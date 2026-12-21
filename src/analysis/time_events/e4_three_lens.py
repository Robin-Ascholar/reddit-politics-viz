"""E4：A1 议题结构 × A2 用词倾向 × A3 固定探针词的跨模块联动（探索性）。"""

from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd

from a4lib import A3, E3, E4, json_dump, save_csv
from a4events import load_events


# 与 A3 e5_time.py 完全相同的 34 个固定解释性探针词（18 C-side, 16 L-side）
PROBES = {
    "C": ["china", "chinese", "coronavirus", "virus", "covid", "pandemic", "vaccine",
          "vaccination", "masks", "mandates", "dems", "floyd", "australia", "iran",
          "romney", "officers", "cruz", "reparations"],
    "L": ["sanders", "clinton", "bernie", "medicare", "vermont", "progressives",
          "progressive", "democratic", "income", "inequality", "hillary", "warren",
          "voters", "wealthy", "corporations", "tax"],
}


def cross_module_table():
    s = pd.read_csv(E3 / "E3_事件变化_结构_bootstrap.csv", encoding="utf-8-sig")
    g = pd.read_csv(E3 / "E3_事件变化_用词倾向差距_bootstrap.csv", encoding="utf-8-sig")
    t = pd.read_csv(E3 / "E3_事件变化_主题_bootstrap.csv", encoding="utf-8-sig")
    out = s.merge(g[["event_id", "gap_neg_before_pp", "gap_neg_after_pp", "delta_gap_neg_pp",
                     "ci_low", "ci_high", "abs_gap_before_pp", "abs_gap_after_pp",
                     "delta_abs_gap_pp", "abs_gap_ci_low", "abs_gap_ci_high"]].rename(
                         columns={"ci_low": "tone_ci_low", "ci_high": "tone_ci_high"}),
                   on="event_id", how="left", validate="one_to_one")

    # top significant-ish topic per event (largest |delta_pp|; report CI and whether excludes 0)
    top = []
    for ev, x in t.groupby("event_id", sort=False):
        x = x.assign(absd=x.delta_pp.abs()).sort_values("absd", ascending=False)
        r = x.iloc[0]
        top.append({"event_id": ev, "top_topic_id": r.topic_id, "top_topic_g": r.g,
                    "top_topic_delta_pp": r.delta_pp, "top_topic_ci_low": r.ci_low,
                    "top_topic_ci_high": r.ci_high,
                    "top_topic_ci_excludes_zero": bool((r.ci_low > 0) or (r.ci_high < 0))})
    out = out.merge(pd.DataFrame(top), on="event_id", how="left")

    topic_sig = []
    for _, r in out.iterrows():
        # 方向判定用 ΔJ_raw 的簇 bootstrap 区间；点估计同时给 ΔJ_equal。
        if r.delta_J_raw < 0 and r["delta_J_raw_ci_high"] < 0:
            ts = "converge"
        elif r.delta_J_raw > 0 and r["delta_J_raw_ci_low"] > 0:
            ts = "diverge"
        else:
            ts = "uncertain"
        # 用语词倾向差距的绝对值是否缩小/扩大来定义趋同/分化；避免把符号翻转误读。
        if r.abs_gap_ci_high < 0:
            tone = "gap_narrow"
        elif r.abs_gap_ci_low > 0:
            tone = "gap_widen"
        else:
            tone = "uncertain"
        if ts == "converge" and tone == "gap_narrow":
            label = "议题趋同 + 负面率差绝对值缩小"
        elif ts == "converge" and tone == "gap_widen":
            label = "议题趋同 + 负面率差绝对值扩大"
        elif ts == "diverge" and tone == "gap_narrow":
            label = "议题分化 + 负面率差绝对值缩小"
        elif ts == "diverge" and tone == "gap_widen":
            label = "议题分化 + 负面率差绝对值扩大"
        else:
            label = "未确认"
        topic_sig.append(ts); out.loc[_, "topic_signal"] = ts; out.loc[_, "tone_signal"] = tone; out.loc[_, "joint_label"] = label
    out["topic_signal"] = topic_sig
    save_csv(out, E4 / "E4_三镜头_事件一致性.csv")
    return out


def probe_tables():
    sys.path.insert(0, str(A3))
    from a3lib import PRIOR_PRIMARY, WEB_CHROME, load_matrix, wlo, wlo_variance
    from a3analysis import Corpus

    t0 = time.time()
    c = Corpus(*load_matrix())
    meta = c.meta
    dev = meta["split"].ne("test").to_numpy()
    print("A3 corpus loaded", round(time.time() - t0, 1), "sec", flush=True)
    picks = [(t, side, rank + 1) for side in ("C", "L") for rank, t in enumerate(PROBES[side])]
    wj = {w: j for j, w in enumerate(c.vocab)}
    evs = load_events(); evs = evs[evs.role.isin(["primary", "background"])].reset_index(drop=True)
    rows = []
    for ei, e in enumerate(evs.itertuples(index=False)):
        ev_ts = pd.Timestamp(e.event_id, tz="UTC")
        for phase, start, end in [
            ("pre", ev_ts - pd.Timedelta(days=28), ev_ts),
            ("post", ev_ts, ev_ts + pd.Timedelta(days=28)),
        ]:
            m = dev & (meta["time"].to_numpy() >= start.timestamp()) & (meta["time"].to_numpy() < end.timestamp())
            wc = c.weights("C", m); wl = c.weights("L", m)
            v = c.weighted_primary(wc, wl)
            d, a = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY)
            z = d / np.sqrt(wlo_variance(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY, a))
            for term, side, rank in picks:
                j = wj[term]
                ok = bool(
                    v["n_cw"][j] >= 20 and v["n_lw"][j] >= 20
                    and v["n_cw"][j] / max(v["m_c"], 1) >= 0.0005
                    and v["n_lw"][j] / max(v["m_l"], 1) >= 0.0005
                    and term not in WEB_CHROME
                )
                rows.append({
                    "event_id": e.event_id, "label": e.label, "role": e.role,
                    "width_days": 28, "phase": phase, "term": term, "R0_side": side, "probe_rank": rank,
                    "C_bodies": int(v["m_c"]), "L_bodies": int(v["m_l"]),
                    "n_cw": int(v["n_cw"][j]), "n_lw": int(v["n_lw"][j]),
                    "prev_C": v["n_cw"][j] / max(v["m_c"], 1), "prev_L": v["n_lw"][j] / max(v["m_l"], 1),
                    "delta": float(d[j]) if ok else np.nan,
                    "z_analytic": float(z[j]) if ok else np.nan,
                    "eligible": ok,
                })
    long = pd.DataFrame(rows)
    save_csv(long, E4 / "E4_事件探针词_长表.csv")
    # wide pre/post change for terms eligible in both phases
    a = long[long.phase == "pre"].set_index(["event_id", "term"])
    b = long[long.phase == "post"].set_index(["event_id", "term"])
    wide = a[["label", "role", "R0_side", "probe_rank", "delta", "z_analytic", "prev_C", "prev_L", "n_cw", "n_lw", "eligible"]].rename(
        columns={"delta": "delta_before", "z_analytic": "z_before", "prev_C": "prev_C_before", "prev_L": "prev_L_before",
                 "n_cw": "n_cw_before", "n_lw": "n_lw_before", "eligible": "eligible_before"}
    ).join(
        b[["delta", "z_analytic", "prev_C", "prev_L", "n_cw", "n_lw", "eligible"]].rename(
            columns={"delta": "delta_after", "z_analytic": "z_after", "prev_C": "prev_C_after", "prev_L": "prev_L_after",
                     "n_cw": "n_cw_after", "n_lw": "n_lw_after", "eligible": "eligible_after"}
        ), how="left"
    ).reset_index()
    wide["eligible_both"] = wide.eligible_before.fillna(False) & wide.eligible_after.fillna(False)
    wide["delta_change"] = np.where(wide.eligible_both, wide.delta_after - wide.delta_before, np.nan)
    wide["direction_before"] = np.where(wide.delta_before > 0, "C", np.where(wide.delta_before < 0, "L", ""))
    wide["direction_after"] = np.where(wide.delta_after > 0, "C", np.where(wide.delta_after < 0, "L", ""))
    wide["direction_changed"] = wide.eligible_both & (wide.direction_before != wide.direction_after)
    save_csv(wide, E4 / "E4_事件探针词_前后变化.csv")
    # summary per event: eligible count, direction change count, mean delta change, missing
    summ = []
    for ev, x in wide.groupby("event_id", sort=False):
        ok = x[x.eligible_both]
        summ.append({
            "event_id": ev, "label": x.label.iloc[0], "role": x.role.iloc[0],
            "n_probes": int(len(x)), "n_eligible_before": int(x.eligible_before.fillna(False).sum()),
            "n_eligible_after": int(x.eligible_after.fillna(False).sum()),
            "n_eligible_both": int(len(ok)),
            "n_direction_changed": int(ok.direction_changed.sum()),
            "mean_abs_delta_change": float(ok.delta_change.abs().mean()) if len(ok) else np.nan,
            "n_delta_change_positive_C": int((ok.delta_change > 0).sum()),
            "n_delta_change_negative_L": int((ok.delta_change < 0).sum()),
            "interpretation": "exploratory fixed-probe direction only; no per-event top-term ranking",
        })
    s = pd.DataFrame(summ)
    save_csv(s, E4 / "E4_事件探针词_汇总.csv")
    return s


def main():
    t0 = time.time()
    print("cross module ...", flush=True)
    cm = cross_module_table()
    print(cm[["event_id", "delta_J_equal", "delta_gap_neg_pp", "joint_label"]].to_string(index=False), flush=True)
    print("probes ...", flush=True)
    ps = probe_tables()
    print(ps.to_string(index=False), flush=True)
    json_dump({
        "modules": ["A1 continuous topic weights", "A2 VADER lexicon word tone", "A3 WLO-DP fixed probes"],
        "primary_JSD": "A1 continuous-weight J_equal; A2 hit-count JSD not mixed",
        "tone": "negative rate gap C-L in pp from A2 official sentiment; delta with hash-cluster bootstrap CI",
        "word_probe": "A3 e5_time 34 fixed probe words, canonical group-body text, support n>=20 per side and prev>=0.05% per phase; exploratory only",
        "classification": "uncertain if CI includes 0 or support insufficient; no causal interpretation",
        "content_time_valid": False,
    }, E4 / "E4_说明.json")
    print("E4 done", round(time.time() - t0, 1), "sec", flush=True)


if __name__ == "__main__":
    main()
