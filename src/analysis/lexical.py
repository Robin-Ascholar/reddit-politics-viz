"""Auditable offline V3 counts and provisional weighted log-odds exports.

Monroe et al. (2008), doi:10.1093/pan/mpn018, equations 16, 20, 22, 23.
No topic predictions are read. Configuration is exploratory until owner sign-off.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
import math
from pathlib import Path
import re

import pyarrow as pa

from src.analysis.exploratory import balanced_sample, csv_file
from src.preprocessing.common import ROOT, Sink, file_hash, fingerprint, load_json, save_json
from src.preprocessing.derived import atomic_directory, inventory_manifest, rows, verify_inventory

RESOURCES = Path(__file__).with_name("resources")
GROUPS = ("liberal", "conservative")
# Exactly the frozen E3 token pattern; no stemming, URLs or punctuation rewriting.
TOKEN = re.compile(r"(?u)\b[a-zA-Z]{3,}\b")
SIGNALS = {"captcha", "cloudflare", "javascript", "commenting", "insticator", "newsletter", "subscribe"}
COUNT_SCHEMA = pa.schema([(name, pa.string() if name == "term" else pa.int64()) for name in
                         ["term", "liberal_count", "conservative_count", "liberal_df", "conservative_df"]])


def stopwords(profile, resource=None):
    resource = resource or load_json(RESOURCES / "stopwords.json")
    if profile not in resource["profiles"]:
        raise ValueError("Unknown stopword profile")
    return set().union(*(resource["layers"][layer] for layer in resource["profiles"][profile]))


def validate_config(config):
    if config["status"] != "exploratory_pending_analysis_confirmation":
        raise ValueError("This exporter cannot certify analysis-owner approval")
    for key in ["prior_strength", "preference_threshold", "strong_threshold"]:
        if not math.isfinite(config[key]) or config[key] <= 0:
            raise ValueError(f"Invalid {key}")
    if config["strong_threshold"] <= config["preference_threshold"]:
        raise ValueError("Strong threshold must exceed preference threshold")
    for strength in config["prior_strength_sensitivity"]:
        if not math.isfinite(strength) or strength <= 0:
            raise ValueError("Invalid sensitivity prior strength")
    for key in ["minimum_combined_document_frequency", "export_terms_per_direction", "month_cap_per_community", "domain_cap_per_month_community"]:
        if not isinstance(config[key], int) or config[key] < 1:
            raise ValueError(f"Invalid {key}")
    if not isinstance(config["export_neutral_terms"], int) or config["export_neutral_terms"] < 0:
        raise ValueError("Invalid neutral export count")
    if not 0 <= config["minimum_document_rate"] <= 1:
        raise ValueError("Document rate must be between zero and one")
    stopwords(config["stopword_profile"])


def unique_in_group(records):
    """One content per community, retaining shared content once in each group."""
    selected = {}
    for row in records:
        key = row["subreddit"], row["model_document_id"]
        if key not in selected or row["record_id"] < selected[key]["record_id"]:
            selected[key] = row
    return [selected[key] for key in sorted(selected)]


def make_cohorts(records, config, start=None, end=None):
    for value in [start, end]:
        if value:
            date.fromisoformat(value)
    if start and end and start > end:
        raise ValueError("Start date exceeds end date")
    eligible = [row for row in records if row["is_recommended"] and row["subreddit"] in GROUPS
                and row["date_utc"] and (not start or row["date_utc"] >= start)
                and (not end or row["date_utc"] <= end)]
    options = dict(cap=config["month_cap_per_community"], seed=config["sampling_seed"])
    matched, _ = balanced_sample(eligible, **options)
    controlled, _ = balanced_sample(eligible, cap=config["domain_cap_per_month_community"],
                                     seed=config["sampling_seed"], match_domain=True,
                                     month_cap=config["month_cap_per_community"])
    quotas = Counter(row["date_utc"][:7] for row in controlled if row["subreddit"] == "liberal")
    reference, _ = balanced_sample(eligible, **options, month_quotas=quotas)
    strict, _ = balanced_sample(eligible, **options, profile="strict")
    alternate, _ = balanced_sample(eligible, cap=config["month_cap_per_community"], seed=2026)
    cohorts = dict(time_matched=matched, full_unique_in_group=unique_in_group(eligible),
                   time_domain_matched=controlled, source_control_reference=reference,
                   time_matched_strict=strict, time_matched_seed2026=alternate)
    if config["primary_cohort"] not in cohorts:
        raise ValueError("Unknown primary cohort")
    if any(not any(row["subreddit"] == group for row in cohorts[config["primary_cohort"]]) for group in GROUPS):
        raise ValueError("Primary cohort requires eligible documents from both communities")
    return cohorts


def complete_documents(chunk_rows, expected):
    """Reconstruct selected documents, validating overlap, continuity and identity."""
    seen = set()
    current, words, previous_end, index, signature = None, [], 0, -1, None

    def finish():
        if current is None:
            return None
        text = " ".join(words)
        if len(words) != expected[current] or current != "model_" + fingerprint(*signature, text):
            raise ValueError("Incomplete or changed model document")
        return current, text

    for row in chunk_rows:
        model_id = row["model_document_id"]
        if model_id not in expected:
            continue
        if model_id != current:
            item = finish()
            if item:
                yield item
            if model_id in seen:
                raise ValueError("Noncontiguous or repeated model document")
            seen.add(model_id)
            current, words, previous_end, index = model_id, [], 0, -1
            signature = row["source_id"], row["text_kind"]
        tokens = row["text"].split()
        start, end = row["start_word"], row["end_word"]
        if (row["chunk_index"] != index + 1 or not 0 <= start <= previous_end
                or end != start + len(tokens) or end <= previous_end
                or row["word_count"] != len(tokens) or row["new_words"] != end - previous_end
                or words[start:previous_end] != tokens[:previous_end - start]
                or signature != (row["source_id"], row["text_kind"])):
            raise ValueError("Invalid chunk continuity or overlap")
        words.extend(tokens[previous_end - start:])
        previous_end, index = end, row["chunk_index"]
    item = finish()
    if item:
        yield item
    if seen != set(expected):
        raise ValueError("Selected model documents are missing chunks")


def count_documents(documents, cohorts):
    membership = defaultdict(Counter)
    sizes = {}
    for name, sample in cohorts.items():
        sizes[name] = Counter(row["subreddit"] for row in sample)
        for row in sample:
            membership[row["model_document_id"]][name, row["subreddit"]] += 1
    counts = {name: {group: Counter() for group in GROUPS} for name in cohorts}
    dfs = {name: {group: Counter() for group in GROUPS} for name in cohorts}
    signal_counts, examples, seen = Counter(), [], set()
    for model_id, text in documents:
        if model_id in seen or model_id not in membership:
            raise ValueError("Duplicate or unknown reconstructed document")
        seen.add(model_id)
        frequency = Counter(TOKEN.findall(text.lower()))
        for (name, group), multiplicity in membership[model_id].items():
            counts[name][group].update({word: value * multiplicity for word, value in frequency.items()})
            dfs[name][group].update({word: multiplicity for word in frequency})
        for signal in sorted(SIGNALS.intersection(frequency)):
            signal_counts[signal] += 1
            if signal_counts[signal] <= 3:
                match = re.search(r"\b" + signal + r"\b", text, re.I)
                examples.append(dict(model_document_id=model_id, signal=signal,
                                     excerpt=text[max(0, match.start() - 100):match.end() + 160],
                                     status="candidate_only_pending_human_review"))
        if len(seen) % 20000 == 0:
            print(f"Reconstructed and counted {len(seen):,} model documents", flush=True)
    if seen != set(membership):
        raise ValueError("Missing selected documents")
    return counts, dfs, sizes, dict(signal_counts), examples


def score_counts(counts, dfs, sizes, config, profile=None, strength=None):
    """Pooled empirical prior over ALL retained tokens, before display DF filters."""
    excluded = stopwords(profile or config["stopword_profile"])
    strength = config["prior_strength"] if strength is None else strength
    if not math.isfinite(strength) or strength <= 0:
        raise ValueError("Prior strength must be finite and positive")
    vocab = sorted((set(counts["liberal"]) | set(counts["conservative"])) - excluded)
    totals = {group: sum(counts[group][word] for word in vocab) for group in GROUPS}
    background_total = sum(totals.values())
    details = dict(document_totals=dict(sizes), token_totals=totals, vocabulary_size=len(vocab),
                   eligible_terms=0, prior_strength=strength, stopword_profile=profile or config["stopword_profile"])
    if any(sizes[group] <= 0 or totals[group] <= 0 for group in GROUPS) or len(vocab) < 2:
        return [], {**details, "status": "insufficient_data"}
    result = []
    for word in vocab:
        l, c = (counts[group][word] for group in GROUPS)
        if dfs["liberal"][word] + dfs["conservative"][word] < config["minimum_combined_document_frequency"]:
            continue
        rates = {group: dfs[group][word] / sizes[group] for group in GROUPS}
        if max(rates.values()) < config["minimum_document_rate"]:
            continue
        alpha = strength * (l + c) / background_total
        # Eq. 16 (liberal minus conservative), eq. 20 variance, eq. 22 z.
        delta = math.log((l + alpha) / (totals["liberal"] - l + strength - alpha)) - math.log(
            (c + alpha) / (totals["conservative"] - c + strength - alpha))
        variance = 1 / (l + alpha) + 1 / (c + alpha)
        z = delta / math.sqrt(variance)
        preferred = "neutral" if abs(z) < config["preference_threshold"] else "liberal" if z > 0 else "conservative"
        groups = {group: dict(rawCount=counts[group][word], tokenTotal=totals[group],
                              per10k=10000 * counts[group][word] / totals[group], docFreq=dfs[group][word],
                              docTotal=sizes[group], docRate=rates[group]) for group in GROUPS}
        result.append(dict(term=word, zScore=z, logOdds=delta, preferredGroup=preferred, **groups))
    result.sort(key=lambda row: (-abs(row["zScore"]), row["term"]))
    return result, {**details, "eligible_terms": len(result), "status": "available"}


def select_export(records, config):
    records = sorted(records, key=lambda row: (-abs(row["zScore"]), row["term"]))
    positive = [row for row in records if row["zScore"] >= config["preference_threshold"]]
    negative = [row for row in records if row["zScore"] <= -config["preference_threshold"]]
    neutral = [row for row in records if abs(row["zScore"]) < config["preference_threshold"]]
    selected = positive[:config["export_terms_per_direction"]] + negative[:config["export_terms_per_direction"]] + neutral[:config["export_neutral_terms"]]
    return sorted(selected, key=lambda row: (-abs(row["zScore"]), row["term"]))


def validate_export(records, config):
    seen = set()
    for row in records:
        if row["term"] in seen:
            raise ValueError("Duplicate export term")
        seen.add(row["term"])
        for key in ["zScore", "logOdds"]:
            if not math.isfinite(row[key]):
                raise ValueError("Nonfinite score")
        z = row["zScore"]
        expected = "neutral" if abs(z) < config["preference_threshold"] else "liberal" if z > 0 else "conservative"
        if row["preferredGroup"] != expected or row["zScore"] * row["logOdds"] < 0:
            raise ValueError("Score direction mismatch")
        for group in GROUPS:
            g = row[group]
            for key in ["rawCount", "tokenTotal", "docFreq", "docTotal"]:
                if not isinstance(g[key], int) or g[key] < 0:
                    raise ValueError("Counts must be nonnegative integers")
            if not (0 < g["docTotal"] and 0 < g["tokenTotal"] and g["docFreq"] <= g["docTotal"]
                    and g["docFreq"] <= g["rawCount"] <= g["tokenTotal"]):
                raise ValueError("Invalid group denominators")
            if not math.isclose(g["docRate"], g["docFreq"] / g["docTotal"], abs_tol=1e-12):
                raise ValueError("Document rate mismatch")
            if not math.isclose(g["per10k"], 10000 * g["rawCount"] / g["tokenTotal"], abs_tol=1e-10):
                raise ValueError("Token rate mismatch")


def flat_records(records):
    for row in records:
        yield {**{key: row[key] for key in ["term", "zScore", "logOdds", "preferredGroup"]},
               **{f"{group}_{key}": value for group in GROUPS for key, value in row[group].items()}}


def rank_set(records, limit=20):
    return {row["term"] for sign in [1, -1] for row in
            [r for r in records if r["zScore"] * sign > 0][:limit]}


def sensitivity_row(name, records, reference):
    a, b = rank_set(records), rank_set(reference)
    return dict(comparison=name, eligible_terms=len(records), top40_terms=len(a),
                top40_shared=len(a & b), top40_jaccard=len(a & b) / len(a | b) if a | b else None,
                abs_z_ge_2=sum(abs(row["zScore"]) >= 2 for row in records),
                abs_z_ge_3=sum(abs(row["zScore"]) >= 3 for row in records))


def build(root=ROOT, config_path=None, overwrite=False, start=None, end=None):
    root = Path(root)
    config_path = Path(config_path or RESOURCES / "v3-config.json")
    config = load_json(config_path)
    validate_config(config)
    destination = root / "data/processed/lexical/course"
    public = root / "data/exports/v3"
    if not overwrite and (destination.exists() or public.exists()):
        raise FileExistsError("V3 output exists; inspect it before using --overwrite")
    folder = root / "data/processed/analysis_ready/course"
    input_manifest = verify_inventory(folder)
    if input_manifest.get("source_id") != "course_reddit_ideology_v1":
        raise ValueError("V3 requires the course source; supplementary data cannot be pooled")
    config_before = file_hash(config_path)
    parent_before = file_hash(folder / "manifest.json")
    stopword_path = RESOURCES / "stopwords.json"
    stopword_before = file_hash(stopword_path)
    columns = ["record_id", "model_document_id", "subreddit", "date_utc", "domain", "is_recommended", "is_strict", "word_count"]
    records = list(rows(folder / "record_index.parquet", columns))
    cohorts = make_cohorts(records, config, start, end)
    expected = {}
    for sample in cohorts.values():
        for row in sample:
            if expected.setdefault(row["model_document_id"], row["word_count"]) != row["word_count"]:
                raise ValueError("Inconsistent model length")
    print("V3 cohorts:", {name: dict(Counter(r["subreddit"] for r in sample)) for name, sample in cohorts.items()}, flush=True)
    # The large count cache and small public aggregates have independent manifests.
    with atomic_directory(destination, overwrite) as stage:
        counts, dfs, sizes, signals, examples = count_documents(
            complete_documents(rows(folder / "model_chunks.parquet"), expected), cohorts)
        for name in cohorts:
            with closing(Sink(stage / (name + "-counts.parquet"), COUNT_SCHEMA)) as sink:
                for word in sorted(set(counts[name]["liberal"]) | set(counts[name]["conservative"])):
                    sink.add(dict(term=word, **{group + "_count": counts[name][group][word] for group in GROUPS},
                                  **{group + "_df": dfs[name][group][word] for group in GROUPS}))
        primary = config["primary_cohort"]
        score_sets, summaries = {}, {}
        for name in cohorts:
            score_sets[name], summaries[name] = score_counts(counts[name], dfs[name], sizes[name], config)
            csv_file(stage / (name + "-scores.csv"), flat_records(score_sets[name]))
        if summaries[primary]["status"] != "available" or not score_sets[primary]:
            raise ValueError("No eligible primary terms; inspect filters and corpus")
        comparisons = [sensitivity_row(name, result, score_sets[primary]) for name, result in score_sets.items()]
        for profile in ["S1", "S2", "S4"]:
            result, _ = score_counts(counts[primary], dfs[primary], sizes[primary], config, profile=profile)
            comparisons.append(sensitivity_row("stopwords_" + profile, result, score_sets[primary]))
        for strength in config["prior_strength_sensitivity"]:
            result, _ = score_counts(counts[primary], dfs[primary], sizes[primary], config, strength=strength)
            comparisons.append(sensitivity_row(f"prior_{strength:g}", result, score_sets[primary]))
        # Matched-source effect must use a reference with the same per-month sizes.
        source_comparison = sensitivity_row("source_matched_vs_equal_size_reference", score_sets["time_domain_matched"], score_sets["source_control_reference"])
        comparisons.append(source_comparison)
        csv_file(stage / "sample_members.csv", (dict(cohort=name, **row) for name, sample in cohorts.items() for row in sample))
        csv_file(stage / "quality_signal_examples.csv", examples, fields=["model_document_id", "signal", "excerpt", "status"])
        input_files = {item["path"]: item["sha256"] for item in input_manifest["artifacts"]}
        metadata = dict(schema_version=1, status=config["status"], source_id=input_manifest["source_id"],
                        parent_manifest_sha256=parent_before, input_artifact_sha256=input_files,
                        config=config, config_sha256=config_before, stopwords_sha256=stopword_before,
                        requested_dates=dict(start=start, end=end), cohorts=summaries,
                        primary_cohort=primary, token_pattern=TOKEN.pattern,
                        count_unit="Full reconstructed model document; overlap removed before tokenization",
                        sample_unit="community-month-model-content for matched cohorts; community-model-content for full_unique_in_group",
                        cross_community_duplicates="Count shared content once in each group; never assign to first community",
                        token_denominator="All retained vocabulary token occurrences after stopword filtering, before DF/display filtering",
                        background="Pooled liberal+conservative token proportions within each cohort/profile; shared prior in both groups; empirical descriptive prior",
                        score_definition="Monroe et al. 2008 eq16/20/22/23; logOdds is smoothed, unstandardized liberal-minus-conservative; zScore uses approximate variance",
                        reference="https://doi.org/10.1093/pan/mpn018",
                        topic_filter="Not applied: article-level final topic predictions are not supplied to this exporter",
                        dynamic_filters="Static cohort files; do not reinterpret them as recalculated time/topic-filtered results",
                        display_scope=f"Top {config['export_terms_per_direction']} per preferred direction and up to {config['export_neutral_terms']} neutral candidates; all means all exported candidates, not all vocabulary",
                        quality_signals=dict(unit="distinct reconstructed content in full selected population", documents_by_signal=signals,
                                             interpretation="Candidate flags only; no automatic deletion and no human validation claim"))
        monthly = Counter((name, row["date_utc"][:7], row["subreddit"]) for name, sample in cohorts.items() for row in sample)
        if any(monthly["time_domain_matched", month, group] != monthly["source_control_reference", month, group]
               for name, month, group in monthly if name in {"time_domain_matched", "source_control_reference"}):
            raise ValueError("Source reference month/group denominators differ")
        for path, before in [(config_path, config_before), (stopword_path, stopword_before), (folder / "manifest.json", parent_before)]:
            if file_hash(path) != before:
                raise ValueError("Input configuration changed during run")
        # Recheck artifact hashes before publishing derived results.
        verify_inventory(folder)
        save_json(stage / "metadata.json", metadata)
        inventory_manifest(stage, kind="v3_lexical_counts", parent_manifest_sha256=parent_before)
        verify_inventory(stage)
    with atomic_directory(public, overwrite) as stage:
        for name, result in score_sets.items():
            exported = select_export(result, config)
            validate_export(exported, config)
            save_json(stage / (name + ".json"), exported)
        exported = select_export(score_sets[primary], config)
        save_json(stage / "term_comparison.json", exported)
        csv_file(stage / "term_comparison.csv", flat_records(exported))
        csv_file(stage / "sensitivity.csv", comparisons)
        csv_file(stage / "monthly_denominators.csv", (dict(cohort=name, month=month, community=group, documents=number)
                                                      for (name, month, group), number in sorted(monthly.items())))
        save_json(stage / "metadata.json", {**metadata, "exported_terms": len(exported),
                  "counts_manifest_sha256": file_hash(destination / "manifest.json")})
        save_json(stage / "quality_checks.json", dict(status="passed", checks=["input inventory hashes", "complete model fingerprints",
                  "chunk overlap and continuity", "all selected model documents counted", "month/group source reference equality",
                  "unique export terms", "finite scores", "score direction", "integer counts and bounded document frequencies",
                  "document and per-10k denominator arithmetic"], human_review="pending", analysis_owner_confirmation="pending"))
        inventory_manifest(stage, kind="v3_lexical_frontend_aggregates", status=config["status"])
        verify_inventory(stage)
    print(f"V3 export: {public}; {len(exported)} display candidates; {len(score_sets[primary])} full scored terms", flush=True)
    return metadata, comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--config", type=Path, default=RESOURCES / "v3-config.json")
    parser.add_argument("--start", help="Inclusive UTC YYYY-MM-DD")
    parser.add_argument("--end", help="Inclusive UTC YYYY-MM-DD")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    build(args.root, args.config, args.overwrite, args.start, args.end)


if __name__ == "__main__":
    main()
