"""Export the V3, V4 and V5 handoffs as static frontend JSON.

Run from the repository root:

    python -X utf8 scripts/export_targeted_frontend_data.py

Outputs (served by Vite from ``public/``):

* ``src/frontend/public/data/sentiment_distribution.json``
* ``src/frontend/public/data/community_interaction.json``
* ``src/frontend/public/data/term_comparison_natural.json``
* ``src/frontend/public/data/term_comparison_r3.json``

The V3 files expose A3's two formal scopes as separate, static populations.
The exporter only reformats frozen A2/A3/A5 aggregate tables. It does not
recompute any analysis and never mixes the supplementary A5 layer into the
course-news layer.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DATA = ROOT / "src" / "frontend" / "public" / "data"
A2_DIR = ROOT.parent / "数据分析" / "情感分析"
A5_DIR = ROOT / "reports" / "A5" / "E6_正式分析与交付"
A3_NATURAL = ROOT / "reports" / "A3" / "E3_稳定性" / "E3_自助法_主榜.csv"
A3_NATURAL_META = ROOT / "reports" / "A3" / "E3_稳定性" / "E3_自助法_摘要.json"
A3_SCOPE_META = ROOT / "reports" / "A3" / "E5_正式分析与交付" / "scope_meta.csv"
A3_R3 = ROOT / "reports" / "A3" / "E5_正式分析与交付" / "E5_源平衡_bootstrap_主榜.csv"
A3_R3_META = ROOT / "reports" / "A3" / "E5_正式分析与交付" / "E5_源平衡_bootstrap_摘要.json"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(
            json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )


# ---------------------------------------------------------------------------
# V3: A3 formal natural-composition and source-balanced R3 rankings
# ---------------------------------------------------------------------------

GROUP_FROM_SIDE = {"C": "conservative", "L": "liberal"}
ORIENTATION = {
    "positive": "liberal",
    "negative": "conservative",
    "sourceDeltaPositive": "conservative",
    "note": (
        "A3 delta/z_boot are positive for C. The export negates delta and "
        "z_boot; it also negates and swaps the A3 interval bounds so that "
        "ciLow <= delta <= ciHigh on the frontend's liberal-positive axis."
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_bool(value: str, field: str) -> bool:
    if value not in {"True", "False"}:
        raise ValueError(f"Unexpected boolean {field}={value!r}")
    return value == "True"


def natural_denominators() -> dict[str, int]:
    rows = read_csv(A3_SCOPE_META)
    scope = next(row for row in rows if row["scope"] == "overall_dev_natural")
    # C is conservative and L is liberal in the A3 tables.
    return {
        "conservative": int(scope["C_bodies"]),
        "liberal": int(scope["L_bodies"]),
    }


def r3_weight_denominators(meta: dict[str, Any]) -> dict[str, float]:
    # These are sums of the fixed analysis weights, not raw body counts.
    # Both totals are mathematically integers; round away float summation noise.
    return {
        "conservative": round(float(meta["C_weight_sum"])),
        "liberal": round(float(meta["L_weight_sum"])),
    }


def build_term_comparison(
    *,
    source: Path,
    source_label: str,
    summary: dict[str, Any],
    scope: str,
    label: str,
    weighted: bool,
    expected_rows: int,
    expected_wlo_main: int,
    denominators: dict[str, float],
) -> dict[str, Any]:
    """Map one frozen A3 main board to the frontend's liberal-positive axis.

    The two scopes remain independent: natural-scope counts are integer token
    occurrences, whereas R3's count/docCount/rate are fixed-weight estimates
    and must never be presented as raw counts.
    """

    rows = read_csv(source)
    records: list[dict[str, Any]] = []
    count_keys = (
        ("conservative", "y_C_weighted", "n_C_weighted_presence", "prev_C"),
        ("liberal", "y_L_weighted", "n_L_weighted_presence", "prev_L"),
    ) if weighted else (
        ("conservative", "y_C", "n_C", "prev_C"),
        ("liberal", "y_L", "n_L", "prev_L"),
    )

    for row in rows:
        term = row["term"]
        if not term or term.strip() != term:
            raise ValueError(f"A3 {scope}: invalid/blank term {term!r}")
        direction = GROUP_FROM_SIDE.get(row["side"])
        if direction is None:
            raise ValueError(f"A3 {scope}: unexpected side {row['side']!r} for {term!r}")

        delta_raw = float(row["delta"])
        z_raw = float(row["z_boot"])
        ci_low_raw = float(row["delta_ci_low"])
        ci_high_raw = float(row["delta_ci_high"])
        q_bh = float(row["q_boot_BH"])
        wlo_main = parse_bool(row["wlo_main"], "wlo_main")
        numbers = (delta_raw, z_raw, ci_low_raw, ci_high_raw, q_bh)
        if not all(math.isfinite(value) for value in numbers):
            raise ValueError(f"A3 {scope}: non-finite statistic for {term!r}")
        if not ci_low_raw <= delta_raw <= ci_high_raw:
            raise ValueError(f"A3 {scope}: source CI does not contain delta for {term!r}")
        if not ((delta_raw > 0) == (z_raw > 0) == (direction == "conservative")):
            raise ValueError(f"A3 {scope}: side/sign mismatch for {term!r}")
        ci_excludes_zero = ci_low_raw > 0 or ci_high_raw < 0
        if wlo_main != (q_bh < 0.05 and ci_excludes_zero):
            raise ValueError(f"A3 {scope}: wlo_main definition mismatch for {term!r}")

        # Frontend direction: positive = liberal. A3 uses delta = C - L.
        delta = -delta_raw
        z_score = -z_raw
        ci_low = -ci_high_raw
        ci_high = -ci_low_raw
        if not ci_low <= delta <= ci_high:
            raise ValueError(f"A3 {scope}: oriented CI does not contain delta for {term!r}")

        record: dict[str, Any] = {
            "term": term,
            "wloMain": wlo_main,
            "qBh": q_bh,
            "zScore": z_score,
            "delta": delta,
            "ciLow": ci_low,
            "ciHigh": ci_high,
            "direction": direction,
            "weighted": weighted,
        }

        for group, count_key, doc_key, rate_key in count_keys:
            count = float(row[count_key]) if weighted else int(row[count_key])
            doc_count = float(row[doc_key]) if weighted else int(row[doc_key])
            rate = float(row[rate_key])
            if count < 0 or doc_count < 0 or not 0 <= rate <= 1:
                raise ValueError(f"A3 {scope}: invalid count/rate for {term!r}/{group}")
            if not math.isclose(
                rate,
                doc_count / denominators[group],
                # The frozen tables store prevalence to about ten significant
                # digits; compare against the unrounded count/denominator.
                rel_tol=1e-7,
                abs_tol=1e-12,
            ):
                raise ValueError(f"A3 {scope}: prevalence does not match counts for {term!r}/{group}")
            record[group] = {
                "count": count,
                "docCount": doc_count,
                "rate": rate,
            }
        records.append(record)

    if len(records) != expected_rows:
        raise ValueError(f"A3 {scope}: expected {expected_rows} rows, got {len(records)}")
    if len({record["term"] for record in records}) != len(records):
        raise ValueError(f"A3 {scope}: duplicate terms")
    wlo_count = sum(record["wloMain"] for record in records)
    if wlo_count != expected_wlo_main:
        raise ValueError(f"A3 {scope}: expected {expected_wlo_main} wlo_main rows, got {wlo_count}")
    if any(record["qBh"] >= 0.05 for record in records):
        raise ValueError(f"A3 {scope}: main board contains qBh >= 0.05")

    weighted_note = (
        "Weighted R3 counts: count/docCount/rate are fixed source-standardization weighted "
        "estimates; count may be fractional and is not a raw occurrence count."
        if weighted
        else "Unweighted natural counts: count/docCount/rate are raw token/document counts/rates."
    )
    field_map = {
        "qBh": "q_boot_BH",
        "wloMain": "wlo_main",
        "zScore": "-z_boot",
        "delta": "-delta",
        "ciLow": "-delta_ci_high",
        "ciHigh": "-delta_ci_low",
        "conservative.count": count_keys[0][1],
        "conservative.docCount": count_keys[0][2],
        "conservative.rate": count_keys[0][3],
        "liberal.count": count_keys[1][1],
        "liberal.docCount": count_keys[1][2],
        "liberal.rate": count_keys[1][3],
    }
    metadata = {
        "schema": "reddit-politics-viz.a3-term-comparison.v1",
        "scope": scope,
        "label": label,
        "source": source_label,
        "sourceSha256": sha256_file(source),
        "rowCount": len(records),
        "wloMainCount": wlo_count,
        "weighted": weighted,
        "weightedCountsNote": weighted_note,
        "staticPopulation": True,
        "refilterPolicy": (
            "Fixed overall population. Do not recompute scores, intervals or "
            "significance after date/topic/keyword filters; intersections are "
            "not precomputed."
        ),
        "orientation": ORIENTATION,
        "ci": {
            "level": 0.95,
            "method": "percentile body-fingerprint cluster bootstrap",
            "replicates": int(summary["B"]),
            "seed": int(summary["seed"]),
            "excludesModelAndTokenizerError": True,
        },
        "multipleTesting": {
            "field": "qBh",
            "method": "Benjamini-Hochberg",
            "eligibleTested": int(summary["eligible_tested"]),
        },
        "wloMainDefinition": "qBh < 0.05 and the 95% delta CI excludes zero",
        "countMeaning": {
            "count": "weighted token occurrences" if weighted else "raw token occurrences",
            "docCount": (
                "weighted number of documents containing the term"
                if weighted
                else "number of documents containing the term"
            ),
            "rate": (
                "weighted document prevalence, 0-1"
                if weighted
                else "raw document prevalence, 0-1"
            ),
        },
        "denominators": {
            group: {
                "docTotal": denominators[group],
                **({"weighted": True} if weighted else {}),
            }
            for group in ("conservative", "liberal")
        },
        "fieldMap": field_map,
        "limitations": [
            (
                "Fixed source-balanced R3 sensitivity estimand over common sources; "
                "not raw counts, not a causal adjustment, and lower effective sample size."
                if weighted
                else "Natural community/media composition; descriptive ecological contrast, not a causal attitude claim."
            ),
            "Main-board rows only (wloMain=true); low-support or non-significant eligible terms are not included.",
            "Static overall export; do not reuse these statistics as filtered subpopulation estimates.",
        ],
    }
    return {"meta": metadata, "records": records}


def build_term_comparison_natural() -> dict[str, Any]:
    summary = json.loads(A3_NATURAL_META.read_text(encoding="utf-8"))
    return build_term_comparison(
        source=A3_NATURAL,
        source_label="reports/A3/E3_稳定性/E3_自助法_主榜.csv",
        summary=summary,
        scope="overall_dev_natural",
        label="自然构成",
        weighted=False,
        expected_rows=8433,
        expected_wlo_main=8433,
        denominators=natural_denominators(),
    )


def build_term_comparison_r3() -> dict[str, Any]:
    summary = json.loads(A3_R3_META.read_text(encoding="utf-8"))
    return build_term_comparison(
        source=A3_R3,
        source_label="reports/A3/E5_正式分析与交付/E5_源平衡_bootstrap_主榜.csv",
        summary=summary,
        scope="R3_source_balanced_common_sources",
        label="来源平衡 R3",
        weighted=True,
        expected_rows=1478,
        expected_wlo_main=1478,
        denominators=r3_weight_denominators(summary),
    )


# ---------------------------------------------------------------------------
# V4: A2 formal sentiment distribution -> SentimentStatResult
# ---------------------------------------------------------------------------

SENTIMENTS = ("positive", "neutral", "negative")
GROUPS = (("liberal", "L"), ("conservative", "C"))


def build_sentiment_distribution() -> dict[str, Any]:
    rows = read_csv(A2_DIR / "正式分布.csv")
    overall = {row["g"]: row for row in rows if row["topic"] == "ALL"}
    if set(overall) != {"C", "L"}:
        raise ValueError("A2 正式分布.csv 缺少 ALL×C/L 总体行")

    # Shape intentionally matches SentimentStatResult in sentimentStats.ts.
    result: dict[str, Any] = {}
    for group, code in GROUPS:
        row = overall[code]
        counts = {label: int(row[label]) for label in SENTIMENTS}
        valid_total = int(row["n"])
        if sum(counts.values()) != valid_total:
            raise ValueError(f"A2 {group} 三类计数之和与 n 不一致")
        if valid_total <= 0:
            percentages = {label: None for label in SENTIMENTS}
        else:
            percentages = {
                label: counts[label] / valid_total * 100 for label in SENTIMENTS
            }
        # Keep full precision for the frontend's own formatting; the values are
        # percentage points (0–100), not fractions (0–1).
        result[group] = {
            "group": group,
            "counts": counts,
            "validTotal": valid_total,
            "missing": 0,
            "percentages": percentages,
        }

    expected_totals = {"liberal": 21472, "conservative": 198690}
    for group, expected in expected_totals.items():
        if result[group]["validTotal"] != expected:
            raise ValueError(f"A2 {group} 有效样本数与冻结值不一致")
        if abs(sum(result[group]["percentages"].values()) - 100) > 1e-9:
            raise ValueError(f"A2 {group} 百分比之和不为 100")
    return result


# ---------------------------------------------------------------------------
# V5: A5 formal undirected co-activity network -> {meta, nodes, pairs}
# ---------------------------------------------------------------------------

BOOL_FIELDS = {
    "support_ok",
    "config_enriched",
    "independence_enriched",
    "independence_below",
    "signal_both_baselines",
}

PAIR_INT_FIELDS = {"N_active", "n_a", "n_b", "c_ab", "tier_order"}
NODE_INT_FIELDS = {"n_active", "degree_with_shared", "strength_raw_c"}


def optional_float(value: str) -> float | None:
    value = value.strip()
    return None if value == "" else float(value)


def build_community_interaction() -> dict[str, Any]:
    contract = json.loads(
        (A5_DIR / "A5_V5交接contract.json").read_text(encoding="utf-8")
    )
    meta_row = json.loads(
        (A5_DIR / "A5_元数据.json").read_text(encoding="utf-8")
    )
    raw_nodes = read_csv(A5_DIR / "A5_社区网络指标.csv")
    raw_pairs = read_csv(A5_DIR / "A5_社区对_共参与.csv")

    nodes: list[dict[str, Any]] = []
    for row in raw_nodes:
        node: dict[str, Any] = {"id": row["community"], "community": row["community"]}
        for key, value in row.items():
            if key == "community":
                continue
            node[key] = int(value) if key in NODE_INT_FIELDS else optional_float(value)
        nodes.append(node)

    pairs: list[dict[str, Any]] = []
    for row in raw_pairs:
        pair: dict[str, Any] = {}
        for key, value in row.items():
            if key in BOOL_FIELDS:
                if value not in {"True", "False"}:
                    raise ValueError(f"Unexpected boolean {key}={value!r}")
                pair[key] = value == "True"
            elif key in PAIR_INT_FIELDS:
                pair[key] = int(value)
            elif key in {"a", "b", "pair", "support_status", "tier", "claim_label"}:
                pair[key] = value
            else:
                pair[key] = optional_float(value)
        pairs.append(pair)

    node_ids = {node["id"] for node in nodes}
    pair_ids = {pair["pair"] for pair in pairs}
    checks = {
        "node_count": len(nodes) == 23,
        "pair_count": len(pairs) == 253,
        "pair_key_unique": len(pair_ids) == len(pairs),
        "canonical_a_lt_b": all(pair["a"] < pair["b"] for pair in pairs),
        "pair_name_matches_ends": all(
            pair["pair"] == f'{pair["a"]}--{pair["b"]}' for pair in pairs
        ),
        "node_ids_match_pairs": {
            endpoint for pair in pairs for endpoint in (pair["a"], pair["b"])
        }
        == node_ids,
        "jaccard_matches_counts": all(
            abs(
                pair["jaccard"]
                - pair["c_ab"] / (pair["n_a"] + pair["n_b"] - pair["c_ab"])
            )
            < 1e-12
            for pair in pairs
        ),
        "jaccard_ci_order": all(
            pair["jaccard_ci_low"]
            <= pair["jaccard"]
            <= pair["jaccard_ci_high"]
            for pair in pairs
        ),
        "supported_count": sum(pair["support_ok"] for pair in pairs) == 96,
        "active_accounts_total": all(
            pair["N_active"] == 19831
            and node_ids == {pair["a"] for pair in pairs} | {pair["b"] for pair in pairs}
            for pair in pairs
        ),
        "tier_order_primary_jaccard_desc": (
            [pair["tier_order"] for pair in pairs]
            == sorted(pair["tier_order"] for pair in pairs)
            and all(
                left["jaccard"] >= right["jaccard"]
                for left, right in zip(pairs, pairs[1:])
                if left["tier_order"] == right["tier_order"]
            )
        ),
    }
    if not all(checks.values()):
        failed = [name for name, passed in checks.items() if not passed]
        raise ValueError(f"A5 export checks failed: {failed}")

    tier_counts: dict[str, int] = {}
    for pair in pairs:
        tier_counts[pair["tier"]] = tier_counts.get(pair["tier"], 0) + 1

    metadata = {
        "contract_version": contract["contract_version"],
        "mode_id": contract["mode_id"],
        "display_name": contract["display_name"],
        "source_id": contract["source_id"],
        "source_role": contract["source_role"],
        "official_course_dataset": contract["official_course_dataset"],
        "period_utc": contract["period_utc"],
        "relation_type": contract["relation_type"],
        "directed": contract["directed"],
        "graph_type": contract["graph_type"],
        "node_id": contract["node_id"],
        "edge_ids": contract["edge_ids"],
        "primary_metric": contract["weight_fields"]["primary_effect"],
        "volume_metric": contract["weight_fields"]["volume"],
        "default_filter": "support_ok == true",
        "default_highlight_tier": "A_双基线一致",
        "pair_order": "tier_order asc, then Jaccard desc; all pairs remain in the file",
        "node_count": len(nodes),
        "pair_count": len(pairs),
        "supported_pair_count": sum(pair["support_ok"] for pair in pairs),
        "low_support_pair_count": sum(not pair["support_ok"] for pair in pairs),
        "active_accounts_total": 19831,
        "tier_counts": tier_counts,
        "required_tooltips": contract["required_tooltips"],
        "forbidden": contract["forbidden"],
        "legacy_type_note": contract["legacy_type_note"],
        "empty_state_course_only": contract["empty_state_course_only"],
        "a5_analysis_version": meta_row["analysis_version"],
    }
    return {"meta": metadata, "nodes": nodes, "pairs": pairs}


def main() -> None:
    natural = build_term_comparison_natural()
    r3 = build_term_comparison_r3()
    sentiment = build_sentiment_distribution()
    community = build_community_interaction()
    natural_path = PUBLIC_DATA / "term_comparison_natural.json"
    r3_path = PUBLIC_DATA / "term_comparison_r3.json"
    sentiment_path = PUBLIC_DATA / "sentiment_distribution.json"
    community_path = PUBLIC_DATA / "community_interaction.json"
    write_json(natural_path, natural)
    write_json(r3_path, r3)
    write_json(sentiment_path, sentiment)
    write_json(community_path, community)

    print("V3 natural ->", natural_path.relative_to(ROOT))
    print(
        "  rows=%d wloMain=%d weighted=%s"
        % (
            len(natural["records"]),
            natural["meta"]["wloMainCount"],
            natural["meta"]["weighted"],
        )
    )
    print("V3 R3 ->", r3_path.relative_to(ROOT))
    print(
        "  rows=%d wloMain=%d weighted=%s"
        % (
            len(r3["records"]),
            r3["meta"]["wloMainCount"],
            r3["meta"]["weighted"],
        )
    )
    print("V4 ->", sentiment_path.relative_to(ROOT))
    for group in ("liberal", "conservative"):
        item = sentiment[group]
        print(f"  {group}: validTotal={item['validTotal']} counts={item['counts']}")
    print("V5 ->", community_path.relative_to(ROOT))
    print(
        "  nodes=%d pairs=%d supported=%d low_support=%d"
        % (
            len(community["nodes"]),
            len(community["pairs"]),
            community["meta"]["supported_pair_count"],
            community["meta"]["low_support_pair_count"],
        )
    )


if __name__ == "__main__":
    main()
