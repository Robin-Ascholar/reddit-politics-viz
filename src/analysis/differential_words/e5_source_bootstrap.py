"""E5: cluster bootstrap for the source-balanced (R3) sensitivity ranking."""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from a3analysis import Corpus
from a3lib import (
    BOOTSTRAP_B, E5, PRIOR_PRIMARY, SEED, WEB_CHROME, eligibility, load_matrix,
    save_csv, wlo, wlo_variance,
)
from bootstrap import boot_summary, bootstrap_wlo


def main():
    E5.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    meta = c.meta
    dev = meta["split"].ne("test")
    sub = meta.loc[dev]
    sc = sub.groupby(["source", "g"]).size().unstack(fill_value=0).reindex(columns=["C", "L"], fill_value=0)
    common = sc.index[(sc.C >= 20) & (sc.L >= 20)].tolist()
    mask = dev & meta["source"].isin(common)
    sm = meta.loc[mask]
    mc = int((sm.g == "C").sum()); ml = int((sm.g == "L").sum())
    cnt = sm.groupby(["g", "source"]).size().unstack(fill_value=0)
    pc = cnt.loc["C"].reindex(common) / mc
    pl = cnt.loc["L"].reindex(common) / ml
    pi = (pc + pl) / 2
    w_c = np.zeros(c.n_bodies); w_l = np.zeros(c.n_bodies)
    for g, w, M, cg in (("C", w_c, mc, cnt.loc["C"]), ("L", w_l, ml, cnt.loc["L"])):
        s = sm[sm.g == g]
        w[s.body_id.to_numpy()] = s.source.map(lambda x: M * pi[x] / cg[x]).to_numpy(float)
    v = c.weighted_primary(w_c, w_l)
    delta, _ = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY)
    dp = v["n_cw"] / v["m_c"] - v["n_lw"] / v["m_l"]
    elig = eligibility(v["n_cw"], v["n_lw"], v["m_c"], v["m_l"], "primary")
    elig &= ~np.isin(c.vocab_arr, list(WEB_CHROME))
    B = int(BOOTSTRAP_B)
    t0 = time.time()
    db, pb, idx = bootstrap_wlo(c, w_c, w_l, elig, PRIOR_PRIMARY, B=B, seed=SEED + 3)
    lo, hi, se, p, q = boot_summary(delta[idx], db)
    dplo, dphi, dpse, dpp, dpq = boot_summary(dp[idx], pb)
    d = delta[idx]
    out = pd.DataFrame({
        "term": np.asarray(c.vocab, dtype=object)[idx], "side": np.where(d > 0, "C", "L"),
        "delta": d, "delta_ci_low": lo, "delta_ci_high": hi, "delta_se_boot": se,
        "p_boot_normal": p, "q_boot_BH": q, "z_boot": d / se,
        "y_C_weighted": v["y_c"][idx], "y_L_weighted": v["y_l"][idx],
        "n_C_weighted_presence": v["n_cw"][idx], "n_L_weighted_presence": v["n_lw"][idx],
        "prev_C": v["n_cw"][idx] / v["m_c"], "prev_L": v["n_lw"][idx] / v["m_l"],
        "prev_diff_C_minus_L": dp[idx], "prev_ci_low": dplo, "prev_ci_high": dphi,
        "prev_p_boot_normal": dpp, "prev_q_boot_BH": dpq,
        "scope": "R3_source_balanced_common_sources",
    })
    out["wlo_main"] = (out.q_boot_BH < 0.05) & (((out.delta_ci_low > 0)) | ((out.delta_ci_high < 0)))
    out["prev_fdr_sig"] = out.prev_q_boot_BH < 0.05
    out["prev_same_direction"] = np.sign(out.prev_diff_C_minus_L) == np.sign(out.delta)
    out["both_direction_concordant"] = out.wlo_main & out.prev_fdr_sig & out.prev_same_direction
    out = out.sort_values("delta", ascending=False).reset_index(drop=True)
    save_csv(out, E5 / "E5_源平衡_bootstrap_全部合格词.csv")
    main = out[out.wlo_main].copy(); main["abs_z_boot"] = main.z_boot.abs()
    main = main.sort_values("abs_z_boot", ascending=False).reset_index(drop=True)
    save_csv(main, E5 / "E5_源平衡_bootstrap_主榜.csv")
    rec = {
        "scope": "R3_source_balanced_common_sources", "B": B, "seed": SEED + 3,
        "common_sources": len(common), "C_bodies": mc, "L_bodies": ml,
        "C_weight_sum": float(w_c.sum()), "L_weight_sum": float(w_l.sum()),
        "C_kish_effective": float(w_c[w_c > 0].sum() ** 2 / np.square(w_c[w_c > 0]).sum()),
        "L_kish_effective": float(w_l[w_l > 0].sum() ** 2 / np.square(w_l[w_l > 0]).sum()),
        "eligible_tested": len(out), "wlo_main_C": int((out.wlo_main & (out.delta > 0)).sum()),
        "wlo_main_L": int((out.wlo_main & (out.delta < 0)).sum()),
        "seconds": round(time.time() - t0, 1),
        "note": "Sensitivity estimand: common sources only, both groups reweighted to averaged source distribution. Bootstrap resamples body fingerprints carrying fixed standardization weights. Not a causal adjustment.",
    }
    (E5 / "E5_源平衡_bootstrap_摘要.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False))
    for side in ("C", "L"):
        x = main[main.side == side].head(25)
        print(side, " | ".join(f"{r.term}({r.z_boot:+.1f};{r.prev_C:.1%}/{r.prev_L:.1%})" for r in x.itertuples()))


if __name__ == "__main__":
    main()
