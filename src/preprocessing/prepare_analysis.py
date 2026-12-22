"""Derive audited model inputs without modifying canonical source observations."""

import argparse
from collections import Counter, defaultdict
import csv
import heapq
from pathlib import Path

import pyarrow as pa

from .common import ROOT, Sink, file_hash, fingerprint, inside, load_json, run_cli, save_json
from .derived import atomic_directory, inventory_manifest, rows, verify_inventory, verify_parent
from .text_quality import Groups, HARD_NOISE, PROFILES, WIDGET_RULES, canonical_url, chunks, inspect_text, prepare_model_text, split_for

PACKAGES = {
    "course": "course/reddit_ideology_v1",
    "binghamton": "supplementary/binghamton_2024_election",
    "arctic": "supplementary/arctic_shift_probes",
}
READY_VERSION = "1.2.0"
DOC_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("document_id", pa.string()), ("model_document_id", pa.string()),
    ("text_kind", pa.string()), ("original_word_count", pa.int64()), ("word_count", pa.int64()),
    ("canonical_text_eligible", pa.bool_()), ("text_changed", pa.bool_()),
    ("quality_flags", pa.list_(pa.string())), ("letter_ratio", pa.float64()), ("repetition_ratio", pa.float64()),
    ("is_lenient", pa.bool_()), ("is_recommended", pa.bool_()), ("is_strict", pa.bool_()),
    ("analysis_reasons", pa.list_(pa.string())), ("strict_reasons", pa.list_(pa.string())),
    ("split_group", pa.string()), ("split", pa.string()), ("chunk_count", pa.int64()),
])
RECORD_INDEX_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("source_role", pa.string()), ("record_id", pa.string()),
    ("document_id", pa.string()), ("model_document_id", pa.string()), ("record_type", pa.string()),
    ("subreddit", pa.string()), ("date_utc", pa.string()), ("created_utc", pa.int64()),
    ("domain", pa.string()), ("canonical_url", pa.string()), ("word_count", pa.int64()),
    ("canonical_text_eligible", pa.bool_()), ("is_time_eligible", pa.bool_()),
    ("is_lenient", pa.bool_()), ("is_recommended", pa.bool_()), ("is_strict", pa.bool_()),
    ("analysis_flags", pa.list_(pa.string())), ("analysis_reasons", pa.list_(pa.string())),
    ("split_group", pa.string()), ("split", pa.string()),
])
CHUNK_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("model_document_id", pa.string()), ("text_kind", pa.string()),
    ("chunk_id", pa.string()), ("chunk_index", pa.int64()), ("start_word", pa.int64()), ("end_word", pa.int64()),
    ("word_count", pa.int64()), ("new_words", pa.int64()), ("text", pa.string()),
    ("split_group", pa.string()), ("split", pa.string()),
])
RECORD_COLUMNS = ["source_id", "source_role", "record_id", "document_id", "record_type", "subreddit", "date_utc",
                  "created_utc", "url", "word_count", "is_text_eligible", "is_time_eligible"]


def chunk_count(words, size, overlap):
    return 1 + (max(0, words - size) + size - overlap - 1) // (size - overlap) if words else 0


def prepare(root, key, overwrite=False, seed=42, size=384, overlap=48, review_limit=3):
    root = Path(root).resolve()
    if size < 1 or not 0 <= overlap < size or review_limit < 1:
        raise ValueError("Invalid chunk size, overlap or review limit")
    origin = root / "data/processed" / PACKAGES[key]
    parent = verify_parent(origin, root)
    parent_hash = file_hash(origin / "manifest.json")
    source, role = parent["source_id"], parent["source_role"]
    primary = "messages.parquet" if "messages.parquet" in parent["record_count"] else "records.parquet"
    destination = root / "data/processed/analysis_ready" / key
    features, groups, urls = {}, Groups(), {}
    print("AUDIT DOCUMENTS:", key, flush=True)
    for row in rows(origin / "documents.parquet", batch_size=64):
        text, audit = inspect_text(row["text"], row["text_kind"], row["is_text_eligible"])
        model_id = "model_" + fingerprint(source, row["text_kind"], text)
        features[row["document_id"]] = dict(
            source_id=source, document_id=row["document_id"], model_document_id=model_id,
            text_kind=row["text_kind"], original_word_count=row["word_count"], word_count=audit["word_count"],
            canonical_text_eligible=row["is_text_eligible"], text_changed=audit["text_changed"],
            quality_flags=audit["quality_flags"], letter_ratio=audit["letter_ratio"], repetition_ratio=audit["repetition_ratio"],
            **{"is_" + profile: audit["eligibility"][profile] for profile in PROFILES},
            analysis_reasons=audit["reasons"]["recommended"], strict_reasons=audit["reasons"]["strict"],
            chunk_count=chunk_count(audit["word_count"], size, overlap) if audit["eligibility"]["recommended"] else 0)
        if len(features) % 50000 == 0:
            print("AUDITED", key, len(features), "documents", flush=True)
    # Exact model content and repeated normalized URLs share one split group.
    for row in rows(origin / primary, RECORD_COLUMNS):
        feature = features.get(row["document_id"])
        if feature and feature["is_recommended"]:
            model_id = feature["model_document_id"]
            groups.find(model_id)
            _, url = canonical_url(row["url"])
            if row["record_type"] == "article" and url:
                groups.union(model_id, urls.setdefault(url, model_id))
    for feature in features.values():
        group = groups.find(feature["model_document_id"])
        feature.update(split_group=group, split=split_for(group, seed))
    summary = dict(source_id=source, source_role=role, canonical_records=parent["record_count"][primary],
                   record_profiles={profile: 0 for profile in PROFILES}, by_community={},
                   exclusion_reasons={}, quality_flags={}, split_records={},
                   document_profiles={profile: sum(f["is_" + profile] for f in features.values()) for profile in PROFILES})
    communities, reasons, flags, splits = defaultdict(Counter), Counter(), Counter(), Counter()
    heaps, candidates = {}, {}
    with atomic_directory(destination, overwrite) as stage:
        doc_sink = Sink(stage / "document_index.parquet", DOC_SCHEMA)
        record_sink = Sink(stage / "record_index.parquet", RECORD_INDEX_SCHEMA)
        chunk_sink = Sink(stage / "model_chunks.parquet", CHUNK_SCHEMA)
        try:
            for feature in features.values():
                doc_sink.add(feature)
            for original in rows(origin / primary, RECORD_COLUMNS):
                feature = features.get(original["document_id"])
                domain, url = canonical_url(original["url"])
                record = {name: original[name] for name in ["source_id", "source_role", "record_id", "document_id", "record_type", "subreddit", "date_utc", "created_utc", "is_time_eligible"]}
                record.update(domain=domain, canonical_url=url, canonical_text_eligible=original["is_text_eligible"],
                              model_document_id=feature["model_document_id"] if feature else None,
                              word_count=feature["word_count"] if feature else original["word_count"],
                              analysis_flags=feature["quality_flags"] if feature else [],
                              analysis_reasons=feature["analysis_reasons"] if feature else ["no_usable_document"],
                              split_group=feature["split_group"] if feature else None,
                              split=feature["split"] if feature else None,
                              **{"is_" + profile: bool(feature and feature["is_" + profile]) for profile in PROFILES})
                record_sink.add(record)
                community = communities[record["subreddit"]]
                community.update(records=1, canonical_text_eligible=int(original["is_text_eligible"]))
                for profile in PROFILES:
                    count = int(record["is_" + profile])
                    summary["record_profiles"][profile] += count
                    community[profile] += count
                reasons.update(record["analysis_reasons"])
                flags.update(record["analysis_flags"])
                if record["is_recommended"]:
                    splits[record["split"]] += 1
                strata = {"recommended" if record["is_recommended"] else "excluded"}
                strata.update(record["analysis_flags"])
                if record["word_count"] > 100000:
                    strata.add("over_100000_words")
                if record["word_count"] < 50:
                    strata.add("under_50_words")
                rank = int(fingerprint(seed, record["record_id"]), 16)
                for stratum in strata:
                    heap = heaps.setdefault((record["subreddit"], stratum), [])
                    item = (-rank, record["record_id"])
                    if len(heap) < review_limit:
                        heapq.heappush(heap, item)
                        candidates[record["record_id"]] = record
                    elif item > heap[0]:
                        heapq.heapreplace(heap, item)
                        candidates[record["record_id"]] = record
            selected = defaultdict(set)
            for (_, stratum), heap in heaps.items():
                for _, record_id in heap:
                    selected[record_id].add(stratum)
            by_document = defaultdict(list)
            for record_id in sorted(selected):
                by_document[candidates[record_id]["document_id"]].append(record_id)
            previews, emitted = {}, set()
            print("WRITE MODEL CHUNKS:", key, flush=True)
            for original in rows(origin / "documents.parquet", batch_size=64):
                feature = features[original["document_id"]]
                text, _ = prepare_model_text(original["text"], original["text_kind"])
                if original["document_id"] in by_document:
                    middle = max(0, len(text) // 2 - 120)
                    previews[original["document_id"]] = (text[:240], text[middle:middle + 240], text[-240:])
                model_id = feature["model_document_id"]
                if feature["is_recommended"] and model_id not in emitted:
                    emitted.add(model_id)
                    for chunk in chunks(text, size, overlap):
                        chunk_sink.add(dict(source_id=source, model_document_id=model_id, text_kind=feature["text_kind"],
                            chunk_id="chunk_" + fingerprint(model_id, size, overlap, chunk["chunk_index"], chunk["start_word"], chunk["end_word"]),
                            split_group=feature["split_group"], split=feature["split"], **chunk))
            fields = ["source_id", "subreddit", "record_id", "document_id", "model_document_id", "word_count", "is_recommended",
                      "strata", "analysis_flags", "analysis_reasons", "start_excerpt", "middle_excerpt", "end_excerpt", "reviewer", "decision", "notes"]
            with (stage / "review_sample.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                for record_id in sorted(selected):
                    row = candidates[record_id]
                    first, middle, last = previews.get(row["document_id"], ("", "", ""))
                    writer.writerow({**{name: row[name] for name in fields if name in row},
                                     "strata": ";".join(sorted(selected[record_id])),
                                     "analysis_flags": ";".join(row["analysis_flags"]),
                                     "analysis_reasons": ";".join(row["analysis_reasons"]),
                                     "start_excerpt": first, "middle_excerpt": middle, "end_excerpt": last,
                                     "reviewer": "", "decision": "pending_human_review", "notes": ""})
        finally:
            for sink in [doc_sink, record_sink, chunk_sink]:
                sink.close()
        summary.update(by_community={key: dict(value) for key, value in sorted(communities.items())},
                       exclusion_reasons=dict(sorted(reasons.items())), quality_flags=dict(sorted(flags.items())),
                       split_records=dict(splits), recommended_model_documents=len(emitted),
                       model_chunks=chunk_sink.count, review_records=len(selected),
                       review_status="Stratified audit sample prepared; no human review is claimed")
        save_json(stage / "summary.json", summary)
        inventory_manifest(stage, kind="analysis_ready", pipeline_version=READY_VERSION, source_id=source, source_role=role,
                           parent_package={"path": str(origin.relative_to(root)), "manifest_sha256": parent_hash},
                           config={"seed": seed, "chunk_words": size, "overlap_words": overlap, "profiles": PROFILES,
                                   "non_article_min_words": {"lenient": 1, "recommended": 1, "strict": 3},
                                   "hard_noise": sorted(HARD_NOISE), "recommended_and_strict_reject_high_repetition": True,
                                   "encoding_repair": "ftfy.fix_encoding; restore_byte_a0=False, replace_lossy_sequences=False, decode_inconsistent_utf8=False",
                                   "footer_removal": "articles only; two exact anchored suffixes, at least 50 preceding words",
                                   "comment_widgets": WIDGET_RULES,
                                   "split": "80/10/10 hash groups; exact model content and normalized article URLs stay together",
                                   "url_normalization": "HTTP(S) host without www, path and sorted nontracking query; no registrable-domain guessing",
                                   "word_unit": "whitespace words; not model tokens", "review_per_stratum": review_limit},
                           limitations=["Heuristic usability profiles are not human-validated accuracy labels.",
                                        "Sampled repetition and character ratios are diagnostics, not language or ideology labels.",
                                        "Chunks are parts of a document, not independent observations.",
                                        "Hash splits prevent known exact-content/URL leakage, not all semantic near-duplicates or temporal leakage."])
        verify_inventory(origin)
        if file_hash(origin / "manifest.json") != parent_hash:
            raise ValueError("Canonical package changed during preparation")
        validate_ready(stage)
    print("PASS ANALYSIS READY:", key, summary["record_profiles"], chunk_sink.count, "chunks", flush=True)
    return summary


def validate_ready(directory):
    directory = Path(directory)
    manifest = verify_inventory(directory)
    if manifest.get("kind") != "analysis_ready":
        raise ValueError("Not an analysis-ready package")
    import pyarrow.parquet as pq
    for name, schema in [("document_index.parquet", DOC_SCHEMA), ("record_index.parquet", RECORD_INDEX_SCHEMA), ("model_chunks.parquet", CHUNK_SCHEMA)]:
        if not pq.ParquetFile(directory / name).schema_arrow.equals(schema):
            raise ValueError("Derived schema mismatch: " + name)
    config = manifest["config"]
    documents, models, seen_records, url_splits = {}, {}, set(), {}
    for row in rows(directory / "document_index.parquet"):
        if row["source_id"] != manifest["source_id"]:
            raise ValueError("Mixed document sources")
        if row["document_id"] in documents:
            raise ValueError("Duplicate canonical document")
        documents[row["document_id"]] = row
        if row["split"] != split_for(row["split_group"], config["seed"]):
            raise ValueError("Incorrect document split")
        if row["is_recommended"] != (not row["analysis_reasons"]):
            raise ValueError("Eligibility/reasons mismatch")
        if row["is_recommended"]:
            value = (row["word_count"], row["text_kind"], row["split_group"], row["split"], row["chunk_count"])
            if models.setdefault(row["model_document_id"], value) != value:
                raise ValueError("Inconsistent normalized model identity")
    counts = Counter({profile: 0 for profile in PROFILES})
    communities, reasons, flags, splits = defaultdict(Counter), Counter(), Counter(), Counter()
    for row in rows(directory / "record_index.parquet"):
        if row["source_id"] != manifest["source_id"] or row["source_role"] != manifest["source_role"]:
            raise ValueError("Mixed record sources")
        if row["record_id"] in seen_records:
            raise ValueError("Duplicate source record")
        seen_records.add(row["record_id"])
        doc = documents.get(row["document_id"])
        if row["document_id"] is not None and doc is None:
            raise ValueError("Unresolved document join")
        for profile in PROFILES:
            if row["is_" + profile] != bool(doc and doc["is_" + profile]):
                raise ValueError("Record/profile mismatch")
            counts[profile] += int(row["is_" + profile])
        community = communities[row["subreddit"]]
        community.update(records=1, canonical_text_eligible=int(row["canonical_text_eligible"]))
        for profile in PROFILES:
            community[profile] += int(row["is_" + profile])
        reasons.update(row["analysis_reasons"])
        flags.update(row["analysis_flags"])
        if row["is_recommended"]:
            splits[row["split"]] += 1
        if doc and any(row[key] != doc[key] for key in ["model_document_id", "split_group", "split", "word_count"]):
            raise ValueError("Record/model join mismatch")
        if row["is_recommended"] and row["record_type"] == "article" and row["canonical_url"]:
            if url_splits.setdefault(row["canonical_url"], row["split"]) != row["split"]:
                raise ValueError("Normalized URL leaked across splits")
    current, reconstructed, previous_end, previous_index, seen_models = None, [], 0, -1, set()

    def finish_model():
        if current is not None:
            expected = models[current]
            if len(reconstructed) != expected[0] or previous_index + 1 != expected[4]:
                raise ValueError("Incomplete model chunk coverage")
            if current != "model_" + fingerprint(manifest["source_id"], expected[1], " ".join(reconstructed)):
                raise ValueError("Chunk reconstruction differs from model fingerprint")

    total_chunks = 0
    for row in rows(directory / "model_chunks.parquet"):
        if row["source_id"] != manifest["source_id"]:
            raise ValueError("Mixed chunk sources")
        model_id = row["model_document_id"]
        if model_id != current:
            finish_model()
            if model_id in seen_models or model_id not in models:
                raise ValueError("Repeated or unregistered model chunk group")
            seen_models.add(model_id)
            current, reconstructed, previous_end, previous_index = model_id, [], 0, -1
        expected = models[current]
        tokens = row["text"].split()
        start = previous_end - config["overlap_words"] if previous_index >= 0 else 0
        if (row["chunk_index"] != previous_index + 1 or row["start_word"] != start or
                row["end_word"] != start + len(tokens) or row["word_count"] != len(tokens) or
                not 0 < len(tokens) <= config["chunk_words"] or row["end_word"] > expected[0] or
                (row["end_word"] < expected[0] and len(tokens) != config["chunk_words"]) or
                row["new_words"] != row["end_word"] - previous_end or
                (row["split_group"], row["split"]) != (expected[2], expected[3])):
            raise ValueError("Invalid chunk bounds, split or word accounting")
        overlap = previous_end - start
        if tokens[:overlap] != reconstructed[start:previous_end]:
            raise ValueError("Chunk overlap text mismatch")
        expected_id = "chunk_" + fingerprint(model_id, config["chunk_words"], config["overlap_words"], row["chunk_index"], start, row["end_word"])
        if row["chunk_id"] != expected_id:
            raise ValueError("Incorrect chunk identity")
        reconstructed.extend(tokens[overlap:])
        previous_end, previous_index = row["end_word"], row["chunk_index"]
        total_chunks += 1
    finish_model()
    if seen_models != set(models):
        raise ValueError("Missing model chunks")
    summary = load_json(directory / "summary.json")
    if len(seen_records) != summary["canonical_records"] or dict(counts) != summary["record_profiles"] or total_chunks != summary["model_chunks"]:
        raise ValueError("Derived summary does not reconcile")
    if (summary["by_community"] != {key: dict(value) for key, value in communities.items()} or
            summary["quality_flags"] != dict(flags) or summary["exclusion_reasons"] != dict(reasons) or
            summary["split_records"] != dict(splits) or summary["recommended_model_documents"] != len(models)):
        raise ValueError("Derived quality aggregates do not reconcile")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--source", choices=["all", *PACKAGES], default="all")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--chunk-words", type=int, default=384)
    parser.add_argument("--overlap-words", type=int, default=48)
    args = parser.parse_args()
    for key in PACKAGES if args.source == "all" else [args.source]:
        if args.validate_only:
            validate_ready(args.root / "data/processed/analysis_ready" / key)
            print("PASS VALIDATED:", key)
        else:
            prepare(args.root, key, args.overwrite, size=args.chunk_words, overlap=args.overlap_words)


if __name__ == "__main__":
    run_cli(main)
