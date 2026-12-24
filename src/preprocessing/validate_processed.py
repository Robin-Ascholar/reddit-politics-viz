"""Validate hashes, schemas, counts, identities and joins in one generated package.

Usage: python -m src.preprocessing.validate_processed data/processed/course/reddit_ideology_v1
"""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import tempfile

import pyarrow.parquet as pq

from .common import (ROOT, REMOVED, RECORD_UNITS, DOCUMENT_SCHEMA, RECORD_SCHEMA, Statistics, author_name,
                     file_hash, fingerprint, inside, load_json, run_cli, source_entry,
                     timestamp, verified_input)
from .preprocess_supplementary import (NATIVE_OCCURRENCE_SCHEMA, OCCURRENCE_SCHEMA,
                                      PATH_SCHEMA, POST_SCHEMA, RELATION_SCHEMA)

SCHEMAS = {"records.parquet": RECORD_SCHEMA, "messages.parquet": RECORD_SCHEMA,
           "text_sample.parquet": RECORD_SCHEMA, "documents.parquet": DOCUMENT_SCHEMA,
           "paths.parquet": PATH_SCHEMA, "path_messages.parquet": OCCURRENCE_SCHEMA,
           "posts.parquet": POST_SCHEMA, "record_occurrences.parquet": NATIVE_OCCURRENCE_SCHEMA,
           "comment_relations.parquet": RELATION_SCHEMA}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parquet_rows(path):
    for batch in pq.ParquetFile(path).iter_batches(batch_size=256):
        yield from batch.to_pylist()


def validate_package(directory, root=ROOT, verify_inputs=False):
    directory, root = Path(directory).resolve(), Path(root).resolve()
    manifest = load_json(directory / "manifest.json")
    quality = load_json(directory / "quality_report.json")
    source = source_entry(root, manifest["source_id"])
    require(manifest["schema_version"] == 1, "Unsupported package schema")
    require(manifest["source_role"] == source["source_role"], "Registry/package source role mismatch")
    require(manifest["platform"] == "Reddit", "Wrong platform")
    if verify_inputs:
        for item in manifest["inputs"]:
            verified_input(root, item)
        for parent in manifest["parent_manifests"]:
            require(file_hash(inside(root, parent["path"])) == parent["sha256"], "Parent manifest hash mismatch")
    artifacts = {}
    for item in manifest["artifacts"]:
        name = item["path"]
        require(name not in artifacts and Path(name).name == name, "Duplicate or nonlocal artifact name")
        path = inside(directory, name)
        require(path.is_file(), f"Missing artifact: {name}")
        require(path.stat().st_size == item["bytes"] and file_hash(path) == item["sha256"], f"Artifact hash/size mismatch: {name}")
        artifacts[name] = item
    require("quality_report.json" in artifacts and "daily_counts.csv" in artifacts, "Missing quality/daily artifacts")
    expected_tables = manifest["record_count"]
    require(manifest["record_units"] == {name: RECORD_UNITS[name] for name in expected_tables}, "Wrong or missing record units")
    require(expected_tables == quality["table_rows"], "Manifest/quality table counts disagree")
    require(set(expected_tables) == {name for name in artifacts if name.endswith(".parquet")}, "Artifact/table inventory mismatch")
    for name, count in expected_tables.items():
        require(name in SCHEMAS, f"Unknown table: {name}")
        table = pq.ParquetFile(directory / name)
        require(table.schema_arrow.equals(SCHEMAS[name]), f"Wrong schema: {name}")
        require(table.metadata.num_rows == count == artifacts[name]["rows"], f"Row count mismatch: {name}")
    require("documents.parquet" in expected_tables, "Missing document table")
    require(("records.parquet" in expected_tables) != ("messages.parquet" in expected_tables), "Expected exactly one primary record table")
    stats = Statistics()
    main = "records.parquet" if "records.parquet" in expected_tables else "messages.parquet"
    inputs = {item["path"]: item["sha256"] for item in manifest["inputs"]}
    with tempfile.TemporaryDirectory(prefix="reddit-preprocess-validation-") as temporary:
        index = sqlite3.connect(Path(temporary) / "checks.sqlite")
        index.execute("CREATE TABLE ids (kind TEXT,key TEXT,value TEXT,PRIMARY KEY(kind,key))")

        def put(kind, key, value=""):
            require(isinstance(key, str) and bool(key), f"Missing {kind} identity")
            try:
                index.execute("INSERT INTO ids VALUES (?,?,?)", (kind, key, value))
            except sqlite3.IntegrityError as error:
                raise ValueError(f"Duplicate {kind} identity: {key}") from error

        def get(kind, key):
            value = index.execute("SELECT value FROM ids WHERE kind=? AND key=?", (kind, key)).fetchone()
            return value[0] if value else None

        for row in parquet_rows(directory / "documents.parquet"):
            require(row["source_id"] == manifest["source_id"] and row["source_role"] == manifest["source_role"], "Mixed document sources")
            require(row["document_id"] == "doc_" + fingerprint(row["source_id"], row["text_kind"], row["text"]), "Wrong document fingerprint")
            require(row["word_count"] == len(row["text"].split()), "Wrong document word count")
            put("document", row["document_id"], fingerprint(row["text_kind"], row["text"], row["is_text_eligible"]))
        for row in parquet_rows(directory / main):
            require(row["source_id"] == manifest["source_id"] and row["source_role"] == manifest["source_role"], "Mixed record sources")
            require(row["platform"] == "Reddit" and row["record_type"] in manifest["record_type"], "Wrong record platform/type")
            require(inputs.get(row["source_file"]) == row["source_sha256"], "Record provenance is not a verified input")
            require(row["source_row"] >= 0, "Invalid source row")
            require(row["subreddit"] == row["subreddit"].lower(), "Community names must be lowercase")
            require(row["author"] == author_name(row["author_raw"]), "Invalid normalized author")
            require(row["word_count"] == len(row["text"].split()), "Wrong record word count")
            config = manifest["config"]
            eligible = bool(row["text"]) and row["text"].lower() not in REMOVED and row["word_count"] >= config["min_words"]
            eligible = eligible and not (config["exclude_long_text"] and row["word_count"] > config["max_words"])
            require(row["is_text_eligible"] == eligible, "Text eligibility/config mismatch")
            created = row["created_utc"]
            require(row["is_time_eligible"] == (created is not None), "Time eligibility mismatch")
            if created is not None:
                require(timestamp(created) == created and row["date_utc"] == datetime.fromtimestamp(created, timezone.utc).strftime("%Y-%m-%d"), "Invalid UTC date/seconds")
            else:
                require(row["date_utc"] is None, "Missing timestamp acquired a fabricated date")
            if row["document_id"]:
                require(get("document", row["document_id"]) == fingerprint(row["text_kind"], row["text"], row["is_text_eligible"]), "Missing or inconsistent linked document")
                index.execute("INSERT OR IGNORE INTO ids VALUES ('used_document',?,'')", (row["document_id"],))
            else:
                require(not row["is_text_eligible"], "Eligible record has no document")
            identity = {"native_id": row["native_id"], "author": row["author"], "record_type": row["record_type"], "row_hash": fingerprint(row)}
            put("record", row["record_id"], json.dumps(identity))
            if row["native_id"]:
                require(row["id_kind"] == "native_reddit", "Native identity not marked as native")
                put("native", row["native_id"], row["record_id"])
            else:
                require(row["id_kind"] != "native_reddit", "Proxy identity marked as native")
            json.loads(row["metadata_json"])
            stats.add(row)
        orphan_count = index.execute("SELECT count(*) FROM ids d WHERE kind='document' AND NOT EXISTS (SELECT 1 FROM ids u WHERE u.kind='used_document' AND u.key=d.key)").fetchone()[0]
        require(orphan_count == 0, "Unreferenced documents")
        for key, value in stats.report().items():
            require(quality[key] == value, f"Quality aggregate mismatch: {key}")
        require(manifest["time_range_utc"] == {"first": stats.minimum, "last": stats.maximum, "timezone": "UTC"}, "Time range mismatch")
        daily = {}
        with (directory / "daily_counts.csv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                key = (row["subreddit"], row["record_type"], row["date_utc"])
                require(key not in daily, "Duplicate daily aggregate")
                daily[key] = Counter(records=int(row["records"]), text_eligible=int(row["text_eligible"]))
        require(daily == stats.daily, "Daily counts disagree with primary records")
        if "text_sample.parquet" in expected_tables:
            sample_counts = Counter()
            for row in parquet_rows(directory / "text_sample.parquet"):
                original = get("record", row["record_id"])
                require(original is not None and row["is_text_eligible"], "Invalid sample member")
                require(json.loads(original)["row_hash"] == fingerprint(row), "Sample changed a source observation")
                put("sample", row["record_id"])
                sample_counts[row["subreddit"]] += 1
            limit = manifest["config"]["sample_per_community"]
            require(all(sample_counts[c] == min(limit, v["text_eligible"]) for c, v in stats.communities.items()), "Wrong per-community sample size")
        if "paths.parquet" in expected_tables:
            for row in parquet_rows(directory / "posts.parquet"):
                require(row["source_id"] == manifest["source_id"], "Mixed post sources")
                put("post_proxy", row["post_fingerprint"])
            for row in parquet_rows(directory / "paths.parquet"):
                require(row["source_id"] == manifest["source_id"], "Mixed path sources")
                require(get("post_proxy", row["post_fingerprint"]) is not None, "Unresolved path post proxy")
                put("path", row["path_id"], str(row["message_count"]))
            counts = Counter()
            for row in parquet_rows(directory / "path_messages.parquet"):
                require(row["source_id"] == manifest["source_id"], "Mixed occurrence sources")
                length = get("path", row["path_id"])
                require(length is not None and 0 <= row["position"] < int(length), "Invalid path/position")
                require(get("record", row["record_id"]) is not None, "Unresolved path message")
                put("path_position", row["path_id"] + ":" + str(row["position"]))
                counts[row["path_id"]] += 1
            for path_id, length in index.execute("SELECT key,value FROM ids WHERE kind='path'"):
                require(counts[path_id] == int(length), "Path occurrence count mismatch")
            require(quality["input_paths"] == quality["retained_paths"] + quality["rejected_paths"], "Input paths do not reconcile")
            require(quality["retained_paths"] == expected_tables["paths.parquet"], "Retained path count mismatch")
            require(quality["message_occurrences"] == expected_tables["path_messages.parquet"], "Message occurrence count mismatch")
            require(quality["repeated_message_occurrences"] == quality["message_occurrences"] - expected_tables[main], "Message dedup counts do not reconcile")
        if "record_occurrences.parquet" in expected_tables:
            for row in parquet_rows(directory / "record_occurrences.parquet"):
                require(get("record", row["record_id"]) is not None, "Unresolved native occurrence")
                require(inputs.get(row["source_file"]) == row["source_sha256"], "Wrong occurrence provenance")
                put("native_occurrence", fingerprint(row["query_index"], row["source_row"]))
            resolved = total = 0
            for row in parquet_rows(directory / "comment_relations.parquet"):
                record = get("record", row["record_id"])
                require(record is not None and json.loads(record)["record_type"] == "comment", "Relation source is not a comment")
                put("relation", row["record_id"])
                parent_id = get("native", row["parent_key"]) if row["parent_key"] else None
                post_id = get("native", row["post_key"]) if row["post_key"] else None
                require(row["parent_resolved"] == (parent_id is not None) and row["parent_record_id"] == parent_id, "Parent resolution mismatch")
                require(row["post_resolved"] == (post_id is not None), "Post resolution mismatch")
                parent_author = json.loads(get("record", parent_id))["author"] if parent_id else None
                require(row["parent_author"] == parent_author, "Fabricated parent author")
                total += 1
                resolved += int(row["parent_resolved"])
            require(quality["input_occurrences"] == expected_tables["record_occurrences.parquet"], "Input occurrence count mismatch")
            require(quality["input_occurrences"] == expected_tables[main] + quality["duplicate_occurrences"], "Native dedup counts do not reconcile")
            require(total == quality["comments"] and resolved == quality["resolved_parents"], "Relation quality counts disagree")
        if manifest["source_role"] == "course_primary":
            require(quality["input_records"] == expected_tables[main] == quality["retained_source_records"], "Course records lost during processing")
            require(quality["discarded_source_records"] == 0, "Unexpected discarded course observations")
        index.close()
    return quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--verify-inputs", action="store_true", help="Also rehash raw files and parent manifests")
    args = parser.parse_args()
    quality = validate_package(args.directory, args.root, args.verify_inputs)
    print("PASS:", args.directory, quality["table_rows"])


if __name__ == "__main__":
    run_cli(main)
