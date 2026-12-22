"""python -m src.preprocessing.preprocess_course [--sample-per-community 500]"""

import argparse
import heapq
from pathlib import Path

import pyarrow.parquet as pq

from .common import (DOCUMENT_SCHEMA, RECORD_SCHEMA, add_arguments, configuration,
                     fingerprint, inside, iter_records, load_json, make_record,
                     package, run_cli, source_entry, verified_input)

SOURCE = "course_reddit_ideology_v1"


def preprocess(args):
    root = args.root.resolve()
    config = configuration(args)
    if args.sample_per_community < 0:
        raise ValueError("sample-per-community must be nonnegative")
    config.update(sample_per_community=args.sample_per_community, seed=args.seed)
    source = source_entry(root, SOURCE)
    manifest_path = inside(root, source["manifest"])
    manifest = load_json(manifest_path)
    if manifest["source_id"] != SOURCE or manifest["source_role"] != "course_primary":
        raise ValueError("Course manifest identity mismatch")
    files = [item for item in manifest["files"] if Path(item["path"]).parent.name == "all_articles"]
    if len(files) != 2 or {Path(item["path"]).stem.lower() for item in files} != {"liberal", "conservative"}:
        raise ValueError("Expected exactly the two all_articles source files")
    inputs = [verified_input(root, item) for item in sorted(files, key=lambda item: item["path"])]
    heaps = {}
    with package(root, "data/processed/course/reddit_ideology_v1", source, config, args.overwrite) as output:
        output.inputs = inputs
        output.parent(manifest_path)
        records = output.sink("records.parquet", RECORD_SCHEMA)
        output.sink("documents.parquet", DOCUMENT_SCHEMA)
        for item in inputs:
            community = Path(item["path"]).stem.lower()
            for row_number, raw in enumerate(iter_records(inside(root, item["path"]))):
                record_id = "row_" + fingerprint(SOURCE, item["path"], item["sha256"], row_number)
                row = make_record(source, item, row_number, record_id, "article", "external_news_article",
                                  raw.get("articles"), community, raw.get("created_utc"), config,
                                  url=raw.get("urls"), metrics={key: raw.get(key) for key in ["num_upvotes", "num_comments"]},
                                  metadata={key: value for key, value in raw.items() if key != "articles"})
                records.add(row)
                output.document(row)
                output.stats.add(row)
                if args.sample_per_community and row["is_text_eligible"]:
                    rank = int(fingerprint(args.seed, record_id), 16)
                    heap = heaps.setdefault(community, [])
                    candidate = (-rank, record_id)
                    if len(heap) < args.sample_per_community:
                        heapq.heappush(heap, candidate)
                    elif candidate > heap[0]:
                        heapq.heapreplace(heap, candidate)
                if records.count % 10000 == 0:
                    print(f"COURSE: {records.count} source records", flush=True)
        expected = source.get("primary_record_count")
        if expected is not None and records.count != expected:
            raise ValueError(f"Course input count {records.count} != registered {expected}")
        records.close()
        if args.sample_per_community:
            selected = {record_id for heap in heaps.values() for _, record_id in heap}
            sample = output.sink("text_sample.parquet", RECORD_SCHEMA)
            for batch in pq.ParquetFile(output.staging / "records.parquet").iter_batches(batch_size=256):
                for row in batch.to_pylist():
                    if row["record_id"] in selected:
                        sample.add(row)
        quality = output.finish({
            "input_records": records.count, "retained_source_records": records.count,
            "discarded_source_records": 0, "record_types": ["article"],
            "sampling": {"records": "All all_articles records; balanced/annotated are never appended",
                         "text_sample": "Smallest SHA256(seed,record_id) ranks per community among text-eligible records",
                         "per_community_limit": args.sample_per_community, "seed": args.seed,
                         "sample_unit": "source article observation, not unique content"},
        }, [
            "Articles are shared external news text; community is not an individual ideology label.",
            "Source timestamps are preserved; exact collection/timestamp semantics need provider confirmation.",
            "No native Reddit IDs, authors, or reply edges; Frequency and annotation Yes/No are not interpreted.",
            "Content sharing is preserved via record-to-document links; records are not a Reddit activity census.",
            "Word counts are whitespace counts, not model tokens; long texts are only excluded when explicitly configured.",
        ])
        print(f"PASS: {records.count} records, {quality['table_rows']['documents.parquet']} distinct cleaned documents; {output.output}")
        return quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_arguments(parser)
    parser.add_argument("--sample-per-community", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    preprocess(parser.parse_args())


if __name__ == "__main__":
    run_cli(main)
