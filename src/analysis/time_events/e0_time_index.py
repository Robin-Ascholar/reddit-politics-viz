"""E0：分享级时间索引、覆盖、隔离对账与正文时间有效性审计。"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from a4lib import (
    A1, A1_E6, A2, A3, CACHE, DATA_CUTOFF, E0, FULL_YEAR_END, FULL_YEAR_START,
    MAIN_END, MAIN_START, TIDS, json_dump, load_shares, save_csv,
)


EVENTS = [
    ("2016-11-08", "2016 美国总统选举日", "scheduled", "primary"),
    ("2017-01-20", "2017 美国总统就职", "scheduled", "primary"),
    ("2018-11-06", "2018 美国中期选举", "scheduled", "primary"),
    ("2020-05-25", "George Floyd 死亡", "sudden", "primary"),
    ("2020-11-03", "2020 美国总统选举日", "scheduled", "primary"),
    ("2021-01-06", "2021-01-06 美国国会大厦骚乱", "sudden", "primary"),
    ("2020-03-13", "美国新冠国家紧急状态", "background", "background"),
    ("2019-09-24", "2019 弹劾调查宣布", "sudden", "alternate"),
    ("2017-08-12", "Charlottesville 事件", "sudden", "alternate"),
    ("2021-01-20", "2021 美国总统就职", "scheduled", "alternate"),
    ("2014-11-04", "2014 美国中期选举", "scheduled", "alternate"),
    ("2015-06-26", "Obergefell 同性婚姻裁决", "scheduled", "alternate"),
    ("2020-01-30", "WHO 宣布 PHEIC", "background", "alternate"),
]


def coverage(df: pd.DataFrame, period_col: str, name: str, start=None, end=None) -> pd.DataFrame:
    d = df if start is None else df[df[period_col].between(start, end)]
    g = d.groupby([period_col, "g"], observed=True)
    t = g.agg(
        n_shares=("docId", "size"),
        n_bodies=("hash", "nunique"),
        n_sources=("source", "nunique"),
        n_valid_sentiment=("sentiment", "count"),
    ).reset_index()
    wide = t.pivot(index=period_col, columns="g", values=["n_shares", "n_bodies", "n_sources", "n_valid_sentiment"])
    wide.columns = [f"{a}_{b}" for a, b in wide.columns]
    wide = wide.reset_index()
    # make sure required columns exist even if a group has no rows in a period
    for gname in "CL":
        for a in ["n_shares", "n_bodies", "n_sources", "n_valid_sentiment"]:
            col = f"{a}_{gname}"
            if col not in wide.columns:
                wide[col] = 0
            wide[col] = wide[col].fillna(0).astype(int)
    wide["both_n"] = np.minimum(wide["n_shares_C"], wide["n_shares_L"])
    for k in [30, 50, 100, 150, 200]:
        wide[f"both_ge_{k}"] = wide["both_n"] >= k
    wide["period"] = wide[period_col].astype(str)
    wide["grain"] = name
    if name == "quarter":
        wide["period_start"] = pd.PeriodIndex(wide["period"].astype(str), freq="Q").to_timestamp(how="start")
    else:
        wide["period_start"] = pd.to_datetime(wide[period_col])
    return wide


def time_validity(df: pd.DataFrame):
    """A3 cache：按正文快照的 covid 探针；正文在 body_id 顺序下与 hashes 对齐。"""
    # 用 A3 的缓存路径（不复制、不修改）
    a3cache = A3 / "cache"
    texts = joblib.load(a3cache / "texts.joblib")
    meta = pd.read_pickle(a3cache / "bodies_primary.pkl")
    pat = re.compile(r"\bcovid(?:-?19)?\b", re.I)
    pat2 = re.compile(r"\bcoronavirus\b", re.I)
    hits = np.zeros(len(texts), dtype=bool)
    hits2 = np.zeros(len(texts), dtype=bool)
    t0 = time.time()
    for i, s in enumerate(texts):
        if pat.search(s):
            hits[i] = True
        if pat2.search(s):
            hits2[i] = True
    print("canary scan", round(time.time() - t0, 1), "sec", flush=True)
    meta["covid"] = hits[meta["body_id"].to_numpy()]
    meta["coronavirus"] = hits2[meta["body_id"].to_numpy()]
    # canonical group-body rows; A3 report numbers may be on dev or all; output both
    out = []
    for split_label, m in [
        ("all_canonical", meta["split"].ne("__none__")),
        ("dev_canonical", meta["split"].ne("test")),
    ]:
        x = meta[m].groupby(["year", "g"], observed=True).agg(
            n_bodies=("body_id", "size"), n_bodies_covid=("covid", "sum"), n_bodies_coronavirus=("coronavirus", "sum")
        ).reset_index()
        x["prev_covid"] = x["n_bodies_covid"] / x["n_bodies"]
        x["prev_coronavirus"] = x["n_bodies_coronavirus"] / x["n_bodies"]
        x["scope"] = split_label
        out.append(x)
    yearly = pd.concat(out, ignore_index=True)
    dev = yearly[(yearly.scope == "dev_canonical") & (yearly.year <= 2019)]
    fail = bool((dev["prev_covid"] >= 0.001).any())
    summary = {
        "canary": "regex \\bcovid(?:-?19)?\\b (case-insensitive) on A3 cached article text; canonical group-body rows",
        "threshold_pre2020_prevalence": 0.001,
        "dev_pre2020_max": {
            row["g"] + "_" + str(int(row["year"])): {"prev": float(row["prev_covid"]), "n": int(row["n_bodies"]), "hits": int(row["n_bodies_covid"])}
            for _, row in dev.iterrows()
        },
        "content_time_valid": not fail,
        "decision": (
            "FAIL: 2020年前正文已出现 covid，正文快照时点不等于分享时点；所有正文层面的时间/事件结论降级为描述性、探索性，不得作历史舆论或因果解释。"
            if fail else "PASS: 预注册探针未发现明显时间穿越"
        ),
    }
    # examples before 2020
    examples = []
    exm = meta[(meta.covid) & (meta.year <= 2019)].sort_values(["year", "g"]).head(20)
    for _, row in exm.iterrows():
        s = texts[int(row["body_id"])]
        mm = pat.search(s)
        pos = mm.start() if mm else 0
        excerpt = s[max(0, pos - 100):pos + 160].replace("\n", " ").replace("\r", " ")
        examples.append({
            "g": row["g"], "year": int(row["year"]), "date": row["date"], "docId": row["docId"],
            "hash": row["hash"], "split": row["split"], "excerpt": excerpt,
        })
    return yearly, pd.DataFrame(examples), summary


def main():
    t0 = time.time()
    df = load_shares(use_cache=False)
    print("loaded", df.shape, "sec", round(time.time() - t0, 1), flush=True)

    # ---------- core reconciliation ----------
    chk = {
        "shares_total": int(len(df)),
        "shares_by_g": df.g.value_counts().to_dict(),
        "bodies_unique": int(df.hash.nunique()),
        "bodies_unique_by_g": {g: int(df.loc[df.g.eq(g), "hash"].nunique()) for g in "CL"},
        "shares_dev": int(df.is_dev.sum()),
        "shares_test": int(df.is_test.sum()),
        "bodies_dev": int(df.loc[df.is_dev, "hash"].nunique()),
        "bodies_test": int(df.loc[df.is_test, "hash"].nunique()),
        "shares_dev_by_g": df.loc[df.is_dev].g.value_counts().to_dict(),
        "bodies_dev_by_g": {g: int(df.loc[df.is_dev & df.g.eq(g), "hash"].nunique()) for g in "CL"},
        "shares_test_by_g": df.loc[df.is_test].g.value_counts().to_dict(),
        "date_min": str(df.date.min().date()), "date_max": str(df.date.max().date()),
        "data_cutoff_expected": str(DATA_CUTOFF.date()),
        "retained_zero_shares": int((df.retained <= 0).sum()),
        "sentiment_valid": int(df.sentiment.notna().sum()),
        "sentiment_missing": int(df.sentiment.isna().sum()),
        "sentiment_missing_test": int((df.sentiment.isna() & df.is_test).sum()),
        "sentiment_reason": df.loc[df.sentiment.isna(), "sentiment_reason"].value_counts().to_dict(),
        "weight_topic_sum_max_abs_diff": float(np.abs(df[TIDS].sum(axis=1) - df.retained).max()),
        "time_equals_date_frac": float((df.time_dt.dt.normalize() == df.date).mean()),
        "dup_docId": int(df.docId.duplicated().sum()),
        "order_key_note": "docId=g:idx; hash=正文指纹; id=A1权重/标签关联键",
    }
    assert chk["shares_total"] == 220832
    assert chk["shares_dev"] == 220162 and chk["shares_test"] == 670
    assert chk["bodies_unique"] == 219851 and chk["bodies_dev"] == 219191
    assert chk["sentiment_valid"] == 220162 and chk["sentiment_missing"] == 670
    assert chk["weight_topic_sum_max_abs_diff"] < 1e-6
    print(json.dumps(chk, ensure_ascii=False, indent=2)[:800], flush=True)

    # compare A3 canonical index
    a3idx = pd.read_csv(A3 / "E0_数据口径" / "正文索引.csv", usecols=["docId", "g", "hash", "split"], encoding="utf-8-sig")
    chk["a3_rows"] = int(len(a3idx))
    chk["a3_dev_rows"] = int((a3idx.split != "test").sum())
    chk["a3_docids_are_subset_of_a1"] = bool(a3idx.docId.isin(set(df.docId)).all())
    chk["a3_dev_hash_nunique"] = int(a3idx.loc[a3idx.split != "test", "hash"].nunique())
    assert chk["a3_dev_rows"] == 220113

    # ---------- write share-level time index and weights ----------
    idx_cols = [
        "docId", "g", "idx", "time", "date", "year", "month", "week", "quarter",
        "hash", "source", "split", "is_test", "words", "topics", "primary_topic",
        "sentiment", "sentiment_reason", "retained",
    ]
    out = df[idx_cols].copy()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    out["month"] = out["month"].dt.strftime("%Y-%m")
    out["week"] = out["week"].dt.strftime("%Y-%m-%d")
    save_csv(out, E0 / "A4_时间索引_分享.csv")
    wout = df[["docId", "retained"] + TIDS].copy()
    save_csv(wout, E0 / "A4_主题权重_分享.csv")

    # ---------- coverage ----------
    # 覆盖/支持量按 A2/A3 对齐的非 test 口径输出；全量仅用于上面的隔离对账。
    dev = df[df.is_dev]
    q = coverage(dev, "quarter", "quarter")
    m = coverage(dev, "month", "month")
    wk = coverage(dev, "week", "week")
    day = coverage(dev, "date", "day")
    save_csv(q, E0 / "E0_覆盖_季度.csv")
    save_csv(m, E0 / "E0_覆盖_月.csv")
    save_csv(wk, E0 / "E0_覆盖_周.csv")
    # day may be ~5000 rows; save compact
    save_csv(day, E0 / "E0_覆盖_日.csv")

    cov_summary = {}
    for name, t in [("quarter", q), ("month", m), ("week", wk), ("day", day)]:
        main = t[(t["period_start"] >= MAIN_START) & (t["period_start"] < MAIN_END)]
        cov_summary[name] = {
            "main_periods": int(len(main)),
            "both_ge_30": int(main["both_ge_30"].sum()),
            "both_ge_50": int(main["both_ge_50"].sum()),
            "both_ge_100": int(main["both_ge_100"].sum()),
            "both_ge_150": int(main["both_ge_150"].sum()),
            "both_ge_200": int(main["both_ge_200"].sum()),
            "min_nC": int(main["n_shares_C"].min()),
            "min_nL": int(main["n_shares_L"].min()),
            "median_nC": float(main["n_shares_C"].median()),
            "median_nL": float(main["n_shares_L"].median()),
        }
    print(cov_summary, flush=True)

    # ---------- candidate event screening ----------
    rows = []
    dev = df[df.is_dev]
    for dstr, label, etype, role in EVENTS:
        e = pd.Timestamp(dstr)
        dd = (dev.date - e).dt.days
        r = {"event_date_utc": dstr, "label": label, "event_type": etype, "role": role}
        for w in (7, 28, 56):
            pre = dev[(dd >= -w) & (dd < 0)]
            post = dev[(dd >= 0) & (dd < w)]
            r[f"Cpre_{w}"] = int((pre.g == "C").sum())
            r[f"Lpre_{w}"] = int((pre.g == "L").sum())
            r[f"Cpost_{w}"] = int((post.g == "C").sum())
            r[f"Lpost_{w}"] = int((post.g == "L").sum())
            r[f"n_valid_pre_{w}"] = int(pre.sentiment.notna().sum())
            r[f"n_valid_post_{w}"] = int(post.sentiment.notna().sum())
        rows.append(r)
    evs = pd.DataFrame(rows)
    save_csv(evs, E0 / "E0_事件初筛.csv")

    # A1 E6 full published event counts vs non-test recomputed
    a1sum = pd.read_csv(A1_E6 / "事件摘要.csv", encoding="utf-8-sig")
    # columns: event,days,C0,L0,C1,L1,...
    cmp = []
    for _, r in a1sum.iterrows():
        ev = r["event"]; w = int(r["days"])
        e = pd.Timestamp(ev); dd = (df.date - e).dt.days
        pre = df[(dd >= -w) & (dd < 0)]; post = df[(dd >= 0) & (dd < w)]
        rec = {"event": ev, "width": w, "A1_C0": int(r.C0), "A1_L0": int(r.L0), "A1_C1": int(r.C1), "A1_L1": int(r.L1),
               "A4_C0": int((pre.g == "C").sum()), "A4_L0": int((pre.g == "L").sum()),
               "A4_C1": int((post.g == "C").sum()), "A4_L1": int((post.g == "L").sum())}
        rec["diff_total"] = (rec["A4_C0"] + rec["A4_L0"] + rec["A4_C1"] + rec["A4_L1"]) - (rec["A1_C0"] + rec["A1_L0"] + rec["A1_C1"] + rec["A1_L1"])
        cmp.append(rec)
    cmp = pd.DataFrame(cmp)
    save_csv(cmp, E0 / "E0_A1E6对账_事件计数.csv")

    # A1 E6 quarterly count comparison
    a1q = pd.read_csv(A1_E6 / "季度.csv", encoding="utf-8-sig")[["q", "nC", "nL"]]
    q_full = coverage(df, "quarter", "quarter")
    ours_q = q_full[["period", "n_shares_C", "n_shares_L"]].rename(columns={"period": "q"})
    qcmp = a1q.merge(ours_q, on="q", how="outer", indicator=True)
    qcmp["diffC"] = qcmp["n_shares_C"].fillna(0) - qcmp["nC"].fillna(0)
    qcmp["diffL"] = qcmp["n_shares_L"].fillna(0) - qcmp["nL"].fillna(0)
    save_csv(qcmp, E0 / "E0_A1E6对账_季度计数.csv")
    chk["A1E6_events_diff_total_sum"] = int(cmp["diff_total"].sum())
    chk["A1E6_quarter_count_sumA1"] = int(a1q[["nC", "nL"]].sum().sum())
    chk["A1E6_quarter_count_sumA4_all"] = int(df.shape[0])
    chk["A1E6_quarter_overlap_max_abs_diffC"] = float(qcmp["diffC"].abs().max())
    chk["A1E6_quarter_overlap_max_abs_diffL"] = float(qcmp["diffL"].abs().max())
    json_dump(chk, E0 / "E0_核验.json")

    # ---------- time validity canary ----------
    yearly, examples, validity = time_validity(df)
    save_csv(yearly, E0 / "E0_时间异常_年度.csv")
    save_csv(examples, E0 / "E0_时间异常_示例.csv")
    # add share-level covid prevalence? canonical-body only is what text audit supports
    validity["note"] = "prevalence is over canonical group-hash bodies (A3 cache), not share-event weighted. A3 report gave similar 2011 C=12.9%,L=2.35%."
    json_dump(validity, E0 / "E0_时间有效性.json")
    json_dump({"coverage": cov_summary, "events": "E0_事件初筛.csv", "isolation": chk}, E0 / "E0_汇总.json")
    print("E0 done", round(time.time() - t0, 1), "sec", flush=True)
    print("content_time_valid", validity["content_time_valid"], flush=True)
    print("events main 28d non-test:\n", evs.loc[evs.role.isin(["primary", "background"]), ["event_date_utc", "label", "role", "Cpre_28", "Lpre_28", "Cpost_28", "Lpost_28"]].to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
