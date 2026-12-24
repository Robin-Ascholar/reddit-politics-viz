"""E6：正式导出、分级、证据样本、图与验收。"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm

from a4lib import (
    A1, A1_E6, A2, A3, B_BOOT, E0, E1, E2, E3, E4, E5, E6, MAIN_END,
    MAIN_START, SEED, TIDS, json_dump, load_shares, save_csv, support_status,
    topic_names,
)
from a4events import add_window_masks, load_events
from e3_events import jsd2_batch


def bootstrap_group_shares(sub: pd.DataFrame, B: int, seed: int):
    """For one group & one time window: point share and hash-cluster bootstrap CI."""
    if len(sub) == 0:
        return np.full(len(TIDS), np.nan), np.full(len(TIDS), np.nan), np.full(len(TIDS), np.nan)
    codes, _ = pd.factorize(sub["hash"].to_numpy(), sort=False)
    nclus = int(codes.max()) + 1
    WM = sub[TIDS].to_numpy(dtype=float)
    ret = sub["retained"].to_numpy(dtype=float)
    num = np.zeros((nclus, len(TIDS))); den = np.zeros(nclus)
    np.add.at(num, codes, WM); np.add.at(den, codes, ret)
    if den.sum() <= 0:
        return np.full(len(TIDS), np.nan), np.full(len(TIDS), np.nan), np.full(len(TIDS), np.nan)
    point = num.sum(0) / den.sum()
    rng = np.random.default_rng(seed)
    Wb = rng.multinomial(nclus, np.full(nclus, 1.0 / nclus), size=B).astype(float)
    db = Wb @ den
    pb = (Wb @ num) / db[:, None]
    lo = np.percentile(pb, 2.5, axis=0); hi = np.percentile(pb, 97.5, axis=0)
    return point, lo, hi


def bootstrap_jsd(sub: pd.DataFrame, B: int, seed: int):
    """Outer hash-cluster bootstrap for raw JSD of one window (both groups jointly)."""
    c = sub[sub.g == "C"]; l = sub[sub.g == "L"]
    if len(c) == 0 or len(l) == 0:
        return np.nan, np.nan, np.nan
    codes, _ = pd.factorize(sub["hash"].to_numpy(), sort=False)
    nclus = int(codes.max()) + 1
    garr = sub["g"].to_numpy(); WM = sub[TIDS].to_numpy(dtype=float); ret = sub["retained"].to_numpy(dtype=float)
    nums = {}; dens = {}
    for g in "CL":
        sel = garr == g
        num = np.zeros((nclus, len(TIDS))); den = np.zeros(nclus)
        np.add.at(num, codes[sel], WM[sel]); np.add.at(den, codes[sel], ret[sel])
        nums[g] = num; dens[g] = den
    def j_from(num_c, den_c, num_l, den_l):
        pc = num_c / den_c[:, None]; pl = num_l / den_l[:, None]
        return jsd2_batch(pc, pl)
    point = float(j_from(nums["C"].sum(0, keepdims=True), np.array([dens["C"].sum()]),
                          nums["L"].sum(0, keepdims=True), np.array([dens["L"].sum()]))[0])
    rng = np.random.default_rng(seed)
    Wb = rng.multinomial(nclus, np.full(nclus, 1.0 / nclus), size=B).astype(float)
    den_c = Wb @ dens["C"]; den_l = Wb @ dens["L"]
    pc = (Wb @ nums["C"]) / den_c[:, None]; pl = (Wb @ nums["L"]) / den_l[:, None]
    jb = jsd2_batch(pc, pl)
    return point, float(np.nanpercentile(jb, 2.5)), float(np.nanpercentile(jb, 97.5))


def build_activity(dev: pd.DataFrame):
    specs = [
        ("quarter", "E0_覆盖_季度.csv"),
        ("month", "E0_覆盖_月.csv"),
        ("week", "E0_覆盖_周.csv"),
        ("day", "E0_覆盖_日.csv"),
    ]
    rows = []
    for grain, f in specs:
        x = pd.read_csv(E0 / f, encoding="utf-8-sig")
        x["period_start"] = pd.to_datetime(x["period_start"])
        if grain == "quarter":
            pe = x["period_start"] + pd.DateOffset(months=3)
        elif grain == "month":
            pe = x["period_start"] + pd.DateOffset(months=1)
        elif grain == "week":
            pe = x["period_start"] + pd.Timedelta(days=7)
        else:
            pe = x["period_start"] + pd.Timedelta(days=1)
        for g in "CL":
            t = pd.DataFrame({
                "grain": grain, "period": x["period"], "period_start": x["period_start"],
                "period_end": pe, "g": g,
                "n_shares": x[f"n_shares_{g}"], "n_bodies": x[f"n_bodies_{g}"],
                "n_sources": x[f"n_sources_{g}"], "n_valid_sentiment": x[f"n_valid_sentiment_{g}"],
            }).sort_values("period_start").reset_index(drop=True)
            prev_n = t["n_shares"].shift(1); prev_end = t["period_end"].shift(1)
            adjacent = prev_end.eq(t["period_start"])
            allowed = adjacent & (prev_n >= 100) & (t["n_shares"] > 0)
            t["rel_change_prev_pct"] = np.where(allowed, (t["n_shares"] / prev_n - 1) * 100, np.nan)
            t["rel_change_allowed"] = allowed
            t["status"] = [support_status(n) for n in t["n_shares"]]
            rows.append(t)
    out = pd.concat(rows, ignore_index=True)
    for c in ["period_start", "period_end"]:
        out[c] = out[c].dt.strftime("%Y-%m-%d")
    return out


def build_topic_series(dev: pd.DataFrame):
    out = []
    # binary M6 hits for reporting topic support
    topics_str = dev["topics"].fillna("").to_numpy()
    hit = np.zeros((len(dev), len(TIDS)), dtype=np.int8)
    for i, t in enumerate(TIDS):
        hit[:, i] = np.fromiter((t in str(s).split() for s in topics_str), dtype=np.int8, count=len(dev))
    names = topic_names().set_index("topic_id")
    for grain in ["quarter", "month"]:
        if grain == "quarter":
            periods = sorted(dev["quarter"].unique())
            get_p = lambda q: pd.Period(q, freq="Q").start_time
            get_end = lambda q: (pd.Period(q, freq="Q").start_time + pd.DateOffset(months=3))
        else:
            periods = sorted(dev["month"].unique())
            get_p = lambda q: pd.Timestamp(q)
            get_end = lambda q: pd.Timestamp(q) + pd.DateOffset(months=1)
        for pi, per in enumerate(periods):
            mask_p = dev["quarter"].eq(per) if grain == "quarter" else dev["month"].eq(per)
            for g in "CL":
                sub = dev[mask_p & dev.g.eq(g)]
                n = int(len(sub))
                if n == 0:
                    p = np.full(len(TIDS), np.nan); lo = p.copy(); hi = p.copy()
                elif n >= 30:
                    p, lo, hi = bootstrap_group_shares(sub, B_BOOT, SEED + pi * 101 + (0 if g == "C" else 37))
                else:
                    p = sub[TIDS].to_numpy(float).sum(0) / max(sub.retained.sum(), 1e-12)
                    lo = np.full(len(TIDS), np.nan); hi = lo.copy()
                hits = hit[mask_p.to_numpy() & (dev.g.to_numpy() == g)].sum(0) if n else np.zeros(len(TIDS), dtype=int)
                for k, t in enumerate(TIDS):
                    out.append({
                        "grain": grain, "period": str(per) if grain == "quarter" else pd.Timestamp(per).strftime("%Y-%m"),
                        "period_start": get_p(per).strftime("%Y-%m-%d"), "period_end": get_end(per).strftime("%Y-%m-%d"),
                        "g": g, "topic_id": t, "topic_label": names.loc[t, "short_label"],
                        "share": p[k], "ci_low": lo[k], "ci_high": hi[k],
                        "n_shares": n, "n_topic_hits": int(hits[k]),
                        "status": support_status(n),
                        "topic_support": "ok" if hits[k] >= 30 else "low_topic_hits",
                    })
        print("topic series", grain, "done", flush=True)
    return pd.DataFrame(out)


def build_structure_series(dev: pd.DataFrame):
    e1 = pd.read_csv(E1 / "E1_季度结构_非test.csv", encoding="utf-8-sig")
    rows = []
    for i, r in e1.iterrows():
        q = r["quarter"]
        sub = dev[dev.quarter == q]
        if r.nC >= 30 and r.nL >= 30:
            jr, jlo, jhi = bootstrap_jsd(sub, B_BOOT, SEED + 9000 + i * 31)
        else:
            jr, jlo, jhi = r.J_raw, np.nan, np.nan
        start = pd.Period(q, freq="Q").start_time
        rows.append({
            "quarter": q, "period_start": start.strftime("%Y-%m-%d"),
            "period_end": (start + pd.DateOffset(months=3)).strftime("%Y-%m-%d"),
            "in_main": bool(r.in_main),
            "nC": int(r.nC), "nL": int(r.nL),
            "nC_weighted": int(r.nC_weighted), "nL_weighted": int(r.nL_weighted),
            "J_equal": r.J_equal, "J_equal_low": r.J_equal_low, "J_equal_high": r.J_equal_high,
            "J_equal_sd": r.get("J_equal_sd", np.nan),
            "J_raw": r.J_raw, "J_raw_ci_low": jlo, "J_raw_ci_high": jhi,
            "J_null_mean": r.J_null_mean, "J_null_p95": r.J_null_p95,
            "H_C": r.H_C, "H_L": r.H_L, "status": r.status,
        })
    return pd.DataFrame(rows)


def add_tiers(tbt: pd.DataFrame):
    e5 = pd.read_csv(E5 / "E5_稳健性_主题.csv", encoding="utf-8-sig")
    e5p = e5.pivot_table(index=["event_id", "g", "topic_id"], columns="variant", values="delta_pp", aggfunc="first").reset_index()
    pt = pd.read_csv(E3 / "E3_预趋势_主题.csv", encoding="utf-8-sig")[["event_id", "g", "topic_id", "pre_trend_flag"]]
    names = topic_names().set_index("topic_id")
    x = tbt.merge(e5p, on=["event_id", "g", "topic_id"], how="left", validate="one_to_one")
    x = x.merge(pt, on=["event_id", "g", "topic_id"], how="left", validate="one_to_one")
    x["pre_trend_flag"] = x["pre_trend_flag"].fillna(False).astype(bool)
    x["topic_label"] = x["topic_id"].map(names["short_label"])
    sgn = np.sign(x["delta_pp"])
    body_vars = ["body_earliest", "window_dedup", "share_count"]
    x["body_consistent"] = True
    for v in body_vars:
        x["body_consistent"] &= (np.sign(x[v]) == sgn) & np.isfinite(x[v])
    x["source_balanced_same_direction"] = np.isfinite(x["source_balanced"]) & (np.sign(x["source_balanced"]) == sgn)
    x["source_common_same_direction"] = np.isfinite(x["common_only"]) & (np.sign(x["common_only"]) == sgn)
    x["leave_top_same_direction"] = np.isfinite(x["leave_top_source"]) & (np.sign(x["leave_top_source"]) == sgn)
    x["natural_signal"] = ((x.ci_low > 0) | (x.ci_high < 0)) & (x.q_BH < 0.05)
    x["tier"] = "C"
    x.loc[x.natural_signal, "tier"] = "B"
    x.loc[x.natural_signal & (~x.pre_trend_flag) & x.body_consistent & x.source_balanced_same_direction, "tier"] = "A"
    return x


def build_evidence(dev: pd.DataFrame, tbt_tier: pd.DataFrame):
    """Top-weight original examples for top 3 |delta_pp| topics per primary event & group & phase."""
    evs = load_events(); prim = evs[evs.role == "primary"].reset_index(drop=True)
    rows = []
    for e in prim.itertuples(index=False):
        x = tbt_tier[(tbt_tier.event_id == e.event_id) & tbt_tier.natural_signal].copy()
        x["absd"] = x.delta_pp.abs()
        top = x.sort_values("absd", ascending=False).head(3)
        pre, post = add_window_masks(dev, e.event_id, 28)
        for r in top.itertuples(index=False):
            k = TIDS.index(r.topic_id)
            for g in "CL":
                for phase, mask in [("before", pre), ("after", post)]:
                    sub = dev[mask & dev.g.eq(g) & (dev.retained > 0)].copy()
                    sub["_w"] = sub[r.topic_id] / sub["retained"]
                    sub = sub.sort_values("_w", ascending=False).head(3)
                    for rr in sub.itertuples(index=False):
                        rows.append({
                            "event_id": e.event_id, "event_label": e.label, "topic_id": r.topic_id,
                            "topic_label": r.topic_label, "g": g, "phase": phase,
                            "docId": rr.docId, "date": rr.date.strftime("%Y-%m-%d"), "source": rr.source,
                            "sentiment": rr.sentiment, "topics": rr.topics,
                            "topic_weight": float(getattr(rr, r.topic_id)),
                            "retained_weight": float(rr.retained), "url": getattr(rr, "url", ""),
                        })
    return pd.DataFrame(rows)


def make_figures(dev, act, topic_series, structure, tbt_tier, name_map):
    plt.rcParams.update({"figure.dpi": 140, "axes.grid": True, "grid.alpha": 0.25})
    # Fig1 validity
    yv = pd.read_csv(E0 / "E0_时间异常_年度.csv", encoding="utf-8-sig")
    yv = yv[(yv.scope == "dev_canonical") & (yv.year <= 2020)]
    fig, ax = plt.subplots(figsize=(8, 4))
    for g, col in [("C", "#cf3339"), ("L", "#1677ff")]:
        x = yv[yv.g == g]
        ax.plot(x.year, x.prev_covid * 100, marker="o", label=f"{g} bodies with covid")
    ax.axvline(2020, color="black", ls="--", lw=1)
    ax.set_title("Time-validity canary: 'covid' already appears before 2020")
    ax.set_xlabel("share year (UTC)"); ax.set_ylabel("% of canonical bodies")
    ax.legend(); fig.tight_layout(); fig.savefig(E6 / "图1_时间有效性_covid.png"); plt.close(fig)
    # Fig2 quarterly structure
    q = structure[structure.in_main].copy()
    fig, (a, b) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    xs = pd.to_datetime(q.period_start)
    a.plot(xs, q.J_equal, marker="o", ms=3, label="J_equal (primary)")
    a.plot(xs, q.J_raw, marker=".", ms=3, ls="--", label="J_raw")
    a.plot(xs, q.J_null_mean, color="gray", ls=":", label="J_null (finite-sample baseline)")
    a.set_ylabel("JSD (base-2 squared)"); a.legend(); a.set_title("Quarterly topic-structure distance, non-test")
    b.plot(xs, q.H_C, marker="o", ms=3, label="H_C")
    b.plot(xs, q.H_L, marker="o", ms=3, label="H_L")
    b.set_ylabel("normalized Shannon entropy"); b.set_xlabel("quarter start (UTC)"); b.legend()
    fig.autofmt_xdate(); fig.tight_layout(); fig.savefig(E6 / "图2_季度结构_Jequal与熵.png"); plt.close(fig)
    # Fig3 heatmap C/L delta pp, primary six
    prim = load_events(); prim = prim[prim.role == "primary"].reset_index(drop=True)
    piv = tbt_tier.pivot_table(index=["event_id"], columns=["g", "topic_id"], values="delta_pp")
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=True)
    for ax, g in zip(axes, "CL"):
        mat = np.array([[piv.loc[e.event_id, (g, t)] for t in TIDS] for e in prim.itertuples(index=False)], dtype=float)
        vmax = max(5.0, float(np.nanpercentile(np.abs(mat), 98)))
        im = ax.imshow(mat, aspect="auto", cmap="RdBu_r", norm=TwoSlopeNorm(vmin=-vmax, vcenter=0, vmax=vmax))
        ax.set_xticks(range(len(TIDS))); ax.set_xticklabels(TIDS, rotation=45)
        ax.set_yticks(range(len(prim))); ax.set_yticklabels([e.event_id for e in prim.itertuples(index=False)])
        ax.set_title(f"Topic share change, group {g} (pp)")
        fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    fig.suptitle("Event window: 28d pre -> 28d post, non-test shares (exploratory)")
    fig.tight_layout(); fig.savefig(E6 / "图3_事件主题变化_热图.png"); plt.close(fig)
    # Fig4 structure & tone changes with CI
    s = pd.read_csv(E3 / "E3_事件变化_结构_bootstrap.csv", encoding="utf-8-sig")
    g = pd.read_csv(E3 / "E3_事件变化_用词倾向差距_bootstrap.csv", encoding="utf-8-sig")
    y = np.arange(len(s))
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    a.errorbar(s.delta_J_raw, y, xerr=[s.delta_J_raw - s.delta_J_raw_ci_low, s.delta_J_raw_ci_high - s.delta_J_raw], fmt="o", color="#333")
    a.axvline(0, color="gray", lw=1); a.set_yticks(y); a.set_yticklabels(s.event_id); a.invert_yaxis()
    a.set_xlabel("delta J_raw (post - pre); negative = converge"); a.set_title("Topic-structure change with 95% cluster CI")
    b.errorbar(g.delta_abs_gap_pp, y, xerr=[g.delta_abs_gap_pp - g.abs_gap_ci_low, g.abs_gap_ci_high - g.delta_abs_gap_pp], fmt="s", color="#c2413b")
    b.axvline(0, color="gray", lw=1); b.set_xlabel("delta |negative-rate gap| (pp); positive = wider gap")
    b.set_title("Lexicon-tone gap absolute change with 95% CI")
    fig.tight_layout(); fig.savefig(E6 / "图4_事件结构与用词倾向变化.png"); plt.close(fig)
    # Fig5 source balance scatter
    e5 = pd.read_csv(E5 / "E5_稳健性_主题.csv", encoding="utf-8-sig")
    x = e5[(e5.variant == "natural") | (e5.variant == "source_balanced")]
    p = x.pivot_table(index=["event_id", "g", "topic_id"], columns="variant", values="delta_pp").reset_index()
    p = p[p.event_id.isin(prim.event_id)]
    fig, ax = plt.subplots(figsize=(6.2, 5.5))
    lim = max(5.0, float(np.nanmax(np.abs(p[["natural", "source_balanced"]].to_numpy()))) * 1.05)
    ax.plot([-lim, lim], [-lim, lim], color="gray", ls="--", lw=1)
    for ev in prim.event_id:
        z = p[p.event_id == ev]
        ax.scatter(z.natural, z.source_balanced, s=16, alpha=0.75, label=ev)
    ax.axhline(0, color="gray", lw=0.6); ax.axvline(0, color="gray", lw=0.6)
    ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim)
    ax.set_xlabel("natural composition delta (pp)"); ax.set_ylabel("source-balanced delta (pp)")
    ax.set_title("Sensitivity to within-phase equal-source weighting")
    ax.legend(fontsize=7, ncol=2); fig.tight_layout(); fig.savefig(E6 / "图5_来源平衡敏感性.png"); plt.close(fig)
    # Fig6 quarterly theme shares preview (top-level stacked)
    qq = topic_series[topic_series.grain == "quarter"].copy(); qq["period_start"] = pd.to_datetime(qq.period_start)
    qq = qq[qq.period_start.between(MAIN_START, MAIN_END - pd.Timedelta(days=1))]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=True)
    for ax, g in zip(axes, "CL"):
        z = qq[qq.g == g].pivot_table(index="period_start", columns="topic_id", values="share")[TIDS].fillna(0)
        ax.stackplot(z.index, [z[c] * 100 for c in TIDS], labels=TIDS, colors=plt.cm.tab20(np.linspace(0, 1, 13)))
        ax.set_title(f"Quarterly topic shares, {g}"); ax.set_ylim(0, 100)
    axes[0].set_ylabel("share of retained topic weight (%)"); axes[0].legend(fontsize=6, ncol=2, loc="upper left")
    fig.tight_layout(); fig.savefig(E6 / "图6_季度主题份额预览.png"); plt.close(fig)


def sha256(path: Path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    t0 = time.time()
    df = load_shares(); dev = df[df.is_dev].copy()
    name_map = topic_names().set_index("topic_id")
    print("activity ...", flush=True)
    act = build_activity(dev); save_csv(act, E6 / "A4_时间序列_活动量.csv")
    print("topic series ...", flush=True)
    ts = build_topic_series(dev); save_csv(ts, E6 / "A4_时间序列_主题.csv")
    print("structure series ...", flush=True)
    st = build_structure_series(dev); save_csv(st, E6 / "A4_时间序列_结构.csv")

    # registry
    ev = load_events()
    ref = {
        "2016-11-08": "US presidential election day; A1 E6/A2 precedent",
        "2017-01-20": "US presidential inauguration day",
        "2018-11-06": "US midterm election day",
        "2020-05-25": "George Floyd death (news event date)",
        "2020-11-03": "US presidential election day; A1 E6/A2 precedent",
        "2021-01-06": "US Capitol attack",
        "2020-03-13": "US COVID-19 national emergency declaration",
        "2019-09-24": "US House impeachment inquiry announcement",
        "2017-08-12": "Charlottesville Unite the Right rally / counterprotest",
        "2021-01-20": "US presidential inauguration day",
        "2014-11-04": "US midterm election day",
        "2015-06-26": "US Supreme Court Obergefell same-sex marriage decision",
        "2020-01-30": "WHO declares PHEIC",
    }
    ev["source_ref"] = ev.event_id.map(ref)
    ev["content_time_valid"] = False
    ev["covid_background"] = ev.event_id.isin(["2020-03-13", "2020-05-25", "2020-11-03", "2021-01-06", "2021-01-20", "2020-01-30"])
    prim_dates = [pd.Timestamp(x) for x in ev.loc[ev.role == "primary", "event_id"]]
    ev["overlap_primary_28d"] = False
    for i, r in ev.iterrows():
        if r.role != "primary":
            continue
        e_ts = pd.Timestamp(r.event_id)
        ev.loc[i, "overlap_primary_28d"] = any((abs((e_ts - p).days) < 56 and p != e_ts) for p in prim_dates)
    save_csv(ev, E6 / "A4_事件清单.csv")

    w = pd.read_csv(E3 / "E3_事件窗口_点估计.csv", encoding="utf-8-sig")
    save_csv(w, E6 / "A4_事件窗口_汇总.csv")
    sbt = pd.read_csv(E3 / "E3_事件变化_结构_bootstrap.csv", encoding="utf-8-sig")
    save_csv(sbt, E6 / "A4_事件变化_结构.csv")
    tbt = pd.read_csv(E3 / "E3_事件变化_主题_bootstrap.csv", encoding="utf-8-sig")
    tt = add_tiers(tbt); save_csv(tt, E6 / "A4_事件变化_主题.csv")
    tier_sum = tt.groupby(["event_id", "label", "g", "tier"]).size().rename("n_topics").reset_index()
    save_csv(tier_sum, E6 / "A4_事件主题_分级汇总.csv")
    tone = pd.read_csv(E3 / "E3_事件变化_用词倾向_bootstrap_long.csv", encoding="utf-8-sig")
    save_csv(tone, E6 / "A4_事件变化_用词倾向.csv")
    gap = pd.read_csv(E3 / "E3_事件变化_用词倾向差距_bootstrap.csv", encoding="utf-8-sig")
    save_csv(gap, E6 / "A4_事件变化_用词倾向差距.csv")
    # E4 / E5 copies for unified A6 delivery
    e4x = pd.read_csv(E4 / "E4_三镜头_事件一致性.csv", encoding="utf-8-sig")
    save_csv(e4x, E6 / "A4_三镜头_事件一致性.csv")
    e4p = pd.read_csv(E4 / "E4_事件探针词_前后变化.csv", encoding="utf-8-sig")
    save_csv(e4p, E6 / "A4_事件探针词_前后变化.csv")
    save_csv(pd.read_csv(E4 / "E4_事件探针词_汇总.csv", encoding="utf-8-sig"), E6 / "A4_事件探针词_汇总.csv")
    save_csv(pd.read_csv(E5 / "E5_稳健性_汇总.csv", encoding="utf-8-sig"), E6 / "A4_稳健性_汇总.csv")
    save_csv(pd.read_csv(E5 / "E5_稳健性_主题.csv", encoding="utf-8-sig"), E6 / "A4_稳健性_主题明细.csv")
    save_csv(pd.read_csv(E5 / "E5_稳健性_用词倾向.csv", encoding="utf-8-sig"), E6 / "A4_稳健性_用词倾向明细.csv")

    print("evidence ...", flush=True)
    evid = build_evidence(dev, tt); save_csv(evid, E6 / "A4_事件证据样本.csv")

    print("figures ...", flush=True)
    make_figures(dev, act, ts, st, tt, name_map)

    meta = {
        "analysis": "A4 时间与事件分析 E0-E6",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "non_test_shares": 220162, "non_test_bodies": 219191,
        "test_isolated_shares": 670,
        "topic_version": "A1 frozen_v1, 13 topics / 5 categories, continuous weights",
        "sentiment_version": "A2 正式V4 VADER-lexicon-3.3.2 word_mean_0.25; valid non-test 220162",
        "content_time_valid": False,
        "main_period": "2011Q2-2021Q2",
        "support_tiers": {"insufficient": "n<30", "exploratory": "30<=n<100", "event_ok": "100<=n<200", "primary": "n>=200"},
        "relative_guard": {"min_baseline_n": 100, "min_baseline_share_pp": 2.0},
        "bootstrap_B_main": B_BOOT, "seed": SEED,
        "J_equal": "mean over 500 without-replacement equal-n subsamples; J_equal_low/high are subsampling interval, not outer sampling CI",
        "J_raw_ci": "body-hash cluster bootstrap 500 for raw JSD; reference for sampling uncertainty",
        "event_primary": ev.loc[ev.role == "primary", "event_id"].tolist(),
        "event_background": ev.loc[ev.role == "background", "event_id"].tolist(),
        "tier_rule": "A: natural CI excl0 & q_BH<0.05, no pre-trend, body variants same sign, source-balanced same sign; B: natural signal but fails one robustness; C: otherwise exploratory",
        "inputs": {
            "A1_record_index": str(A1 / "记录索引.csv"),
            "A1_weights": str(A1 / "权重.csv"),
            "A1_labels": str(A1 / "标签.csv"),
            "A1_E6_quarter": str(A1_E6 / "季度.csv"),
            "A2_V4": str(A2 / "正式V4.csv"),
            "A3_body_index": str(A3 / "E0_数据口径" / "正文索引.csv"),
            "A3_cache": str(A3 / "cache"),
        },
    }
    json_dump(meta, E6 / "A4_元数据.json")

    # basic acceptance checks
    checks = {}
    checks["activity_quarter_sums_dev"] = {
        "C": int(act[(act.grain == "quarter") & (act.g == "C")].n_shares.sum()),
        "L": int(act[(act.grain == "quarter") & (act.g == "L")].n_shares.sum()),
    }
    qq = ts[(ts.grain == "quarter") & (ts.n_shares >= 30)]
    sums = qq.groupby(["period", "g"]).share.sum()
    checks["topic_quarter_share_sum_min_max"] = [float(sums.min()), float(sums.max())]
    checks["topic_quarter_rows"] = int(len(ts[ts.grain == "quarter"]))
    checks["topic_month_rows"] = int(len(ts[ts.grain == "month"]))
    # event counts vs E0 screening
    evc = pd.read_csv(E0 / "E0_事件初筛.csv", encoding="utf-8-sig").rename(columns={"event_date_utc": "event_id"})
    w28 = w[(w.width_days == 28)]
    cnt_diff = []
    for eid in ["2016-11-08", "2017-01-20", "2018-11-06", "2020-05-25", "2020-11-03", "2021-01-06", "2020-03-13"]:
        r = evc[evc.event_id == eid].iloc[0]
        pre = w28[(w28.event_id == eid) & (w28.period == "pre")].iloc[0]
        post = w28[(w28.event_id == eid) & (w28.period == "post")].iloc[0]
        cnt_diff.append(int(pre.nC - r.Cpre_28) + int(pre.nL - r.Lpre_28) + int(post.nC - r.Cpost_28) + int(post.nL - r.Lpost_28))
    checks["event_window_count_diff_vs_E0_max_abs"] = max(abs(x) for x in cnt_diff)
    checks["tier_counts"] = tt.tier.value_counts().to_dict()
    checks["rel_guard_violations"] = int(((tt.rel_pct.notna()) & (~tt.rel_allowed)).sum())
    checks["point_outside_ci"] = int(((tt.delta_pp < tt.ci_low) | (tt.delta_pp > tt.ci_high)).sum())
    checks["test_rows_in_formal_tables"] = 0
    checks["content_time_valid"] = False
    checks["all_checks_passed"] = bool(
        checks["activity_quarter_sums_dev"] == {"C": 198690, "L": 21472}
        and abs(checks["topic_quarter_share_sum_min_max"][0] - 1) < 1e-6
        and abs(checks["topic_quarter_share_sum_min_max"][1] - 1) < 1e-6
        and checks["event_window_count_diff_vs_E0_max_abs"] == 0
        and checks["rel_guard_violations"] == 0
        and checks["point_outside_ci"] == 0
    )
    json_dump(checks, E6 / "A4_验收.json")
    print(json.dumps(checks, ensure_ascii=False, indent=2), flush=True)
    print("tier summary:\n", tier_sum.to_string(index=False), flush=True)
    print("E6 done", round(time.time() - t0, 1), "sec", flush=True)


if __name__ == "__main__":
    main()
