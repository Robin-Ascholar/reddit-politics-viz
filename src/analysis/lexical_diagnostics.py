"""Audit single-content concentration and per-document TF-cap stress tests."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from pathlib import Path
import re
import shutil

from src.analysis.exploratory import csv_file
from src.analysis.lexical import (COUNT_SCHEMA, GROUPS, TOKEN, complete_documents, flat_records,
                                 score_counts, sensitivity_row)
from src.preprocessing.common import ROOT, Sink, file_hash, load_json, save_json
from src.preprocessing.derived import atomic_directory, inventory_manifest, rows, verify_inventory


def diagnose(root=ROOT):
    root = Path(root)
    public = root / "data/exports/v3"
    cache = root / "data/processed/lexical/course"
    folder = root / "data/processed/analysis_ready/course"
    public_manifest = verify_inventory(public)
    verify_inventory(cache)
    verify_inventory(folder)
    metadata = load_json(public / "metadata.json")
    config = metadata["config"]
    primary = metadata["primary_cohort"]
    if file_hash(folder / "manifest.json") != metadata["parent_manifest_sha256"]:
        raise ValueError("Model package changed since base counts")
    baseline = load_json(public / "term_comparison.json")
    terms = {r["term"] for r in baseline}
    membership, expected = defaultdict(list), {}
    with (cache / "sample_members.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["cohort"] == primary:
                membership[row["model_document_id"]].append(row)
                expected[row["model_document_id"]] = int(row["word_count"])
    counts = {group: Counter() for group in GROUPS}
    dfs = {group: Counter() for group in GROUPS}
    capped = {limit: {group: Counter() for group in GROUPS} for limit in [1, 5]}
    sizes, maximums, contexts = Counter(), {}, {}
    for model_id, text in complete_documents(rows(folder / "model_chunks.parquet"), expected):
        frequency = Counter(TOKEN.findall(text.lower()))
        by_group = Counter(row["subreddit"] for row in membership[model_id])
        for group, multiplicity in by_group.items():
            sizes[group] += multiplicity
            counts[group].update({word: count * multiplicity for word, count in frequency.items()})
            dfs[group].update({word: multiplicity for word in frequency})
            for limit in [1, 5]:
                capped[limit][group].update({word: min(count, limit) * multiplicity for word, count in frequency.items()})
            for word in terms.intersection(frequency):
                contribution = frequency[word] * multiplicity
                key = group, word
                previous = maximums.get(key, (0, ""))
                if contribution > previous[0] or (contribution == previous[0] and model_id < previous[1]):
                    maximums[key] = contribution, model_id
                    row = next(r for r in membership[model_id] if r["subreddit"] == group)
                    match = re.search(r"\b" + re.escape(word) + r"\b", text, re.I)
                    contexts[key] = dict(term=word, community=group, model_document_id=model_id,
                                         representative_record_id=row["record_id"], date_utc=row["date_utc"], domain=row["domain"],
                                         content_word_count=expected[model_id], content_term_count=frequency[word],
                                         sample_multiplicity=multiplicity,
                                         excerpt=text[max(0, match.start() - 120):match.end() + 240],
                                         review_status="AI_assisted_candidate_pending_human_review")
    # Fresh reconstruction must reproduce the entire uncapped count vocabulary.
    cached_rows = list(rows(cache / (primary + "-counts.parquet")))
    for group in GROUPS:
        if counts[group] != Counter({r["term"]: r[group + "_count"] for r in cached_rows}):
            raise ValueError("Fresh primary token counts differ from cache")
        if dfs[group] != Counter({r["term"]: r[group + "_df"] for r in cached_rows}):
            raise ValueError("Fresh primary document frequencies differ from cache")
    del cached_rows
    full_baseline, summary = score_counts(counts, dfs, sizes, config)
    if summary != metadata["cohorts"][primary]:
        raise ValueError("Fresh primary totals differ")
    diagnostics = []
    for term in baseline:
        conflict = term["zScore"] * (term["liberal"]["docRate"] - term["conservative"]["docRate"]) < 0
        for group in GROUPS:
            contribution = maximums.get((group, term["term"]), (0, ""))[0]
            total = term[group]["rawCount"]
            share = contribution / total if total else 0
            diagnostics.append(dict(term=term["term"], zScore=term["zScore"], community=group,
                                    raw_count=total, doc_freq=term[group]["docFreq"],
                                    maximum_single_content_count=contribution, maximum_single_content_share=share,
                                    concentration_review_candidate=share >= .2,
                                    frequency_vs_coverage_direction_conflict=conflict))
    local = root / "data/processed/lexical/diagnostics"
    with atomic_directory(local, overwrite=True) as stage:
        csv_file(stage / "highest_contribution_contexts.csv", (contexts[key] for key in sorted(contexts)))
        cap_results = []
        for limit in [1, 5]:
            records, _ = score_counts(capped[limit], dfs, sizes, config)
            csv_file(stage / f"tf_cap_{limit}-scores.csv", flat_records(records))
            with closing(Sink(stage / f"tf_cap_{limit}-counts.parquet", COUNT_SCHEMA)) as sink:
                for word in sorted(set(counts["liberal"]) | set(counts["conservative"])):
                    sink.add(dict(term=word, **{group + "_count": capped[limit][group][word] for group in GROUPS},
                                  **{group + "_df": dfs[group][word] for group in GROUPS}))
            cap_results.append(sensitivity_row(f"per_document_tf_cap_{limit}", records, full_baseline))
        metadata_out = dict(status="exploratory_diagnostic_only", primary_cohort=primary,
                            base_term_comparison_sha256=file_hash(public / "term_comparison.json"),
                            base_counts_manifest_sha256=file_hash(cache / "manifest.json"),
                            fresh_primary_counts_match_cache=True, primary_model_documents=len(expected),
                            coverage_direction_conflict_terms=sum(any(r["frequency_vs_coverage_direction_conflict"] for r in diagnostics if r["term"] == word) for word in terms),
                            concentration_candidate_terms=sum(any(r["concentration_review_candidate"] for r in diagnostics if r["term"] == word) for word in terms),
                            concentration_rule="At least 20% of a group term count comes from one content; review trigger only, not an exclusion rule",
                            tf_cap_rule="Cap each word at 1 or 5 occurrences per sample before aggregation, then recompute vocabulary totals and scores; stress tests, not finalized alternative methods",
                            interpretation="Frequency-vs-coverage reversal is possible without a software error; inspect long/repeated content and compare capped counts",
                            human_review="pending")
        save_json(stage / "metadata.json", metadata_out)
        inventory_manifest(stage, kind="v3_concentration_diagnostics")
    with atomic_directory(public, overwrite=True) as stage:
        for path in public.iterdir():
            if path.name not in {"manifest.json", "term_diagnostics.csv", "stress_sensitivity.csv", "diagnostics.json"}:
                shutil.copyfile(path, stage / path.name)
        csv_file(stage / "term_diagnostics.csv", diagnostics)
        csv_file(stage / "stress_sensitivity.csv", cap_results)
        save_json(stage / "diagnostics.json", {**metadata_out, "diagnostics_cache_manifest_sha256": file_hash(local / "manifest.json")})
        inventory_manifest(stage, **{k: v for k, v in public_manifest.items() if k not in {"artifacts", "schema_version"}})
        verify_inventory(stage)
    print("V3 concentration:", metadata_out)
    return metadata_out, cap_results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    diagnose(parser.parse_args().root)
