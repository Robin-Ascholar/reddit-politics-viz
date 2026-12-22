"""A4 事件窗口的共享计算：点估计、结构指标、事件定义读取。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from a4lib import E0, E1, SEED, TIDS, get_weights, jsd2, norm_entropy, support_status


def load_events() -> pd.DataFrame:
    ev = pd.read_csv(E0 / "E0_事件初筛.csv", encoding="utf-8-sig")
    ev = ev.rename(columns={"event_date_utc": "event_id", "event_type": "kind"})
    ev["event_id"] = ev["event_id"].astype(str)
    ev["label"] = ev["label"].astype(str)
    ev["kind"] = ev["kind"].astype(str)
    ev["role"] = ev["role"].astype(str)
    ev["primary"] = ev["role"].eq("primary")
    ev["background"] = ev["role"].eq("background")
    return ev[["event_id", "label", "kind", "role", "primary", "background"]].copy()


def add_window_masks(df: pd.DataFrame, event_date: str, width: int):
    e = pd.Timestamp(event_date)
    dd = (df.date - e).dt.days
    pre = (dd >= -width) & (dd < 0)
    post = (dd >= 0) & (dd < width)
    return pre, post


def tone_counts(sub: pd.DataFrame, g: str):
    x = sub[(sub.g == g) & sub.sentiment.notna()]
    n = int(len(x))
    if n == 0:
        return dict(n_valid=0, n_negative=0, n_neutral=0, n_positive=0, neg_rate=np.nan, neutral_rate=np.nan, positive_rate=np.nan, gap_valid=0)
    vc = x.sentiment.value_counts()
    neg = int(vc.get("negative", 0)); neu = int(vc.get("neutral", 0)); pos = int(vc.get("positive", 0))
    return dict(
        n_valid=n, n_negative=neg, n_neutral=neu, n_positive=pos,
        neg_rate=neg / n, neutral_rate=neu / n, positive_rate=pos / n,
    )


def share_vector(sub: pd.DataFrame, g: str):
    x = sub[(sub.g == g) & (sub.retained > 0)]
    den = float(x.retained.sum())
    if len(x) == 0 or den <= 0:
        return np.full(len(TIDS), np.nan)
    return x[TIDS].to_numpy(dtype=float).sum(axis=0) / den


def equal_n_sim(Wc, Dc, Wl, Dl, m, b, rng):
    sims = np.empty(b, dtype=float)
    for i in range(b):
        ic = rng.choice(len(Wc), size=m, replace=False)
        il = rng.choice(len(Wl), size=m, replace=False)
        pc = Wc[ic].sum(axis=0) / Dc[ic].sum()
        pl = Wl[il].sum(axis=0) / Dl[il].sum()
        sims[i] = jsd2(pc, pl)
    return sims


def structural_metrics(sub: pd.DataFrame, b_eq: int = 500, b_null: int = 200, seed: int = SEED):
    """Point J_equal / J_raw / H / null baseline for one window."""
    cv = sub[(sub.g == "C") & (sub.retained > 0)]
    lv = sub[(sub.g == "L") & (sub.retained > 0)]
    nC = int((sub.g == "C").sum()); nL = int((sub.g == "L").sum())
    if len(cv) == 0 or len(lv) == 0:
        return dict(
            nC=nC, nL=nL, nC_weighted=int(len(cv)), nL_weighted=int(len(lv)),
            J_raw=np.nan, J_equal=np.nan, J_equal_low=np.nan, J_equal_high=np.nan,
            J_null_mean=np.nan, J_null_p95=np.nan, H_C=np.nan, H_L=np.nan,
        )
    Wc = get_weights(cv); Wl = get_weights(lv)
    Dc = cv.retained.to_numpy(float); Dl = lv.retained.to_numpy(float)
    pC = Wc.sum(axis=0) / Dc.sum(); pL = Wl.sum(axis=0) / Dl.sum()
    rng = np.random.default_rng(seed)
    m = min(len(cv), len(lv))
    sims = equal_n_sim(Wc, Dc, Wl, Dl, m, b_eq, rng)
    Wp = np.vstack([Wc, Wl]); Dp = np.concatenate([Dc, Dl])
    n1, n2 = len(cv), len(lv)
    rng2 = np.random.default_rng(seed + 11)
    nulls = np.empty(b_null, dtype=float)
    for i in range(b_null):
        perm = rng2.permutation(n1 + n2)
        ic = perm[:n1]; il = perm[n1:]
        pc = Wp[ic].sum(axis=0) / Dp[ic].sum()
        pl = Wp[il].sum(axis=0) / Dp[il].sum()
        nulls[i] = jsd2(pc, pl)
    return dict(
        nC=nC, nL=nL, nC_weighted=int(len(cv)), nL_weighted=int(len(lv)),
        J_raw=float(jsd2(pC, pL)), J_equal=float(sims.mean()),
        J_equal_low=float(np.percentile(sims, 2.5)), J_equal_high=float(np.percentile(sims, 97.5)),
        J_null_mean=float(nulls.mean()), J_null_p95=float(np.percentile(nulls, 95)),
        H_C=float(norm_entropy(pC)), H_L=float(norm_entropy(pL)),
    )


def build_event_window_points(df: pd.DataFrame, widths=(7, 14, 28, 56), roles=("primary", "background")):
    """Event x width x phase 的结构、语气与样本量点估计。"""
    evs = load_events()
    evs = evs[evs.role.isin(roles)].copy()
    rows = []
    for ei, e in evs.reset_index(drop=True).iterrows():
        for wi, w in enumerate(widths):
            pre, post = add_window_masks(df, e.event_id, w)
            for pi, (pname, mask, ws, we) in enumerate([
                ("pre", pre, pd.Timestamp(e.event_id) - pd.Timedelta(days=w), pd.Timestamp(e.event_id)),
                ("post", post, pd.Timestamp(e.event_id), pd.Timestamp(e.event_id) + pd.Timedelta(days=w)),
            ]):
                sub = df[mask]
                sm = structural_metrics(sub, seed=SEED + ei * 1009 + wi * 101 + pi * 7)
                tc = tone_counts(sub, "C"); tl = tone_counts(sub, "L")
                row = {
                    "event_id": e.event_id, "label": e.label, "kind": e.kind, "role": e.role,
                    "width_days": w, "period": pname,
                    "window_start_utc": ws.strftime("%Y-%m-%d"), "window_end_utc": we.strftime("%Y-%m-%d"),
                    "nC": sm["nC"], "nL": sm["nL"],
                    "nC_valid_sentiment": tc["n_valid"], "nL_valid_sentiment": tl["n_valid"],
                    "nC_weighted": sm["nC_weighted"], "nL_weighted": sm["nL_weighted"],
                    "J_raw": sm["J_raw"], "J_equal": sm["J_equal"],
                    "J_equal_low": sm["J_equal_low"], "J_equal_high": sm["J_equal_high"],
                    "J_null_mean": sm["J_null_mean"], "J_null_p95": sm["J_null_p95"],
                    "H_C": sm["H_C"], "H_L": sm["H_L"],
                    "neg_rate_C": tc["neg_rate"], "neg_rate_L": tl["neg_rate"],
                    "gap_neg": (tc["neg_rate"] - tl["neg_rate"]) * 100 if tc["n_valid"] and tl["n_valid"] else np.nan,
                    "status": support_status(min(sm["nC"], sm["nL"])),
                }
                rows.append(row)
    return pd.DataFrame(rows)


def window_topic_shares(sub: pd.DataFrame):
    """Return (group->shares vector, group->n shares, group->n weighted)."""
    out = {}
    for g in "CL":
        x = sub[sub.g == g]
        p = share_vector(sub, g)
        out[g] = p
    return out


def build_event_topic_points(df: pd.DataFrame, widths=(7, 14, 28, 56), roles=("primary", "background")):
    evs = load_events(); evs = evs[evs.role.isin(roles)].reset_index(drop=True)
    rows = []
    for e in evs.itertuples(index=False):
        for w in widths:
            pre, post = add_window_masks(df, e.event_id, w)
            for pname, mask in [("pre", pre), ("post", post)]:
                sub = df[mask]
                for g in "CL":
                    p = share_vector(sub, g)
                    x = sub[sub.g == g]
                    n = int(len(x)); nw = int((x.retained > 0).sum())
                    for k, t in enumerate(TIDS):
                        rows.append({
                            "event_id": e.event_id, "label": e.label, "role": e.role,
                            "width_days": w, "period": pname, "g": g, "topic_id": t,
                            "share": p[k], "n_shares": n, "n_weighted": nw,
                        })
    return pd.DataFrame(rows)
