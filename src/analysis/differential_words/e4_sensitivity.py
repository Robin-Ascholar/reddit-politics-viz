"""E4: time, source and topic composition sensitivity of the WLO ranking."""

from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from a3analysis import Corpus
from a3lib import (
    E3, E4, PRIOR_PRIMARY, WEB_CHROME, eligibility, jaccard, load_matrix,
    save_csv, wlo, wlo_variance,
)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def top_terms(vocab, delta, eligible, n=50):
    out = {}
    vocab = np.asarray(vocab, dtype=object)
    for side, sgn in (("C", 1), ("L", -1)):
        idx = np.flatnonzero(eligible & (sgn * delta > 0))
        order = idx[np.argsort(np.abs(delta[idx]))[::-1][:n]]
        out[side] = vocab[order].tolist()
    return out


def kish(w):
    w = np.asarray(w, dtype=float)
    return float(w.sum() ** 2 / np.square(w).sum()) if len(w) else float("nan")


def main():
    E4.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    st = c.primary_dev()
    dev = c.meta["split"].ne("test")
    base_elig = eligibility(st["n_cw"], st["n_lw"], st["m_c"], st["m_l"], "primary")
    base_elig &= ~np.isin(c.vocab_arr, list(WEB_CHROME))
    base, _ = wlo(st["y_c"], st["y_l"], st["n_c"], st["n_l"], PRIOR_PRIMARY)
    base_z = base / np.sqrt(wlo_variance(st["y_c"], st["y_l"], st["n_c"], st["n_l"], PRIOR_PRIMARY))
    base_top = {k: set(v) for k, v in top_terms(c.vocab, base_z, base_elig, 50).items()}
    base_order = top_terms(c.vocab, base_z, base_elig, 50)
    base_top100 = sorted(set(base_order["C"]) | set(base_order["L"]))
    word_index = {w: i for i, w in enumerate(c.vocab)}
    base_idx = np.asarray([word_index[w] for w in base_top100])

    results = {}
    summary = []
    detail = {}
    clean = ~np.isin(c.vocab_arr, list(WEB_CHROME))

    def add(name, wc, wl, note=""):
        v = c.weighted_primary(wc, wl)
        d, _ = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY)
        dz = d / np.sqrt(wlo_variance(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY))
        results[name] = {"wc": wc, "wl": wl, "delta": d, "z": dz, "v": v, "note": note}
        ts = {k: set(x) for k, x in top_terms(c.vocab, dz, base_elig, 50).items()}
        elig_v = eligibility(v["n_cw"], v["n_lw"], v["m_c"], v["m_l"], "primary") & clean
        rev = int(np.sum(np.sign(d[base_idx]) != np.sign(base[base_idx])))
        ratio = np.abs(d[base_idx]) / np.maximum(np.abs(base[base_idx]), 1e-12)
        summary.append({
            "variant": name, "note": note,
            "C_bodies": int((wc > 0).sum()), "L_bodies": int((wl > 0).sum()),
            "C_weight_sum": float(wc.sum()), "L_weight_sum": float(wl.sum()),
            "C_tokens_weighted": v["n_c"], "L_tokens_weighted": v["n_l"],
            "C_kish_weighted_bodies": kish(wc[wc > 0]), "L_kish_weighted_bodies": kish(wl[wl > 0]),
            "eligible_terms_variant": int(elig_v.sum()),
            "jaccard_top50_vs_R0_C": jaccard(base_top["C"], ts["C"]),
            "jaccard_top50_vs_R0_L": jaccard(base_top["L"], ts["L"]),
            "direction_reversal_among_R0_top100": rev,
            "median_abs_delta_ratio_among_R0_top100": float(np.median(ratio)),
        })
        detail[name] = d[base_idx].astype(np.float32)
        log(name, "C/L bodies", int((wc > 0).sum()), int((wl > 0).sum()))

    # R0 natural composition.
    add("R0_natural", st["w_c"], st["w_l"], "overall dev, unique body per community, natural time/source/topic composition")

    # R1 common main period and quarter-balanced.
    qmain = list(pd.period_range("2011Q2", "2021Q2", freq="Q").astype(str))
    main_mask = dev & c.meta["q"].isin(qmain)
    add("R1_main_period", c.weights("C", main_mask), c.weights("L", main_mask),
        "2011Q2–2021Q2 common 41-quarter coverage window")

    def stratified_weights(mask, col, levels, target=None, equal=False):
        sub = c.meta.loc[mask]
        wc = np.zeros(c.n_bodies, dtype=float)
        wl = np.zeros(c.n_bodies, dtype=float)
        counts = sub.groupby(["g", col]).size().unstack(fill_value=0)
        # rows g x levels
        mc = int((sub.g == "C").sum()); ml = int((sub.g == "L").sum())
        pc = counts.loc["C"].reindex(levels, fill_value=0) / mc if "C" in counts.index else pd.Series(0, index=levels)
        pl = counts.loc["L"].reindex(levels, fill_value=0) / ml if "L" in counts.index else pd.Series(0, index=levels)
        if equal:
            pi = pd.Series(1.0 / len(levels), index=levels)
        elif target is not None:
            pi = pd.Series(target).reindex(levels).fillna(0)
        else:
            pi = (pc + pl) / 2
        for g, w, m, p, M in (("C", wc, mc, pc, mc), ("L", wl, ml, pl, ml)):
            sg = sub[sub.g == g]
            if len(sg):
                # Each observed level has count > 0 for this group.
                ww = sg[col].map(lambda s: M * pi[s] / max(counts.loc[g].get(s, 0), 1))
                w[sg.body_id.to_numpy()] = ww.to_numpy(dtype=float)
        return wc, wl

    wc_q, wl_q = stratified_weights(main_mask, "q", qmain)
    add("R1_quarter_balanced", wc_q, wl_q,
        "within main period, both groups reweighted to averaged quarter distribution")

    # R2/R3 source-based.
    sub = c.meta.loc[dev]
    sc = sub.groupby(["source", "g"]).size().unstack(fill_value=0).reindex(columns=["C", "L"], fill_value=0)
    sc["C_bodies"] = sc["C"]; sc["L_bodies"] = sc["L"]
    sc["common_ge20"] = (sc.C >= 20) & (sc.L >= 20)
    sc[["C_bodies", "L_bodies", "common_ge20"]].to_csv(E4 / "E4_来源覆盖.csv", index=True, encoding="utf-8-sig")
    common = sc.index[sc.common_ge20].tolist()
    common_mask = dev & c.meta["source"].isin(common)
    add("R2_common_sources", c.weights("C", common_mask), c.weights("L", common_mask),
        "only sources with >=20 unique bodies in both communities (96 sources expected)")
    wc_s, wl_s = stratified_weights(common_mask, "source", common)
    add("R3_source_balanced", wc_s, wl_s,
        "common sources; both groups reweighted to averaged source distribution")
    wc_e, wl_e = stratified_weights(common_mask, "source", common, equal=True)
    add("R3_source_equal", wc_e, wl_e, "common sources; every common source has equal target weight")

    # R4 remove each group's dominant outlet.
    topc = sub.loc[sub.g == "C", "source"].value_counts().idxmax()
    topl = sub.loc[sub.g == "L", "source"].value_counts().idxmax()
    drop_mask = dev & ~((c.meta.g.eq("C") & c.meta.source.eq(topc)) | (c.meta.g.eq("L") & c.meta.source.eq(topl)))
    add("R4_drop_own_top_source", c.weights("C", drop_mask), c.weights("L", drop_mask),
        f"drop C top source {topc} from C and L top source {topl} from L")
    json_dump_extra = {"dropped_C": topc, "dropped_L": topl, "common_sources": len(common)}

    # R5 within-topic WLO.  Topics are frozen A1 M6 labels; each body enters
    # only the topics it has, so no shares are duplicated inside a topic.
    topic_masks = {}
    topic_delta_all = []
    topic_summary = []
    topic_top_rows = []
    for t in [f"T{i:02d}" for i in range(1, 14)]:
        tm = dev & c.meta["topics"].str.split().map(lambda z: t in z)
        topic_masks[t] = tm
        wc = c.weights("C", tm); wl = c.weights("L", tm)
        v = c.weighted_primary(wc, wl)
        d, _ = wlo(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY)
        dz = d / np.sqrt(wlo_variance(v["y_c"], v["y_l"], v["n_c"], v["n_l"], PRIOR_PRIMARY))
        topic_delta_all.append(d.astype(np.float32))
        te = eligibility(v["n_cw"], v["n_lw"], v["m_c"], v["m_l"], "primary")
        te &= ~np.isin(c.vocab_arr, list(WEB_CHROME))
        top = top_terms(c.vocab, dz, te, 30)
        topic_summary.append({
            "topic": t, "C_bodies": len(c.rows("C", tm)), "L_bodies": len(c.rows("L", tm)),
            "C_tokens": v["n_c"], "L_tokens": v["n_l"], "eligible_terms": int(te.sum()),
            "top5_C": " ".join(top["C"][:5]), "top5_L": " ".join(top["L"][:5]),
        })
        for side in ("C", "L"):
            for rank, term in enumerate(top[side], 1):
                j = word_index[term]
                topic_top_rows.append({
                    "topic": t, "side": side, "rank": rank, "term": term,
                    "delta": float(d[j]), "z_analytic": float(dz[j]),
                    "y_C": int(v["y_c"][j]), "y_L": int(v["y_l"][j]),
                    "n_C": int(v["n_cw"][j]), "n_L": int(v["n_lw"][j]),
                    "prev_C": v["n_cw"][j] / v["m_c"], "prev_L": v["n_lw"][j] / v["m_l"],
                })
    np.save(E4 / "E4_R5_topic_delta_float32.npy", np.vstack(topic_delta_all))
    tsdf = pd.DataFrame(topic_summary)
    save_csv(tsdf, E4 / "E4_R5_主题摘要.csv")
    save_csv(pd.DataFrame(topic_top_rows), E4 / "E4_R5_分主题Top30.csv")
    # For baseline top100: in how many topics is direction same as R0?
    topic_delta_all = np.vstack(topic_delta_all)
    sign_consistency = []
    for w in base_top100:
        j = word_index[w]
        tc = int(np.sum(np.sign(topic_delta_all[:, j]) == np.sign(base[j])))
        sign_consistency.append({
            "term": w, "R0_side": "C" if base[j] > 0 else "L", "R0_delta": float(base[j]),
            "topics_available": 13, "topics_same_direction": tc,
            "topics_reversed": 13 - tc,
        })
    save_csv(pd.DataFrame(sign_consistency), E4 / "E4_R5_总体Top100跨主题方向.csv")

    # Details and summaries.
    sdf = pd.DataFrame(summary)
    save_csv(sdf, E4 / "E4_口径汇总.csv")
    dd = pd.DataFrame({"term": base_top100, "R0_side": ["C" if base[i] > 0 else "L" for i in base_idx], "R0_delta": base[base_idx]})
    for name, vals in detail.items():
        dd[f"delta_{name}"] = vals
        dd[f"reversed_{name}"] = np.sign(vals) != np.sign(base[base_idx])
    save_csv(dd, E4 / "E4_Top100敏感性明细.csv")
    json_dump_extra["base_top100"] = len(base_top100)
    json_dump_extra["ranking"] = "abs analytic WLO z among primary-support T1a terms"
    json_dump_extra["topic_summary"] = topic_summary
    (E4 / "E4_摘要.json").write_text(json.dumps(json_dump_extra, ensure_ascii=False, indent=2), encoding="utf-8")
    print(sdf.to_string(index=False))
    print("\nTopics")
    print(tsdf[["topic", "C_bodies", "L_bodies", "eligible_terms", "top5_C", "top5_L"]].to_string(index=False))
    # Save top terms under each sensitivity definition (for reading the
    # composition-standardized vocabulary, not only overlap statistics).
    vt_rows = []
    for name, r in results.items():
        v = r["v"]
        ev = eligibility(v["n_cw"], v["n_lw"], v["m_c"], v["m_l"], "primary") & clean
        tops = top_terms(c.vocab, r["z"], ev, 40)
        for side in ("C", "L"):
            for rank, term in enumerate(tops[side], 1):
                j = word_index[term]
                vt_rows.append({
                    "variant": name, "side": side, "rank": rank, "term": term,
                    "z_analytic": float(r["z"][j]), "delta": float(r["delta"][j]),
                    "prev_C": v["n_cw"][j] / v["m_c"], "prev_L": v["n_lw"][j] / v["m_l"],
                })
    save_csv(pd.DataFrame(vt_rows), E4 / "E4_各口径Top40.csv")


if __name__ == "__main__":
    main()
