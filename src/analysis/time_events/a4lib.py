"""A4 时间与事件分析：共享路径、数据装载和统计口径。

本模块只读 A1/A2/A3 的冻结产物，不修改它们。所有新文件写入本目录。
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.distance import jensenshannon


ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent
WORKSPACE = DATA.parent

A1 = DATA / "主题发现" / "E4 多标签阈值实验" / "frozen_v1"
A1_E6 = DATA / "主题发现" / "E6 社区议题关注与演化分析" / "frozen_v1"
A2 = DATA / "情感分析"
A3 = DATA / "差异词分析"
RAW = WORKSPACE / "reddit-politics-viz" / "data" / "course" / "raw" / "reddit_ideology_v1" / "all_articles"

E0 = ROOT / "E0_时间口径"
E1 = ROOT / "E1_粒度与支持量"
E2 = ROOT / "E2_变化指标"
E3 = ROOT / "E3_事件研究"
E4 = ROOT / "E4_三镜头联动"
E5 = ROOT / "E5_稳健性"
E6 = ROOT / "E6_正式分析与交付"
CACHE = ROOT / "cache"
for _d in (E0, E1, E2, E3, E4, E5, E6, CACHE):
    _d.mkdir(parents=True, exist_ok=True)

SEED = 20261221
B_BOOT = 500
N_TOPICS = 13
TIDS = [f"T{i:02d}" for i in range(1, N_TOPICS + 1)]

# 主比较期、完整年度与数据边界（来自 A1 E0）
MAIN_START = pd.Timestamp("2011-04-01")
MAIN_END = pd.Timestamp("2021-07-01")  # [start, end): 2011Q2 .. 2021Q2
FULL_YEAR_START = 2011
FULL_YEAR_END = 2020
DATA_CUTOFF = pd.Timestamp("2021-08-10")

# 支持量初值（E1 校准后冻结；此处先写为常量，最终由 E1 产物覆盖校验）
MIN_N_SUPPRESS = 30
MIN_N_EXPLORE = 100
MIN_N_QUARTER = 200
MIN_TOPIC_HITS = 30

# A4 E2/E3 相对变化率分母保护（初值；E2 冻结）
REL_MIN_BASELINE_N = 100
REL_MIN_BASELINE_SHARE_PP = 2.0


def ensure_dirs():
    for _d in (E0, E1, E2, E3, E4, E5, E6, CACHE):
        _d.mkdir(parents=True, exist_ok=True)


def save_csv(df: pd.DataFrame, path: Path, float_format: str = "%.9g") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig", float_format=float_format)


def json_dump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")


def _json_default(x):
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp,)):
        return x.isoformat()
    if isinstance(x, Path):
        return str(x)
    return str(x)


def topic_names() -> pd.DataFrame:
    m = pd.read_csv(A1 / "映射.csv", encoding="utf-8-sig")
    out = m[["二级编号", "展示主题", "完整名称", "一级类别"]].copy()
    out = out.rename(columns={"二级编号": "topic_id", "展示主题": "short_label", "完整名称": "label", "一级类别": "category"})
    return out.sort_values("topic_id").reset_index(drop=True)


def label_columns():
    w = pd.read_csv(A1 / "权重.csv", nrows=0)
    return [c for c in w.columns if c.startswith("T")]


def load_shares(load_topic_weights: bool = True, use_cache: bool = True) -> pd.DataFrame:
    """Return one row per A1 share with time bins, A1 topic weights, M6 labels, A2 tone.

    Keys: docId = g:idx. A1 weights/labels join on id (hash-level id repeated for
    repeated shares of the same body). A2 sentiment joins on docId.
    """
    cache_path = CACHE / "shares_enriched.pkl"
    if use_cache and cache_path.exists():
        return pd.read_pickle(cache_path)

    r = pd.read_csv(A1 / "记录索引.csv", encoding="utf-8-sig")
    r["docId"] = r["g"].astype(str) + ":" + r["idx"].astype(str)
    r["date"] = pd.to_datetime(r["date"])
    r["time_dt"] = pd.to_datetime(r["time"], unit="s", utc=True).dt.tz_localize(None)
    r["year"] = r["date"].dt.year.astype("int16")
    r["month"] = r["date"].dt.to_period("M").dt.start_time
    r["week"] = r["date"].dt.to_period("W-SUN").dt.start_time
    r["quarter"] = r["q"].astype(str)
    r["is_test"] = r["split"].eq("test")
    r["is_dev"] = ~r["is_test"]

    tcols = label_columns()
    w = pd.read_csv(A1 / "权重.csv", encoding="utf-8-sig")
    l = pd.read_csv(A1 / "标签.csv", encoding="utf-8-sig")
    assert len(w) == len(l) == 219851
    # topic id from leading Txx token
    w = w.rename(columns={c: c.split()[0] for c in tcols})
    l = l.rename(columns={c: c.split()[0] for c in tcols})
    wv = w[TIDS].astype("float32")
    wv["retained"] = w["retained"].astype("float32")
    wv["id"] = w["id"].astype("int64")
    lv = l[TIDS].astype("int8")
    lv["id"] = l["id"].astype("int64")
    # M6 topics string and primary topic
    lab_cols = l[TIDS].to_numpy(dtype=np.int8)
    topic_str = []
    primary = []
    for row in lab_cols:
        ids = [TIDS[j] for j, v in enumerate(row) if v == 1]
        topic_str.append(" ".join(ids))
        primary.append(ids[0] if len(ids) == 1 else (ids[0] if ids else ""))
    lv["topics"] = topic_str
    # primary label in A1 is encoded as 1..13 topic number; derive from first hit to avoid ambiguity
    lv["primary_topic"] = primary

    df = r.merge(wv, on="id", how="left", validate="many_to_one")
    df = df.merge(lv[["id", "topics", "primary_topic"]], on="id", how="left", validate="many_to_one")

    a2v = pd.read_csv(A2 / "正式V4.csv", usecols=["docId", "sentiment", "reason"], encoding="utf-8-sig")
    a2v = a2v.rename(columns={"reason": "sentiment_reason"})
    assert a2v["docId"].is_unique
    df = df.merge(a2v, on="docId", how="left", validate="one_to_one")
    df["sentiment"] = df["sentiment"].astype("string")
    df["sentiment_reason"] = df["sentiment_reason"].fillna("")
    # 确保 test 的 sentiment 确实为空且标 reason
    assert df.loc[df.is_test, "sentiment"].isna().all()
    assert df.loc[df.is_dev, "sentiment"].notna().all()

    # normalized topic share per share row: raw weights / retained
    denom = df["retained"].to_numpy(dtype=float)
    for t in TIDS:
        df[t] = df[t].astype("float32")
    # keep raw weights; helper computes group shares as sum(raw)/sum(retained)
    df = df.sort_values(["date", "time", "g", "idx"]).reset_index(drop=True)
    # 首次构建时总是写入内部缓存；后续脚本可直接读取，避免重复 merge 权重。
    df.to_pickle(cache_path)
    return df


def get_weights(df: pd.DataFrame) -> np.ndarray:
    return df[TIDS].to_numpy(dtype=np.float64, copy=False)


def jsd2(p, q) -> float:
    """Jensen-Shannon divergence base 2 (squared distance), 0..1."""
    p = np.asarray(p, dtype=float)
    q = np.asarray(q, dtype=float)
    sp, sq = p.sum(), q.sum()
    if not np.isfinite(sp) or not np.isfinite(sq) or sp <= 0 or sq <= 0:
        return np.nan
    p = p / sp
    q = q / sq
    d = jensenshannon(p, q, base=2.0)
    return float(d * d)


def norm_entropy(p, k: int = N_TOPICS) -> float:
    p = np.asarray(p, dtype=float)
    s = p.sum()
    if s <= 0:
        return np.nan
    p = p / s
    nz = p[p > 0]
    return float(-(nz * np.log(nz)).sum() / math.log(k))


def share_from_rows(weights: np.ndarray, retained: np.ndarray) -> np.ndarray:
    """Group topic shares = sum(raw weights) / sum(retained)."""
    den = float(np.sum(retained, dtype=float))
    if den <= 0:
        return np.full(weights.shape[1], np.nan)
    return np.asarray(weights.sum(axis=0, dtype=float), dtype=float) / den


def bh_q(p) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    q = np.full(p.shape, np.nan)
    ok = np.isfinite(p)
    vals = p[ok]
    n = len(vals)
    if n == 0:
        return q
    order = np.argsort(vals, kind="stable")
    ranked = vals[order] * n / (np.arange(n) + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(ranked, 0, 1)
    q[ok] = out
    return q


def support_status(n: int, both_n: int | None = None) -> str:
    """Window-level support status. both_n=min(nC,nL) if not given n."""
    x = int(n) if both_n is None else int(both_n)
    if x < MIN_N_SUPPRESS:
        return "insufficient"
    if x < MIN_N_EXPLORE:
        return "exploratory"
    if x < MIN_N_QUARTER:
        return "event_ok"
    return "primary"


def canonical_cols():
    return [
        "docId", "g", "idx", "time", "date", "year", "month", "week", "quarter",
        "hash", "source", "split", "is_test", "is_dev", "words",
        "topics", "primary_topic", "sentiment", "sentiment_reason", "retained",
    ] + TIDS
