"""E1: compare frequency gap, ordinary smoothed log-odds, token WLO and doc WLO."""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from a3analysis import Corpus
from a3lib import (
    E1, PRIOR_PRIMARY, bh_q, eligibility, load_matrix, read_csv, save_csv,
    simple_logodds_add, wlo, wlo_variance,
)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def top_table(corpus: Corpus, st: dict, score: np.ndarray, eligible: np.ndarray, method: str, n=30, sort_score=None):
    rows = []
    order_score = score if sort_score is None else sort_score
    for side, mask in (("C", eligible & (score > 0)), ("L", eligible & (score < 0))):
        idx = np.flatnonzero(mask)
        order = idx[np.argsort(np.abs(order_score[idx]))[::-1][:n]]
        for rank, j in enumerate(order, 1):
            rows.append({
                "method": method, "side": side, "rank": rank,
                "term": corpus.vocab[j], "score": score[j],
                "y_C": int(st["y_c"][j]), "y_L": int(st["y_l"][j]),
                "n_C": int(st["n_cw"][j]), "n_L": int(st["n_lw"][j]),
                "prev_C": st["n_cw"][j] / st["m_c"], "prev_L": st["n_lw"][j] / st["m_l"],
            })
    return pd.DataFrame(rows)


def main():
    E1.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    st = c.primary_dev()
    vc, vl, nc, nl = st["y_c"], st["y_l"], st["n_c"], st["n_l"]
    elig = eligibility(st["n_cw"], st["n_lw"], st["m_c"], st["m_l"], "primary")
    log("vocab", len(c.vocab), "eligible", int(elig.sum()), "bodies", st["m_c"], st["m_l"], "tokens", nc, nl)

    gap = (vc / nc - vl / nl) * 10000
    m1 = simple_logodds_add(vc, vl, nc, nl, 0.5)
    m2, a = wlo(vc, vl, nc, nl, PRIOR_PRIMARY)
    z = m2 / np.sqrt(wlo_variance(vc, vl, nc, nl, PRIOR_PRIMARY, a))
    m3, _ = wlo(st["n_cw"], st["n_lw"], st["m_c"], st["m_l"], PRIOR_PRIMARY)
    z3 = m3 / np.sqrt(wlo_variance(st["n_cw"], st["n_lw"], st["m_c"], st["m_l"], PRIOR_PRIMARY))

    np.savez_compressed(
        E1 / "overall_arrays.npz",
        y_C=vc, y_L=vl, n_C=st["n_cw"], n_L=st["n_lw"],
        eligible=elig, gap=gap, delta_M1=m1, delta_M2=m2, delta_M3=m3,
        z_M2=z, z_M3=z3,
    )
    top = pd.concat([
        top_table(c, st, gap, elig, "M0_per10k_gap"),
        top_table(c, st, m1, elig, "M1_add0.5_logodds"),
        top_table(c, st, m2, elig, "M2_WLO_token"),
        top_table(c, st, m2, elig, "M2_WLO_token_zrank", sort_score=z),
        top_table(c, st, m3, elig, "M3_WLO_document"),
    ], ignore_index=True)
    save_csv(top, E1 / "E1_候选Top30.csv")

    # Method agreement on shared eligible vocabulary; absolute ranks by |score|.
    summary = []
    for name_a, a_, name_b, b_ in [
        ("M0", gap, "M1", m1), ("M0", gap, "M2", m2), ("M1", m1, "M2", m2),
        ("M2", m2, "M3", m3),
    ]:
        rho = spearmanr(np.abs(a_[elig]), np.abs(b_[elig])).statistic
        for side, sgn in (("C", 1), ("L", -1)):
            ia = set(np.asarray(c.vocab)[elig & (sgn * a_ > 0)][np.argsort(sgn * a_[elig & (sgn * a_ > 0)])[-50:]])
            ii = np.flatnonzero(elig & (sgn * b_ > 0))
            ib = set(np.asarray(c.vocab)[ii[np.argsort(sgn * b_[ii])[-50:]]])
            summary.append({
                "comparison": f"{name_a}_vs_{name_b}", "side": side,
                "jaccard_top50": len(ia & ib) / len(ia | ib),
                "spearman_abs_scores": rho,
            })
    save_csv(pd.DataFrame(summary), E1 / "E1_方法一致性.csv")

    rec = {
        "scope": "overall_dev_dedup_primary", "vocab": len(c.vocab),
        "eligible_primary": int(elig.sum()), "C_bodies": st["m_c"], "L_bodies": st["m_l"],
        "C_tokens": nc, "L_tokens": nl, "prior_fraction": PRIOR_PRIMARY,
        "prior_pseudo_tokens": PRIOR_PRIMARY * (nc + nl),
        "M2_abs_delta_median": float(np.median(np.abs(m2[elig]))),
        "M2_max_abs_delta": float(np.max(np.abs(m2[elig]))),
    }
    (E1 / "E1_摘要.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    for method in ("M2_WLO_token", "M3_WLO_document"):
        print("\n", method)
        for side in ("C", "L"):
            x = top[(top.method == method) & (top.side == side)].head(12)
            print(side, ", ".join(x.term.tolist()))
    log(json.dumps(rec, ensure_ascii=False))


if __name__ == "__main__":
    main()
