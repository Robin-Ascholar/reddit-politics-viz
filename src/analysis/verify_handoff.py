"""Independently verify prepared inputs, sample balance and exploratory denominators."""

import argparse
from collections import Counter
import csv
from pathlib import Path

from src.preprocessing.common import ROOT, file_hash, inside, load_json, run_cli
from src.preprocessing.derived import verify_inventory, rows
from src.preprocessing.prepare_analysis import PACKAGES, validate_ready
from .exploratory import balanced_sample, event_counts


def verify(root, verify_ready=True):
    root = Path(root).resolve()
    for key in PACKAGES:
        folder = root / "data/processed/analysis_ready" / key
        summary = validate_ready(folder) if verify_ready else load_json(folder / "summary.json")
        if not verify_ready:
            verify_inventory(folder)
        manifest = load_json(folder / "manifest.json")
        parent = manifest["parent_package"]
        if file_hash(inside(root, parent["path"]) / "manifest.json") != parent["manifest_sha256"]:
            raise ValueError("Canonical parent package changed: " + key)
        print("PASS READY", key, summary["record_profiles"], flush=True)
    folder = root / "data/processed/exploratory"
    manifest = verify_inventory(folder)
    for key, parent in manifest["parents"].items():
        if file_hash(inside(root, parent["path"]) / "manifest.json") != parent["manifest_sha256"]:
            raise ValueError("Exploratory parent package changed: " + key)
    relations = manifest["canonical_relation_input"]
    if file_hash(inside(root, relations["path"])) != relations["sha256"]:
        raise ValueError("Canonical relation input changed")
    course = list(rows(root / "data/processed/analysis_ready/course/record_index.parquet"))
    with (folder / "sample_members.csv").open(encoding="utf-8", newline="") as stream:
        sample = list(csv.DictReader(stream))
    controlled, _ = balanced_sample(course, cap=5, match_domain=True, month_cap=20)
    quotas = Counter(row["date_utc"][:7] for row in controlled if row["subreddit"] == "conservative")
    configs = {"time_matched": dict(), "time_matched_seed2026": dict(seed=2026), "time_domain_matched": dict(cap=5, match_domain=True, month_cap=20),
               "source_control_reference": dict(month_quotas=quotas), "time_matched_strict": dict(profile="strict")}
    for name, kwargs in configs.items():
        expected, _ = balanced_sample(course, **kwargs)
        actual = [row for row in sample if row["cohort"] == name]
        if Counter(row["record_id"] for row in expected) != Counter(row["record_id"] for row in actual):
            raise ValueError("Matched sample is not reproducible: " + name)
        if len({row["record_id"] for row in actual}) != len(actual):
            raise ValueError("Duplicate record in matched sample")
        print("PASS MATCHED SAMPLE", name, len(actual), flush=True)
    source_control = [row for row in sample if row["cohort"] == "time_domain_matched"]
    reference = [row for row in sample if row["cohort"] == "source_control_reference"]
    if Counter((row["month"], row["community"]) for row in source_control) != Counter((row["month"], row["community"]) for row in reference):
        raise ValueError("Source control and reference differ in month/community sample sizes")
    hosts = Counter((row["month"], row["domain"], row["community"]) for row in source_control)
    if any(hosts[(month, host, "conservative")] != hosts[(month, host, "liberal")] for month, host, _ in hosts):
        raise ValueError("Source-host counts are not balanced between communities")
    print("PASS SOURCE CONTROL: identical month/community counts and paired source hosts", flush=True)
    expected = event_counts(course, manifest["config"]["event_definitions"])
    with (folder / "events.csv").open(encoding="utf-8", newline="") as stream:
        actual = list(csv.DictReader(stream))
    if len(expected) != len(actual):
        raise ValueError("Wrong event window inventory")
    for first, second in zip(expected, actual):
        for field in ["event_id", "date", "community", "window_days", "before", "day", "after", "before_recommended", "day_recommended", "after_recommended"]:
            if str(first[field]) != second[field]:
                raise ValueError("Event denominator differs from source records")
        for phase in ["before", "day", "after"]:
            if not 0 <= int(second[phase + "_keyword_screened"]) <= int(second[phase + "_recommended"]):
                raise ValueError("Keyword candidate count exceeds its denominator")
    print("PASS EVENT DENOMINATORS: 7/14/30 days, event day separate", flush=True)
    print("PASS HANDOFF: integrity and functional checks; human/model accuracy validation remains separate", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--eda-only", action="store_true", help="Reuse completed chunk verification; still verify package inventories")
    args = parser.parse_args()
    verify(args.root, verify_ready=not args.eda_only)


if __name__ == "__main__":
    run_cli(main)
