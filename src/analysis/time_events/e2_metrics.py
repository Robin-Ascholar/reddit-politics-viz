"""E2：变化指标比较与相对变化率分母保护实验。"""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from a4lib import (
    E2, MIN_N_EXPLORE, REL_MIN_BASELINE_N, REL_MIN_BASELINE_SHARE_PP,
    SEED, TIDS, json_dump, load_shares, save_csv, support_status,
)
from a4events import add_window_masks, build_event_topic_points, load_events


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if (a | b) else np.nan


def main():
    t0 = time.time()
    df = load_shares(); dev = df[df.is_dev].copy()
    evs = load_events()
    pt = build_event_topic_points(dev, widths=(7, 14, 28, 56), roles=("primary", "background"))
    save_csv(pt, E2 / "E2_事件主题份额_点估计.csv")
    pre = pt[pt.period == "pre"].copy()
    post = pt[pt.period == "post"].copy()
    key = ["event_id", "label", "role", "width_days", "g", "topic_id"]
    pre = pre.rename(columns={"share": "share_before", "n_shares": "n_before", "n_weighted": "n_weighted_before"})
    post = post.rename(columns={"share": "share_after", "n_shares": "n_after", "n_weighted": "n_weighted_after"})
    m = pre[key + ["share_before", "n_before", "n_weighted_before"]].merge(
        post[key + ["share_after", "n_after", "n_weighted_after"]], on=key, how="outer", validate="one_to_one")
    m["delta_pp"] = (m["share_after"] - m["share_before"]) * 100
    m["rel_pct_raw"] = np.where(m["share_before"] > 0, (m["share_after"] / m["share_before"] - 1) * 100, np.nan)
    m["log_ratio"] = np.where((m["share_before"] > 0) & (m["share_after"] > 0), np.log(m["share_after"] / m["share_before"]), np.nan)
    m["window_support"] = [support_status(x) for x in np.minimum(m.n_before, m.n_after)]
    m["rel_allowed"] = (
        (np.minimum(m.n_before, m.n_after) >= REL_MIN_BASELINE_N)
        & (m.share_before * 100 >= REL_MIN_BASELINE_SHARE_PP)
        & (m.share_before > 0) & (m.share_after > 0)
    )
    m["rel_pct"] = np.where(m.rel_allowed, m.rel_pct_raw, np.nan)
    m["rel_reason"] = np.where(m.rel_allowed, "", np.where(m.share_before <= 0, "zero_baseline", "baseline_too_small"))
    save_csv(m, E2 / "E2_指标对比_事件主题.csv")

    # 活动量指标 M0：原始分享计数相对变化率，仅作 V1 活动量，不用于 C/L 议题份额比较
    rows = []
    for e in evs[evs.role.isin(["primary", "background"])].itertuples(index=False):
        for w in (7, 14, 28, 56):
            pre_m, post_m = add_window_masks(dev, e.event_id, w)
            for g in "CL":
                nb = int((pre_m & (dev.g == g)).sum()); na = int((post_m & (dev.g == g)).sum())
                rows.append({
                    "event_id": e.event_id, "label": e.label, "role": e.role, "width_days": w, "g": g,
                    "n_before": nb, "n_after": na, "delta_count": na - nb,
                    "rel_count_pct_raw": ((na / nb - 1) * 100) if nb > 0 else np.nan,
                    "rel_allowed": bool(nb >= REL_MIN_BASELINE_N and na > 0),
                    "rel_count_pct": ((na / nb - 1) * 100) if (nb >= REL_MIN_BASELINE_N and na > 0) else np.nan,
                    "window_support": support_status(min(nb, na)),
                })
    vol = pd.DataFrame(rows)
    save_csv(vol, E2 / "E2_活动量_事件变化.csv")

    # 排序对比：|Δpp| vs |raw R%| 在 28 天主窗口（primary+background）
    summ = []
    main28 = m[(m.width_days == 28) & m.role.isin(["primary", "background"])].copy()
    for ev, x in main28.groupby("event_id", sort=False):
        x = x.copy()
        x["abs_pp"] = x.delta_pp.abs(); x["abs_rel"] = x.rel_pct_raw.abs()
        ok = x.dropna(subset=["abs_pp", "abs_rel"])
        rho = spearmanr(ok.abs_pp, ok.abs_rel).statistic if len(ok) > 2 else np.nan
        top_pp = ok.nlargest(10, "abs_pp").index
        top_rel = ok.nlargest(10, "abs_rel").index
        top_rel_low = ok.loc[top_rel]
        summ.append({
            "event_id": ev, "label": x.label.iloc[0], "role": x.role.iloc[0],
            "n_cells": int(len(ok)),
            "spearman_abs_pp_vs_abs_rel_raw": float(rho),
            "top10_jaccard_pp_vs_rel": float(jaccard(top_pp, top_rel)),
            "top10_rel_not_allowed_count": int((~top_rel_low.rel_allowed).sum()),
            "rel_allowed_fraction": float(x.rel_allowed.mean()),
            "top_rel_lowbase_examples": "; ".join(
                f"{r.g}-{r.topic_id}:{r.rel_pct_raw:.1f}% (base {r.share_before*100:.2f}pp)" for _, r in
                top_rel_low[~top_rel_low.rel_allowed].head(3).iterrows()),
        })
    summ = pd.DataFrame(summ)
    save_csv(summ, E2 / "E2_指标排序对比.csv")

    # risk examples: largest raw relative change among disallowed cells in primary 28d
    risk = main28[~main28.rel_allowed].copy()
    risk["abs_rel"] = risk.rel_pct_raw.abs()
    risk = risk.sort_values("abs_rel", ascending=False).head(20)
    save_csv(risk, E2 / "E2_相对变化率_风险示例.csv")

    frozen = {
        "primary_agenda_metric": "delta_pp = 100*(share_after-share_before), with body-hash cluster bootstrap CI",
        "secondary_metric": "rel_pct = 100*(share_after/share_before-1), only shown when min(n_before,n_after)>=100 and share_before>=2pp; otherwise null",
        "rel_min_baseline_n": REL_MIN_BASELINE_N,
        "rel_min_baseline_share_pp": REL_MIN_BASELINE_SHARE_PP,
        "ranking_rule": "rank and summarize by |delta_pp|, never by relative %",
        "log_ratio": "appendix only, not default",
        "activity_metric": "raw share counts n and relative count change only if n_before>=100; event-day count never enters equal-window relative rate",
        "JSD_metric": "A1 continuous weights J_equal primary; A2 hit-count JSD is not comparable",
        "decision": "M1 delta_pp + J_equal primary; M2 relative rate guarded companion; M0 only for activity volume",
        "frozen_before_formal_events": True,
    }
    json_dump(frozen, E2 / "E2_冻结口径.json")
    print(summ.to_string(index=False), flush=True)
    print("E2 done", round(time.time() - t0, 1), "sec", flush=True)


if __name__ == "__main__":
    main()
