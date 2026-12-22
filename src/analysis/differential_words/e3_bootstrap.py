"""E3/E5: 500-replicate body-cluster bootstrap for the overall primary scope."""

from __future__ import annotations

import json
import os
import time

import numpy as np
import pandas as pd

from a3analysis import Corpus
from a3lib import (
    BOOTSTRAP_B, E3, PRIOR_PRIMARY, SEED, WEB_CHROME, eligibility, load_matrix, read_csv,
    save_csv, wlo,
)
from bootstrap import boot_summary, bootstrap_wlo


def main():
    E3.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    st = c.primary_dev()
    elig = eligibility(st["n_cw"], st["n_lw"], st["m_c"], st["m_l"], "primary")
    elig &= ~np.isin(c.vocab_arr, list(WEB_CHROME))
    delta, _ = wlo(st["y_c"], st["y_l"], st["n_c"], st["n_l"], PRIOR_PRIMARY)
    dp_point = st["n_cw"] / st["m_c"] - st["n_lw"] / st["m_l"]
    B = int(os.environ.get("A3_BOOTSTRAP", str(BOOTSTRAP_B)))
    t0 = time.time()
    db, pb, idx = bootstrap_wlo(c, st["w_c"], st["w_l"], elig, PRIOR_PRIMARY, B=B, seed=SEED)
    print("bootstrap seconds", round(time.time() - t0, 1), "shape", db.shape, flush=True)
    lo, hi, se, p, q = boot_summary(delta[idx], db)
    dplo, dphi, dpse, dpp, dpq = boot_summary(dp_point[idx], pb)
    d = delta[idx]
    out = pd.DataFrame({
        "term": np.asarray(c.vocab, dtype=object)[idx],
        "side": np.where(d > 0, "C", "L"),
        "delta": d, "delta_ci_low": lo, "delta_ci_high": hi, "delta_se_boot": se,
        "p_boot_normal": p, "q_boot_BH": q,
        "y_C": st["y_c"][idx].astype(np.int64), "y_L": st["y_l"][idx].astype(np.int64),
        "n_C": st["n_cw"][idx].astype(np.int64), "n_L": st["n_lw"][idx].astype(np.int64),
        "prev_C": st["n_cw"][idx] / st["m_c"], "prev_L": st["n_lw"][idx] / st["m_l"],
        "prev_diff_C_minus_L": dp_point[idx],
        "prev_ci_low": dplo, "prev_ci_high": dphi,
        "prev_p_boot_normal": dpp, "prev_q_boot_BH": dpq,
    })
    out["z_boot"] = out["delta"] / out["delta_se_boot"]
    out["boot_ci_excl_zero"] = (out.delta_ci_low > 0) | (out.delta_ci_high < 0)
    out["wlo_main"] = (out.q_boot_BH < 0.05) & out.boot_ci_excl_zero
    out["prev_fdr_sig"] = out.prev_q_boot_BH < 0.05
    out["prev_same_direction"] = np.sign(out.prev_diff_C_minus_L) == np.sign(out.delta)
    out["both_direction_concordant"] = out.wlo_main & out.prev_fdr_sig & out.prev_same_direction
    out["support_tier"] = "primary"
    out = out.sort_values("delta", ascending=False).reset_index(drop=True)
    save_csv(out, E3 / "E3_自助法_全部合格词.csv")
    main = out[out.wlo_main].copy()
    main["abs_delta"] = main["delta"].abs()
    main["abs_z_boot"] = main["z_boot"].abs()
    main = main.sort_values("abs_z_boot", ascending=False).reset_index(drop=True)
    main["rank_overall_abs_z_boot"] = np.arange(1, len(main) + 1)
    save_csv(main, E3 / "E3_自助法_主榜.csv")
    rec = {
        "B": B, "seed": SEED, "prior_fraction": PRIOR_PRIMARY,
        "eligible_tested": int(len(out)),
        "wlo_main_terms": int(out.wlo_main.sum()),
        "wlo_main_C": int((out.wlo_main & (out.delta > 0)).sum()),
        "wlo_main_L": int((out.wlo_main & (out.delta < 0)).sum()),
        "both_direction_concordant": int(out.both_direction_concordant.sum()),
        "bootstrap_seconds": round(time.time() - t0, 1),
        "note": "Bounded only to primary-support T1a terms (web-chrome tokens excluded); normal approximation p from bootstrap SD; BH across these eligible terms. Intervals are percentile, excluding model/tokenizer error. Main list sorted by |delta/bootstrap SE|.",
    }
    (E3 / "E3_自助法_摘要.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False))
    print(main.head(10)[["term", "side", "delta", "prev_C", "prev_L"]].to_string(index=False))


if __name__ == "__main__":
    main()
