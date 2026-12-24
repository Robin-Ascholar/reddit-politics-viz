"""python -m src.preprocessing.preprocess_supplementary --source binghamton|arctic"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json

import pyarrow as pa
import pyarrow.parquet as pq

from .common import (DOCUMENT_SCHEMA, RECORD_SCHEMA, add_arguments, author_name, canonical,
                     configuration, fingerprint, inside, load_json, make_record, package,
                     run_cli, source_entry, timestamp, verified_input)

HF = "supplementary_binghamton_2024_election"
QUALIFIED = HF + "_qualified_2024_07_to_11"
ARCTIC = "supplementary_arctic_shift_probes"
START, END = 1719792000, 1733011200  # [2024-07-01, 2024-12-01), UTC

PATH_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("path_id", pa.string()), ("post_fingerprint", pa.string()),
    ("subreddit", pa.string()), ("source_file", pa.string()), ("source_row", pa.int64()),
    ("message_count", pa.int64()), ("metadata_json", pa.string()),
])
OCCURRENCE_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("path_id", pa.string()), ("record_id", pa.string()),
    ("position", pa.int64()), ("serialization_role", pa.string()), ("metadata_json", pa.string()),
])
POST_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("post_fingerprint", pa.string()), ("subreddit", pa.string()),
    ("author", pa.string()), ("created_utc", pa.int64()), ("title", pa.string()),
    ("metadata_json", pa.string()),
])
NATIVE_OCCURRENCE_SCHEMA = pa.schema([
    ("record_id", pa.string()), ("source_file", pa.string()), ("source_sha256", pa.string()),
    ("source_row", pa.int64()), ("query_index", pa.int64()), ("sampling", pa.string()),
    ("metadata_json", pa.string()),
])
RELATION_SCHEMA = pa.schema([
    ("record_id", pa.string()), ("native_id", pa.string()), ("parent_id_raw", pa.string()),
    ("link_id_raw", pa.string()), ("parent_key", pa.string()), ("post_key", pa.string()),
    ("author", pa.string()), ("parent_record_id", pa.string()), ("parent_author", pa.string()),
    ("parent_resolved", pa.bool_()), ("post_resolved", pa.bool_()),
])


def checked_manifest(root, source):
    path = inside(root, source["manifest"])
    manifest = load_json(path)
    if manifest["source_id"] != source["source_id"] or manifest["source_role"] != "supplementary_reference":
        raise ValueError("Supplementary manifest identity mismatch")
    return path, manifest


def binghamton(args):
    root, config = args.root.resolve(), configuration(args)
    config.update(time_filter={"after_inclusive": START, "before_exclusive": END},
                  message_identity="SHA256(community, raw author, raw timestamp, exact raw text); proxy only")
    source = source_entry(root, QUALIFIED)
    qualified_path, qualified = checked_manifest(root, source)
    parent_source = source_entry(root, HF)
    raw_manifest_path, raw_manifest = checked_manifest(root, parent_source)
    if inside(root, qualified["path"]).is_file():
        inputs = [verified_input(root, qualified)]
        input_kind = "qualified"
    else:
        inputs = [verified_input(root, item) for item in raw_manifest["files"]]
        input_kind = "raw_with_strict_time_filter"
    config["input_kind"] = input_kind
    counts = Counter(input_paths=0, retained_paths=0, rejected_paths=0, message_occurrences=0,
                     metadata_conflicts=0, paths_with_missing_community=0)
    with package(root, "data/processed/supplementary/binghamton_2024_election", source, config, args.overwrite) as output:
        output.inputs = inputs
        output.parent(qualified_path)
        output.parent(raw_manifest_path)
        messages = output.sink("messages.parquet", RECORD_SCHEMA)
        output.sink("documents.parquet", DOCUMENT_SCHEMA)
        paths = output.sink("paths.parquet", PATH_SCHEMA)
        occurrences = output.sink("path_messages.parquet", OCCURRENCE_SCHEMA)
        posts = output.sink("posts.parquet", POST_SCHEMA)
        for item in inputs:
            source_row = 0
            for batch in pq.ParquetFile(inside(root, item["path"])).iter_batches(batch_size=256):
                for raw in batch.to_pylist():
                    number = source_row
                    source_row += 1
                    counts["input_paths"] += 1
                    meta = raw.get("metadata") or {}
                    post = meta.get("post") or {}
                    conversation = raw.get("conversations") or []
                    times = [post.get("created_utc")] + [(m.get("metadata") or {}).get("created_utc") for m in conversation]
                    valid = bool(conversation) and all(timestamp(t) is not None and START <= timestamp(t) < END for t in times)
                    if not valid:
                        counts["rejected_paths"] += 1
                        if input_kind == "qualified":
                            raise ValueError("Registered qualified subset contains an out-of-window path")
                        continue
                    counts["retained_paths"] += 1
                    community = ((meta.get("subreddit") or {}).get("name") or "unknown").lower()
                    counts["paths_with_missing_community"] += int(community == "unknown")
                    post_id = "post_proxy_" + fingerprint(community, post.get("author"), post.get("created_utc"), post.get("title"))
                    path_id = "path_" + fingerprint(QUALIFIED, item["path"], item["sha256"], number)
                    paths.add(dict(source_id=QUALIFIED, path_id=path_id, post_fingerprint=post_id,
                                   subreddit=community, source_file=item["path"], source_row=number,
                                   message_count=len(conversation), metadata_json=canonical(meta)))
                    if output.index.first("post", post_id):
                        posts.add(dict(source_id=QUALIFIED, post_fingerprint=post_id, subreddit=community,
                                       author=author_name(post.get("author")), created_utc=timestamp(post.get("created_utc")),
                                       title=post.get("title"), metadata_json=canonical(post)))
                    for position, message in enumerate(conversation):
                        m = message.get("metadata") or {}
                        content = message.get("content")
                        record_id = "message_proxy_" + fingerprint(community, m.get("author"), m.get("created_utc"), content)
                        counts["message_occurrences"] += 1
                        metadata = canonical(m)
                        occurrences.add(dict(source_id=QUALIFIED, path_id=path_id, record_id=record_id,
                                             position=position, serialization_role=message.get("role"), metadata_json=metadata))
                        if output.index.first("message", record_id, metadata):
                            row = make_record(source, item, number, record_id, "message", "serialized_message",
                                              content, community, m.get("created_utc"), config,
                                              author=m.get("author"), metrics={"score": m.get("score"), "num_upvotes": m.get("upvotes")},
                                              metadata=m, id_kind="message_fingerprint_proxy")
                            messages.add(row)
                            output.document(row)
                            output.stats.add(row)
                        elif output.index.get("message", record_id) != metadata:
                            counts["metadata_conflicts"] += 1
                if counts["input_paths"] % 25600 == 0:
                    print(f"BINGHAMTON: {counts['input_paths']} paths, {messages.count} message proxies", flush=True)
        if paths.count != qualified["conversation_rows"] or occurrences.count != qualified["message_occurrences"]:
            raise ValueError("Retained path/message-occurrence counts disagree with the qualified manifest")
        quality = output.finish({
            **dict(counts), "unique_message_proxies": messages.count,
            "repeated_message_occurrences": occurrences.count - messages.count,
            "record_types": ["message", "post", "conversation_path"],
            "sampling": {"scope": "Strict time-qualified paths only; original provider sampling is not fully documented",
                         "message_unit": "community/author/time/exact-text fingerprint proxy",
                         "metadata_conflicts": "First occurrence supplies message metadata; every occurrence retains its own metadata"},
        }, [
            "Message/post fingerprints are proxies, not native Reddit IDs; collisions/false merges are possible, especially for missing authors.",
            "Path ordering and user/assistant serialization roles do not establish real reply edges or ideology labels.",
            "No Liberal community; not a substitute for the course's two-community comparison.",
            "Coverage ends near November 8; no complete 30-day post-election window or activity census.",
            "Post metadata is separate; it is not counted again as an independent message.",
        ])
        print(f"PASS: {paths.count} paths, {occurrences.count} occurrences, {messages.count} message proxies; {output.output}")
        return quality


def native_key(value, kind=None):
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    if value.startswith(("t1_", "t3_")):
        prefix, suffix = value.split("_", 1)
        if kind and prefix != kind:
            return None
    elif kind:
        prefix, suffix = kind, value
    else:
        return None  # Never guess whether an untyped parent is a post or comment.
    return prefix + "_" + suffix if suffix and all(c in "0123456789abcdefghijklmnopqrstuvwxyz" for c in suffix) else None


def arctic(args):
    root, config = args.root.resolve(), configuration(args)
    source = source_entry(root, ARCTIC)
    manifest_path, manifest = checked_manifest(root, source)
    queries = manifest["queries"]
    indexed = [(number, q, verified_input(root, q)) for number, q in enumerate(queries) if q["status"] == "downloaded"]
    counts = Counter(input_occurrences=0, unique_records=0, duplicate_occurrences=0,
                     invalid_native_ids=0, metadata_conflicts=0, comments=0,
                     resolved_parents=0, resolved_posts=0)
    with package(root, "data/processed/supplementary/arctic_shift_probes", source, config, args.overwrite) as output:
        output.inputs = [item for _, _, item in indexed]
        output.parent(manifest_path)
        records = output.sink("records.parquet", RECORD_SCHEMA)
        output.sink("documents.parquet", DOCUMENT_SCHEMA)
        occurrences = output.sink("record_occurrences.parquet", NATIVE_OCCURRENCE_SCHEMA)
        relations = output.sink("comment_relations.parquet", RELATION_SCHEMA)
        for query_index, query, item in indexed:
            raw_rows = load_json(inside(root, item["path"]))["data"]
            if not isinstance(raw_rows, list) or len(raw_rows) != query["records"]:
                raise ValueError("API response count disagrees with the query manifest")
            kind = query["kind"]
            if kind not in {"posts", "comments"}:
                raise ValueError(f"Unknown API record kind: {kind}")
            for number, raw in enumerate(raw_rows):
                counts["input_occurrences"] += 1
                community = raw.get("subreddit", "").lower()
                created = timestamp(raw.get("created_utc"))
                after = int(datetime.fromisoformat(query["query"]["after"]).replace(tzinfo=timezone.utc).timestamp())
                before = int(datetime.fromisoformat(query["query"]["before"]).replace(tzinfo=timezone.utc).timestamp())
                if community != query["query"]["subreddit"].lower() or created is None or not after <= created < before:
                    raise ValueError("API row violates its community/time query scope")
                native = native_key(raw.get("id"), "t3" if kind == "posts" else "t1")
                record_id = ARCTIC + ":" + native if native else "row_" + fingerprint(ARCTIC, item["path"], item["sha256"], number)
                counts["invalid_native_ids"] += int(native is None)
                original = canonical(raw)
                occurrences.add(dict(record_id=record_id, source_file=item["path"], source_sha256=item["sha256"],
                                     source_row=number, query_index=query_index, sampling=query["sampling"], metadata_json=original))
                if not output.index.first("native", record_id, original):
                    counts["duplicate_occurrences"] += 1
                    counts["metadata_conflicts"] += int(output.index.get("native", record_id) != original)
                    continue
                counts["unique_records"] += 1
                text = raw.get("body") if kind == "comments" else "\n\n".join(
                    text for text in [raw.get("title"), raw.get("selftext")] if isinstance(text, str) and text.strip() and text.strip().lower() not in {"[removed]", "[deleted]"})
                row = make_record(source, item, number, record_id, "comment" if kind == "comments" else "post",
                                  "comment_body" if kind == "comments" else "post_title_and_selftext",
                                  text, community, created, config, author=raw.get("author"), native_id=native,
                                  url=raw.get("permalink"), metrics={"score": raw.get("score"), "num_comments": raw.get("num_comments")},
                                  metadata=raw, id_kind="native_reddit" if native else "source_row_proxy")
                records.add(row)
                output.document(row)
                output.stats.add(row)
                if native:
                    output.index.first("node", native, canonical({"record_id": record_id, "author": row["author"]}))
                if kind == "comments":
                    counts["comments"] += 1
                    output.index.first("relation", record_id, canonical({"record_id": record_id, "native_id": native,
                        "parent_id_raw": raw.get("parent_id"), "link_id_raw": raw.get("link_id"),
                        "parent_key": native_key(raw.get("parent_id")), "post_key": native_key(raw.get("link_id"), "t3"), "author": row["author"]}))
        cursor = output.index.connection.execute("SELECT value FROM identities WHERE namespace='relation' ORDER BY key")
        for (value,) in cursor:
            row = json.loads(value)
            parent = output.index.get("node", row["parent_key"]) if row["parent_key"] else None
            post = output.index.get("node", row["post_key"]) if row["post_key"] else None
            parent = json.loads(parent) if parent else {}
            row.update(parent_record_id=parent.get("record_id"), parent_author=parent.get("author"),
                       parent_resolved=bool(parent), post_resolved=post is not None)
            relations.add(row)
            counts["resolved_parents"] += int(row["parent_resolved"])
            counts["resolved_posts"] += int(row["post_resolved"])
        quality = output.finish({
            **dict(counts), "parent_resolution_rate": counts["resolved_parents"] / counts["comments"] if counts["comments"] else None,
            "query_statuses": [{"query": q["query"], "kind": q["kind"], "status": q["status"], "sampling": q["sampling"]} for q in queries],
            "record_types": ["post", "comment"],
            "sampling": {"scope": "Bounded archive availability probes, not random or comprehensive",
                         "query_count": len(queries), "failed_queries": sum(q["status"] != "downloaded" for q in queries),
                         "deduplication": "source_id + typed native ID; first observation retained, all occurrences kept"},
        }, [
            "Missing parent/post nodes stay unresolved; no fabricated reply edges or author identities.",
            "Deleted author placeholders are null; they never become one shared user.",
            "A reply happens within its recorded community; activity in multiple communities is not proof of cross-ideology replies.",
            "Capped samples and failed requests do not support full activity rates or global interaction rankings.",
        ])
        print(f"PASS: {records.count} native/proxy records, {counts['resolved_parents']}/{counts['comments']} parents resolved; {output.output}")
        return quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_arguments(parser)
    parser.add_argument("--source", required=True, choices=["binghamton", "arctic"])
    args = parser.parse_args()
    (binghamton if args.source == "binghamton" else arctic)(args)


if __name__ == "__main__":
    run_cli(main)
