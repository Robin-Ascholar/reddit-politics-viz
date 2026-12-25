"""真实关键词与代表新闻摘录增强。

正式数据到位后，基于 A3 cache 的 T1 词频矩阵提取聚类真实关键词（用簇内
份额相对全库份额的 lift 区分度，而非裸词频），并基于正文给代表新闻补摘录。
大文件只加载一次，由 :func:`load_a3` 返回后在各函数间复用。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import joblib
import numpy as np
from scipy import sparse

from .a7lib import A3_BUNDLE, A7Config


@dataclass
class A3Resources:
    t1: sparse.csr_matrix
    vocab: list[str]
    texts: list[str]


def load_a3() -> A3Resources:
    t1 = sparse.load_npz(A3_BUNDLE / "t1_counts.npz")
    vocab = joblib.load(A3_BUNDLE / "t1_vocab.joblib")
    texts = joblib.load(A3_BUNDLE / "texts.joblib")
    return A3Resources(t1=t1, vocab=list(vocab), texts=list(texts))


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def real_keywords(
    bodies,
    a3: A3Resources,
    config: A7Config,
    min_doc: int = 8,
    cluster_doc_frac: float = 0.06,
) -> dict[int, list[dict]]:
    """返回每个聚类的真实关键词列表。

    区分度 lift = 簇内词频份额 / 全库词频份额。先要求词在簇内至少
    ``min_doc`` 篇、且不少于簇大小 ``cluster_doc_frac`` 比例的文档出现，
    过滤极低频偶然词，再按 lift 降序取前 N。
    """
    t1 = a3.t1
    vocab = a3.vocab

    global_counts = np.asarray(t1.sum(axis=0), dtype=float).ravel()
    global_total = global_counts.sum()

    out: dict[int, list[dict]] = {}
    for cid, sub in bodies.groupby("cluster"):
        rows = sub["body_id"].to_numpy(dtype=int)
        sub_mat = t1[rows]

        c_counts = np.asarray(sub_mat.sum(axis=0), dtype=float).ravel()
        c_doc = np.asarray((sub_mat > 0).sum(axis=0)).ravel()
        c_total = c_counts.sum()

        doc_threshold = max(min_doc, int(round(cluster_doc_frac * len(sub))))
        eligible = (c_doc >= doc_threshold) & (c_counts > 0)
        p_cluster = c_counts / c_total
        p_global = global_counts / global_total
        lift = np.where(eligible, p_cluster / np.maximum(p_global, 1e-12), -1.0)

        top_idx = np.argsort(lift)[::-1][: config.n_keywords]
        out[int(cid)] = [
            {
                "term": vocab[int(k)],
                "lift": round(float(lift[k]), 3),
                "count": int(c_counts[k]),
                "docFreq": int(c_doc[k]),
            }
            for k in top_idx
            if lift[k] > 0
        ]
    return out


def make_excerpt(body_id: int, a3: A3Resources, lead: int = 420) -> str:
    """取正文开头的空白规范化摘录。"""
    return _normalize_ws(a3.texts[int(body_id)])[:lead]
