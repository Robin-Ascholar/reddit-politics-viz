"""Verify V3 delivery against the hashed local count cache, without raw text."""

import argparse
from collections import Counter, defaultdict
import csv
import math
from pathlib import Path

from src.analysis.lexical import GROUPS, RESOURCES, flat_records, score_counts, select_export, sensitivity_row, validate_config, validate_export
from src.preprocessing.common import ROOT, file_hash, load_json
from src.preprocessing.derived import rows, verify_inventory


def verify(root=ROOT):
    root = Path(root)
    public = root / "data/exports/v3"
    cache = root / "data/processed/lexical/course"
    verify_inventory(public)
    verify_inventory(cache)
    metadata = load_json(public / "metadata.json")
    config = metadata["config"]
    validate_config(config)
    if metadata["counts_manifest_sha256"] != file_hash(cache / "manifest.json"):
        raise ValueError("Counts package differs from export parent")
    if metadata["stopwords_sha256"] != file_hash(RESOURCES / "stopwords.json"):
        raise ValueError("Stopword snapshot changed")
    if load_json(cache / "metadata.json") != {k: v for k, v in metadata.items() if k not in {"exported_terms", "counts_manifest_sha256"}}:
        raise ValueError("Count cache and public metadata disagree")
    sizes = defaultdict(Counter)
    membership = set()
    with (cache / "sample_members.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            identity = (row["cohort"], row["subreddit"], row["model_document_id"])
            if row["cohort"] != "full_unique_in_group":
                identity += (row["date_utc"][:7],)
            if identity in membership:
                raise ValueError("Duplicated statistical unit")
            membership.add(identity)
            sizes[row["cohort"]][row["subreddit"]] += 1
    compared_terms = 0
    primary_records = None
    for name, summary in metadata["cohorts"].items():
        if dict(sizes[name]) != summary["document_totals"]:
            raise ValueError("Document denominators differ from sample membership")
        counts = {group: Counter() for group in GROUPS}
        dfs = {group: Counter() for group in GROUPS}
        for row in rows(cache / (name + "-counts.parquet")):
            for group in GROUPS:
                count, df = row[group + "_count"], row[group + "_df"]
                if not 0 <= df <= min(count, sizes[name][group]):
                    raise ValueError("Count cache contains invalid document frequencies")
                if row["term"] in counts[group]:
                    raise ValueError("Duplicate count-cache vocabulary term")
                counts[group][row["term"]], dfs[group][row["term"]] = count, df
        calculated, calculated_summary = score_counts(counts, dfs, sizes[name], config)
        if calculated_summary != summary:
            raise ValueError("Vocabulary or denominator summary differs from cached counts")
        published = load_json(public / (name + ".json"))
        validate_export(published, config)
        if published != select_export(calculated, config):
            raise ValueError("Published scores differ from full count-cache calculation")
        compared_terms += len(published)
        if name == metadata["primary_cohort"]:
            primary_records = calculated
            if published != load_json(public / "term_comparison.json") or len(published) != metadata["exported_terms"]:
                raise ValueError("Primary delivery alias disagrees")
            with (public / "term_comparison.csv").open(encoding="utf-8", newline="") as stream:
                actual = list(csv.DictReader(stream))
            expected = list(flat_records(published))
            if len(actual) != len(expected):
                raise ValueError("CSV/JSON row count differs")
            for a, b in zip(actual, expected):
                if set(a) != set(b):
                    raise ValueError("CSV/JSON fields differ")
                for key, value in b.items():
                    if isinstance(value, (int, float)):
                        if not math.isclose(float(a[key]), value, rel_tol=1e-12, abs_tol=1e-12):
                            raise ValueError("CSV/JSON numeric value differs")
                    elif a[key] != value:
                        raise ValueError("CSV/JSON text value differs")
    diagnostics_checked = False
    if (public / "diagnostics.json").exists():
        diagnostic = load_json(public / "diagnostics.json")
        local = root / "data/processed/lexical/diagnostics"
        verify_inventory(local)
        if (diagnostic["diagnostics_cache_manifest_sha256"] != file_hash(local / "manifest.json")
                or diagnostic["base_term_comparison_sha256"] != file_hash(public / "term_comparison.json")
                or diagnostic["base_counts_manifest_sha256"] != file_hash(cache / "manifest.json")):
            raise ValueError("Concentration diagnostics have a different parent")
        with (local / "highest_contribution_contexts.csv").open(encoding="utf-8", newline="") as stream:
            context_maximums = {(r["community"], r["term"]): int(r["content_term_count"]) * int(r["sample_multiplicity"]) for r in csv.DictReader(stream)}
        published = {r["term"]: r for r in load_json(public / "term_comparison.json")}
        with (public / "term_diagnostics.csv").open(encoding="utf-8", newline="") as stream:
            diagnostic_rows = list(csv.DictReader(stream))
        if len(diagnostic_rows) != 2 * len(published) or len({(r["community"], r["term"]) for r in diagnostic_rows}) != len(diagnostic_rows):
            raise ValueError("Missing or duplicate term concentration rows")
        for row in diagnostic_rows:
            original = published[row["term"]]
            group = row["community"]
            maximum = context_maximums.get((group, row["term"]), 0)
            raw = original[group]["rawCount"]
            share = maximum / raw if raw else 0
            conflict = original["zScore"] * (original["liberal"]["docRate"] - original["conservative"]["docRate"]) < 0
            if (int(row["maximum_single_content_count"]) != maximum or int(row["raw_count"]) != raw
                    or not math.isclose(float(row["maximum_single_content_share"]), share, abs_tol=1e-12)
                    or row["concentration_review_candidate"] != str(share >= .2)
                    or row["frequency_vs_coverage_direction_conflict"] != str(conflict)):
                raise ValueError("Concentration statistics differ from recorded contexts")
        with (public / "stress_sensitivity.csv").open(encoding="utf-8", newline="") as stream:
            stress = list(csv.DictReader(stream))
        for index, limit in enumerate([1, 5]):
            counts = {group: Counter() for group in GROUPS}
            dfs = {group: Counter() for group in GROUPS}
            for row in rows(local / f"tf_cap_{limit}-counts.parquet"):
                for group in GROUPS:
                    count, df = row[group + "_count"], row[group + "_df"]
                    if not df <= count <= limit * df:
                        raise ValueError("Capped counts violate per-document limit")
                    counts[group][row["term"]], dfs[group][row["term"]] = count, df
            scores, _ = score_counts(counts, dfs, sizes[metadata["primary_cohort"]], config)
            expected = sensitivity_row(f"per_document_tf_cap_{limit}", scores, primary_records)
            if index >= len(stress) or any(str(value) != stress[index][key] for key, value in expected.items()):
                raise ValueError("Stress-test statistics differ from capped counts")
        diagnostics_checked = True
    result = dict(status="passed", cohorts=len(metadata["cohorts"]), checked_export_terms=compared_terms,
                  concentration_and_stress_checked=diagnostics_checked,
                  primary_export_terms=metadata["exported_terms"], analysis_owner_confirmation="pending")
    print("PASS V3:", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    verify(args.root)


if __name__ == "__main__":
    main()
