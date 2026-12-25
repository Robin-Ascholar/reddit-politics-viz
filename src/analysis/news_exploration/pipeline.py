"""A7 核心处理管线：去重 -> 投影 -> 聚类 -> 簇摘要。

所有计算都基于数据组已有的 13 维主题权重，不重新训练主题模型。
主入口 :func:`build_a7` 接收分享 DataFrame 与配置，返回 :class:`A7Result`。
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA

from .a7lib import (
    A3_BUNDLE,
    A7Config,
    GROUP_FROM_CODE,
    TOPIC_IDS,
    TOPIC_LABELS,
    round_float,
)
from .enrich import A3Resources, load_a3, make_excerpt, real_keywords

# 模拟阶段的主题示意英文词（正式版将基于正文词频替换为真实关键词）。
MOCK_TOPIC_WORDS: dict[str, list[str]] = {
    "T01": ["tax", "economy", "jobs", "wages", "climate", "energy", "budget"],
    "T02": ["race", "education", "school", "students", "history", "diversity"],
    "T03": ["congress", "senate", "campaign", "donors", "lobbying", "bill"],
    "T04": ["war", "diplomacy", "immigration", "border", "foreign", "refugees"],
    "T05": ["police", "shooting", "gun", "crime", "safety", "violence"],
    "T06": ["election", "vote", "poll", "voters", "ballot", "turnout"],
    "T07": ["trump", "biden", "president", "whitehouse", "administration"],
    "T08": ["health", "insurance", "medicare", "covid", "pandemic", "vaccine"],
    "T09": ["marriage", "religion", "abortion", "church", "values", "faith"],
    "T10": ["russia", "investigation", "meddling", "mueller", "kremlin"],
    "T11": ["court", "supreme", "judge", "justice", "ruling", "lawsuit"],
    "T12": ["clinton", "sanders", "democrat", "primary", "campaign"],
    "T13": ["romney", "republican", "governor", "nominee", "mitt"],
}


@dataclass
class A7Result:
    """管线产物容器，供导出模块使用。"""

    bodies: pd.DataFrame          # 去重正文，含 x/y/cluster 与统计
    cluster_summary: list[dict]   # 每个聚类的摘要（主题/关键词/代表新闻）
    explained_variance: list[float] | None
    sampled: bool                 # 是否触发了星图分层采样
    n_total_bodies: int           # 采样前的去重正文总数


# ----------------------------------------------------------------------------
# 1) 非测试集过滤 + 正文去重，保留与原分享的对应关系
# ----------------------------------------------------------------------------
def dedupe_bodies(shares: pd.DataFrame) -> pd.DataFrame:
    dev = shares[~shares["is_test"]].copy()

    # 每个正文在两个社区的非测试分享次数。
    counts = (
        dev.groupby(["body_id", "g"]).size().unstack("g", fill_value=0)
    )
    for code in ("C", "L"):
        if code not in counts.columns:
            counts[code] = 0
    counts = counts.rename(
        columns={"C": "share_conservative", "L": "share_liberal"}
    )[["share_liberal", "share_conservative"]]

    # 取每个 body 最早的一条分享作为 canonical 记录。
    dev = dev.sort_values(["body_id", "created_utc", "idx"])
    first = dev.drop_duplicates("body_id", keep="first").set_index("body_id")

    bodies = first.join(counts).reset_index()
    bodies["share_total"] = (
        bodies["share_liberal"] + bodies["share_conservative"]
    )
    return bodies


# ----------------------------------------------------------------------------
# 2) 星图分层采样（按主主题比例，保证确定性）
# ----------------------------------------------------------------------------
def stratified_sample(
    bodies: pd.DataFrame, max_points: int, seed: int
) -> tuple[pd.DataFrame, bool]:
    if max_points <= 0 or len(bodies) <= max_points:
        return bodies, False

    target_ratio = max_points / len(bodies)
    parts: list[pd.DataFrame] = []
    for _, sub in bodies.groupby("primary_topic"):
        k = max(1, round(len(sub) * target_ratio))
        parts.append(sub.sample(n=min(k, len(sub)), random_state=seed))
    sampled = pd.concat(parts)
    if len(sampled) > max_points:
        sampled = sampled.sample(n=max_points, random_state=seed)
    return sampled.sort_index(), True


# ----------------------------------------------------------------------------
# 3) 二维投影
# ----------------------------------------------------------------------------
def project(
    bodies: pd.DataFrame, config: A7Config
) -> tuple[np.ndarray, list[float] | None]:
    X = bodies[TOPIC_IDS].to_numpy(dtype=float)

    if config.projection == "pca":
        pca = PCA(n_components=2, random_state=config.random_state)
        coords = pca.fit_transform(X)
        variance = [float(v) for v in pca.explained_variance_ratio_]
        return coords, variance

    if config.projection == "umap":
        import umap  # 延迟导入，未使用 UMAP 时不加载 numba

        model = umap.UMAP(
            n_components=2,
            n_neighbors=config.umap_n_neighbors,
            min_dist=config.umap_min_dist,
            metric=config.umap_metric,
            random_state=config.random_state,
            transform_seed=config.random_state,
            # 固定单线程以配合随机种子，保证结果可复现。
            n_jobs=1,
            # 固定 0.5.x 布局流程，避免未来版本默认变更导致结果漂移。
            compatibility_layout=True,
        )
        coords = model.fit_transform(X)
        return np.asarray(coords), None

    raise ValueError(f"未知投影方法 projection={config.projection!r}")


# ----------------------------------------------------------------------------
# 4) 在原始 13 维特征空间聚类
# ----------------------------------------------------------------------------
def cluster_bodies(bodies: pd.DataFrame, config: A7Config) -> np.ndarray:
    X = bodies[TOPIC_IDS].to_numpy(dtype=float)
    kmeans = KMeans(
        n_clusters=config.n_clusters,
        random_state=config.random_state,
        n_init=10,
    )
    return kmeans.fit_predict(X)


# ----------------------------------------------------------------------------
# 5) 聚类摘要：主要主题、关键词、代表新闻
# ----------------------------------------------------------------------------
def _cluster_keywords(top_topics: list[str], n_keywords: int) -> list[str]:
    words: list[str] = []
    for topic in top_topics:
        for w in MOCK_TOPIC_WORDS.get(topic, []):
            if w not in words:
                words.append(w)
    return words[:n_keywords]


def summarize_clusters(
    bodies: pd.DataFrame,
    config: A7Config,
    a3: A3Resources | None = None,
    keyword_map: dict[int, list[dict]] | None = None,
) -> list[dict]:
    summary: list[dict] = []
    for cid, sub in bodies.groupby("cluster"):
        cid = int(cid)
        mean_weights = sub[TOPIC_IDS].mean().sort_values(ascending=False)
        top_topics = list(mean_weights.index[:5])

        # 代表新闻：簇内分享次数最高的若干篇。
        exemplars = sub.sort_values(
            ["share_total", "body_id"], ascending=[False, True]
        ).head(config.n_exemplars)

        # 真实关键词优先；无 A3 资源时回退到主题示意词。
        if keyword_map and cid in keyword_map:
            keywords = [d["term"] for d in keyword_map[cid]]
        else:
            keywords = _cluster_keywords(top_topics, config.n_keywords)

        total_shares = int(sub["share_total"].sum())
        lib_shares = int(sub["share_liberal"].sum())
        con_shares = int(sub["share_conservative"].sum())

        summary.append({
            "clusterId": int(cid),
            "size": int(len(sub)),
            "shareCount": total_shares,
            "shareByGroup": {
                "liberal": lib_shares,
                "conservative": con_shares,
            },
            "groupSharePct": {
                "liberal": round_float(
                    lib_shares / total_shares if total_shares else None, 4
                ),
                "conservative": round_float(
                    con_shares / total_shares if total_shares else None, 4
                ),
            },
            "centroid": {
                "x": round_float(sub["x"].mean()),
                "y": round_float(sub["y"].mean()),
            },
            "topTopics": [
                {
                    "topic": t,
                    "label": TOPIC_LABELS[t],
                    "meanWeight": round_float(mean_weights[t], 4),
                }
                for t in top_topics
            ],
            "keywords": keywords,
            "representativeNews": [
                {
                    "bodyId": int(r.body_id),
                    "url": r.url,
                    "source": r.source,
                    "date": r.date_utc,
                    "primaryTopic": r.primary_topic,
                    "shareTotal": int(r.share_total),
                    # 有 A3 正文时补摘录；模拟数据无正文则为 null。
                    "excerpt": (
                        make_excerpt(int(r.body_id), a3)
                        if a3 is not None else None
                    ),
                }
                for r in exemplars.itertuples()
            ],
        })
    return sorted(summary, key=lambda d: d["clusterId"])


# ----------------------------------------------------------------------------
# 主入口
# ----------------------------------------------------------------------------
def build_a7(shares: pd.DataFrame, config: A7Config) -> A7Result:
    n_clusters = config.n_clusters

    bodies_full = dedupe_bodies(shares)
    n_total = len(bodies_full)

    bodies, sampled = stratified_sample(
        bodies_full, config.max_points, config.random_state
    )

    coords, variance = project(bodies, config)
    bodies["x"] = coords[:, 0]
    bodies["y"] = coords[:, 1]

    bodies["cluster"] = cluster_bodies(bodies, config)

    # 正式数据且 A3 bundle 可用时，启用真实关键词与正文摘录；否则占位。
    a3: A3Resources | None = None
    keyword_map: dict[int, list[dict]] | None = None
    if config.source == "index" and (A3_BUNDLE / "t1_counts.npz").exists():
        a3 = load_a3()
        keyword_map = real_keywords(bodies, a3, config)

    cluster_summary = summarize_clusters(
        bodies, config, a3=a3, keyword_map=keyword_map
    )

    return A7Result(
        bodies=bodies,
        cluster_summary=cluster_summary,
        explained_variance=variance,
        sampled=sampled,
        n_total_bodies=n_total,
    )
