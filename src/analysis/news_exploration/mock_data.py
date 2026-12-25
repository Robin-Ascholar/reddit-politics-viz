"""模拟数据生成器。

在数据组正式「A6 分享实体索引」到位前，生成与其字段结构一致的模拟
DataFrame（grain = 一条 Reddit 分享），供 A7 管线开发与前端并行对接。

为了让 PCA/UMAP 投影能呈现真实的分群效果，模拟正文围绕若干潜在主题簇
中心做 Dirichlet 抖动，而不是纯随机噪声。
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .a7lib import SEED, TOPIC_IDS

# 模拟新闻来源站点（与真实 source 字段形态一致）。
SOURCES = [
    "reuters.com", "cnn.com", "foxnews.com", "nytimes.com",
    "washingtonpost.com", "breitbart.com", "huffpost.com", "politico.com",
    "nbcnews.com", "theguardian.com", "newsmax.com", "dailycaller.com",
]
SENTIMENTS = ["positive", "neutral", "negative"]

# 真实数据主分析区间：2011Q2 - 2021Q2。
START_TS = int(datetime(2011, 4, 1, tzinfo=timezone.utc).timestamp())
END_TS = int(datetime(2021, 6, 30, tzinfo=timezone.utc).timestamp())


def _fake_hash(body_id: int, rng: np.random.Generator) -> str:
    raw = f"mock-body-{body_id}".encode() + rng.bytes(8)
    return hashlib.sha256(raw).hexdigest()


def build_mock_index(
    n_shares: int = 2000,
    n_clusters: int = 13,
    random_state: int = SEED,
) -> pd.DataFrame:
    """返回结构对齐 A6 全量索引的模拟分享 DataFrame。"""
    rng = np.random.default_rng(random_state)
    n_topic = len(TOPIC_IDS)

    # 1) 构造 n_clusters 个主题簇中心：每个簇以一个主题为主，叠加背景分量。
    centers = np.full((n_clusters, n_topic), 0.05)
    for k in range(n_clusters):
        centers[k, k % n_topic] += 1.0
    centers /= centers.sum(axis=1, keepdims=True)

    # 2) 生成去重正文（body 数约为分享数的 78%，留出重复分享空间）。
    n_bodies = max(n_clusters, int(n_shares * 0.78))
    body_cluster = rng.integers(0, n_clusters, size=n_bodies)
    weights = np.zeros((n_bodies, n_topic))
    for i in range(n_bodies):
        alpha = centers[body_cluster[i]] * 30 + 0.05
        weights[i] = rng.dirichlet(alpha)

    body_hash = [_fake_hash(i, rng) for i in range(n_bodies)]

    # 3) 把正文展开成分享：每个 body 至少一条首发，其余随机追加。
    body_ids = list(range(n_bodies))
    body_ids.extend(rng.integers(0, n_bodies, size=n_shares - n_bodies).tolist())
    rng.shuffle(body_ids)

    community_idx = {"C": 0, "L": 0}  # 各社区原始数组下标计数器
    rows: list[dict] = []
    for body_id in body_ids:
        g = rng.choice(["C", "L"], p=[0.7, 0.3])
        idx = community_idx[g]
        community_idx[g] += 1

        created = int(rng.integers(START_TS, END_TS))
        dt = datetime.fromtimestamp(created, tz=timezone.utc)
        is_test = rng.random() < 0.03
        split = "test" if is_test else rng.choice(
            ["train", "valid"], p=[0.85, 0.15]
        )
        source = SOURCES[rng.integers(0, len(SOURCES))]
        w = weights[body_id]

        # 多标签：权重超过 0.18 的主题，primary 一定包含在内。
        topic_codes = [TOPIC_IDS[j] for j in np.where(w > 0.18)[0]]
        primary = TOPIC_IDS[int(np.argmax(w))]
        if primary not in topic_codes:
            topic_codes.append(primary)

        rows.append({
            "share_id": f"{g}:{idx}",
            "g": g,
            "idx": idx,
            "article_id": int(body_id),
            "body_hash": body_hash[body_id],
            "body_id": int(body_id),
            "created_utc": created,
            "date_utc": dt.strftime("%Y-%m-%d"),
            "quarter": f"{dt.year}Q{(dt.month - 1) // 3 + 1}",
            "year": dt.year,
            "source": source,
            "url": f"https://{source}/article/{body_id}-{idx}",
            "is_test": bool(is_test),
            "split": split,
            "raw_words": int(rng.integers(120, 1800)),
            "token_count": int(rng.integers(100, 1600)),
            "primary_topic": primary,
            "topics": " ".join(topic_codes),
            "n_topics": len(topic_codes),
            "sentiment": SENTIMENTS[int(rng.integers(0, 3))],
            **{TOPIC_IDS[j]: float(w[j]) for j in range(n_topic)},
        })

    df = pd.DataFrame(rows)

    # 同一正文 hash 在全部分享中的出现次数（含 test）。
    share_count = df.groupby("body_hash").size()
    df["share_count_body"] = df["body_hash"].map(share_count).astype(int)

    return df
