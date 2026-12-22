"""E5：正文单位、来源构成、窗口/锚点、bootstrap 种子稳健性。"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from a4lib import E2, E3, E5, SEED, TIDS, json_dump, load_shares, save_csv, support_status
from a4events import add_window_masks, load_events, tone_counts
from e3_events import bootstrap_two_phases, simple_stats


def weighted_block(x: pd.DataFrame, wcol: str | None = None):
    """Weighted topic shares and tone rates for one event phase."""
    out = {}
    for g in "CL":
        xg = x[x.g == g]
        if wcol is None:
            w = np.ones(len(xg), dtype=float)
        else:
            w = xg[wcol].to_numpy(dtype=float)
        ret = xg["retained"].to_numpy(dtype=float)
        W = xg[TIDS].to_numpy(dtype=float)
        den = float(np.sum(w * ret))
        p = np.sum(w[:, None] * W, axis=0) / den if den > 0 else np.full(len(TIDS), np.nan)
        sent = xg["sentiment"].to_numpy(dtype=object)
        valid = pd.notna(sent); neg = sent == "negative"
        wv = float(w[valid].sum())
        neg_rate = float(w[neg].sum() / wv * 100.0) if wv > 0 else np.nan
        kish = float((w.sum() ** 2) / np.square(w).sum()) if np.square(w).sum() > 0 else np.nan
        out[g] = dict(p=p, neg_rate=neg_rate, n=int(len(xg)), n_valid=int(valid.sum()),
                      kish=kish, n_sources=int(xg.source.nunique()) if len(xg) else 0)
    return out


def event_variants(dev: pd.DataFrame, dedup: pd.DataFrame, common_src: set, top_src: dict, e, w: int = 28):
    """Return dict variant -> (pre_frame, post_frame, weightcol or None, family, sample_meta)."""
    pre, post = add_window_masks(dev, e.event_id, w)
    xpre = dev[pre].copy(); xpost = dev[post].copy()
    out = {
        "natural": (xpre, xpost, None, "base"),
        "body_earliest": None, "window_dedup": None, "share_count": None,
        "common_only": None, "source_balanced": None, "leave_top_source": None,
    }
    dpre_m, dpost_m = add_window_masks(dedup, e.event_id, w)
    dpre = dedup[dpre_m].copy(); dpost = dedup[dpost_m].copy()
    out["body_earliest"] = (dpre, dpost, None, "body")
    out["window_dedup"] = (
        xpre.sort_values(["g", "hash", "date", "time", "idx"]).drop_duplicates(["g", "hash"], keep="first"),
        xpost.sort_values(["g", "hash", "date", "time", "idx"]).drop_duplicates(["g", "hash"], keep="first"),
        None, "body",
    )
    # share_count weighting on earliest body: assign each body its total group share count to earliest date
    sc = dedup["g"].astype(str) + "\x1f" + dedup["hash"].astype(str)
    counts = dev.assign(_k=dev["g"].astype(str) + "\x1f" + dev["hash"].astype(str)).groupby("_k").size()
    for x in (dpre, dpost):
        x["_w"] = _key(x).map(counts).astype(float).to_numpy()
    out["share_count"] = (dpre.copy(), dpost.copy(), "_w", "body")
    # source variants
    for x in (xpre, xpost):
        x["_w"] = 1.0
    out["common_only"] = (xpre[xpre.source.isin(common_src)].copy(), xpost[xpost.source.isin(common_src)].copy(), None, "source")
    # fixed source set across all four group-phase cells; equal total weight per source within each group-phase
    cell_sources = []
    for x in (xpre, xpost):
        for g in "CL":
            cell_sources.append(set(x.loc[x.g == g, "source"]))
    elig_src = set(common_src)
    for s in cell_sources:
        elig_src &= s
    src_pre = xpre[xpre.source.isin(elig_src)].copy()
    src_post = xpost[xpost.source.isin(elig_src)].copy()
    for x in (src_pre, src_post):
        if len(x):
            cnt = x.groupby(["g", "source"])["docId"].transform("size")
            x["_w"] = 1.0 / cnt.to_numpy(dtype=float)
    out["source_balanced"] = (src_pre, src_post, "_w", "source")
    # leave each group's overall top source out
    out["leave_top_source"] = (
        xpre[~((xpre.g == "C") & (xpre.source == top_src["C"]) | (xpre.g == "L") & (xpre.source == top_src["L"]))].copy(),
        xpost[~((xpost.g == "C") & (xpost.source == top_src["C"]) | (xpost.g == "L") & (xpost.source == top_src["L"]))].copy(),
        None, "source",
    )
    return out, len(elig_src)


def _key(x):
    return x["g"].astype(str) + "\x1f" + x["hash"].astype(str)


def main():
    t0 = time.time()
    df = load_shares(); dev = df[df.is_dev].copy()
    evs = load_events(); use = evs[evs.role.isin(["primary", "background"])].reset_index(drop=True)
    prim = evs[evs.role == "primary"].reset_index(drop=True)

    # global source definitions on non-test
    src_n = dev.groupby(["source", "g"])["hash"].nunique().unstack(fill_value=0)
    common_src = set(src_n.index[(src_n.get("C", 0) >= 20) & (src_n.get("L", 0) >= 20)])
    top_src = {g: dev.loc[dev.g == g].source.value_counts().idxmax() for g in "CL"}
    print("common_src", len(common_src), "top_src", top_src, flush=True)
    # earliest canonical body per group-hash
    dedup = dev.sort_values(["g", "hash", "date", "time", "idx"]).drop_duplicates(["g", "hash"], keep="first").reset_index(drop=True)

    topic_rows = []; trow = []; sample_rows = []; summ = []
    for e in use.itertuples(index=False):
        variants, eligible_src_n = event_variants(dev, dedup, common_src, top_src, e, 28)
        # natural topic delta for comparisons
        nat = weighted_block(variants["natural"][0]); nat2 = weighted_block(variants["natural"][1])
        nat_delta = {}
        for g in "CL":
            for k, t in enumerate(TIDS):
                nat_delta[(g, t)] = (nat2[g]["p"][k] - nat[g]["p"][k]) * 100
        nat_gap = nat["C"]["neg_rate"] - nat["L"]["neg_rate"]
        nat_gap2 = nat2["C"]["neg_rate"] - nat2["L"]["neg_rate"]
        for variant, (xp, xq, wc, family) in variants.items():
            a = weighted_block(xp, wc); b = weighted_block(xq, wc)
            vals = []
            for g in "CL":
                for k, t in enumerate(TIDS):
                    d = (b[g]["p"][k] - a[g]["p"][k]) * 100
                    vals.append(d)
                    topic_rows.append({
                        "event_id": e.event_id, "label": e.label, "role": e.role,
                        "family": family, "variant": variant, "g": g, "topic_id": t,
                        "share_before": a[g]["p"][k], "share_after": b[g]["p"][k], "delta_pp": d,
                    })
            vals = np.asarray(vals, dtype=float)
            base = np.asarray([nat_delta[(g, t)] for g in "CL" for t in TIDS], dtype=float)
            ok = np.isfinite(vals) & np.isfinite(base)
            rho = float(spearmanr(base[ok], vals[ok]).statistic) if ok.sum() > 2 else np.nan
            summ.append({
                "event_id": e.event_id, "label": e.label, "family": family, "variant": variant,
                "n_cells": int(ok.sum()), "n_same_sign": int((np.sign(base[ok]) == np.sign(vals[ok])).sum()),
                "n_direction_reversal": int((np.sign(base[ok]) * np.sign(vals[ok]) < 0).sum()),
                "spearman_vs_natural": rho,
                "max_abs_diff_pp": float(np.nanmax(np.abs(vals - base))) if ok.any() else np.nan,
                "mean_abs_diff_pp": float(np.nanmean(np.abs(vals - base))) if ok.any() else np.nan,
                "eligible_source_count": int(eligible_src_n) if variant == "source_balanced" else np.nan,
            })
            for g in "CL":
                gap = ((b["C"]["neg_rate"] - b["L"]["neg_rate"]) - (a["C"]["neg_rate"] - a["L"]["neg_rate"]))
                for ph, blk in [("before", a), ("after", b)]:
                    pass
            gap_before = a["C"]["neg_rate"] - a["L"]["neg_rate"]
            gap_after = b["C"]["neg_rate"] - b["L"]["neg_rate"]
            trow.append({
                "event_id": e.event_id, "label": e.label, "role": e.role, "family": family, "variant": variant,
                "gap_neg_before_pp": gap_before, "gap_neg_after_pp": gap_after,
                "delta_gap_neg_pp": gap_after - gap_before,
                "neg_rate_C_before": a["C"]["neg_rate"], "neg_rate_C_after": b["C"]["neg_rate"],
                "neg_rate_L_before": a["L"]["neg_rate"], "neg_rate_L_after": b["L"]["neg_rate"],
                "status": support_status(min(a["C"]["n"], a["L"]["n"], b["C"]["n"], b["L"]["n"])),
            })
            for g in "CL":
                for ph, blk in [("before", a), ("after", b)]:
                    sample_rows.append({
                        "event_id": e.event_id, "label": e.label, "family": family, "variant": variant,
                        "g": g, "phase": ph, "n_shares": blk[g]["n"], "n_valid_sentiment": blk[g]["n_valid"],
                        "n_sources": blk[g]["n_sources"], "kish_effective_n": blk[g]["kish"],
                    })
        print("variant event", e.event_id, "done; balanced sources", eligible_src_n, flush=True)
    topic_df = pd.DataFrame(topic_rows); tone_df = pd.DataFrame(trow); sample_df = pd.DataFrame(sample_rows); summ_df = pd.DataFrame(summ)
    save_csv(topic_df, E5 / "E5_稳健性_主题.csv")
    save_csv(tone_df, E5 / "E5_稳健性_用词倾向.csv")
    save_csv(sample_df, E5 / "E5_稳健性_样本.csv")
    save_csv(summ_df, E5 / "E5_稳健性_汇总.csv")
    save_csv(sample_df[sample_df.variant == "source_balanced"], E5 / "E5_来源平衡_有效样本.csv")

    # window sensitivity summary from point tables
    m = pd.read_csv(E2 / "E2_指标对比_事件主题.csv", encoding="utf-8-sig")
    m = m[m.role == "primary"]
    wrows = []
    for ev in prim.event_id:
        x28 = m[(m.event_id == ev) & (m.width_days == 28)].set_index(["g", "topic_id"]).delta_pp
        for w in (7, 14, 28, 56):
            xw = m[(m.event_id == ev) & (m.width_days == w)].set_index(["g", "topic_id"]).delta_pp.reindex(x28.index)
            ok = np.isfinite(xw) & np.isfinite(x28)
            wrows.append({
                "event_id": ev, "width_days": w, "n_cells": int(ok.sum()),
                "n_same_sign_vs_28": int((np.sign(xw[ok]) == np.sign(x28[ok])).sum()),
                "n_direction_reversal_vs_28": int((np.sign(xw[ok]) * np.sign(x28[ok]) < 0).sum()),
                "spearman_vs_28": float(spearmanr(x28[ok], xw[ok]).statistic) if ok.sum() > 2 else np.nan,
                "max_abs_diff_pp_vs_28": float(np.nanmax(np.abs(xw[ok] - x28[ok]))) if ok.any() else np.nan,
            })
    save_csv(pd.DataFrame(wrows), E5 / "E5_窗口敏感性_主题.csv")
    st = pd.read_csv(E3 / "E3_事件变化_结构_点估计.csv", encoding="utf-8-sig")
    save_csv(st[st.role == "primary"], E5 / "E5_窗口敏感性_结构.csv")
    wp = pd.read_csv(E3 / "E3_事件窗口_点估计.csv", encoding="utf-8-sig")
    wp = wp[wp.role == "primary"]
    piv = wp.pivot_table(index=["event_id", "label", "width_days"], columns="period", values="gap_neg").reset_index()
    piv["delta_gap_neg_pp"] = piv["post"] - piv["pre"]
    save_csv(piv, E5 / "E5_窗口敏感性_用词倾向.csv")

    # anchor +/-1 day sensitivity
    arows = []
    for e in prim.itertuples(index=False):
        base = pd.Timestamp(e.event_id)
        for sh in (-1, 0, 1):
            stt = simple_stats(dev, (base + pd.Timedelta(days=sh)).strftime("%Y-%m-%d"), 28)
            arows.append({"event_id": e.event_id, "label": e.label, "anchor_shift_days": sh,
                          "anchor_date": (base + pd.Timedelta(days=sh)).strftime("%Y-%m-%d"), **stt})
    save_csv(pd.DataFrame(arows), E5 / "E5_锚点敏感性.csv")

    # bootstrap seed stability: second independent seed, B=200, compare topic delta SE/CI direction
    tbt = pd.read_csv(E3 / "E3_事件变化_主题_bootstrap.csv", encoding="utf-8-sig")
    srows = []
    for ei, e in enumerate(prim.itertuples(index=False)):
        pre, post = add_window_masks(dev, e.event_id, 28)
        r = bootstrap_two_phases(dev, pre, post, 200, SEED + 77001 + ei * 1009)
        rows = []
        for g in "CL":
            for k, t in enumerate(TIDS):
                db = (r[f"p_boot_after_{g}"][:, k] - r[f"p_boot_before_{g}"][:, k]) * 100
                se = float(np.std(db, ddof=1))
                lo, hi = np.percentile(db, [2.5, 97.5])
                p = tbt[(tbt.event_id == e.event_id) & (tbt.g == g) & (tbt.topic_id == t)].iloc[0]
                rows.append({"se_alt": se, "se_main": p.boot_se, "ci_sign_alt": int((lo > 0) or (hi < 0)), "ci_sign_main": int((p.ci_low > 0) or (p.ci_high < 0))})
        z = pd.DataFrame(rows)
        srows.append({
            "event_id": e.event_id, "label": e.label, "n_cells": len(z), "B_alt": 200,
            "spearman_boot_se": float(spearmanr(z.se_main, z.se_alt).statistic),
            "median_rel_diff_se": float(np.median(np.abs(z.se_alt - z.se_main) / z.se_main)),
            "max_rel_diff_se": float(np.max(np.abs(z.se_alt - z.se_main) / z.se_main)),
            "ci_exclusion_agreement": float((z.ci_sign_alt == z.ci_sign_main).mean()),
        })
    save_csv(pd.DataFrame(srows), E5 / "E5_自助法种子稳定性.csv")

    json_dump({
        "source_common_definition": "sources with >=20 unique bodies in each community over non-test; source-balanced variant uses sources present in all four group-phase cells and equal total weight per source within group-phase",
        "top_source": {k: str(v) for k, v in top_src.items()},
        "common_source_count": len(common_src),
        "variants_body": ["natural", "body_earliest", "window_dedup", "share_count"],
        "variants_source": ["natural", "common_only", "source_balanced", "leave_top_source"],
        "window_sensitivity": [7, 14, 28, 56],
        "anchor_sensitivity_days": [-1, 0, 1],
        "seed_main": SEED, "seed_alt_offset": 77001,
        "note": "Weighted variants change the target population and effective sample size; non-reversal or attenuation is reported, not hidden. No causal inference.",
    }, E5 / "E5_稳健性说明.json")
    print(summ_df[summ_df.variant != "natural"].to_string(index=False), flush=True)
    print(pd.DataFrame(srows).to_string(index=False), flush=True)
    print("E5 done", round(time.time() - t0, 1), "sec", flush=True)


if __name__ == "__main__":
    main()
