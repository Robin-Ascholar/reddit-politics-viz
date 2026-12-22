"""E1：时间粒度覆盖、支持量校准、JSD 小样本偏差实验与非 test 季度结构基线。"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from a4lib import (
    B_BOOT, E0, E1, MAIN_END, MAIN_START, MIN_N_EXPLORE, MIN_N_QUARTER,
    MIN_N_SUPPRESS, SEED, TIDS, get_weights, jsd2, json_dump, load_shares,
    norm_entropy, save_csv, support_status,
)


def quarter_structure(dev: pd.DataFrame, b_eq: int = 500, b_null: int = 200) -> pd.DataFrame:
    rows = []
    quarters = sorted(dev["quarter"].unique())
    for qi, q in enumerate(quarters):
        sub = dev[dev.quarter == q]
        c = sub[sub.g == "C"]
        l = sub[sub.g == "L"]
        cv = c[c.retained > 0]
        lv = l[l.retained > 0]
        if len(cv) == 0 or len(lv) == 0:
            rows.append(dict(quarter=q, nC=len(c), nL=len(l), nC_weighted=len(cv), nL_weighted=len(lv),
                             J_equal=np.nan, J_equal_low=np.nan, J_equal_high=np.nan,
                             J_raw=np.nan, J_null_mean=np.nan, J_null_p95=np.nan,
                             H_C=np.nan, H_L=np.nan, status="insufficient"))
            continue
        Wc = get_weights(cv); Wl = get_weights(lv)
        Dc = cv.retained.to_numpy(dtype=float); Dl = lv.retained.to_numpy(dtype=float)
        pC = Wc.sum(axis=0) / Dc.sum()
        pL = Wl.sum(axis=0) / Dl.sum()
        jraw = jsd2(pC, pL)
        hc = norm_entropy(pC); hl = norm_entropy(pL)
        m = min(len(cv), len(lv))
        rng = np.random.default_rng(SEED + qi * 97 + 1)
        sims = np.empty(b_eq, dtype=float)
        for b in range(b_eq):
            ic = rng.choice(len(cv), size=m, replace=False)
            il = rng.choice(len(lv), size=m, replace=False)
            pc = Wc[ic].sum(axis=0) / Dc[ic].sum()
            pl = Wl[il].sum(axis=0) / Dl[il].sum()
            sims[b] = jsd2(pc, pl)
        # null: pool both groups, randomly split according to actual group sizes
        Wpool = np.vstack([Wc, Wl]); Dpool = np.concatenate([Dc, Dl])
        nC, nL = len(cv), len(lv)
        rng2 = np.random.default_rng(SEED + qi * 97 + 2)
        nulls = np.empty(b_null, dtype=float)
        for b in range(b_null):
            perm = rng2.permutation(nC + nL)
            ic = perm[:nC]; il = perm[nC:]
            pc = Wpool[ic].sum(axis=0) / Dpool[ic].sum()
            pl = Wpool[il].sum(axis=0) / Dpool[il].sum()
            nulls[b] = jsd2(pc, pl)
        status = support_status(min(len(c), len(l)), min(len(c), len(l)))
        rows.append({
            "quarter": q,
            "nC": int(len(c)), "nL": int(len(l)),
            "nC_weighted": int(len(cv)), "nL_weighted": int(len(lv)),
            "J_equal": float(sims.mean()),
            "J_equal_low": float(np.percentile(sims, 2.5)),
            "J_equal_high": float(np.percentile(sims, 97.5)),
            "J_equal_sd": float(sims.std(ddof=1)),
            "J_raw": float(jraw),
            "J_null_mean": float(nulls.mean()),
            "J_null_p95": float(np.percentile(nulls, 95)),
            "H_C": float(hc), "H_L": float(hl),
            "status": status,
        })
    out = pd.DataFrame(rows)
    out["in_main"] = (
        (pd.PeriodIndex(out["quarter"], freq="Q").to_timestamp(how="start") >= MAIN_START)
        & (pd.PeriodIndex(out["quarter"], freq="Q").to_timestamp(how="start") < MAIN_END)
    )
    return out


def downsample_experiment(dev: pd.DataFrame, b: int = 200) -> pd.DataFrame:
    main = dev[(dev.date >= MAIN_START) & (dev.date < MAIN_END) & (dev.retained > 0)]
    c = main[main.g == "C"]; l = main[main.g == "L"]
    Wc = get_weights(c).astype(float); Wl = get_weights(l).astype(float)
    Dc = c.retained.to_numpy(float); Dl = l.retained.to_numpy(float)
    Wp = np.vstack([Wc, Wl]); Dp = np.concatenate([Dc, Dl])
    rng = np.random.default_rng(SEED + 7001)
    rows = []
    for n in [10, 20, 30, 50, 100, 200, 500]:
        actual = np.empty(b); null = np.empty(b)
        for j in range(b):
            ic = rng.choice(len(Wc), size=n, replace=False)
            il = rng.choice(len(Wl), size=n, replace=False)
            actual[j] = jsd2(Wc[ic].sum(0) / Dc[ic].sum(), Wl[il].sum(0) / Dl[il].sum())
            ip = rng.choice(len(Wp), size=2 * n, replace=False)
            null[j] = jsd2(Wp[ip[:n]].sum(0) / Dp[ip[:n]].sum(), Wp[ip[n:]].sum(0) / Dp[ip[n:]].sum())
        rows.append({
            "n_per_group": n,
            "actual_mean_J": float(actual.mean()),
            "actual_p2_5": float(np.percentile(actual, 2.5)),
            "actual_p97_5": float(np.percentile(actual, 97.5)),
            "actual_sd": float(actual.std(ddof=1)),
            "null_mean_J": float(null.mean()),
            "null_p95": float(np.percentile(null, 95)),
            "null_p99": float(np.percentile(null, 99)),
            "null_sd": float(null.std(ddof=1)),
            "B": b,
        })
    return pd.DataFrame(rows)


def main():
    t0 = time.time()
    df = load_shares()
    dev = df[df.is_dev].copy()
    cov_summary = json.loads((E0 / "E0_汇总.json").read_text(encoding="utf-8"))["coverage"]
    rows = []
    for g, d in cov_summary.items():
        rows.append({"grain": g, **d})
    save_csv(pd.DataFrame(rows), E1 / "E1_粒度覆盖.csv")

    print("quarter structure ...", flush=True)
    qs = quarter_structure(dev)
    save_csv(qs, E1 / "E1_季度结构_非test.csv")
    print(qs[qs.in_main][["quarter", "nC", "nL", "J_raw", "J_equal", "J_null_mean", "H_C", "H_L"]].head().to_string(index=False), flush=True)

    print("downsample ...", flush=True)
    ds = downsample_experiment(dev, b=200)
    save_csv(ds, E1 / "E1_JSD下采样模拟.csv")
    print(ds.to_string(index=False), flush=True)

    frozen = {
        "decision": "freeze support tiers as initial values; J_equal is primary structural distance; J_raw kept for reconciliation only",
        "support_tiers": {
            "insufficient": f"n<{MIN_N_SUPPRESS}",
            "exploratory": f"{MIN_N_SUPPRESS}<=n<{MIN_N_EXPLORE}",
            "event_ok": f"{MIN_N_EXPLORE}<=n<{MIN_N_QUARTER}",
            "primary": f"n>={MIN_N_QUARTER}",
            "topic_hits_min": 30,
            "note": "per compared group; 30/100/200 are initial values from coverage and are not re-tuned after outcomes",
        },
        "JSD": {
            "definition": "Jensen-Shannon divergence base 2 squared, 0..1",
            "primary_estimator": "J_equal: mean over 500 without-replacement equal-n subsamples; quantiles are subsampling interval, not outer sampling CI",
            "J_raw": "A1 E6-like raw JSD for reconciliation/reference only",
            "J_null": "pool both groups and randomly split by actual nC,nL, 200 reps; finite-sample bias baseline",
        },
        "B_eq": 500, "B_null": 200, "B_downsample": 200, "seed": SEED,
        "main_comparison": "2011Q2-2021Q2, non-test shares, 41 quarters",
        "content_time_valid": False,
    }
    json_dump(frozen, E1 / "E1_冻结口径.json")
    print("E1 done", round(time.time() - t0, 1), "sec", flush=True)


if __name__ == "__main__":
    main()
