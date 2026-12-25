"""JSON 导出与质量检查。

把 :class:`~src.analysis.news_exploration.pipeline.A7Result` 转成前端
「新闻探索空间」需要的四个 JSON：
  - a7_news_points.json  星图点（坐标/聚类/分享次数/时间/来源）
  - a7_clusters.json     聚类摘要（主题/关键词/代表新闻）
  - a7_topic_river.json  主题河流图（主题 × 季度份额）
  - a7_manifest.json     接口说明、参数与质检结果
"""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from .a7lib import (
    A7Config,
    COLORS,
    OUTPUT,
    TOPIC_IDS,
    TOPIC_LABELS,
    A7_VERSION,
    json_dump,
    round_float,
)
from .pipeline import A7Result

POINT_FILE = "a7_news_points.json"
CLUSTER_FILE = "a7_clusters.json"
RIVER_FILE = "a7_topic_river.json"
MANIFEST_FILE = "a7_manifest.json"


# ----------------------------------------------------------------------------
# 星图点
# ----------------------------------------------------------------------------
def build_points_payload(result: A7Result, config: A7Config) -> dict:
    points = []
    for r in result.bodies.itertuples():
        points.append({
            "bodyId": int(r.body_id),
            "bodyHash": r.body_hash,
            "x": round_float(r.x),
            "y": round_float(r.y),
            "clusterId": int(r.cluster),
            "primaryTopic": r.primary_topic,
            "shareTotal": int(r.share_total),
            "shareByGroup": {
                "liberal": int(r.share_liberal),
                "conservative": int(r.share_conservative),
            },
            "firstSeenUtc": int(r.created_utc),
            "date": r.date_utc,
            "quarter": r.quarter,
            "source": r.source,
            "url": r.url,
            "sentiment": r.sentiment,
        })

    return {
        "schema": "a7-news-points",
        "version": A7_VERSION,
        "source": config.source,
        "projection": config.projection,
        "count": len(points),
        "sampled": result.sampled,
        "totalBodies": result.n_total_bodies,
        "points": points,
    }


# ----------------------------------------------------------------------------
# 聚类摘要
# ----------------------------------------------------------------------------
def build_clusters_payload(result: A7Result) -> dict:
    return {
        "schema": "a7-clusters",
        "version": A7_VERSION,
        "count": len(result.cluster_summary),
        "clusters": result.cluster_summary,
    }


# ----------------------------------------------------------------------------
# 主题河流图（季度内主题权重和与份额）
# ----------------------------------------------------------------------------
def build_river_payload(result: A7Result) -> dict:
    bodies = result.bodies
    quarters = sorted(bodies["quarter"].unique())

    quarter_grid: dict[str, tuple] = {}
    for q in quarters:
        sums = bodies.loc[bodies["quarter"] == q, TOPIC_IDS].sum()
        quarter_grid[q] = (sums, float(sums.sum()))

    topics = []
    for t in TOPIC_IDS:
        series = []
        for q in quarters:
            sums, total = quarter_grid[q]
            weight = float(sums[t])
            series.append({
                "quarter": q,
                "weight": round_float(weight, 4),
                "share": round_float(weight / total if total else 0.0, 4),
            })
        topics.append({"topic": t, "label": TOPIC_LABELS[t], "series": series})

    return {
        "schema": "a7-topic-river",
        "version": A7_VERSION,
        "quarters": quarters,
        "topics": topics,
    }


# ----------------------------------------------------------------------------
# 质量检查
# ----------------------------------------------------------------------------
def quality_checks(result: A7Result, config: A7Config) -> dict:
    b = result.bodies
    coords = b[["x", "y"]].to_numpy(dtype=float)

    cluster_ids = sorted(int(c) for c in b["cluster"].unique())
    sizes = b.groupby("cluster").size()

    checks = {
        "no_missing_coords": bool(b[["x", "y"]].notna().all().all()),
        "coords_finite": bool(np.isfinite(coords).all()),
        "share_counts_consistent": bool(
            (b["share_total"]
             == b["share_liberal"] + b["share_conservative"]).all()
        ),
        "all_shares_positive": bool((b["share_total"] >= 1).all()),
        "cluster_ids_complete": cluster_ids == list(range(config.n_clusters)),
        "no_empty_clusters": bool((sizes > 0).all()),
        "cluster_size_sum_matches_points": int(sizes.sum()) == len(b),
        "summary_size_matches_points": (
            sum(c["size"] for c in result.cluster_summary) == len(b)
        ),
    }

    metrics = {
        "points": len(b),
        "totalBodies": result.n_total_bodies,
        "clusters": len(cluster_ids),
        "timeRange": [b["date_utc"].min(), b["date_utc"].max()],
        "explainedVariance": [
            round_float(v, 4) for v in result.explained_variance
        ] if result.explained_variance else None,
    }

    return {
        "allPass": all(checks.values()),
        "checks": checks,
        "metrics": metrics,
    }


# ----------------------------------------------------------------------------
# 导出全部
# ----------------------------------------------------------------------------
def export_all(result: A7Result, config: A7Config) -> list[str]:
    from .a7lib import ensure_dirs
    ensure_dirs()

    points_payload = build_points_payload(result, config)
    clusters_payload = build_clusters_payload(result)
    river_payload = build_river_payload(result)
    qc = quality_checks(result, config)

    is_mock = config.source == "mock"
    if is_mock:
        field_notes = {
            "docRate": "本模块不涉及 docRate；分享次数为非测试集口径。",
            "keywords": "mock 阶段关键词为主题示意词，正式版基于正文词频提取。",
            "excerpt": "模拟数据无正文，representativeNews.excerpt 为 null。",
            "sampling": "数据超过 max_points 时按主主题分层采样。",
        }
    else:
        field_notes = {
            "docRate": "本模块不涉及 docRate；分享次数为非测试集口径。",
            "keywords": "基于 A3 T1 词频，按簇内/全库份额 lift 提取真实关键词。",
            "excerpt": "representativeNews.excerpt 为正文开头规范化摘录。",
            "sampling": f"全量 {result.n_total_bodies} 篇超过 max_points，按主主题分层采样。",
            "imbalance": "数据保守派约 90%、自由派约 10%，群体着色呈不平衡属真实情况。",
        }

    manifest = {
        "schema": "a7-manifest",
        "version": A7_VERSION,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "source": config.source,
        "isMock": is_mock,
        "colors": COLORS,
        "config": config.to_dict(),
        "files": [POINT_FILE, CLUSTER_FILE, RIVER_FILE, MANIFEST_FILE],
        "qualityChecks": qc,
        "fieldNotes": field_notes,
    }

    json_dump(points_payload, OUTPUT / POINT_FILE)
    json_dump(clusters_payload, OUTPUT / CLUSTER_FILE)
    json_dump(river_payload, OUTPUT / RIVER_FILE)
    json_dump(manifest, OUTPUT / MANIFEST_FILE)

    return manifest["files"]
