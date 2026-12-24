"""E3：事件窗口点估计、正文簇 bootstrap、预趋势与同年安慰剂检验。"""

from __future__ import annotations

import time
import json

import numpy as np
import pandas as pd
from scipy.stats import norm

from a4lib import (
    B_BOOT, E3, REL_MIN_BASELINE_N, REL_MIN_BASELINE_SHARE_PP, SEED, TIDS,
    bh_q, get_weights, jsd2, load_shares, save_csv, support_status, json_dump,
)
from a4events import (
    add_window_masks, build_event_window_points, load_events, share_vector, tone_counts,
)


def jsd2_batch(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    p = np.asarray(p, dtype=float); q = np.asarray(q, dtype=float)
    p = p / p.sum(axis=1, keepdims=True)
    q = q / q.sum(axis=1, keepdims=True)
    m = (p + q) / 2.0
    with np.errstate(divide="ignore", invalid="ignore"):
        a = np.where(p > 0, p * np.log2(p / m), 0.0).sum(axis=1)
        b = np.where(q > 0, q * np.log2(q / m), 0.0).sum(axis=1)
    return 0.5 * (a + b)


def bootstrap_two_phases(df: pd.DataFrame, m1: pd.Series, m2: pd.Series, B: int, seed: int):
    """Joint body-hash cluster bootstrap of two phases.

    Returns point shares/tone and bootstrap arrays. Clusters are resampled
    within the union of both phases; all shares of the same hash (including
    cross-community copies) enter/exit together.
    """
    union = (m1 | m2).to_numpy()
    sub = df.loc[union]
    a1 = m1.to_numpy()[union]; a2 = m2.to_numpy()[union]
    if len(sub) == 0:
        raise ValueError("empty union")
    codes, uniq = pd.factorize(sub["hash"].to_numpy(), sort=False)
    nclus = len(uniq)
    WM = sub[TIDS].to_numpy(dtype=float)
    ret = sub["retained"].to_numpy(dtype=float)
    sent = sub["sentiment"].to_numpy(dtype=object)
    valid_flag = pd.notna(sent)
    neg_flag = sent == "negative"
    garr = sub["g"].to_numpy(dtype=object)
    rng = np.random.default_rng(seed)
    Wb = rng.multinomial(nclus, np.full(nclus, 1.0 / nclus), size=B).astype(float)
    out = {"n_clusters": nclus, "B": B}
    for phase, m in [("before", a1), ("after", a2)]:
        for g in "CL":
            sel = m & (garr == g)
            num = np.zeros((nclus, len(TIDS)), dtype=float)
            den = np.zeros(nclus, dtype=float)
            np.add.at(num, codes[sel], WM[sel])
            np.add.at(den, codes[sel], ret[sel])
            den_sum = den.sum()
            point = num.sum(axis=0) / den_sum if den_sum > 0 else np.full(len(TIDS), np.nan)
            den_b = Wb @ den
            p_b = (Wb @ num) / den_b[:, None]
            out[f"p_{phase}_{g}"] = point
            out[f"p_boot_{phase}_{g}"] = p_b
            out[f"n_{phase}_{g}"] = int((m & (garr == g)).sum())
            # tone
            vsel = sel & valid_flag
            nsel = sel & neg_flag
            vc = np.zeros(nclus); nc = np.zeros(nclus)
            np.add.at(vc, codes[vsel], 1.0)
            np.add.at(nc, codes[nsel], 1.0)
            nv = vc.sum(); nn = nc.sum()
            rate = (nn / nv * 100.0) if nv > 0 else np.nan
            v_b = Wb @ vc
            n_b = Wb @ nc
            with np.errstate(divide="ignore", invalid="ignore"):
                rate_b = n_b / v_b * 100.0
            out[f"neg_rate_{phase}_{g}"] = rate
            out[f"neg_rate_boot_{phase}_{g}"] = rate_b
            out[f"n_valid_{phase}_{g}"] = int(nv)
            out[f"n_neg_{phase}_{g}"] = int(nn)
    # structure raw JSD per bootstrap replicate
    for phase in ["before", "after"]:
        out[f"J_raw_{phase}"] = jsd2(out[f"p_{phase}_C"], out[f"p_{phase}_L"])
        out[f"J_boot_{phase}"] = jsd2_batch(out[f"p_boot_{phase}_C"], out[f"p_boot_{phase}_L"])
    out["delta_J_boot"] = out["J_boot_after"] - out["J_boot_before"]
    out["delta_J_point"] = out["J_raw_after"] - out["J_raw_before"]
    return out


def event_bootstrap_tables(dev: pd.DataFrame, wpoints: pd.DataFrame, B: int = B_BOOT):
    evs = load_events(); evs = evs[evs.role.isin(["primary", "background"])].reset_index(drop=True)
    topic_rows = []; tone_rows = []; struct_rows = []
    for ei, e in enumerate(evs.itertuples(index=False)):
        t0 = time.time()
        pre, post = add_window_masks(dev, e.event_id, 28)
        r = bootstrap_two_phases(dev, pre, post, B, SEED + ei * 1009)
        # structure point (J_equal from wpoints)
        wpre = wpoints[(wpoints.event_id == e.event_id) & (wpoints.width_days == 28) & (wpoints.period == "pre")].iloc[0]
        wpost = wpoints[(wpoints.event_id == e.event_id) & (wpoints.width_days == 28) & (wpoints.period == "post")].iloc[0]
        jb = r["delta_J_boot"]
        struct_rows.append({
            "event_id": e.event_id, "label": e.label, "role": e.role, "width_days": 28,
            "J_equal_before": wpre.J_equal, "J_equal_after": wpost.J_equal,
            "delta_J_equal": wpost.J_equal - wpre.J_equal,
            "J_raw_before": r["J_raw_before"], "J_raw_after": r["J_raw_after"],
            "delta_J_raw": r["delta_J_point"],
            "delta_J_raw_ci_low": float(np.percentile(jb, 2.5)),
            "delta_J_raw_ci_high": float(np.percentile(jb, 97.5)),
            "J_null_mean_before": wpre.J_null_mean, "J_null_mean_after": wpost.J_null_mean,
            "H_C_before": wpre.H_C, "H_C_after": wpost.H_C,
            "H_L_before": wpre.H_L, "H_L_after": wpost.H_L,
            "nC_before": r["n_before_C"], "nC_after": r["n_after_C"],
            "nL_before": r["n_before_L"], "nL_after": r["n_after_L"],
            "status": support_status(min(r["n_before_C"], r["n_before_L"], r["n_after_C"], r["n_after_L"])),
        })
        # topic changes
        for g in "CL":
            for k, t in enumerate(TIDS):
                before = r[f"p_before_{g}"][k]; after = r[f"p_after_{g}"][k]
                dpt = (after - before) * 100
                db = (r[f"p_boot_after_{g}"][:, k] - r[f"p_boot_before_{g}"][:, k]) * 100
                boot_se = float(np.std(db, ddof=1))
                p_two = float(2 * norm.sf(abs(dpt) / boot_se)) if boot_se > 0 else 1.0
                nb = r[f"n_before_{g}"]; na = r[f"n_after_{g}"]
                rel_allowed = bool(min(nb, na) >= REL_MIN_BASELINE_N and before * 100 >= REL_MIN_BASELINE_SHARE_PP and before > 0 and after > 0)
                relraw = (after / before - 1) * 100 if before > 0 else np.nan
                if rel_allowed:
                    rb = (r[f"p_boot_after_{g}"][:, k] / r[f"p_boot_before_{g}"][:, k] - 1) * 100
                    rel_lo, rel_hi = float(np.percentile(rb, 2.5)), float(np.percentile(rb, 97.5))
                else:
                    rel_lo = rel_hi = np.nan
                topic_rows.append({
                    "event_id": e.event_id, "label": e.label, "role": e.role, "width_days": 28,
                    "g": g, "topic_id": t,
                    "share_before": before, "share_after": after,
                    "n_before": nb, "n_after": na,
                    "delta_pp": dpt, "ci_low": float(np.percentile(db, 2.5)), "ci_high": float(np.percentile(db, 97.5)),
                    "boot_se": boot_se, "p_boot_two_sided": p_two,
                    "rel_pct_raw": relraw, "rel_pct": relraw if rel_allowed else np.nan,
                    "rel_ci_low": rel_lo, "rel_ci_high": rel_hi,
                    "rel_allowed": rel_allowed, "status": support_status(min(nb, na)),
                })
        # tone: per group long + gap summary wide
        for g in "CL":
            for phase in ["before", "after"]:
                pass
            vb = r[f"n_valid_before_{g}"]; va = r[f"n_valid_after_{g}"]
            rb = r[f"neg_rate_before_{g}"]; ra = r[f"neg_rate_after_{g}"]
            d = ra - rb
            db = r[f"neg_rate_boot_after_{g}"] - r[f"neg_rate_boot_before_{g}"]
            tone_rows.append({
                "event_id": e.event_id, "label": e.label, "role": e.role, "width_days": 28, "g": g,
                "n_valid_before": vb, "n_valid_after": va,
                "neg_rate_before": rb, "neg_rate_after": ra,
                "delta_pp": d, "ci_low": float(np.nanpercentile(db, 2.5)), "ci_high": float(np.nanpercentile(db, 97.5)),
                "status": support_status(min(vb, va)),
            })
        print("event", e.event_id, "bootstrap", round(time.time() - t0, 1), "sec", flush=True)
    return pd.DataFrame(topic_rows), pd.DataFrame(tone_rows), pd.DataFrame(struct_rows), r if False else None


def tone_gap_rows(tone_long: pd.DataFrame) -> pd.DataFrame:
    """Derive gap neg=C-L and delta gap CI from bootstrap arrays is not in long table;
    this function only computes point estimate; CI is filled in main from boot arrays."""
    # placeholder, actual gap rows built in event_bootstrap_tables_gap
    return tone_long


def build_tone_gap(dev, wpoints, B: int = B_BOOT, seed_offset: int = 0):
    evs = load_events(); evs = evs[evs.role.isin(["primary", "background"])].reset_index(drop=True)
    rows = []
    for ei, e in enumerate(evs.itertuples(index=False)):
        pre, post = add_window_masks(dev, e.event_id, 28)
        r = bootstrap_two_phases(dev, pre, post, B, SEED + ei * 1009) if seed_offset == 0 else bootstrap_two_phases(dev, pre, post, B, seed_offset + ei * 1009)
        gb = r["neg_rate_before_C"] - r["neg_rate_before_L"]
        ga = r["neg_rate_after_C"] - r["neg_rate_after_L"]
        gb_b = r["neg_rate_boot_before_C"] - r["neg_rate_boot_before_L"]
        ga_b = r["neg_rate_boot_after_C"] - r["neg_rate_boot_after_L"]
        dg = ga - gb; dg_b = ga_b - gb_b
        abs_before = abs(gb); abs_after = abs(ga)
        dabs_b = np.abs(ga_b) - np.abs(gb_b)
        rows.append({
            "event_id": e.event_id, "label": e.label, "role": e.role, "width_days": 28,
            "gap_neg_before_pp": gb, "gap_neg_after_pp": ga,
            "delta_gap_neg_pp": dg,
            "ci_low": float(np.nanpercentile(dg_b, 2.5)), "ci_high": float(np.nanpercentile(dg_b, 97.5)),
            "abs_gap_before_pp": abs_before, "abs_gap_after_pp": abs_after,
            "delta_abs_gap_pp": abs_after - abs_before,
            "abs_gap_ci_low": float(np.nanpercentile(dabs_b, 2.5)),
            "abs_gap_ci_high": float(np.nanpercentile(dabs_b, 97.5)),
            "n_valid_C_before": r["n_valid_before_C"], "n_valid_C_after": r["n_valid_after_C"],
            "n_valid_L_before": r["n_valid_before_L"], "n_valid_L_after": r["n_valid_after_L"],
            "status": support_status(min(r["n_valid_before_C"], r["n_valid_after_C"], r["n_valid_before_L"], r["n_valid_after_L"])),
        })
    return pd.DataFrame(rows)


def pretrend_tables(dev: pd.DataFrame, B: int = 300):
    evs = load_events(); prim = evs[evs.role == "primary"].reset_index(drop=True)
    topic_rows = []; summ_rows = []
    for ei, e in enumerate(prim.itertuples(index=False)):
        e_ts = pd.Timestamp(e.event_id)
        dd = (dev.date - e_ts).dt.days
        early = (dd >= -56) & (dd < -28)
        late = (dd >= -28) & (dd < 0)
        post = (dd >= 0) & (dd < 28)
        r = bootstrap_two_phases(dev, early, late, B, SEED + 5000 + ei * 131)
        for g in "CL":
            for k, t in enumerate(TIDS):
                sb = r[f"p_before_{g}"][k]; sa = r[f"p_after_{g}"][k]
                d = (sa - sb) * 100
                db = (r[f"p_boot_after_{g}"][:, k] - r[f"p_boot_before_{g}"][:, k]) * 100
                lo, hi = float(np.percentile(db, 2.5)), float(np.percentile(db, 97.5))
                # 预趋势阳性：相邻两个基期窗口已有 CI 不含 0 且 |差|>=1pp 的变化
                flag = bool((lo > 0 or hi < 0) and abs(d) >= 1.0)
                sp_lo = share_vector(dev[post], g)[k]
                topic_rows.append({
                    "event_id": e.event_id, "label": e.label, "g": g, "topic_id": t,
                    "share_early": sb, "share_late": sa, "delta_pre_pp": d,
                    "ci_low": lo, "ci_high": hi, "pre_trend_flag": flag,
                    "share_post": sp_lo,
                    "delta_post_vs_late_pp": (sp_lo - sa) * 100,
                })
        # event-level J pre trend
        jd = r["delta_J_boot"]
        ev_rows = [x for x in topic_rows if x["event_id"] == e.event_id]
        summ_rows.append({
            "event_id": e.event_id, "label": e.label,
            "n_topic_cells": int(len(ev_rows)),
            "n_pre_trend_flags": int(sum(x["pre_trend_flag"] for x in ev_rows)),
            "J_raw_early": r["J_raw_before"], "J_raw_late": r["J_raw_after"],
            "delta_J_pre_raw": r["delta_J_point"],
            "delta_J_pre_ci_low": float(np.percentile(jd, 2.5)),
            "delta_J_pre_ci_high": float(np.percentile(jd, 97.5)),
        })
    return pd.DataFrame(topic_rows), pd.DataFrame(summ_rows)


def simple_stats(df: pd.DataFrame, anchor: str, width: int = 28):
    e_ts = pd.Timestamp(anchor); dd = (df.date - e_ts).dt.days
    pre = df[(dd >= -width) & (dd < 0)]; post = df[(dd >= 0) & (dd < width)]
    n = {f"Cpre": int((pre.g == "C").sum()), f"Lpre": int((pre.g == "L").sum()),
         f"Cpost": int((post.g == "C").sum()), f"Lpost": int((post.g == "L").sum())}
    if min(n.values()) == 0:
        return {"anchor": anchor, **n, "delta_J_raw": np.nan, "max_abs_delta_pp": np.nan, "delta_gap_neg_pp": np.nan}
    pCpre = share_vector(pre, "C"); pCpost = share_vector(post, "C")
    pLpre = share_vector(pre, "L"); pLpost = share_vector(post, "L")
    jpre = jsd2(pCpre, pLpre); jpost = jsd2(pCpost, pLpost)
    dC = (pCpost - pCpre) * 100; dL = (pLpost - pLpre) * 100
    tc = tone_counts(pre, "C"); tc2 = tone_counts(post, "C")
    tl = tone_counts(pre, "L"); tl2 = tone_counts(post, "L")
    gb = (tc["neg_rate"] - tl["neg_rate"]) * 100 if tc["n_valid"] and tl["n_valid"] else np.nan
    ga = (tc2["neg_rate"] - tl2["neg_rate"]) * 100 if tc2["n_valid"] and tl2["n_valid"] else np.nan
    return {"anchor": anchor, **n, "delta_J_raw": jpost - jpre,
            "max_abs_delta_pp": float(np.nanmax(np.abs(np.concatenate([dC, dL])))),
            "delta_gap_neg_pp": ga - gb}


def placebo_tables(dev: pd.DataFrame, min_n: int = 100):
    evs = load_events(); prim = evs[evs.role == "primary"].reset_index(drop=True)
    all_primary_dates = [pd.Timestamp(x) for x in prim.event_id]
    detail = []; summary = []
    for ei, e in enumerate(prim.itertuples(index=False)):
        e_ts = pd.Timestamp(e.event_id)
        start = pd.Timestamp(year=e_ts.year, month=1, day=1)
        end = pd.Timestamp(year=e_ts.year, month=12, day=31)
        # all dates in same year with same weekday as the real anchor
        cand = pd.date_range(start, end, freq="7D")
        # align first candidate to the same weekday as event
        first = start + pd.Timedelta(days=(e_ts.weekday() - start.weekday()) % 7)
        cand = pd.date_range(first, end, freq="7D")
        kept = []
        for c in cand:
            if c == e_ts:
                continue
            if any(abs((c - p).days) <= 56 for p in all_primary_dates):
                continue
            if c - pd.Timedelta(days=28) < dev.date.min() or c + pd.Timedelta(days=28) > dev.date.max():
                continue
            st = simple_stats(dev, c.strftime("%Y-%m-%d"), 28)
            if min(st["Cpre"], st["Lpre"], st["Cpost"], st["Lpost"]) < min_n:
                continue
            st["event_id"] = e.event_id
            kept.append(st)
        threshold_used = min_n
        if len(kept) < 15:  # fallback to 30 if same-year same-weekday is too sparse
            threshold_used = 30
            kept = []
            for c in cand:
                if c == e_ts:
                    continue
                if any(abs((c - p).days) <= 56 for p in all_primary_dates):
                    continue
                if c - pd.Timedelta(days=28) < dev.date.min() or c + pd.Timedelta(days=28) > dev.date.max():
                    continue
                st = simple_stats(dev, c.strftime("%Y-%m-%d"), 28)
                if min(st["Cpre"], st["Lpre"], st["Cpost"], st["Lpost"]) < 30:
                    continue
                st["event_id"] = e.event_id
                kept.append(st)
        pk = pd.DataFrame(kept)
        detail.append(pk)
        real = simple_stats(dev, e.event_id, 28)
        def pct(col):
            if len(pk) == 0 or not np.isfinite(real[col]):
                return np.nan
            return float((1 + (pk[col].abs() >= abs(real[col])).sum()) / (len(pk) + 1))
        summary.append({
            "event_id": e.event_id, "label": e.label, "min_n_threshold": threshold_used,
            "n_placebo_dates": int(len(pk)),
            "real_delta_J_raw": real["delta_J_raw"],
            "p_placebo_abs_deltaJ_raw": pct("delta_J_raw"),
            "real_max_abs_delta_pp": real["max_abs_delta_pp"],
            "p_placebo_max_abs_delta_pp": pct("max_abs_delta_pp"),
            "real_delta_gap_neg_pp": real["delta_gap_neg_pp"],
            "p_placebo_abs_delta_gap_neg": pct("delta_gap_neg_pp"),
        })
    return pd.concat(detail, ignore_index=True), pd.DataFrame(summary)


def main():
    t0 = time.time()
    df = load_shares(); dev = df[df.is_dev].copy()

    print("event window points ...", flush=True)
    wpoints = build_event_window_points(dev, widths=(7, 14, 28, 56), roles=("primary", "background"))
    save_csv(wpoints, E3 / "E3_事件窗口_点估计.csv")
    # structure changes (point)
    pre = wpoints[wpoints.period == "pre"].set_index(["event_id", "width_days"])
    post = wpoints[wpoints.period == "post"].set_index(["event_id", "width_days"])
    srows = []
    for idx in pre.index:
        a = pre.loc[idx]; b = post.loc[idx]
        srows.append({
            "event_id": idx[0], "label": a.label, "role": a.role, "width_days": int(idx[1]),
            "J_equal_before": a.J_equal, "J_equal_after": b.J_equal, "delta_J_equal": b.J_equal - a.J_equal,
            "J_raw_before": a.J_raw, "J_raw_after": b.J_raw, "delta_J_raw": b.J_raw - a.J_raw,
            "J_null_mean_before": a.J_null_mean, "J_null_mean_after": b.J_null_mean,
            "H_C_before": a.H_C, "H_C_after": b.H_C, "H_L_before": a.H_L, "H_L_after": b.H_L,
            "gap_neg_before_pp": a.gap_neg, "gap_neg_after_pp": b.gap_neg,
            "delta_gap_neg_pp": b.gap_neg - a.gap_neg,
            "nC_before": a.nC, "nC_after": b.nC, "nL_before": a.nL, "nL_after": b.nL,
            "status": support_status(min(a.nC, a.nL, b.nC, b.nL)),
        })
    sdf = pd.DataFrame(srows)
    save_csv(sdf, E3 / "E3_事件变化_结构_点估计.csv")

    print("event bootstrap 28d ...", flush=True)
    tbt, tnt, sbt, _ = event_bootstrap_tables(dev, wpoints, B=B_BOOT)
    tbt["q_BH"] = np.nan
    for ev, idx in tbt.groupby("event_id").groups.items():
        tbt.loc[idx, "q_BH"] = bh_q(tbt.loc[idx, "p_boot_two_sided"].to_numpy())
    save_csv(tbt, E3 / "E3_事件变化_主题_bootstrap.csv")
    save_csv(tnt, E3 / "E3_事件变化_用词倾向_bootstrap_long.csv")
    save_csv(sbt, E3 / "E3_事件变化_结构_bootstrap.csv")
    gap = build_tone_gap(dev, wpoints, B=B_BOOT)
    save_csv(gap, E3 / "E3_事件变化_用词倾向差距_bootstrap.csv")

    print("pre-trend ...", flush=True)
    pt, ps = pretrend_tables(dev, B=300)
    save_csv(pt, E3 / "E3_预趋势_主题.csv")
    save_csv(ps, E3 / "E3_预趋势_汇总.csv")

    print("placebo ...", flush=True)
    pdetail, psummary = placebo_tables(dev, min_n=100)
    save_csv(pdetail, E3 / "E3_安慰剂_明细.csv")
    save_csv(psummary, E3 / "E3_安慰剂_事件分位.csv")

    # event registry
    evs = load_events()
    evs["content_time_valid"] = False
    evs["background_covid"] = evs.event_id.isin(["2020-05-25", "2020-11-03", "2021-01-06", "2020-03-13", "2021-01-20", "2020-01-30"])
    evs.to_csv(E3 / "E3_事件清单.csv", index=False, encoding="utf-8-sig")
    json_dump({
        "primary_events": evs.loc[evs.role == "primary", "event_id"].tolist(),
        "background_events": evs.loc[evs.role == "background", "event_id"].tolist(),
        "primary_window_days": 28, "windows_sensitivity": [7, 14, 28, 56],
        "event_day": "belongs to post [e,e+w)",
        "bootstrap": "body-hash cluster bootstrap B=500 (28d primary/background); seed=20261221+event offset",
        "pretrend": "B=300, adjacent pre windows [-56,-28) vs [-28,0); flag if CI excludes 0 and |delta|>=1pp",
        "placebo": "same-year same-weekday pseudo anchors, exclude within 56d of any primary event, min n>=100 (fallback 30)",
        "content_time_valid": False,
        "causal_claim": "none; descriptive only",
    }, E3 / "E3_事件冻结说明.json")
    print("E3 done", round(time.time() - t0, 1), "sec", flush=True)
    print(sbt[["event_id", "delta_J_equal", "delta_J_raw", "delta_J_raw_ci_low", "delta_J_raw_ci_high"]].to_string(index=False), flush=True)
    print(gap[["event_id", "gap_neg_before_pp", "gap_neg_after_pp", "delta_gap_neg_pp", "ci_low", "ci_high"]].to_string(index=False), flush=True)
    print(psummary.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
