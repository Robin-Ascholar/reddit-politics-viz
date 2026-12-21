"""E0: verify raw text/index keys, build the body-level index and sparse terms."""

from __future__ import annotations

import gc
import hashlib
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer

from a3lib import (
    CACHE, E0, FROZEN, LINK, PRIOR_GRID, RAW, ROOT, SUPPORT_GRID,
    TOKEN_RE, bh_q, eligibility, jaccard, json_dump, read_csv, save_csv,
    stopwords,
)


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


def build_index():
    """Read frozen A1 index and A2 topic link; produce one row per (g, body)."""
    r = read_csv(FROZEN / "记录索引.csv")
    r["docId"] = r["g"] + ":" + r["idx"].astype(str)
    topic = read_csv(LINK, usecols=["docId", "g", "topics"], dtype=str)
    assert len(r) == len(topic) == 220832
    assert (r["docId"].to_numpy() == topic["docId"].to_numpy()).all()
    assert (r["g"].to_numpy() == topic["g"].to_numpy()).all()
    r["topics"] = topic["topics"].fillna("").to_numpy()
    r["year"] = pd.to_datetime(r["time"], unit="s", utc=True).dt.year.astype(int)
    # One canonical article observation per community: earliest share.
    r = r.sort_values(["g", "hash", "time", "idx"])
    first = r.drop_duplicates(["g", "hash"], keep="first").copy()
    share_count = r.groupby(["g", "hash"]).size().rename("share_count")
    first = first.merge(share_count, left_on=["g", "hash"], right_index=True, how="left")
    first["share_count"] = first["share_count"].astype(int)
    hashes = sorted(first["hash"].unique())
    hid = {h: i for i, h in enumerate(hashes)}
    first["body_id"] = first["hash"].map(hid).astype(int)
    first = first.sort_values(["g", "idx"]).reset_index(drop=True)
    assert len(first) == 220783
    assert first.groupby("g")["share_count"].sum().to_dict() == {"C": 199030, "L": 21802}
    return r, first, hashes


def load_texts(r: pd.DataFrame, hashes: list[str]):
    """Load raw JSON, verify each selected record's normalized text hash."""
    texts = {}
    wanted = r.set_index(["g", "idx"])["hash"].to_dict()
    raw_stats = {}
    for g in ("Conservative", "Liberal"):
        t0 = time.time()
        path = RAW / f"{g}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_stats[g] = len(data)
        rows = r[r["g"] == g[0]]
        for idx, expected in zip(rows["idx"].astype(int), rows["hash"]):
            rec = data[idx]
            s = " ".join(rec["articles"].split())
            actual = hashlib.sha256(s.lower().encode("utf-8")).hexdigest()
            if actual != expected:
                raise AssertionError(f"hash mismatch {g} idx={idx}")
            if expected not in texts:
                texts[expected] = s
        del data
        gc.collect()
        log("loaded", g, "records", len(rows), "seconds", round(time.time() - t0, 1))
    assert len(texts) == len(hashes) == 219851
    return texts, raw_stats


def tokenize_and_cache(texts: dict, first: pd.DataFrame, r: pd.DataFrame, raw_stats: dict):
    ordered = [texts[h] for h in sorted(texts)]
    # Reorder aligned to sorted hashes.
    hashes = sorted(texts)
    hid = {h: i for i, h in enumerate(hashes)}
    token_count = np.empty(len(ordered), dtype=np.int64)
    t0 = time.time()
    for i, text in enumerate(ordered):
        token_count[i] = len(TOKEN_RE.findall(text.lower()))
        if i and i % 25000 == 0:
            log("token-count", i, round(time.time() - t0, 1))
    zero_tokens = int((token_count == 0).sum())
    first["token_count"] = token_count[first["body_id"].to_numpy()]
    log("token-count done", round(time.time() - t0, 1), "total", int(token_count.sum()), "zero-token bodies", zero_tokens)

    CACHE.mkdir(exist_ok=True)
    E0.mkdir(exist_ok=True)
    joblib.dump(ordered, CACHE / "texts.joblib", compress=0)
    joblib.dump(hashes, CACHE / "hashes.joblib", compress=0)
    first.to_pickle(CACHE / "bodies_primary.pkl")
    r[["docId", "g", "idx", "time", "source", "q", "year", "hash", "split", "topics", "words"]].to_pickle(
        CACHE / "shares.pkl"
    )
    first[["body_id", "docId", "idx", "g", "hash", "time", "date", "q", "year", "source", "split", "topics", "words", "share_count", "token_count"]].to_csv(
        E0 / "正文索引.csv", index=False, encoding="utf-8-sig"
    )
    log("saved texts and body index")
    return ordered, token_count


def build_matrix(ordered: list[str]):
    """Build T1 unigram count matrix (stop words excluded from vocabulary)."""
    t0 = time.time()
    sw = stopwords()
    vec = CountVectorizer(
        lowercase=True,
        token_pattern=r"(?u)\b[a-z]{2,}\b",
        stop_words=sorted(sw),
        min_df=10,
        dtype=np.int32,
    )
    X = vec.fit_transform(ordered)
    vocab = vec.get_feature_names_out().tolist()
    log("CountVectorizer", X.shape, "nnz", X.nnz, "seconds", round(time.time() - t0, 1))
    sparse.save_npz(CACHE / "t1_counts.npz", X, compressed=False)
    joblib.dump(vocab, CACHE / "t1_vocab.joblib", compress=0)
    swsorted = sorted(sw)
    (E0 / "T1_stopwords.json").write_text(json.dumps(swsorted, ensure_ascii=False, indent=2), encoding="utf-8")
    return X, vocab


def scope_meta(first: pd.DataFrame, token_count: np.ndarray, hashes: list[str]):
    """Raw descriptive counts for overall, topic and time scopes."""
    rows = []

    def add(scope, sub):
        for g in ("C", "L"):
            s = sub[sub["g"] == g]
            rows.append({
                "scope": scope, "g": g, "shares": int(s["share_count"].sum()),
                "bodies": int(len(s)), "tokens_all": int(s["token_count"].sum()),
                "mean_tokens": float(s["token_count"].mean()) if len(s) else np.nan,
                "median_tokens": float(s["token_count"].median()) if len(s) else np.nan,
                "sources": int(s["source"].nunique()),
            })
    add("overall_all", first)
    dev = first[first["split"] != "test"]
    add("overall_dev", dev)
    main = dev[dev["q"].between("2011Q2", "2021Q2", inclusive="both")]
    add("main_2011Q2_2021Q2", main)
    for t in [f"T{i:02d}" for i in range(1, 14)]:
        sub = dev[dev["topics"].str.split().map(lambda x: t in x)]
        add(f"topic_{t}", sub)
    for y in sorted(dev["year"].unique()):
        add(f"year_{y}", dev[dev["year"] == y])
    for q in sorted(dev["q"].unique()):
        add(f"quarter_{q}", dev[dev["q"] == q])
    meta = pd.DataFrame(rows)
    save_csv(meta, E0 / "范围元数据.csv")
    return meta


def main():
    E0.mkdir(parents=True, exist_ok=True)
    r, first, hashes = build_index()
    log("index", len(r), len(first), len(hashes))
    texts, raw_stats = load_texts(r, hashes)
    ordered, token_count = tokenize_and_cache(texts, first, r, raw_stats)
    # Keep only token_count added to cached frame.
    first = pd.read_pickle(CACHE / "bodies_primary.pkl")
    X, vocab = build_matrix(ordered)
    assert X.shape[0] == len(hashes)
    assert X.indptr.shape[0] == X.shape[0] + 1
    meta = scope_meta(first, token_count, hashes)

    # Reconcile key facts.
    rec = {
        "raw_record_counts": raw_stats,
        "shares_all": int(len(r)),
        "bodies_unique_all": len(hashes),
        "shares_by_g": r.groupby("g").size().to_dict(),
        "unique_bodies_by_g": r.groupby("g")["hash"].nunique().to_dict(),
        "overlap_body_clusters": int(len(set(r.loc[r.g == "C", "hash"]).intersection(set(r.loc[r.g == "L", "hash"])))),
        "duplicate_extra_shares_within_g": {g: int(len(r[r.g == g]) - r[r.g == g].hash.nunique()) for g in ("C", "L")},
        "split_share_counts": r.split.value_counts().to_dict(),
        "test_shares": int((r.split == "test").sum()),
        "test_unique_bodies": int(r.loc[r.split == "test", "hash"].nunique()),
        "dev_shares": int((r.split != "test").sum()),
        "dev_unique_bodies": int(r.loc[r.split != "test", "hash"].nunique()),
        "body_g_rows": int(len(first)),
        "t1_vocab": len(vocab),
        "t1_nnz": int(X.nnz),
        "zero_token_bodies": int((token_count == 0).sum()),
        "t1_tokens_in_all_alphabetic_denominator": {g: int(first.loc[first.g == g, "token_count"].sum()) for g in ("C", "L")},
        "mean_tokens_by_g": first.groupby("g")["token_count"].mean().round(2).to_dict(),
        "median_tokens_by_g": first.groupby("g")["token_count"].median().to_dict(),
        "source_count": int(r.source.nunique()),
        "top10_source_share_by_g": {
            g: float(first[first.g == g].source.value_counts(normalize=True).head(10).sum()) for g in ("C", "L")
        },
        "top_source_by_g": {g: first[first.g == g].source.value_counts().head(1).to_dict() for g in ("C", "L")},
        "no_topic_shares": int((r.topics == "").sum()),
        "hash_split_consistent": bool((r.groupby("hash").split.nunique() == 1).all()),
    }
    json_dump(rec, E0 / "E0_核验.json")
    log(json.dumps(rec, ensure_ascii=False))


if __name__ == "__main__":
    main()
