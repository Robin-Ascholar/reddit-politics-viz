"""E5: produce the V3-facing tables and verify their counts/evidence."""

from __future__ import annotations

import json
import re
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse

from a3analysis import Corpus
from a3lib import (
    CACHE, E3, E4, E5, PRIOR_PRIMARY, ROOT, WEB_CHROME, eligibility,
    load_matrix, read_csv, save_csv, wlo,
)


def main():
    E5.mkdir(exist_ok=True)
    c = Corpus(*load_matrix())
    st = c.primary_dev()
    raw = read_csv(E3 / "E3_自助法_全部合格词.csv")
    # Official V3-facing schema.  "tokens" means occurrences of THIS term in
    # deduplicated bodies, not the corpus token denominator.
    out = pd.DataFrame({
        "scope": "overall_dev_natural", "term": raw.term, "direction": raw.side,
        "delta": raw.delta, "ci_low": raw.delta_ci_low, "ci_high": raw.delta_ci_high,
        "se_boot": raw.delta_se_boot, "z_boot": raw.z_boot,
        "p_boot_normal": raw.p_boot_normal, "q_BH": raw.q_boot_BH,
        "n_C": raw.n_C.astype(int), "n_L": raw.n_L.astype(int),
        "prev_C": raw.prev_C, "prev_L": raw.prev_L, "prev_diff_C_minus_L": raw.prev_diff_C_minus_L,
        "prev_ci_low": raw.prev_ci_low, "prev_ci_high": raw.prev_ci_high,
        "prev_p_boot_normal": raw.prev_p_boot_normal, "prev_q_BH": raw.prev_q_boot_BH,
        "tokens_C": raw.y_C.astype(int), "tokens_L": raw.y_L.astype(int),
        "support_tier": "primary_T1a", "wlo_main": raw.wlo_main.astype(bool),
        "prev_fdr_sig": raw.prev_fdr_sig.astype(bool),
        "prev_same_direction": raw.prev_same_direction.astype(bool),
        "both_direction_concordant": raw.both_direction_concordant.astype(bool),
        "term_rule_version": "T1a-v1",
        "tokenizer_version": "lowercase_[a-z]{2,}_generic_stopwords_minus_negations_plus_31_chrome",
        "model_version": "WLO-DP_prior0.005_500bodyclusterbootstrap_v1",
    })
    save_csv(out, E5 / "E5_总体_全部合格词.csv")
    top = out[out.wlo_main].copy()
    top["abs_z_boot"] = top.z_boot.abs()
    for side in ("C", "L"):
        x = top[top.direction == side].sort_values("abs_z_boot", ascending=False).head(30).copy()
        x["rank"] = np.arange(1, len(x) + 1)
        save_csv(x, E5 / f"E5_总体Top30_{'保守派C' if side == 'C' else '自由派L'}_原始自然构成.csv")

    # If the source-balanced bootstrap has completed, export its ranked main table.
    src_path = E5 / "E5_源平衡_bootstrap_全部合格词.csv"
    src_meta = {}
    if src_path.exists():
        sr = read_csv(src_path)
        sr2 = sr.copy()
        sr2["direction"] = sr2.side
        sr2["ci_low"] = sr2.delta_ci_low; sr2["ci_high"] = sr2.delta_ci_high
        sr2["q_BH"] = sr2.q_boot_BH
        save_csv(sr2, E5 / "E5_源平衡_全部合格词.csv")
        sm = sr2[sr2.wlo_main].copy()
        for side in ("C", "L"):
            x = sm[sm.direction == side].sort_values("z_boot", key=lambda s: s.abs(), ascending=False).head(30).copy()
            x["rank"] = np.arange(1, len(x) + 1)
            save_csv(x, E5 / f"E5_源平衡Top30_{'保守派C' if side == 'C' else '自由派L'}.csv")
        src_meta = json.loads((E5 / "E5_源平衡_bootstrap_摘要.json").read_text(encoding="utf-8"))

    # Scope metadata for the V3 handoff and report.
    meta_rows = [{
        "scope": "overall_dev_natural", "description": "社区自然分享构成，去重正文，每篇一权",
        "C_bodies": int(st["m_c"]), "L_bodies": int(st["m_l"]),
        "C_tokens_all_tokens": st["n_c"], "L_tokens_all_tokens": st["n_l"],
        "C_distinct_sources": int(c.meta.loc[c.meta.g.eq("C") & c.meta["split"].ne("test"), "source"].nunique()),
        "L_distinct_sources": int(c.meta.loc[c.meta.g.eq("L") & c.meta["split"].ne("test"), "source"].nunique()),
        "prior_fraction": PRIOR_PRIMARY, "bootstrap_B": 500,
        "support_gate": "each side n>=20 and prevalence>=0.05%", "term_rule": "T1a-v1",
    }]
    if src_meta:
        meta_rows.append({
            "scope": "R3_source_balanced_common_sources", "description": "仅96个共同来源，两组重加权到平均来源分布",
            "C_bodies": int(src_meta["C_bodies"]), "L_bodies": int(src_meta["L_bodies"]),
            "C_tokens_all_tokens": np.nan, "L_tokens_all_tokens": np.nan,
            "C_distinct_sources": src_meta["common_sources"], "L_distinct_sources": src_meta["common_sources"],
            "prior_fraction": PRIOR_PRIMARY, "bootstrap_B": src_meta["B"],
            "support_gate": "variant weighted support + T1a", "term_rule": "T1a-v1",
        })
    save_csv(pd.DataFrame(meta_rows), E5 / "scope_meta.csv")

    # Evidence snippets for raw overall top 30 per direction.
    texts = joblib.load(CACHE / "texts.joblib")
    vocab = c.vocab; vj = {w: j for j, w in enumerate(vocab)}
    xcsr = c.X.tocsr()
    evrows = []
    rng = np.random.default_rng(20261221)
    rawtop = out[out.wlo_main].copy()
    chosen = []
    for side in ("C", "L"):
        chosen += rawtop[rawtop.direction == side].sort_values("z_boot", key=lambda s: s.abs(), ascending=False).head(30).term.tolist()
    for term in chosen:
        j = vj[term]
        nz = set(xcsr[:, j].nonzero()[0].tolist())
        pat = re.compile(r"(?i)(?<![a-z])" + re.escape(term) + r"(?![a-z])")
        for g in ("C", "L"):
            candidates = c.meta[(c.meta["split"] != "test") & (c.meta.g == g) & (c.meta.body_id.isin(nz))]
            # deterministic diverse sample: prefer different sources when possible
            ids = candidates.sort_values(["hash"]).reset_index(drop=True)
            if len(ids) == 0:
                continue
            for k in range(min(2, len(ids))):
                row = ids.iloc[(k * max(1, len(ids) // 2)) % len(ids)]
                t = texts[int(row.body_id)]
                m = pat.search(t)
                if not m:
                    # tokenizer word-boundary differs only for rare unicode case
                    m = re.search(re.escape(term), t, flags=re.I)
                snippet = "" if not m else " ".join(t[max(0, m.start() - 170):m.end() + 170].split())
                evrows.append({
                    "term": term, "group": g, "docId": row.docId, "hash": row.hash,
                    "date": row.date, "source": row.source, "topics": row.topics,
                    "count_in_body": int(xcsr[row.body_id, j]),
                    "snippet": snippet,
                })
    ev = pd.DataFrame(evrows)
    save_csv(ev, E5 / "E5_证据样本.csv")

    # Acceptance checks against authoritative point estimates and raw text.
    checks = {}
    checks["export_rows_equal_bootstrap_eligible"] = len(out) == len(raw) == int((eligibility(st["n_cw"], st["n_lw"], st["m_c"], st["m_l"], "primary") & ~np.isin(c.vocab_arr, list(WEB_CHROME))).sum())
    checks["unique_terms"] = bool(out.term.is_unique)
    checks["main_subset_consistent"] = bool(((out.q_BH < .05) & ((out.ci_low > 0) | (out.ci_high < 0))).sum() == int(out.wlo_main.sum()))
    checks["direction_matches_delta"] = bool(((out.delta > 0) == (out.direction == "C")).all())
    # Exact per-row point counts against corpus arrays (not just aggregate ORM-style shortcut).
    idx = np.asarray([vj[t] for t in out.term])
    checks["token_counts_match_matrix"] = bool(np.array_equal(out.tokens_C.to_numpy(), st["y_c"][idx].astype(np.int64)) and np.array_equal(out.tokens_L.to_numpy(), st["y_l"][idx].astype(np.int64)))
    checks["doc_counts_match_matrix"] = bool(np.array_equal(out.n_C.to_numpy(), st["n_cw"][idx].astype(np.int64)) and np.array_equal(out.n_L.to_numpy(), st["n_lw"][idx].astype(np.int64)))
    checks["no_web_chrome_term"] = bool(not (set(out.term) & WEB_CHROME))
    checks["evidence_rows"] = int(len(ev))
    coverage = ev.groupby(["term", "group"]).size().unstack(fill_value=0)
    checks["evidence_each_has_two_per_group"] = bool((coverage[["C", "L"]] >= 2).all().all() and len(coverage) == len(chosen))
    checks["evidence_snippet_contains_term"] = bool(all(re.search(r"(?i)" + re.escape(r.term), r.snippet) is not None for r in ev.itertuples()))
    checks["evidence_count_positive"] = bool((ev.count_in_body > 0).all())
    checks["no_test_evidence"] = bool(not ev.docId.isin(c.meta.loc[c.meta["split"] == "test", "docId"]).any())
    checks["C_bodies_gt_0_and_L_bodies_gt_0"] = bool(st["m_c"] > 0 and st["m_l"] > 0)
    checks["source_balanced_export_present"] = bool(src_path.exists())
    json_path = E5 / "E5_验收.json"
    json_path.write_text(json.dumps({"checks": checks, "all_passed": bool(all(v is True or isinstance(v, int) for v in checks.values()))}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
