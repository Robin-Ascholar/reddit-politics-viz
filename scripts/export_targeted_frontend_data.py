"""Export the V4 sentiment and V5 co-activity handoffs as static frontend JSON.

Run from the repository root:

    python -X utf8 scripts/export_targeted_frontend_data.py

Outputs (served by Vite from ``public/``):

* ``src/frontend/public/data/sentiment_distribution.json``
* ``src/frontend/public/data/community_interaction.json``

The exporter only reformats frozen A2/A5 aggregate tables. It does not
recompute either analysis and never mixes the supplementary A5 layer into the
course-news layer.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DATA = ROOT / "src" / "frontend" / "public" / "data"
A2_DIR = ROOT.parent / "数据分析" / "情感分析"
A5_DIR = ROOT / "reports" / "A5" / "E6_正式分析与交付"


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
    sentiment = build_sentiment_distribution()
    community = build_community_interaction()
    sentiment_path = PUBLIC_DATA / "sentiment_distribution.json"
    community_path = PUBLIC_DATA / "community_interaction.json"
    write_json(sentiment_path, sentiment)
    write_json(community_path, community)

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
