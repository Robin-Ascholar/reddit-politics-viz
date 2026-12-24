"""Export A4 (V1/V2) and A6 evidence (V6) as static frontend JSON.

Run from the repository root:

    python -X utf8 scripts/export_a4_a6_frontend_data.py

The A4 files read the frozen report copies under ``reports/A4/E6_正式分析与交付``;
the A6 evidence file reads the frozen ``reports/A6/E2_代表性文本/A6_代表性文本.csv``.
These copies have the same cell values as the full workspace tables in
``数据分析``.  The complete non-test index is NOT stored in Git, so shard
generation additionally needs the full local ``A6_分享实体索引.csv.gz`` (or
``A6_INDEX_CSV_GZ`` pointing to it).

The exporter only converts types, maps blank CSV cells to JSON null, adds
metadata and bytes.  It never recomputes A4 statistics, alters frozen values,
publishes test rows, or mixes the independent A5 supplementary layer into the
course-news layer.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DATA = ROOT / "src" / "frontend" / "public" / "data"
INDEX_SHARD_DIR = PUBLIC_DATA / "a6_index"

A4_DIR = ROOT / "reports" / "A4" / "E6_正式分析与交付"
A6_DIR = ROOT / "reports" / "A6"
A6_E3_DIR = A6_DIR / "E3_导出契约"
A6_EVIDENCE_CSV = A6_DIR / "E2_代表性文本" / "A6_代表性文本.csv"
A6_CONTRACT_JSON = A6_E3_DIR / "A6_数据契约.json"
A6_STATUS_RULES_CSV = A6_E3_DIR / "A6_状态与显示规则.csv"
A6_TOPIC_METADATA_CSV = A6_E3_DIR / "A6_主题元数据.csv"
A6_EVIDENCE_DICTIONARY_CSV = A6_E3_DIR / "A6_证据字段字典.csv"
A6_E1_NOTES_JSON = A6_DIR / "E1_统一实体索引" / "A6_E1_索引说明.json"

DEFAULT_INDEX_SOURCE = (
    ROOT.parent / "数据分析" / "证据提取与数据导出" / "E1_统一实体索引" / "A6_分享实体索引.csv.gz"
)

CONTRACT_VERSION = "A6-export-1.0"
A6_VERSION = "A6-v1.0"
EXPECTED_A4_ACTIVITY_ROWS = 10418
EXPECTED_A4_TOPIC_ROWS = 5486
EXPECTED_A4_EVENT_WINDOWS = 56
EXPECTED_A4_EVENT_CHANGES = 182
EXPECTED_A4_EVENTS = 13
EXPECTED_EVIDENCE_ROWS = 1222
EXPECTED_INDEX_ROWS = 220832
EXPECTED_NONTEST_ROWS = 220162
EXPECTED_TEST_ROWS = 670
EXPECTED_INDEX_COLUMNS = 49

GROUP_NAMES = {"C": "conservative", "L": "liberal"}
TOPIC_IDS = tuple(f"T{i:02d}" for i in range(1, 14))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def json_bytes(data: Any, *, pretty: bool) -> bytes:
    if pretty:
        text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    else:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return text.encode("utf-8")


def write_json(path: Path, data: Any, *, pretty: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(data, pretty=pretty))


def write_gzip_json(path: Path, data: Any) -> tuple[bytes, int]:
    """Write deterministic gzip-compressed, compact UTF-8 JSON.

    ``mtime=0`` keeps the bytes stable across runs.  Static servers may or may
    not add ``Content-Encoding: gzip``, so the frontend helper in the handoff
    document checks that response header before using DecompressionStream.
    """
    raw = json_bytes(data, pretty=False)
    compressed = gzip.compress(raw, compresslevel=9, mtime=0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(compressed)
    return compressed, len(raw)


# ---------------------------------------------------------------------------
# CSV -> typed JSON.  "?" kinds are nullable; a blank source cell becomes null.
# ---------------------------------------------------------------------------

ACTIVITY_SCHEMA = {
    "grain": "str",
    "period": "str",
    "period_start": "str",
    "period_end": "str",
    "g": "str",
    "n_shares": "int",
    "n_bodies": "int",
    "n_sources": "int",
    "n_valid_sentiment": "int",
    "rel_change_prev_pct": "float?",
    "rel_change_allowed": "bool",
    "status": "str",
}

TOPIC_SERIES_SCHEMA = {
    "grain": "str",
    "period": "str",
    "period_start": "str",
    "period_end": "str",
    "g": "str",
    "topic_id": "str",
    "topic_label": "str",
    "share": "float?",
    "ci_low": "float?",
    "ci_high": "float?",
    "n_shares": "int",
    "n_topic_hits": "int",
    "status": "str",
    "topic_support": "str",
}

EVENT_LIST_SCHEMA = {
    "event_id": "str",
    "label": "str",
    "kind": "str",
    "role": "str",
    "primary": "bool",
    "background": "bool",
    "source_ref": "str",
    "content_time_valid": "bool",
    "covid_background": "bool",
    "overlap_primary_28d": "bool",
}

EVENT_WINDOW_SCHEMA = {
    "event_id": "str",
    "label": "str",
    "kind": "str",
    "role": "str",
    "width_days": "int",
    "period": "str",
    "window_start_utc": "str",
    "window_end_utc": "str",
    "nC": "int",
    "nL": "int",
    "nC_valid_sentiment": "int",
    "nL_valid_sentiment": "int",
    "nC_weighted": "int",
    "nL_weighted": "int",
    "J_raw": "float",
    "J_equal": "float",
    "J_equal_low": "float",
    "J_equal_high": "float",
    "J_null_mean": "float",
    "J_null_p95": "float",
    "H_C": "float",
    "H_L": "float",
    "neg_rate_C": "float",
    "neg_rate_L": "float",
    "gap_neg": "float",
    "status": "str",
}

EVENT_CHANGE_SCHEMA = {
    "event_id": "str",
    "label": "str",
    "role": "str",
    "width_days": "int",
    "g": "str",
    "topic_id": "str",
    "share_before": "float",
    "share_after": "float",
    "n_before": "int",
    "n_after": "int",
    "delta_pp": "float",
    "ci_low": "float",
    "ci_high": "float",
    "boot_se": "float",
    "p_boot_two_sided": "float",
    "rel_pct_raw": "float",
    "rel_pct": "float?",
    "rel_ci_low": "float?",
    "rel_ci_high": "float?",
    "rel_allowed": "bool",
    "status": "str",
    "q_BH": "float",
    "body_earliest": "float",
    "common_only": "float",
    "leave_top_source": "float",
    "natural": "float",
    "share_count": "float",
    "source_balanced": "float",
    "window_dedup": "float",
    "pre_trend_flag": "bool",
    "topic_label": "str",
    "body_consistent": "bool",
    "source_balanced_same_direction": "bool",
    "source_common_same_direction": "bool",
    "leave_top_same_direction": "bool",
    "natural_signal": "bool",
    "tier": "str",
}

EVIDENCE_SCHEMA = {
    "evidence_id": "str",
    "evidence_type": "str",
    "origin_module": "str",
    "view_refs": "str",
    "scope_ref": "str",
    "origin_ref": "str",
    "g": "str",
    "topic_id": "str?",
    "pair_a": "str?",
    "pair_b": "str?",
    "term": "str?",
    "event_id": "str?",
    "phase": "str?",
    "rank": "int",
    "origin_rank": "str?",
    "score_name": "str",
    "score_value": "float",
    "share_id": "str",
    "body_hash": "str",
    "body_id": "int",
    "date_utc": "str",
    "source": "str",
    "url": "str",
    "topics": "str?",
    "sentiment": "str",
    "term_count_in_body": "float?",
    "excerpt": "str",
    "excerpt_chars": "int",
    "excerpt_rule": "str",
    "selection_rule": "str",
    "caveat": "str",
}

INDEX_SCHEMA = {
    "share_id": "str",
    "g": "str",
    "community_label": "str",
    "idx": "int",
    "article_id": "int",
    "body_hash": "str",
    "body_id": "int",
    "created_utc": "int",
    "date_utc": "str",
    "quarter": "str",
    "year": "int",
    "source": "str",
    "url": "str",
    "raw_words": "int",
    "token_count": "int",
    "share_count_body": "int",
    "split": "str",
    "is_test": "bool",
    "default_visible": "bool",
    "topics": "str?",
    "primary_topic": "str?",
    "n_topics": "int",
    **{topic: "float" for topic in TOPIC_IDS},
    "retained_weight": "float",
    "sum_topic_weight": "float",
    "sentiment": "str?",
    "sentiment_score": "float?",
    "sentiment_method": "str",
    "sentiment_input": "str",
    "sentiment_reason": "str?",
    "source_id": "str",
    "source_role": "str",
    "record_type": "str",
    "platform": "str",
    "text_kind": "str",
    "topic_version": "str",
    "sentiment_version": "str",
}

FIELD_TYPE_NAMES = {
    "str": "string",
    "str?": "string|null",
    "int": "integer",
    "int?": "integer|null",
    "float": "number",
    "float?": "number|null",
    "bool": "boolean",
}


def parse_bool(raw: str, field: str) -> bool:
    if raw == "True":
        return True
    if raw == "False":
        return False
    raise ValueError(f"Unexpected boolean for {field}: {raw!r}")


def convert_value(raw: str, kind: str, field: str) -> Any:
    if raw == "":
        if kind.endswith("?"):
            return None
        raise ValueError(f"Unexpected blank for required A4/A6 field {field!r}")
    if kind in {"str", "str?"}:
        return raw
    if kind in {"int", "int?"}:
        value = int(raw)
        return value
    if kind in {"float", "float?"}:
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError(f"Non-finite number for {field!r}: {raw!r}")
        return value
    if kind == "bool":
        return parse_bool(raw, field)
    raise AssertionError(f"Unknown schema kind {kind!r}")


def convert_rows(rows: list[dict[str, str]], schema: dict[str, str], source: str) -> list[dict[str, Any]]:
    if not rows:
        raise ValueError(f"Empty table: {source}")
    if list(rows[0]) != list(schema):
        raise ValueError(
            f"Unexpected columns for {source}: expected {list(schema)}, got {list(rows[0])}"
        )
    converted: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if set(row) != set(schema):
            raise ValueError(f"Unexpected row shape for {source} at row {index}")
        try:
            converted.append({field: convert_value(row[field], kind, field) for field, kind in schema.items()})
        except (TypeError, ValueError) as error:
            raise ValueError(f"{source}, row {index + 1}: {error}") from error
    return converted


def field_type_map(schema: dict[str, str]) -> dict[str, str]:
    return {field: FIELD_TYPE_NAMES[kind] for field, kind in schema.items()}


def read_contract() -> dict[str, Any]:
    contract = read_json(A6_CONTRACT_JSON)
    if contract["contract_version"] != CONTRACT_VERSION or contract["a6_version"] != A6_VERSION:
        raise ValueError("A6 contract version changed; update this exporter deliberately")
    return contract


def status_rules_for(module: str) -> list[dict[str, str]]:
    rules = read_csv(A6_STATUS_RULES_CSV)
    selected = [row for row in rules if row["module"] == module]
    if not selected:
        raise ValueError(f"No A6 status rules for module {module!r}")
    return selected


A1_E6_BASELINE = {
    "included_in_this_file": False,
    "role": "frozen_baseline_only",
    "includes_test": True,
    "warning": (
        "A1 E6 含 670 条 test，只作冻结基准；默认 V1/V2 交互统计必须使用本文件的 A4 非test结果。"
        "不得把 A1 E6 与本文件拼成同一序列，也不得把 A1 E6 的份额当作 A4 非test估计。"
    ),
}

TEST_ISOLATION = {
    "policy": "strict_non_test",
    "group_scope": "course_news_only",
    "non_test_shares": EXPECTED_NONTEST_ROWS,
    "test_shares_excluded": EXPECTED_TEST_ROWS,
    "test_rows_included": 0,
    "rule": "test 仅保留在对账用全量索引；UI、代表证据和导出使用非test。仅test命中显示隔离未展示，不当成0匹配。",
}

A5_LAYER = {
    "included_in_this_file": False,
    "source_role": "supplementary_reference",
    "views": ["V5"],
    "rule": "A5 是独立补充数据层，使用 A5 自己的契约和证据；不得并进课程新闻的 A4/A6 计数、证据或导出。",
}


# ---------------------------------------------------------------------------
# V1: A4 activity by day/week/month/quarter x group
# ---------------------------------------------------------------------------

def build_a4_activity() -> dict[str, Any]:
    source = A4_DIR / "A4_时间序列_活动量.csv"
    rows = convert_rows(read_csv(source), ACTIVITY_SCHEMA, "A4_时间序列_活动量.csv")
    if len(rows) != EXPECTED_A4_ACTIVITY_ROWS:
        raise ValueError(f"A4 activity expected {EXPECTED_A4_ACTIVITY_ROWS} rows, got {len(rows)}")
    a4_meta = read_json(A4_DIR / "A4_元数据.json")

    for row in rows:
        if row["g"] not in GROUP_NAMES:
            raise ValueError(f"Unexpected group in A4 activity: {row['g']!r}")
        if row["rel_change_allowed"] and row["rel_change_prev_pct"] is None:
            raise ValueError("A4 activity allows a relative change but has no value")
        if not row["rel_change_allowed"] and row["rel_change_prev_pct"] is not None:
            raise ValueError("A4 activity has a relative change while rel_change_allowed=false")

    meta = {
        "schema": "reddit-politics-viz.a4-activity.v1",
        "contract_version": CONTRACT_VERSION,
        "a6_version": A6_VERSION,
        "source": str(source.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": sha256_file(source),
        "row_count": len(rows),
        "primary_module": "A4",
        "views": ["V1"],
        "scope": "A4_time_series_nontest",
        "record_type": "activity_time_bucket",
        "grain": ["day", "week", "month", "quarter"],
        "groups": ["C", "L"],
        "group_names": GROUP_NAMES,
        "unit": {
            "n_shares": "Reddit share rows; one article_share record per share",
            "n_bodies": "distinct body_hash within the period and group",
            "n_sources": "distinct news source within the period and group",
            "n_valid_sentiment": "shares with a non-test valid VADER sentiment label",
        },
        "time_basis": "Reddit share UTC time (created_utc), not inferred article publication time.",
        "period_semantics": "UTC calendar period; [period_start, period_end) is half-open. Use period_start for ordering.",
        "test_isolation": TEST_ISOLATION,
        "status_rules": status_rules_for("A4"),
        "support_tiers": a4_meta["support_tiers"],
        "relative_change": {
            "value_field": "rel_change_prev_pct",
            "allowed_field": "rel_change_allowed",
            "unit": "percent",
            "display_when_not_allowed": "不可计算",
            "rule": (
                "Only when the previous same-grain period is adjacent, its n_shares >= 100 and "
                "the current n_shares > 0.  When false, rel_change_prev_pct is null; show "
                "不可计算/分母不足, never 0%, infinity or an invented placeholder."
            ),
        },
        "a1_e6_baseline": A1_E6_BASELINE,
        "a5_layer": A5_LAYER,
        "content_time_valid": bool(a4_meta["content_time_valid"]),
        "main_period": a4_meta["main_period"],
        "limitations": [
            "Activity counts are not public-opinion intensity and do not establish causality.",
            "Article content-time validity is not approved; use the share UTC time for V1.",
            "The source also contains sparse low-support periods. Keep their raw counts and show the status; do not suppress them into zeros.",
            "A4 is strict non-test. A1 E6 is a separate frozen baseline and is not included here.",
        ],
        "field_types": field_type_map(ACTIVITY_SCHEMA),
    }
    return {"meta": meta, "records": rows}


# ---------------------------------------------------------------------------
# V2: A4 topic time series (month/quarter x group x topic)
# ---------------------------------------------------------------------------

def build_a4_topic_series() -> dict[str, Any]:
    source = A4_DIR / "A4_时间序列_主题.csv"
    rows = convert_rows(read_csv(source), TOPIC_SERIES_SCHEMA, "A4_时间序列_主题.csv")
    if len(rows) != EXPECTED_A4_TOPIC_ROWS:
        raise ValueError(f"A4 topic series expected {EXPECTED_A4_TOPIC_ROWS} rows, got {len(rows)}")
    a4_meta = read_json(A4_DIR / "A4_元数据.json")
    contract = read_contract()

    for row in rows:
        if row["g"] not in GROUP_NAMES or row["topic_id"] not in TOPIC_IDS:
            raise ValueError(f"Unexpected A4 topic-series key: {row['g']}/{row['topic_id']}")
        if row["share"] is None and row["n_shares"] != 0:
            raise ValueError("A4 topic share is null without a zero denominator")
        if row["share"] is not None and row["n_shares"] == 0:
            raise ValueError("A4 topic share has a value while n_shares=0")
        has_ci = row["ci_low"] is not None and row["ci_high"] is not None
        if (row["ci_low"] is None) != (row["ci_high"] is None):
            raise ValueError("A4 topic CI has only one bound")
        if row["status"] == "insufficient" and has_ci:
            raise ValueError("A4 topic insufficient cell unexpectedly has a CI")
        if row["status"] != "insufficient" and not has_ci:
            raise ValueError("A4 topic supported cell is missing a CI")

    low_hit_zero = sum(
        1
        for row in rows
        if row["topic_support"] == "low_topic_hits" and row["share"] == 0
    )
    zero_denominator = sum(1 for row in rows if row["share"] is None)
    meta = {
        "schema": "reddit-politics-viz.a4-topic-series.v1",
        "contract_version": CONTRACT_VERSION,
        "a6_version": A6_VERSION,
        "source": str(source.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": sha256_file(source),
        "row_count": len(rows),
        "primary_module": "A4",
        "views": ["V2"],
        "scope": "A4_time_series_nontest",
        "record_type": "topic_share_time_bucket",
        "grain": ["month", "quarter"],
        "groups": ["C", "L"],
        "group_names": GROUP_NAMES,
        "topic_ids": list(TOPIC_IDS),
        "unit": "13-topic continuous weight share; fractions 0..1 (display as percentages by x100).",
        "share_denominator": contract["topic_metadata"]["share_denominator"],
        "time_basis": "Reddit share UTC time; periods are UTC calendar month/quarter.",
        "period_semantics": "Half-open [period_start, period_end); use period_start for ordering.",
        "test_isolation": TEST_ISOLATION,
        "status_rules": status_rules_for("A4"),
        "support_tiers": a4_meta["support_tiers"],
        "topic_support_rules": {
            "field": "topic_support",
            "ok": "n_topic_hits >= 30",
            "low_topic_hits": "n_topic_hits < 30",
            "display_rule": (
                "When topic_support=low_topic_hits, show the low-topic-support state and do not "
                "draw a 0% share as if it were a valid estimate. Keep the raw value. "
                "share=0 with n_topic_hits=0 is a low-support raw result, not proof of zero prevalence; "
                "share=null with n_shares=0 is a zero denominator (暂无数据), not zero."
            ),
            "raw_zero_share_rows_retained": low_hit_zero,
            "raw_null_share_rows_zero_denominator": zero_denominator,
        },
        "uncertainty": {
            "fields": ["ci_low", "ci_high"],
            "bootstrap_replicates": a4_meta["bootstrap_B_main"],
            "seed": a4_meta["seed"],
            "ci_null_when": "status=insufficient (n_shares < 30)",
            "note": "A4 topic-share intervals apply only to cells with a non-null CI; do not carry them across filters or mix with A1 E6.",
        },
        "a1_e6_baseline": A1_E6_BASELINE,
        "a5_layer": A5_LAYER,
        "content_time_valid": bool(a4_meta["content_time_valid"]),
        "main_period": a4_meta["main_period"],
        "limitations": [
            "Shares are sums of continuous topic weights divided by retained_weight in that group/cell; they are not unweighted article proportions or binary M6 hit rates.",
            "A1 E6 quarterly shares include test and are a frozen benchmark only; do not concatenate them with this non-test A4 series.",
            "A4 status/topic_support are evidence-support labels, not effect sizes or causal claims.",
            "Do not average a filtered subset or reuse a fixed-cell CI as an estimate for a new cross-filter.",
        ],
        "field_types": field_type_map(TOPIC_SERIES_SCHEMA),
    }
    return {"meta": meta, "records": rows}


# ---------------------------------------------------------------------------
# V1/V2: A4 event registry, event-window statistics and event topic changes
# ---------------------------------------------------------------------------

def build_a4_event_stats() -> dict[str, Any]:
    list_source = A4_DIR / "A4_事件清单.csv"
    window_source = A4_DIR / "A4_事件窗口_汇总.csv"
    change_source = A4_DIR / "A4_事件变化_主题.csv"
    events = convert_rows(read_csv(list_source), EVENT_LIST_SCHEMA, "A4_事件清单.csv")
    windows = convert_rows(read_csv(window_source), EVENT_WINDOW_SCHEMA, "A4_事件窗口_汇总.csv")
    changes = convert_rows(read_csv(change_source), EVENT_CHANGE_SCHEMA, "A4_事件变化_主题.csv")
    if len(events) != EXPECTED_A4_EVENTS:
        raise ValueError(f"A4 events expected {EXPECTED_A4_EVENTS} rows, got {len(events)}")
    if len(windows) != EXPECTED_A4_EVENT_WINDOWS:
        raise ValueError(f"A4 event windows expected {EXPECTED_A4_EVENT_WINDOWS} rows, got {len(windows)}")
    if len(changes) != EXPECTED_A4_EVENT_CHANGES:
        raise ValueError(f"A4 event topic changes expected {EXPECTED_A4_EVENT_CHANGES} rows, got {len(changes)}")
    a4_meta = read_json(A4_DIR / "A4_元数据.json")

    event_ids = {row["event_id"] for row in events}
    if len(event_ids) != len(events):
        raise ValueError("A4 event list has duplicate event_id values")
    if any(row["event_id"] not in event_ids for row in windows + changes):
        raise ValueError("A4 event window/topic change references an event absent from the event list")
    if any(row["g"] not in GROUP_NAMES or row["topic_id"] not in TOPIC_IDS for row in changes):
        raise ValueError("Unexpected A4 event topic-change key")
    if any(row["width_days"] not in {7, 14, 28, 56} or row["period"] not in {"pre", "post"} for row in windows):
        raise ValueError("Unexpected A4 event-window width/period")
    if any(row["rel_allowed"] and row["rel_pct"] is None for row in changes):
        raise ValueError("A4 event topic change allows a relative change without a value")
    if any((not row["rel_allowed"]) and row["rel_pct"] is not None for row in changes):
        raise ValueError("A4 event topic change has a relative value while rel_allowed=false")
    if any(row["tier"] not in {"A", "B", "C"} for row in changes):
        raise ValueError("Unexpected A4 event topic tier")
    if any(row["status"] not in {"insufficient", "exploratory", "event_ok", "primary"} for row in changes + windows):
        raise ValueError("Unexpected A4 event status")

    primary_events = [row["event_id"] for row in events if row["primary"]]
    background_events = [row["event_id"] for row in events if row["background"]]
    tier_counts = Counter(row["tier"] for row in changes)
    change_status_counts = Counter(row["status"] for row in changes)
    window_status_counts = Counter(row["status"] for row in windows)
    meta = {
        "schema": "reddit-politics-viz.a4-event-stats.v1",
        "contract_version": CONTRACT_VERSION,
        "a6_version": A6_VERSION,
        "sources": [
            {
                "table": "events",
                "file": str(list_source.relative_to(ROOT)).replace("\\", "/"),
                "sha256": sha256_file(list_source),
            },
            {
                "table": "windows",
                "file": str(window_source.relative_to(ROOT)).replace("\\", "/"),
                "sha256": sha256_file(window_source),
            },
            {
                "table": "topic_changes",
                "file": str(change_source.relative_to(ROOT)).replace("\\", "/"),
                "sha256": sha256_file(change_source),
            },
        ],
        "counts": {
            "events": len(events),
            "windows": len(windows),
            "topic_changes": len(changes),
        },
        "primary_module": "A4",
        "views": ["V1", "V2"],
        "scope": "A4_time_series_nontest",
        "groups": ["C", "L"],
        "group_names": GROUP_NAMES,
        "top_level_arrays": {
            "events": "event registry (13 events: primary, background and alternate)",
            "windows": "event 7/14/28/56-day pre/post window counts and distribution summaries",
            "topic_changes": "fixed 28-day before/after topic-share changes by event x group x topic",
        },
        "primary_events": primary_events,
        "background_events": background_events,
        "window_choices": {"width_days": [7, 14, 28, 56], "periods": ["pre", "post"]},
        "window_semantics": (
            "window_start_utc/window_end_utc form a half-open UTC interval [start, end). "
            "pre ends at the event date and post starts at it; no separate event-day bucket. "
            "Use this interval plus g for V1→V6 linkage."
        ),
        "topic_change_semantics": (
            "Only width_days=28 is precomputed. share_before/share_after are 0..1 weight shares; "
            "delta_pp is in percentage points; rel_pct fields are percent change and may be null. "
            "Positive/tier labels are descriptive, not causal."
        ),
        "metric_notes": {
            "nC": "share count in group C for the event window (same for nL/L).",
            "nC_valid_sentiment": "shares in group C with a valid VADER sentiment label.",
            "nC_weighted": "source-standardized weighted group count for the window (may differ slightly from nC).",
            "J_raw": "raw Jensen-Shannon divergence summary; reference for sampling uncertainty.",
            "J_equal": "mean JSD under 500 without-replacement equal-n subsamples; J_equal_low/high are subsampling intervals, not outer sampling CIs.",
            "H_C": "topic entropy for group C in the window (H_L for L).",
            "neg_rate_C": "negative sentiment rate for group C (neg_rate_L for L); gap_neg is the negative-rate difference.",
            "delta_pp": "100 * (share_after - share_before); rank/primary change metric.",
            "rel_pct": "100 * (share_after / share_before - 1), only when rel_allowed=true.",
            "tier": "A/B/C evidence grade from A4 robustness checks; it is not a causal grade.",
        },
        "test_isolation": TEST_ISOLATION,
        "status_rules": status_rules_for("A4"),
        "support_tiers": a4_meta["support_tiers"],
        "relative_change": {
            "allowed_field": "rel_allowed",
            "value_fields": ["rel_pct", "rel_ci_low", "rel_ci_high"],
            "value_field_raw": "rel_pct_raw",
            "display_when_not_allowed": "不可计算",
            "guard": a4_meta["relative_guard"],
            "rule": (
                "Relative change is allowed only when min(n_before,n_after) >= 100, "
                "share_before >= 2.0 percentage points, and both before/after are positive. "
                "Otherwise rel_allowed=false and the displayed rel_pct/rel_ci fields are null; "
                "do not show 0%, infinity, or rank relative changes under low baseline."
            ),
            "note": "rel_pct_raw is retained as an undisplayed source diagnostic. Do not show it as an allowed effect when rel_allowed=false.",
        },
        "event_tier_rule": a4_meta["tier_rule"],
        "aggregate_status_counts": {
            "topic_changes_by_tier": dict(sorted(tier_counts.items())),
            "topic_changes_by_status": dict(sorted(change_status_counts.items())),
            "windows_by_status": dict(sorted(window_status_counts.items())),
        },
        "a1_e6_baseline": A1_E6_BASELINE,
        "a5_layer": A5_LAYER,
        "content_time_valid": bool(a4_meta["content_time_valid"]),
        "main_period": a4_meta["main_period"],
        "limitations": [
            "Event windows are descriptive context, not causal effects; pre-trend and robustness flags remain relevant.",
            "Article content time is not trustworthy; V1 activity and event windows use share UTC time.",
            "The event list includes alternate/background events that are not all present in the fixed window/topic-change tables. Select primary=true for the primary six; inspect role/background explicitly.",
            "Do not recompute population A4 CIs on a new cross-filter or merge A1 E6 benchmark values into these event estimates.",
        ],
        "field_types": {
            "events": field_type_map(EVENT_LIST_SCHEMA),
            "windows": field_type_map(EVENT_WINDOW_SCHEMA),
            "topic_changes": field_type_map(EVENT_CHANGE_SCHEMA),
        },
    }
    return {"meta": meta, "events": events, "windows": windows, "topic_changes": changes}


# ---------------------------------------------------------------------------
# V6: A6 representative evidence, all rows are non-test
# ---------------------------------------------------------------------------

def build_a6_evidence() -> dict[str, Any]:
    contract = read_contract()
    rows = convert_rows(read_csv(A6_EVIDENCE_CSV), EVIDENCE_SCHEMA, "A6_代表性文本.csv")
    if len(rows) != EXPECTED_EVIDENCE_ROWS:
        raise ValueError(f"A6 evidence expected {EXPECTED_EVIDENCE_ROWS} rows, got {len(rows)}")
    if len({row["evidence_id"] for row in rows}) != len(rows):
        raise ValueError("A6 evidence_id is not unique")
    types_from_contract = contract["evidence_protocol"]["types"]
    type_counts = Counter(row["evidence_type"] for row in rows)
    if set(type_counts) != set(types_from_contract):
        raise ValueError("A6 evidence types do not match the A6 contract")
    expected_type_counts = {
        "topic_pair_highweight_example": 468,
        "term_occurrence_example": 460,
        "event_window_example": 216,
        "topic_highweight_example": 78,
    }
    if dict(type_counts) != expected_type_counts:
        raise ValueError(f"A6 evidence type counts changed: {dict(type_counts)}")
    group_counts = Counter(row["g"] for row in rows)
    if group_counts != {"C": 611, "L": 611}:
        raise ValueError(f"A6 evidence group counts changed: {dict(group_counts)}")
    if any(row["g"] not in GROUP_NAMES for row in rows):
        raise ValueError("A6 evidence contains an unexpected group")
    if any(row["evidence_type"] not in types_from_contract for row in rows):
        raise ValueError("A6 evidence contains an unexpected evidence_type")
    if any("A5" in row["evidence_type"] or row["scope_ref"].startswith("A5") for row in rows):
        raise ValueError("A5 supplementary evidence must not be merged into A6 news evidence")
    if any(row["term_count_in_body"] is not None and row["evidence_type"] != "term_occurrence_example" for row in rows):
        raise ValueError("term_count_in_body is set outside term evidence")
    if any(row["term_count_in_body"] is None and row["evidence_type"] == "term_occurrence_example" for row in rows):
        raise ValueError("term evidence is missing term_count_in_body")
    if any(row["sentiment"] not in {"positive", "neutral", "negative"} for row in rows):
        raise ValueError("A6 evidence contains an unexpected sentiment label")

    topic_meta = read_csv(A6_TOPIC_METADATA_CSV)
    topic_labels = {row["topic_id"]: row["label"] for row in topic_meta}
    if tuple(topic_labels) != TOPIC_IDS:
        raise ValueError("A1 frozen topic metadata does not contain T01..T13 in order")
    field_dictionary = read_csv(A6_EVIDENCE_DICTIONARY_CSV)
    if [row["field"] for row in field_dictionary] != list(EVIDENCE_SCHEMA):
        raise ValueError("A6 evidence field dictionary order differs from the exported schema")

    evidence_types: dict[str, Any] = {}
    for name, item in types_from_contract.items():
        evidence_types[name] = {
            "origin": item["origin"],
            "views": item["views"],
            "selection": item["selection"],
            "row_count": type_counts[name],
        }

    meta = {
        "schema": "reddit-politics-viz.a6-evidence.v1",
        "contract_version": CONTRACT_VERSION,
        "a6_version": A6_VERSION,
        "a6_generated_date": contract["generated_date"],
        "source": str(A6_EVIDENCE_CSV.relative_to(ROOT)).replace("\\", "/"),
        "source_sha256": sha256_file(A6_EVIDENCE_CSV),
        "contract_source": str(A6_CONTRACT_JSON.relative_to(ROOT)).replace("\\", "/"),
        "contract_sha256": sha256_file(A6_CONTRACT_JSON),
        "row_count": len(rows),
        "primary_key": "evidence_id",
        "primary_module": "A6",
        "views": ["V1", "V2", "V3", "V6"],
        "scope": "A6_evidence_non_test",
        "record_type": "representative_evidence_example",
        "unit": "one evidence example row, linked to one Reddit share and one news body",
        "use": "illustration and drill-down only; never estimate prevalence, effect or uncertainty from this table.",
        "not_probability_sample": True,
        "all_rows_nontest": True,
        "test_isolation": TEST_ISOLATION,
        "counts": {
            "rows": len(rows),
            "by_type": dict(sorted(type_counts.items())),
            "by_group": dict(sorted(group_counts.items())),
            "by_origin_module": dict(sorted(Counter(row["origin_module"] for row in rows).items())),
            "unique_share_ids": len({row["share_id"] for row in rows}),
            "unique_body_hashes": len({row["body_hash"] for row in rows}),
        },
        "evidence_types": evidence_types,
        "topic_labels": topic_labels,
        "group_names": GROUP_NAMES,
        "view_refs_semantics": "Space-separated view tokens in the original row, e.g. 'V2 V6'. Split on whitespace before membership tests.",
        "query_fields": {
            "evidence_type": "exact evidence type",
            "origin_module": "A1, A3 or A4 for this course-news table",
            "g": "C or L; every type has both groups",
            "topic_id": "exact Txx on topic_highweight_example and event_window_example; null on term and topic-pair rows",
            "pair_a/pair_b": "exact Txx unordered pair labels on topic_pair_highweight_example only; preserve recorded order",
            "term": "exact lowercase T1a term; only official natural/R3 Top30 union (115 terms), up to two examples per term/group",
            "event_id/phase": "exact event date and before/after for event_window_example",
            "share_id/body_hash/body_id": "drill-down keys back to A6 E1 and A4/A3 facts",
            "combined_filters": "intersect exact fields in the browser; do not reinterpret example count as population count",
        },
        "coverage": {
            "topic_examples": "13 topics x C/L x 3 rows = 78; topic_highweight_example",
            "term_examples": "official natural/R3 top30 union = 115 terms; 2 examples per term x group = 460",
            "event_examples": "6 primary events; A4 fixed frame; event_window_example",
            "pair_examples": "78 topic pairs x C/L x 3 rows = 468; topic_pair_highweight_example",
            "topics_on_pair_rows": "topic_id is null; use pair_a/pair_b or topics for pair evidence.",
        },
        "empty_result_policy": {
            "zero_match": "After non-test filtering, no row is a zero-match result: show 暂无匹配/0条匹配, not a claim that the whole corpus has zero.",
            "test_isolated": "If an authoritative full-index query finds only test rows, show 测试集隔离未展示; do not show 0 or use test excerpts as evidence.",
            "not_precomputed": "An absent term/topic/event combination in this 1222-row table may mean not precomputed or not an example, not zero prevalence. Use the index/A3 or lookup_evidence.py for on-demand coverage.",
            "never_fill_with_mock": "Do not fill missing evidence with mock or supplementary A5 messages.",
        },
        "status_rules": status_rules_for("A6"),
        "a5_layer": {
            "included_in_this_file": False,
            **contract["evidence_protocol"]["a5_layer"],
        },
        "limitations": [
            "Representative rows are deterministic examples, not a random/probability sample. Never estimate prevalence, effect, uncertainty or ranking share from them.",
            "Excerpts are short windows (about 420 leading characters or term +/-170 characters), not full article text. URLs may expire.",
            "Evidence dates are share dates; body content-time validity is not approved.",
            "A5 supplementary messages stay in the independent A5 layer and are not included in this file.",
            "Topic pair evidence uses pair_a/pair_b and can contain both topics; topic_id is null on those rows.",
        ],
        "field_dictionary": field_dictionary,
        "field_types": field_type_map(EVIDENCE_SCHEMA),
    }
    return {"meta": meta, "records": rows}


# ---------------------------------------------------------------------------
# V6: full non-test share index as static gzip JSON shards
# ---------------------------------------------------------------------------

def index_source_path() -> Path:
    override = os.environ.get("A6_INDEX_CSV_GZ")
    return Path(override).expanduser() if override else DEFAULT_INDEX_SOURCE


def quarter_sort_key(item: tuple[str, str]) -> tuple[int, int, str]:
    quarter, group = item
    match = re.fullmatch(r"(\d{4})Q([1-4])", quarter)
    if not match:
        raise ValueError(f"Unexpected index quarter {quarter!r}")
    return int(match.group(1)), int(match.group(2)), group


def build_a6_index_bundle(*, write_shards: bool = True) -> dict[str, Any]:
    source = index_source_path()
    if not source.is_file():
        raise FileNotFoundError(
            "Full A6 index is required for shard generation but was not found. "
            f"Expected {source}, or set A6_INDEX_CSV_GZ to A6_分享实体索引.csv.gz."
        )
    e1_notes = read_json(A6_E1_NOTES_JSON)
    source_hash = sha256_file(source)
    if source_hash != e1_notes["csv_gz_sha256"]:
        raise ValueError(
            "A6 index csv.gz SHA-256 differs from A6 E1 notes; refusing to publish unmatched shards"
        )
    if e1_notes["csv_gz_bytes"] != source.stat().st_size:
        raise ValueError("A6 index csv.gz byte size differs from A6 E1 notes")

    by_partition: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    group_counts: Counter[str] = Counter()
    quarter_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    column_names: list[str] | None = None
    source_rows = 0
    non_test_rows = 0
    test_rows = 0

    with gzip.open(source, "rt", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("A6 index csv.gz has no header")
        column_names = list(reader.fieldnames)
        if column_names != list(INDEX_SCHEMA):
            raise ValueError("A6 index columns differ from the expected 49-column A6-v1.0 schema")
        if len(column_names) != EXPECTED_INDEX_COLUMNS:
            raise ValueError("A6 index does not have 49 columns")
        for row_number, row in enumerate(reader, start=2):
            source_rows += 1
            if row["is_test"] not in {"True", "False"} or row["default_visible"] not in {"True", "False"}:
                raise ValueError(f"A6 index row {row_number}: invalid is_test/default_visible")
            typed = convert_rows([row], INDEX_SCHEMA, f"A6 index row {row_number}")[0]
            if typed["is_test"] != (typed["split"] == "test"):
                raise ValueError(f"A6 index row {row_number}: is_test does not match split=test")
            if typed["is_test"]:
                test_rows += 1
                if typed["default_visible"]:
                    raise ValueError(f"A6 index row {row_number}: test row is marked default_visible")
                if typed["sentiment"] is not None or typed["sentiment_score"] is not None:
                    raise ValueError(f"A6 index row {row_number}: test row leaked a sentiment value")
                status_counts["test_isolated"] += 1
                continue
            if not typed["default_visible"]:
                raise ValueError(f"A6 index row {row_number}: non-test row is not default_visible")
            non_test_rows += 1
            group_counts[typed["g"]] += 1
            quarter_counts[typed["quarter"]] += 1
            by_partition[(typed["quarter"], typed["g"])].append(typed)

    if source_rows != EXPECTED_INDEX_ROWS or non_test_rows != EXPECTED_NONTEST_ROWS or test_rows != EXPECTED_TEST_ROWS:
        raise ValueError(
            "Unexpected A6 index row counts: "
            f"all={source_rows}, non-test={non_test_rows}, test={test_rows}"
        )
    if set(group_counts) != {"C", "L"}:
        raise ValueError(f"Unexpected A6 index groups: {sorted(group_counts)}")
    if sum(1 for rows in by_partition.values() if rows) == 0:
        raise ValueError("A6 index has no non-test rows to shard")

    shards: list[dict[str, Any]] = []
    seen_share_ids: set[str] = set()
    for quarter, group in sorted(by_partition, key=quarter_sort_key):
        rows = by_partition[(quarter, group)]
        for row in rows:
            share_id = row["share_id"]
            if share_id in seen_share_ids:
                raise ValueError(f"Duplicate share_id in A6 index: {share_id!r}")
            seen_share_ids.add(share_id)
            if not share_id.startswith(group + ":"):
                raise ValueError(f"share_id prefix does not match g: {share_id!r}/{group}")
            if row["is_test"] or not row["default_visible"]:
                raise AssertionError("test row reached shard output")
        # Shard paths are relative to the manifest's directory (public/data/),
        # so new URL(shard.path, manifestUrl) works under any deployment base.
        path = f"a6_index/{quarter}_{group}.json.gz"
        shard_payload = {
            "meta": {
                "schema": "reddit-politics-viz.a6-share-index-shard.v1",
                "contract_version": CONTRACT_VERSION,
                "a6_version": A6_VERSION,
                "shard_key": f"{quarter}_{group}",
                "quarter": quarter,
                "g": group,
                "row_count": len(rows),
                "default_filter": "is_test == false and default_visible == true",
                "test_rows_included": 0,
                "note": "Complete non-test rows for this quarter x group; filter other dimensions in the browser.",
            },
            "columns": column_names,
            "records": rows,
        }
        if write_shards:
            compressed, raw_bytes = write_gzip_json(PUBLIC_DATA / path, shard_payload)
        else:
            raw = json_bytes(shard_payload, pretty=False)
            compressed = gzip.compress(raw, compresslevel=9, mtime=0)
            raw_bytes = len(raw)
        shards.append(
            {
                "shard_key": f"{quarter}_{group}",
                "quarter": quarter,
                "g": group,
                "year": int(quarter[:4]),
                "row_count": len(rows),
                "date_min": min(row["date_utc"] for row in rows),
                "date_max": max(row["date_utc"] for row in rows),
                "path": path,
                "encoding": "gzip",
                "content_type": "application/json",
                "bytes": len(compressed),
                "uncompressed_bytes": raw_bytes,
                "sha256": sha256_bytes(compressed),
            }
        )

    if sum(shard["row_count"] for shard in shards) != non_test_rows:
        raise AssertionError("Shard row counts do not add up to the non-test index")
    if len(seen_share_ids) != non_test_rows:
        raise AssertionError("Shard keys do not cover exactly the non-test index")

    expected_paths = {shard["path"] for shard in shards}
    if write_shards:
        actual_paths = {path.relative_to(PUBLIC_DATA).as_posix() for path in INDEX_SHARD_DIR.glob("*.json.gz")}
        if expected_paths != actual_paths:
            raise ValueError(
                "Stale or missing A6 index shard files: "
                f"extra={sorted(actual_paths - expected_paths)}, missing={sorted(expected_paths - actual_paths)}"
            )

    meta = {
        "schema": "reddit-politics-viz.a6-share-index-manifest.v1",
        "contract_version": CONTRACT_VERSION,
        "a6_version": A6_VERSION,
        "source": "数据分析/证据提取与数据导出/E1_统一实体索引/A6_分享实体索引.csv.gz",
        "source_sha256": source_hash,
        "source_bytes": source.stat().st_size,
        "source_rows": source_rows,
        "columns": column_names,
        "column_count": len(column_names),
        "row_count": non_test_rows,
        "grain": "one row per Reddit share of one news body (article_share)",
        "primary_key": "share_id",
        "body_key": "body_hash",
        "body_matrix_key": "body_id",
        "record_type": "article_share",
        "groups": ["C", "L"],
        "group_names": GROUP_NAMES,
        "group_row_counts": dict(sorted(group_counts.items())),
        "quarter_count": len(quarter_counts),
        "shard_count": len(shards),
        "default_filter": "is_test == false and default_visible == true",
        "test_isolation": {
            **TEST_ISOLATION,
            "excluded_test_shares": test_rows,
            "source_rows_including_test": source_rows,
            "static_shards_are_non_test_only": True,
            "empty_result_semantics": (
                "An empty result means no match in the published non-test index. "
                "It is NOT proof of zero corpus-wide matches. The static shard package deliberately "
                "contains no test rows and cannot by itself distinguish a true zero from a test-only match. "
                "Show '当前非test索引无匹配；测试集已隔离、未参与检索' and use an authoritative full-index "
                "query service (test rows kept out of frontend payloads) if the UI must identify test-only hits."
            ),
        },
        "shard_index": {
            "manifest_path": "data/a6_share_index_manifest.json",
            "directory": "a6_index",
            "path_base": "relative to the manifest URL (the manifest lives in public/data/)",
            "partition_keys": ["quarter", "g"],
            "path_pattern": "a6_index/{quarter}_{g}.json.gz",
            "manifest_sort": "quarter ascending, then group C/L",
            "content": "UTF-8 JSON object {meta, columns, records}; records are row objects keyed by 'columns'",
            "compression": "deterministic gzip (mtime=0) of compact UTF-8 JSON",
            "fetch_guide": (
                "Resolve each shard URL against the manifest URL: new URL(shard.path, manifestUrl). "
                "For a date range, choose shards whose quarter overlaps it (and g if filtered), fetch them "
                "in parallel, decompress, then filter date_utc/topic/sentiment locally. Use row.g and "
                "row.date_utc exactly as stored."
            ),
            "decompression_guide": (
                "Static hosts differ: if the response has Content-Encoding: gzip, fetch/response.json() "
                "has already decompressed it; otherwise pipe response.body through "
                "new DecompressionStream('gzip') before JSON.parse. See the A4/A6 frontend handoff."
            ),
        },
        "query_notes": {
            "date": "date_utc is a UTC calendar day; quarter partitions are for date filtering and are not an event window.",
            "topic": "topics is space-separated multi-label Txx; filter with tokens, not substring or primary_topic only. T01..T13 are continuous topic weights, not binary indicators.",
            "sentiment": "Use sentiment exactly; all shipped non-test rows have a non-null label. Test has missing sentiment for test_isolated and is excluded.",
            "term": "The index has no per-term count matrix. A3 term/body_hash joins to the index; body counts and share counts can differ when a body was shared more than once.",
            "share_count_body": "This source field counts shares of the same body across the full index including test; keeping it does not make test rows visible.",
            "a5": "A5 supplementary messages are not in this index and must not be joined into course-news counts.",
            "share_ids_are_global": "share_id is g:idx and is unique across the complete non-test index.",
        },
        "field_types": field_type_map(INDEX_SCHEMA),
        "identity_fields": ["source_id", "source_role", "record_type", "share_id", "body_hash"],
        "source_metadata": e1_notes,
        "limitations": [
            "Full non-test index with 49 fields per row; static shards contain no test rows, no article full text, and no A5 messages.",
            "URLs are original source links and may expire; excerpts are not part of this index.",
            "This index is for lookup/evidence drill-down. Aggregate claims must use the frozen A4/A2/A3/A5 tables with their own denominators and support rules.",
            "When the UI needs to distinguish 'test-only match' from 'true zero', static non-test shards alone are insufficient; see test_isolation.empty_result_semantics.",
        ],
    }
    return {"meta": meta, "shards": shards}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    activity = build_a4_activity()
    topics = build_a4_topic_series()
    events = build_a4_event_stats()
    evidence = build_a6_evidence()
    index = build_a6_index_bundle(write_shards=True)

    outputs = [
        (PUBLIC_DATA / "a4_activity.json", activity),
        (PUBLIC_DATA / "a4_topic_series.json", topics),
        (PUBLIC_DATA / "a4_event_stats.json", events),
        (PUBLIC_DATA / "a6_evidence.json", evidence),
        (PUBLIC_DATA / "a6_share_index_manifest.json", index),
    ]
    for path, data in outputs:
        write_json(path, data)
        print(f"{path.relative_to(ROOT)}: {path.stat().st_size:,} bytes")

    print("A4 activity rows:", len(activity["records"]))
    print("A4 topic series rows:", len(topics["records"]))
    print(
        "A4 events/windows/topic changes:",
        len(events["events"]),
        len(events["windows"]),
        len(events["topic_changes"]),
    )
    print("A6 evidence rows:", len(evidence["records"]))
    print(
        "A6 non-test index shards:",
        len(index["shards"]),
        "rows:",
        sum(shard["row_count"] for shard in index["shards"]),
    )


if __name__ == "__main__":
    main()
