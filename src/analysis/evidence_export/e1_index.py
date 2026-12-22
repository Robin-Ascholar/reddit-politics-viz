"""A6 E1: build one canonical share-level entity index from frozen A1/A2 and A3 body map.

Authoritative inputs:
  A1 E4 记录索引.csv (share key, time, source, url, hash, split)
  A1 E4 权重.csv / 标签.csv (unique article, joined by id)
  A2 正式V4.csv (sentiment per share; test explicitly missing)
  A3 cache bodies_primary.pkl (hash -> body_id/token_count only, no upstream numbers changed)

Writes E1_统一实体索引/.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

from a6lib import (
    A1_F, A2, A3_CACHE, A4_CACHE, E1, GENERATED_DATE, GROUPS, GROUP_LABEL,
    SOURCE_ID, TOPIC_IDS, A6_VERSION, ensure_dirs, json_dump, save_csv,
    sha256_file,
)

ensure_dirs()

idx = pd.read_csv(A1_F / "记录索引.csv")
idx["share_id"] = idx["g"].astype(str) + ":" + idx["idx"].astype(str)
assert idx["share_id"].is_unique

# ---- weights and labels: both are one row per article `id` (219,851 rows)
w = pd.read_csv(A1_F / "权重.csv")
assert len(w) == idx["id"].nunique()
w = w.rename(columns={c: c[:3] for c in w.columns[:13]})
assert list(w.columns[:13]) == TOPIC_IDS
w = w[["id"] + TOPIC_IDS + ["retained"]].rename(columns={"retained": "retained_weight"})

lab = pd.read_csv(A1_F / "标签.csv")
lab = lab.rename(columns={c: c[:3] for c in lab.columns[:13]})
assert len(lab) == len(w)
lab = lab[["id"] + TOPIC_IDS + ["primary"]]

# labels are integer 0/1; weights stay the frozen aggregated 13-topic values.
# Do NOT re-normalise them here: A1 E6 and A4 public shares depend on raw retained weights.
lab_ids = lab["id"].astype(int).to_numpy()
primary = lab["primary"].astype(int).to_numpy()
lab_bin = lab[TOPIC_IDS].astype(np.int8)
# Build topic string in canonical T01..T13 order.
topics_arr = lab_bin.to_numpy()
topics_str = [" ".join(t for t, v in zip(TOPIC_IDS, row) if v == 1) for row in topics_arr]
primary_str = [f"T{p:02d}" if p > 0 else "" for p in primary]
lab_small = pd.DataFrame({"id": lab_ids, "topics": topics_str, "primary_topic": primary_str,
                          "n_topics": topics_arr.sum(axis=1).astype(np.int16)})

out = idx.rename(columns={"g": "g", "idx": "idx", "time": "created_utc", "source": "source",
                          "url": "url", "words": "raw_words", "hash": "hash", "id": "article_id",
                          "date": "date_utc", "q": "quarter", "split": "split"}).copy()
out["article_id"] = out["article_id"].astype(int)
out["created_utc"] = out["created_utc"].astype("int64")
out["raw_words"] = out["raw_words"].astype("int64")
out["year"] = out["date_utc"].astype(str).str[:4].astype(int)

# merge weights by article id
out = out.merge(w[["id"] + TOPIC_IDS + ["retained_weight"]].rename(columns={"id": "article_id"}),
                on="article_id", how="left", validate="many_to_one")
assert out[TOPIC_IDS[0]].notna().all() and out["retained_weight"].notna().all()
out = out.merge(lab_small.rename(columns={"id": "article_id"}), on="article_id", how="left",
                validate="many_to_one")
assert out["topics"].notna().all()
out["sum_topic_weight"] = out[TOPIC_IDS].sum(axis=1)

# body id/token count from A3 primary body table (one row per hash; not a metric copy)
b = pd.read_pickle(A3_CACHE / "bodies_primary.pkl")
hb = b.drop_duplicates("hash")[["hash", "body_id", "token_count"]].copy()
out = out.merge(hb, on="hash", how="left", validate="many_to_one")
assert out["body_id"].notna().all()
out["body_id"] = out["body_id"].astype("int64")
out["token_count"] = out["token_count"].astype("int64")
out["share_count_body"] = out["hash"].map(out["hash"].value_counts()).astype("int64")

# A2 sentiment. test rows stay NA with reason test_isolated.
v4 = pd.read_csv(A2 / "正式V4.csv", usecols=["docId", "sentiment", "score", "reason", "model", "input"])
v4 = v4.rename(columns={"docId": "share_id", "score": "sentiment_score", "reason": "sentiment_reason",
                        "model": "sentiment_method", "input": "sentiment_input"})
out = out.merge(v4, on="share_id", how="left", validate="one_to_one")
out["is_test"] = out["split"].eq("test")
out["default_visible"] = ~out["is_test"]
out["g"] = out["g"].astype(str)
out["community_label"] = out["g"].map(GROUP_LABEL)
out["source_id"] = SOURCE_ID
out["source_role"] = "course_primary"
out["record_type"] = "article_share"
out["platform"] = "Reddit"
out["text_kind"] = "news_article_body"
out["topic_version"] = "A1_frozen_v1_13topics_M6_0.15_0.4_3"
out["sentiment_version"] = "A2_VADER-lexicon-3.3.2_word_mean_0.25"
out = out.rename(columns={"hash": "body_hash"})

cols = [
    "share_id", "g", "community_label", "idx", "article_id", "body_hash", "body_id",
    "created_utc", "date_utc", "quarter", "year", "source", "url", "raw_words", "token_count",
    "share_count_body", "split", "is_test", "default_visible", "topics", "primary_topic",
    "n_topics", *TOPIC_IDS, "retained_weight", "sum_topic_weight", "sentiment", "sentiment_score",
    "sentiment_method", "sentiment_input", "sentiment_reason", "source_id", "source_role",
    "record_type", "platform", "text_kind", "topic_version", "sentiment_version",
]
out = out[cols].sort_values(["g", "idx"], kind="stable").reset_index(drop=True)

# ---- cross-check against the A4 enriched cache read-only (provenance only)
cache = pd.read_pickle(A4_CACHE / "shares_enriched.pkl").set_index("docId")
ours = out.set_index("share_id")
assert set(ours.index) == set(cache.index)
c2 = cache.loc[ours.index]
checks = {
    "rows": int(len(out)),
    "unique_share_id": int(out["share_id"].nunique()),
    "unique_body_hash": int(out["body_hash"].nunique()),
    "non_test_rows": int((~out["is_test"]).sum()),
    "test_rows": int(out["is_test"].sum()),
    "group_counts": out["g"].value_counts().to_dict(),
    "split_counts": out["split"].value_counts().to_dict(),
    "body_id_coverage": float(out["body_id"].notna().mean()),
    "max_abs_weight_diff_vs_A4_cache": float(np.nanmax(np.abs(ours[TOPIC_IDS].to_numpy() - c2[TOPIC_IDS].astype(float).to_numpy()))),
    "max_abs_retained_diff_vs_A4_cache": float(np.nanmax(np.abs(ours["retained_weight"].to_numpy() - c2["retained"].astype(float).to_numpy()))),
    "topics_string_mismatch_vs_A4_cache": int((ours["topics"].fillna("").values != c2["topics"].fillna("").values).sum()),
    "sentiment_mismatch_vs_A4_cache": int((ours["sentiment"].fillna("").values != c2["sentiment"].fillna("").values).sum()),
    "sentiment_missing": int(out["sentiment"].isna().sum()),
    "sentiment_missing_equals_test": bool((out["sentiment"].isna().values == out["is_test"].values).all()),
    "missing_sentiment_reason_counts": out.loc[out["sentiment"].isna(), "sentiment_reason"].fillna("<NA>").value_counts().to_dict(),
    "sentiment_counts": out["sentiment"].value_counts(dropna=False).to_dict(),
    "n_topics_max": int(out["n_topics"].max()),
    "n_topics_mean": float(out["n_topics"].mean()),
    "n_topics_distribution": out["n_topics"].value_counts().sort_index().to_dict(),
    "body_rows_with_zero_retained": int((out["retained_weight"] <= 0).sum()),
}
json_dump(checks, E1 / "A6_E1_一致性核对.json")

pq = E1 / "A6_分享实体索引.pkl"
out.to_pickle(pq, protocol=4)
csvgz = E1 / "A6_分享实体索引.csv.gz"
out.to_csv(csvgz, index=False, encoding="utf-8", compression="gzip")
json_dump({
    "a6_version": A6_VERSION, "generated_date": GENERATED_DATE, "primary_file": pq.name,
    "read_hint": "pd.read_pickle(E1/'A6_分享实体索引.pkl'); 或 pd.read_csv('A6_分享实体索引.csv.gz', encoding='utf-8')",
    "csv_gz_file": csvgz.name, "csv_gz_bytes": csvgz.stat().st_size,
    "rows": int(len(out)), "columns": len(out.columns), "bytes": pq.stat().st_size,
    "sha256": sha256_file(pq), "csv_gz_sha256": sha256_file(csvgz),
    "grain": "one row per Reddit share of one news body (article_share)",
    "primary_key": "share_id = g + ':' + idx (same as upstream docId)",
    "body_key": "body_hash = A1/A2/A3正文指纹; body_id = A3 T1矩阵行号",
    "default_query": "is_test == false (220,162 shares)", "test_policy": "is_test rows kept only for reconciliation; sentiment is NA; no test in evidence",
    "upstream": {
        "A1_record_index": "数据分析/主题发现/E4 多标签阈值实验/frozen_v1/记录索引.csv",
        "A1_weights": "数据分析/主题发现/E4 多标签阈值实验/frozen_v1/权重.csv",
        "A1_labels": "数据分析/主题发现/E4 多标签阈值实验/frozen_v1/标签.csv",
        "A2_sentiment": "数据分析/情感分析/正式V4.csv",
        "A3_body_map_only": "数据分析/差异词分析/cache/bodies_primary.pkl",
    },
}, E1 / "A6_E1_索引说明.json")

# field dictionary
field_notes = {
    "share_id": ("string", "分享唯一键 g:idx（与上游docId同值）", "主键"),
    "g": ("string", "社区分组 C=Conservative / L=Liberal", "分组"),
    "community_label": ("string", "g 的英文全称", "展示"),
    "idx": ("int64", "该分享在社区原始JSON数组中的下标", "回连原始来源"),
    "article_id": ("int64", "A1 唯一正文/文章 id（0..219850），对应权重/标签表", "回连A1权重标签"),
    "body_hash": ("string", "规整后正文 SHA-256 指纹；跨分享去重键", "回连A3正文"),
    "body_id": ("int64", "A3 t1_counts 矩阵行号/正文索引；同一hash跨社区同一body_id", "回连A3词项证据"),
    "created_utc": ("int64", "Reddit分享UTC秒", "V1时间"),
    "date_utc": ("string", "分享UTC日历日 YYYY-MM-DD", "V1/V6时间"),
    "quarter": ("string", "分享UTC季度 YYYYQn", "V2时序"),
    "year": ("int64", "分享UTC年份", "辅助"),
    "source": ("string", "新闻来源站点（上游字符串，未做站点归并）", "来源过滤/敏感性"),
    "url": ("string", "原始新闻URL，可能失效", "原文链接，不保证可访问"),
    "raw_words": ("int64", "A1记录索引原词数", "原文属性"),
    "token_count": ("int64", "A3 T1a正文token数 [a-z]{2,}（含停用词/网页词）", "词项分母参考"),
    "share_count_body": ("int64", "同一正文hash在全部分享中出现的次数（含test）", "揭示正文复用"),
    "split": ("string", "A1冻结划分 train/valid/test/outside", "测试隔离"),
    "is_test": ("bool", "split==test；证据/默认筛选必须排除", "隔离标志"),
    "default_visible": ("bool", "默认前端/证据查询可见=非test", "默认查询"),
    "topics": ("string", "A1 M6离散标签，空格分隔T01..T13，可空", "多标签筛选"),
    "primary_topic": ("string", "A1 primary（0基编号+1对应Txx）；无标签为空", "主主题"),
    "n_topics": ("int64", "M6标签个数0..3", "多标签"),
    **{t: ("float64", f"A1 E4 frozen_v1 聚合主题权重 {t}（未重新归一化）", "连续权重") for t in TOPIC_IDS},
    "retained_weight": ("float64", "A1冻结保留分量权重和（未保留项不进份额分母）", "主题份额分母"),
    "sum_topic_weight": ("float64", "13个展示主题权重之和（供核对；一般<=retained_weight）", "辅助"),
    "sentiment": ("string", "A2 VADER标签 positive/neutral/negative；test为空", "V4筛选"),
    "sentiment_score": ("float64", "A2 VADER词均值分；test为空", "V4解释"),
    "sentiment_method": ("string", "VADER-lexicon-3.3.2", "版本"),
    "sentiment_input": ("string", "word_mean_0.25 输入聚合规则", "版本"),
    "sentiment_reason": ("string", "非test为空；test为test_isolated", "缺失原因"),
    "source_id": ("string", SOURCE_ID, "来源"),
    "source_role": ("string", "course_primary", "来源隔离"),
    "record_type": ("string", "article_share = 一条Reddit新闻分享，不是唯一文章也不是评论", "计数单位"),
    "platform": ("string", "Reddit", "来源"),
    "text_kind": ("string", "news_article_body（本索引不含全文）", "证据用摘录"),
    "topic_version": ("string", "A1冻结主题版本", "版本"),
    "sentiment_version": ("string", "A2冻结情感版本", "版本"),
}
fd = pd.DataFrame([{"field": c, "dtype": out[c].dtype.__str__(), "meaning": field_notes[c][1],
                    "role": field_notes[c][2], "nullable": bool(out[c].isna().any())} for c in cols])
save_csv(fd, E1 / "A6_E1_字段字典.csv")

# tiny preview (non-test only) for quick reading; full table in parquet
prev_cols = ["share_id", "g", "date_utc", "quarter", "source", "body_hash", "body_id",
             "topics", "primary_topic", "retained_weight", "sentiment", "sentiment_score", "split"]
save_csv(out.loc[~out["is_test"], prev_cols].head(20), E1 / "A6_E1_索引预览_20行.csv")
print("E1 done", len(out), "rows", len(cols), "cols", pq.stat().st_size, "bytes")
print(checks)
