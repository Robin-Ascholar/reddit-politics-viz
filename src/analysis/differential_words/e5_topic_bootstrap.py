"""E5 supplementary: body-cluster bootstrap within each of the 13 frozen topics."""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from a3analysis import Corpus
from a3lib import (
    BOOTSTRAP_B, E5, PRIOR_PRIMARY, SEED, WEB_CHROME, eligibility, load_matrix,
    save_csv, wlo,
)
from bootstrap import boot_summary, bootstrap_wlo


def main():
    E5.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    dev = c.meta["split"].ne("test")
    clean = ~np.isin(c.vocab_arr, list(WEB_CHROME))
    B = int(BOOTSTRAP_B)
    all_tables, main_tables, sums = [], [], []
    t0 = time.time()
    for ti in range(1, 14):
        t = f"T{ti:02d}"
        mask = dev & c.meta["topics"].str.split().map(lambda z: t in z)
        wc, wl = c.weights("C", mask), c.weights("L", mask)
        v = c.weighted_primary(wc, wl)
        delta, _ = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY)
        dpp = v["n_cw"] / v["m_c"] - v["n_lw"] / v["m_l"]
        elig = eligibility(v["n_cw"], v["n_lw"], v["m_c"], v["m_l"], "primary") & clean
        db, pb, idx = bootstrap_wlo(c, wc, wl, elig, PRIOR_PRIMARY, B=B, seed=SEED + ti, batch=20)
        lo, hi, se, p, q = boot_summary(delta[idx], db)
        dplo, dphi, dpse, dppv, dpq = boot_summary(dpp[idx], pb)
        d = delta[idx]
        out = pd.DataFrame({
            "scope": f"topic_{t}", "topic": t, "term": c.vocab_arr[idx],
            "direction": np.where(d > 0, "C", "L"), "delta": d,
            "ci_low": lo, "ci_high": hi, "se_boot": se, "z_boot": d / se,
            "p_boot_normal": p, "q_BH": q,
            "n_C": v["n_cw"][idx], "n_L": v["n_lw"][idx],
            "prev_C": v["n_cw"][idx] / v["m_c"], "prev_L": v["n_lw"][idx] / v["m_l"],
            "prev_diff_C_minus_L": dpp[idx],
            "prev_ci_low": dplo, "prev_ci_high": dphi, "prev_q_BH": dpq,
            "tokens_C": v["y_c"][idx], "tokens_L": v["y_l"][idx],
            "support_tier": "primary_T1a",
        })
        out["wlo_main"] = (out.q_BH < .05) & ((out.ci_low > 0) | (out.ci_high < 0))
        out["prev_fdr_sig"] = out.prev_q_BH < .05
        out["prev_same_direction"] = np.sign(out.prev_diff_C_minus_L) == np.sign(out.delta)
        out["both_direction_concordant"] = out.wlo_main & out.prev_fdr_sig & out.prev_same_direction
        all_tables.append(out)
        mm = out[out.wlo_main].copy()
        mm["abs_z_boot"] = mm.z_boot.abs()
        mm = mm.sort_values("abs_z_boot", ascending=False)
        for side in ("C", "L"):
            top = mm[mm.direction == side].head(50).copy()
            top["rank"] = np.arange(1, len(top) + 1)
            main_tables.append(top)
        sums.append({
            "topic": t, "C_bodies": int(v["m_c"]), "L_bodies": int(v["m_l"]),
            "eligible_tested": len(out), "wlo_main": int(out.wlo_main.sum()),
            "wlo_main_C": int((out.wlo_main & (out.direction == "C")).sum()),
            "wlo_main_L": int((out.wlo_main & (out.direction == "L")).sum()),
            "both_direction_concordant": int(out.both_direction_concordant.sum()),
            "C_tokens": v["n_c"], "L_tokens": v["n_l"],
        })
        print(time.strftime("%H:%M:%S"), t, sums[-1], flush=True)
    all_out = pd.concat(all_tables, ignore_index=True)
    main_out = pd.concat(main_tables, ignore_index=True)
    save_csv(all_out, E5 / "E5_分主题_全部合格词_bootstrap.csv")
    save_csv(main_out, E5 / "E5_分主题主榜_bootstrap.csv")
    save_csv(pd.DataFrame(sums), E5 / "E5_分主题bootstrap摘要.csv")
    (E5 / "E5_分主题bootstrap说明.json").write_text(json.dumps({
        "B": B, "seeds": "20261221+topic number", "prior_fraction": PRIOR_PRIMARY,
        "topics": "13 frozen A1 M6 labels, multilabel bodies counted in each belonging topic but not summed",
        "seconds": round(time.time() - t0, 1),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(pd.DataFrame(sums).to_string(index=False))


if __name__ == "__main__":
    main()
