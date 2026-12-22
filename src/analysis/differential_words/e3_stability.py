"""E3: weight dependence, hash-level half-split stability, prior grid and ranking."""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from a3analysis import Corpus
from a3lib import (
    CACHE, E3, PRIOR_GRID, PRIOR_PRIMARY, SEED, WEB_CHROME, eligibility, jaccard,
    load_matrix, save_csv, wlo, wlo_variance,
)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def top_sets(vocab, score, eligible, n=50):
    out = {}
    for side, sgn in (("C", 1), ("L", -1)):
        idx = np.flatnonzero(eligible & (sgn * score > 0))
        out[side] = set(vocab[idx[np.argsort(np.abs(score[idx]))[::-1][:n]]])
    return out


def zscore(v, frac):
    d, a = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], frac)
    return d, d / np.sqrt(wlo_variance(v["y_c"], v["y_l"], v["n_c"], v["n_l"], frac, a))


def main():
    E3.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    st = c.primary_dev()
    base_elig = eligibility(st["n_cw"], st["n_lw"], st["m_c"], st["m_l"], "primary")
    base_elig &= ~np.isin(c.vocab_arr, list(WEB_CHROME))
    base, _ = wlo(st["y_c"], st["y_l"], st["n_c"], st["n_l"], PRIOR_PRIMARY)
    base_z = base / np.sqrt(wlo_variance(st["y_c"], st["y_l"], st["n_c"], st["n_l"], PRIOR_PRIMARY))
    base_top = top_sets(c.vocab_arr, base_z, base_elig)
    log("baseline eligible", int(base_elig.sum()))

    # ---- S1: how a document contributes -----------------------------------
    rows = []
    weights_defs = {}
    dev = c.meta["split"].ne("test")
    wc_share = c.weights("C", dev, "share_count")
    wl_share = c.weights("L", dev, "share_count")
    wc_equal = c.weights("C", dev)
    wl_equal = c.weights("L", dev)
    wc_equal = np.divide(wc_equal, c.body_tokens, out=np.zeros(c.n_bodies), where=c.body_tokens > 0)
    wl_equal = np.divide(wl_equal, c.body_tokens, out=np.zeros(c.n_bodies), where=c.body_tokens > 0)
    variants = {
        "primary_unique_body": st,
        "share_weighted": c.weighted_primary(wc_share, wl_share),
        "equal_length_weighted": c.weighted_primary(wc_equal, wl_equal),
    }
    for name, v in variants.items():
        d, z = zscore(v, PRIOR_PRIMARY)
        ts = top_sets(c.vocab_arr, z, base_elig)
        common = np.flatnonzero(base_elig)
        rho = spearmanr(base_z[common], z[common]).statistic
        rows.append({
            "variant": name,
            "C_weight_sum": float(v["w_c"].sum()), "L_weight_sum": float(v["w_l"].sum()),
            "C_tokens": v["n_c"], "L_tokens": v["n_l"],
            "jaccard_top50_C": jaccard(base_top["C"], ts["C"]),
            "jaccard_top50_L": jaccard(base_top["L"], ts["L"]),
            "spearman_z_eligible": rho,
        })
        weights_defs[name] = z.astype(np.float32)
    save_csv(pd.DataFrame(rows), E3 / "E3_S1_权重口径.csv")
    print(pd.DataFrame(rows).to_string(index=False))

    # ---- S2: deterministic hash-stratified halves --------------------------
    # Membership category x coarse source bucket x year bin.  A shared body is
    # always in the same half for both communities.
    active = c.active_dev.copy()
    sub = c.meta.loc[dev]
    all_bodies = np.flatnonzero(active)
    mem = sub.groupby("body_id")["g"].agg(lambda x: "".join(sorted(set(x)))).to_dict()
    # first canonical row per body for attributes; C row when shared
    attr = sub.sort_values("g").drop_duplicates("body_id").set_index("body_id")
    top_sources = set(sub["source"].value_counts().head(12).index)
    rng = np.random.default_rng(SEED)
    half = np.full(c.n_bodies, -1, dtype=np.int8)
    strata = {}
    for bid in all_bodies:
        row = attr.loc[bid]
        src = row["source"] if row["source"] in top_sources else "__other__"
        yr = "pre2013" if row["year"] <= 2012 else ("2013_2016" if row["year"] <= 2016 else "2017plus")
        key = (mem[bid], src, yr)
        strata.setdefault(key, []).append(int(bid))
    for key, ids in strata.items():
        ids = np.asarray(ids)
        rng.shuffle(ids)
        half[ids] = np.arange(len(ids)) % 2
    assert (half[all_bodies] >= 0).all()
    half_rows = []
    half_delta = {}
    for h in (0, 1):
        hidx = set(np.flatnonzero(half == h).tolist())
        m = dev & c.meta["body_id"].isin(hidx)
        v = c.weighted_primary(c.weights("C", m), c.weights("L", m))
        d, z = zscore(v, PRIOR_PRIMARY)
        half_delta[h] = z
        ts = top_sets(c.vocab_arr, z, base_elig)
        half_rows.append({
            "half": h, "C_bodies": int(v["m_c"]), "L_bodies": int(v["m_l"]),
            **{f"top50_jaccard_vs_full_{s}": jaccard(base_top[s], ts[s]) for s in ("C", "L")},
        })
    common = np.flatnonzero(base_elig)
    half_agree = {
        "spearman_z_half0_vs_half1_eligible": spearmanr(half_delta[0][common], half_delta[1][common]).statistic,
        "top50_jaccard_half0_vs_half1_C": jaccard(top_sets(c.vocab_arr, half_delta[0], base_elig)["C"], top_sets(c.vocab_arr, half_delta[1], base_elig)["C"]),
        "top50_jaccard_half0_vs_half1_L": jaccard(top_sets(c.vocab_arr, half_delta[0], base_elig)["L"], top_sets(c.vocab_arr, half_delta[1], base_elig)["L"]),
        "half0_direction_agreement": float(np.mean(np.sign(half_delta[0][common]) == np.sign(base_z[common]))),
        "C_bodies_half0": int(half_rows[0]["C_bodies"]), "L_bodies_half0": int(half_rows[0]["L_bodies"]),
    }
    save_csv(pd.DataFrame(half_rows), E3 / "E3_S2_两半稳定性.csv")
    (E3 / "E3_S2_摘要.json").write_text(json.dumps(half_agree, ensure_ascii=False, indent=2), encoding="utf-8")
    print(half_agree)

    # ---- S3: prior strength ------------------------------------------------
    prior_rows = []
    for frac in PRIOR_GRID:
        d, z = zscore(st, frac)
        ts = top_sets(c.vocab_arr, z, base_elig)
        prior_rows.append({
            "prior_fraction": frac, "prior_pseudo_tokens": frac * (st["n_c"] + st["n_l"]),
            "jaccard_top50_C_vs_primary": jaccard(base_top["C"], ts["C"]),
            "jaccard_top50_L_vs_primary": jaccard(base_top["L"], ts["L"]),
            "spearman_z_vs_primary": spearmanr(base_z[common], z[common]).statistic,
            "max_abs_delta": float(np.max(np.abs(d[base_elig]))),
        })
    save_csv(pd.DataFrame(prior_rows), E3 / "E3_S3_先验强度.csv")
    print(pd.DataFrame(prior_rows).to_string(index=False))

    # ---- S4: sort by |z| versus |delta| -----------------------------------
    _, a = wlo(st["y_c"], st["y_l"], st["n_c"], st["n_l"], PRIOR_PRIMARY)
    z = base_z
    abs_delta_top = top_sets(c.vocab_arr, base, base_elig)
    abs_z_top = top_sets(c.vocab_arr, z, base_elig)
    sort_rows = [{
        "comparison": "rank_abs_delta_vs_rank_abs_analytic_z",
        "jaccard_top50_C": jaccard(abs_delta_top["C"], abs_z_top["C"]),
        "jaccard_top50_L": jaccard(abs_delta_top["L"], abs_z_top["L"]),
        "spearman_abs_delta_vs_abs_z": spearmanr(np.abs(base[base_elig]), np.abs(z[base_elig])).statistic,
        "decision": "z-rank frozen: |delta| alone promotes very rare extreme-contrast words; z balances effect and precision",
    }]
    save_csv(pd.DataFrame(sort_rows), E3 / "E3_S4_排序比较.csv")
    print(sort_rows[0])

    np.savez_compressed(E3 / "E3_primary_arrays.npz", delta=base.astype(np.float32), z=z.astype(np.float32), eligible=base_elig)


if __name__ == "__main__":
    main()
