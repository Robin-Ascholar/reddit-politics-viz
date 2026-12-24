"""E5: year-by-year direction stability and two election-window checks."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from a3analysis import Corpus
from a3lib import (
    E4, E5, PRIOR_PRIMARY, WEB_CHROME, eligibility, load_matrix, read_csv, save_csv,
    wlo, wlo_variance,
)


def main():
    E5.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    meta = c.meta
    dev = meta["split"].ne("test")
    clean = ~np.isin(c.vocab_arr, list(WEB_CHROME))
    # A fixed, interpretable probe set of substantive words that survived both
    # natural-composition and source-balanced FDR in the same direction.  It is
    # not a new top ranking per year; yearly estimates are descriptive only.
    probe = {
        "C": ["china", "chinese", "coronavirus", "virus", "covid", "pandemic", "vaccine",
              "vaccination", "masks", "mandates", "dems", "floyd", "australia", "iran",
              "romney", "officers", "cruz", "reparations"],
        "L": ["sanders", "clinton", "bernie", "medicare", "vermont", "progressives",
              "progressive", "democratic", "income", "inequality", "hillary", "warren",
              "voters", "wealthy", "corporations", "tax"],
    }
    picks = pd.DataFrame([(t, s, r + 1) for s, ts in probe.items() for r, t in enumerate(ts)],
                         columns=["term", "R0_side", "probe_rank"])
    terms = picks.term.tolist()
    wj = {w: j for j, w in enumerate(c.vocab)}
    rows = []
    for y in range(2011, 2022):
        m = dev & meta.year.eq(y)
        wc = c.weights("C", m); wl = c.weights("L", m)
        v = c.weighted_primary(wc, wl)
        d, a = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY)
        z = d / np.sqrt(wlo_variance(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY, a))
        for base_side, term in zip(picks.R0_side, terms):
            j = wj[term]
            ok = (
                v["n_cw"][j] >= 20 and v["n_lw"][j] >= 20
                and v["n_cw"][j] / v["m_c"] >= 0.0005 and v["n_lw"][j] / v["m_l"] >= 0.0005
            )
            rows.append({
                "year": y, "term": term, "R0_side": base_side,
                "C_bodies": int(v["m_c"]), "L_bodies": int(v["m_l"]),
                "delta": d[j] if ok else np.nan, "z_analytic": z[j] if ok else np.nan,
                "prev_C": v["n_cw"][j] / v["m_c"], "prev_L": v["n_lw"][j] / v["m_l"],
                "eligible_this_year": bool(ok),
            })
    long = pd.DataFrame(rows)
    save_csv(long, E5 / "E5_年度差异词动态.csv")
    summ = []
    for (side, term), x in long.groupby(["R0_side", "term"], sort=False):
        ok = x[x.eligible_this_year & x.delta.notna()]
        same = int((np.sign(ok.delta) == (1 if side == "C" else -1)).sum())
        summ.append({
            "term": term, "R0_side": side, "years_tested": len(ok),
            "years_same_direction": same, "sign_consistency": same / len(ok) if len(ok) else np.nan,
            "median_delta": float(np.median(ok.delta)) if len(ok) else np.nan,
            "min_delta": float(ok.delta.min()) if len(ok) else np.nan,
            "max_delta": float(ok.delta.max()) if len(ok) else np.nan,
        })
    save_csv(pd.DataFrame(summ), E5 / "E5_年度方向一致性.csv")

    # 28-day windows around U.S. election days, event day assigned to post.
    events = {"2016": "2016-11-08", "2020": "2020-11-03"}
    erows, etops = [], []
    for year, ds in events.items():
        ev = pd.Timestamp(ds, tz="UTC")
        for phase, start, end in [
            ("pre28", ev - pd.Timedelta(days=28), ev),
            ("post28", ev, ev + pd.Timedelta(days=28)),
        ]:
            m = dev & (meta.time >= start.timestamp()) & (meta.time < end.timestamp())
            v = c.weighted_primary(c.weights("C", m), c.weights("L", m))
            d, a = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY)
            z = d / np.sqrt(wlo_variance(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY, a))
            elig = eligibility(v["n_cw"], v["n_lw"], v["m_c"], v["m_l"], "primary") & clean
            erows.append({
                "event": year, "phase": phase, "start_utc": str(start), "end_utc": str(end),
                "C_bodies": int(v["m_c"]), "L_bodies": int(v["m_l"]),
                "eligible_terms": int(elig.sum()),
            })
            for side, sgn in (("C", 1), ("L", -1)):
                ix = np.flatnonzero(elig & (sgn * z > 0))
                ix = ix[np.argsort(np.abs(z[ix]))[::-1][:10]]
                for rank, j in enumerate(ix, 1):
                    etops.append({
                        "event": year, "phase": phase, "side": side, "rank": rank,
                        "term": c.vocab[j], "z_analytic": float(z[j]), "delta": float(d[j]),
                        "prev_C": v["n_cw"][j] / v["m_c"], "prev_L": v["n_lw"][j] / v["m_l"],
                    })
            # Direction of the 40 fixed overall candidates in this window.
    save_csv(pd.DataFrame(erows), E5 / "E5_事件窗口摘要.csv")
    save_csv(pd.DataFrame(etops), E5 / "E5_事件窗口Top10_探索.csv")
    (E5 / "E5_时间说明.json").write_text(json.dumps({
        "years": "2011–2021 on non-test primary body observations",
        "year_gate": "both-side n>=20 and prevalence>=0.05% within that year for fixed candidate",
        "event_windows": "UTC, 28 days before/after; event day belongs to post; descriptive only",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(pd.DataFrame(summ).sort_values(["sign_consistency", "years_tested"]).head(20).to_string(index=False))
    print(pd.DataFrame(erows).to_string(index=False))


if __name__ == "__main__":
    main()
