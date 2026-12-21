"""E2: term-rule comparison (T0 vs frozen T1) and document-support grid."""

from __future__ import annotations

import json
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer

from a3analysis import Corpus
from a3lib import (
    CACHE, E2, PRIOR_GRID, PRIOR_PRIMARY, SUPPORT_GRID, TOKEN_RE, WEB_CHROME,
    eligibility, load_matrix, save_csv, stopwords, wlo, wlo_variance,
)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def top_terms(vocab, delta, eligible, n=50):
    out = {}
    for side, sgn in (("C", 1), ("L", -1)):
        mask = eligible & (sgn * delta > 0)
        idx = np.flatnonzero(mask)
        order = idx[np.argsort(np.abs(delta[idx]))[::-1][:n]]
        out[side] = vocab[order].tolist()
    return out


def main():
    E2.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    st = c.primary_dev()
    vc, vl, nc, nl = st["y_c"], st["y_l"], st["n_c"], st["n_l"]
    ncw, nlw = st["n_cw"], st["n_lw"]
    mask_dev = c.meta["split"].ne("test")
    idx_c = c.meta.loc[mask_dev & c.meta.g.eq("C"), "body_id"].to_numpy()
    idx_l = c.meta.loc[mask_dev & c.meta.g.eq("L"), "body_id"].to_numpy()

    # T0 contrast: add the retained generic stop-word columns to the T1
    # vocabulary.  This isolates the stop-word decision; extremely rare
    # non-stop tokens (<10 docs globally) remain outside both vocabularies.
    ordered = joblib.load(CACHE / "texts.joblib")
    sw = sorted(stopwords())
    svec = CountVectorizer(
        lowercase=True, token_pattern=r"(?u)\b[a-z]{2,}\b",
        vocabulary={w: i for i, w in enumerate(sw)}, dtype=np.int32,
    )
    S = svec.transform(ordered)
    log("stopword matrix", S.shape, "nnz", S.nnz)

    # T1 primary arrays first.
    elig = eligibility(ncw, nlw, st["m_c"], st["m_l"], "primary")
    delta, _ = wlo(vc, vl, nc, nl, PRIOR_PRIMARY)
    z = delta / np.sqrt(wlo_variance(vc, vl, nc, nl, PRIOR_PRIMARY))
    top_t1 = top_terms(c.vocab_arr, z, elig, 50)
    clean = ~np.isin(c.vocab_arr, list(WEB_CHROME))
    elig_clean = elig & clean
    z_clean = np.where(clean, z, 0.0)
    top_t1a = top_terms(c.vocab_arr, z_clean, elig_clean, 50)

    # Append stopword columns to T1 counts/presence.
    def extended(Srows):
        ys = np.asarray(S[Srows].sum(axis=0)).ravel()
        ns = np.asarray(S[Srows].getnnz(axis=0)).ravel()
        return ys, ns

    syc, snc = extended(idx_c)
    syl, snl = extended(idx_l)
    yc_all = np.r_[vc, syc].astype(float)
    yl_all = np.r_[vl, syl].astype(float)
    ncw_all = np.r_[ncw, snc].astype(float)
    nlw_all = np.r_[nlw, snl].astype(float)
    vocab_all = np.r_[c.vocab_arr, np.asarray(sw, dtype=object)]
    elig_all = eligibility(ncw_all, nlw_all, st["m_c"], st["m_l"], "primary")
    delta_all, _ = wlo(yc_all, yl_all, nc, nl, PRIOR_PRIMARY)
    z_all = delta_all / np.sqrt(wlo_variance(yc_all, yl_all, nc, nl, PRIOR_PRIMARY))
    top_t0 = top_terms(vocab_all, z_all, elig_all, 50)
    rows = []
    for side in ("C", "L"):
        a, b, b_clean = set(top_t0[side]), set(top_t1[side]), set(top_t1a[side])
        rows.append({
            "rule": "T0_no_stopword_removal", "side": side,
            "eligible_terms": int(elig_all.sum()),
            "jaccard_vs_T1_top50": len(a & b) / len(a | b),
            "jaccard_vs_T1a_top50": len(a & b_clean) / len(a | b_clean),
            "only_in_T0": " ".join(sorted(a - b)[:30]),
            "top10": " ".join(top_t0[side][:10]),
        })
        rows.append({
            "rule": "T1_generic_stopwords_raw", "side": side,
            "eligible_terms": int(elig.sum()), "jaccard_vs_T1_top50": 1.0,
            "jaccard_vs_T1a_top50": len(b & b_clean) / len(b | b_clean),
            "only_in_T0": " ".join(sorted(b - b_clean)[:30]),
            "top10": " ".join(top_t1[side][:10]),
        })
        rows.append({
            "rule": "T1a_web_chrome_removed_FROZEN", "side": side,
            "eligible_terms": int(elig_clean.sum()), "jaccard_vs_T1_top50": len(b_clean & b) / len(b_clean | b),
            "jaccard_vs_T1a_top50": 1.0, "only_in_T0": "",
            "top10": " ".join(top_t1a[side][:10]),
        })
    rows.append({
        "rule": "T1a_both_sides_frozen", "side": "both",
        "eligible_terms": int(elig_clean.sum()), "jaccard_vs_T1_top50": np.nan,
        "jaccard_vs_T1a_top50": 1.0, "only_in_T0": "",
        "top10": " | ".join(" ".join(top_t1a[s][:10]) for s in ("C", "L")),
    })
    save_csv(pd.DataFrame(rows), E2 / "E2_词项规则比较.csv")

    # Support grid on the frozen T1 representation.
    grid = []
    for level, (mind, prev) in SUPPORT_GRID.items():
        e = eligibility(ncw, nlw, st["m_c"], st["m_l"], level) & clean
        tops = top_terms(c.vocab_arr, z, e, 50)
        grid.append({
            "level": level, "min_docs_each": mind, "min_prevalence_each": prev,
            "eligible_terms": int(e.sum()),
            **{f"top50_jaccard_vs_primary_{s}": len(set(tops[s]) & set(top_t1a[s])) / len(set(tops[s]) | set(top_t1a[s])) for s in ("C", "L")},
        })
    save_csv(pd.DataFrame(grid), E2 / "E2_支持量网格.csv")

    # Optional T2 (lemmatization) and T3 (bigrams) are not promoted unless
    # they improve stability; this run records their explicit disposition.
    disposition = {
        "T0": "executed: T1 + generic stop words appended; rejected (top list dominated by closed-class words)",
        "T1": "raw generic-stopword-removed representation; retained for audit trail, not final",
        "T1a": "FROZEN final: T1 plus 31 audited website-chrome/HTML tokens hidden from candidate list; all tokens remain in denominators; raw T1 top lists preserved",
        "T2": "not executed: WordNet data not installed; optional lemmatization not required for frozen T1a",
        "T3": "not executed: optional bigram extension not adopted; unigrams keep V3 evidence exact-string compatible",
        "support_primary": SUPPORT_GRID["primary"],
    }
    (E2 / "E2_说明.json").write_text(json.dumps(disposition, ensure_ascii=False, indent=2), encoding="utf-8")
    print(pd.DataFrame(rows).to_string(index=False))
    print(pd.DataFrame(grid).to_string(index=False))
    log("E2 done")


if __name__ == "__main__":
    main()
