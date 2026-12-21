"""独立验收 A5 E0–E6 产物并生成 SHA-256 清单。

不修改 E0–E5 结果；只写 A5_验收.json / 验收汇总.json / 产物清单_SHA256.csv。
"""
from __future__ import annotations

import json
import itertools
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import hypergeom

from a5lib import ROOT, CACHE, RAW, RAW_MANIFEST
from a5lib import ensure_dirs, sha256_file, bh_fdr

E0 = ROOT / "E0_数据口径与对账"
E2 = ROOT / "E2_活跃门槛与支持量"
E3 = ROOT / "E3_社区对与零模型"
E4 = ROOT / "E4_桥梁账号与证据"
E5 = ROOT / "E5_稳健性"
E6 = ROOT / "E6_正式分析与交付"


def main() -> None:
    ensure_dirs()
    checks = []

    def ck(name: str, cond: bool, detail=""):
        checks.append({"check": name, "passed": bool(cond), "detail": str(detail)})
        if not cond:
            print("FAIL", name, detail)

    # ---------- 输入、E0 ----------
    raw_manifest = json.loads(RAW_MANIFEST.read_text(encoding="utf-8"))
    expected = raw_manifest["files"][0]["sha256"]
    ck("raw_exists_and_sha256", RAW.exists() and sha256_file(RAW) == expected, str(RAW))
    e0 = json.loads((E0 / "A5_E0_对账.json").read_text(encoding="utf-8"))
    msgs = pd.read_parquet(E0 / "A5_消息索引.parquet")
    posts = pd.read_parquet(CACHE / "posts_full.parquet")
    ck("e0_unique_message_count", len(msgs) == 421310 == e0["qualified_unique_messages"], len(msgs))
    ck("e0_message_key_unique", msgs["msg_key"].nunique() == len(msgs), msgs["msg_key"].nunique())
    ck("e0_valid_author_messages", int(msgs["author_valid"].sum()) == 414701 == e0["qualified_messages_authors_valid"])
    ck("e0_invalid_author_messages", int((~msgs["author_valid"]).sum()) == 6609)
    ck("e0_removed_unique", int(msgs["removed_or_empty"].sum()) == 232 == e0["qualified_removed_or_empty_unique_messages"])
    ck("e0_posts_proxy_count", len(posts) == 17280 == e0["qualified_unique_posts"])
    ck("e0_author_count", msgs.loc[msgs["author_valid"], "account_id"].nunique() == 96467 == e0["qualified_valid_message_authors"])
    ck("e0_time_range", e0["qualified_min_utc"].startswith("2024-07-01") and e0["qualified_max_utc"].startswith("2024-11-08"))
    ck("e0_valid_authors_seen_all_communities_le_23", msgs.loc[msgs["author_valid"], "community"].nunique() == 23)
    ck("e0_no_duplicate_keys", not msgs["msg_key"].duplicated().any())

    # ---------- E2 / 主口径 ----------
    wide = pd.read_parquet(CACHE / "main_counts_matrix.parquet")
    acct = pd.read_csv(E6 / "A5_账号_主口径.csv", encoding="utf-8-sig", dtype={"account_id": str})
    dec = json.loads((E2 / "E2_主门槛决定.json").read_text(encoding="utf-8"))
    N, K = wide.shape
    ck("main_shape", (N, K) == (19831, 23) == (dec["N_active"], dec["communities"]), (N, K))
    ck("main_accounts_unique", wide.index.is_unique and wide.index.nunique() == N)
    ck("main_no_zero_rows", bool((wide.sum(axis=1) >= 5).all()))
    ck("main_counts_nonnegative_integers", bool((wide.to_numpy() >= 0).all() and np.issubdtype(wide.to_numpy().dtype, np.number)))
    ck("main_community_sizes", dict(zip(wide.columns, wide.gt(0).sum().astype(int).tolist())) == dec["community_sizes"])
    ck("main_bridge_count", int((wide.gt(0).sum(axis=1) >= 2).sum()) == 4458 == dec["bridges"])
    ck("main_no_confirmed_bots", not (set(wide.index) & set(dec["confirmed_bot_account_ids"])))
    ck("main_account_table_matches", set(acct["account_id"]) == set(wide.index) and len(acct) == N)
    ck("main_account_scores_match_wide", int(np.abs(acct.set_index("account_id").loc[wide.index, "W_u"].to_numpy() - wide.sum(axis=1).to_numpy()).max()) == 0)
    # recompute expH
    P = wide.to_numpy(float) / wide.sum(axis=1).to_numpy(float)[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        exp_h = np.exp(-np.nansum(np.where(P > 0, P * np.log(P), 0.0), axis=1))
    ck("expH_recomputed", float(np.nanmax(np.abs(exp_h - acct.set_index("account_id").loc[wide.index, "exp_H_u"].to_numpy()))) < 1e-11)
    aa = acct.set_index("account_id").loc[wide.index]
    k = wide.gt(0).sum(axis=1).to_numpy()
    ck("expH_ci_brackets_point", bool(((aa["expH_ci_low"].to_numpy() <= aa["exp_H_u"].to_numpy() + 1e-9) & (aa["exp_H_u"].to_numpy() <= aa["expH_ci_high"].to_numpy() + 1e-9)).all()))
    ck("single_community_expH_one", bool(np.allclose(aa.loc[k == 1, "exp_H_u"], 1.0)))
    ck("bridge_table_count", len(pd.read_csv(E6 / "A5_账号_桥梁.csv", encoding="utf-8-sig", dtype={"account_id": str})) == 4458)
    acct_long = pd.read_csv(E6 / "A5_账号社区_参与长表.csv", encoding="utf-8-sig", dtype={"account_id": str})
    ck("long_table_edges", len(acct_long) == int(wide.gt(0).sum().sum()), len(acct_long))
    recalc_w = acct_long.groupby("account_id")["w_uv"].sum().reindex(wide.index).fillna(0).astype(int)
    ck("long_table_row_sums_match", np.array_equal(recalc_w.to_numpy(), wide.sum(axis=1).to_numpy()))

    # ---------- E3 / 正式社区对 ----------
    p = pd.read_csv(E6 / "A5_社区对_共参与.csv", encoding="utf-8-sig")
    cols = list(wide.columns)
    ck("pairs_count", len(p) == 253 == K * (K - 1) // 2, len(p))
    ck("pairs_unique_unordered", len({tuple(sorted((a, b))) for a, b in zip(p.a, p.b)}) == 253 and (p.a < p.b).all())
    expected_pairs = set(itertools.combinations(cols, 2))
    ck("pairs_all_canonical", {tuple(sorted((a, b))) for a, b in zip(p.a, p.b)} == expected_pairs)
    M = wide.gt(0).to_numpy().astype(int)
    na = M.sum(axis=0); n_map = dict(zip(cols, na))
    idx = {c: i for i, c in enumerate(cols)}
    ok_c = True; max_j_diff = 0; max_lift_diff = 0; max_exp_diff = 0; ci_bracket = True
    for r in p.itertuples(index=False):
        i, j = idx[r.a], idx[r.b]
        c = int(M[:, i] @ M[:, j])
        if int(r.c_ab) != c or int(r.n_a) != int(na[i]) or int(r.n_b) != int(na[j]) or int(r.N_active) != N:
            ok_c = False; break
        J = c / (na[i] + na[j] - c)
        max_j_diff = max(max_j_diff, abs(J - r.jaccard))
        if c > 0:
            max_lift_diff = max(max_lift_diff, abs(c * N / (na[i] * na[j]) - r.lift))
        max_exp_diff = max(max_exp_diff, abs(na[i] * na[j] / N - r.expected_c))
        if bool(r.support_ok) and not (r.jaccard_ci_low <= r.jaccard + 1e-12 and r.jaccard <= r.jaccard_ci_high + 1e-12):
            ci_bracket = False
    ck("pairs_c_n_recomputed", ok_c and max_j_diff < 1e-12 and max_lift_diff < 1e-10 and max_exp_diff < 1e-9, (max_j_diff, max_lift_diff, max_exp_diff))
    expected_sup = (p.c_ab >= 10) & (p.n_a >= 30) & (p.n_b >= 30)
    ck("pair_support_rule", bool((expected_sup == p.support_ok.astype(bool)).all()), int(p.support_ok.sum()))
    ck("pair_jaccard_ci_brackets_point", ci_bracket)
    ck("tier_counts", p.support_ok.astype(bool).sum() == 96 and p.loc[p.support_ok.astype(bool), "tier"].value_counts().to_dict() == {"C_描述性未校准": 47, "A_双基线一致": 33, "B_仅配置零模型": 16})
    ck("low_support_status", (p.loc[~p.support_ok.astype(bool), "tier"] == "NA_低支持").all())
    ck("tier_A_requires_both", bool((p.loc[p.tier == "A_双基线一致", "signal_both_baselines"].astype(bool)).all()))
    ck("tier_B_only_config", bool((p.loc[p.tier == "B_仅配置零模型", "config_enriched"].astype(bool)).all() and (~p.loc[p.tier == "B_仅配置零模型", "signal_both_baselines"].astype(bool)).all()))
    # BH config recompute on supported using q values
    sup = p[p.support_ok.astype(bool)].copy()
    q_re = bh_fdr(sup["p_config_two_sided"].to_numpy())
    ck("q_BH_config_recomputed", float(np.nanmax(np.abs(q_re - sup["q_BH_config"].to_numpy()))) < 1e-12)
    # hypergeom p recompute for few/all supported
    p_re = []
    for r in sup.itertuples(index=False):
        c = int(r.c_ab)
        hi = hypergeom.sf(c - 1, N, int(r.n_a), int(r.n_b))
        lo = hypergeom.cdf(c, N, int(r.n_a), int(r.n_b))
        p_re.append(min(1.0, 2 * min(float(hi), float(lo))))
    ck("p_hypergeom_recomputed", float(np.nanmax(np.abs(np.array(p_re) - sup["p_hypergeom_two_sided"].to_numpy()))) < 1e-10)
    ck("raw_top10_lift_below1", int((sup.sort_values("c_ab", ascending=False).head(10)["lift"] < 1).sum()) == 5)
    ck("config_null_file", (CACHE / "null_config_pairs.npz").exists() and len(np.load(CACHE / "null_config_pairs.npz")["c_null"]) == 200)
    ck("config_null_degree_sum_constant", abs(float(np.load(CACHE / "null_config_pairs.npz")["c_null"].mean(axis=1).mean()) - float(p["c_ab"].mean())) < 0.5)

    # ---------- E4 证据 ----------
    ev = pd.read_csv(E6 / "A5_内容证据样本.csv", encoding="utf-8-sig", dtype={"account_id": str})
    ck("evidence_n_110", len(ev) == 110 and ev["msg_key"].nunique() == 110)
    ck("evidence_12_accounts_19_communities", ev["account_id"].nunique() == 12 and ev["community"].nunique() == 19)
    ck("evidence_ids_unique", ev["evidence_id"].nunique() == 110)
    evsum = pd.read_csv(E6 / "A5_内容证据_分类汇总.csv", encoding="utf-8-sig")
    counts = ev["theme_code"].value_counts().to_dict()
    ck("evidence_theme_counts", counts == evsum.set_index("theme_code")["n"].to_dict() and sum(counts.values()) == 110, counts)
    ck("evidence_substantive_count", int(ev["substantive_political"].sum()) == 91)
    ck("evidence_excerpts_present", bool(ev["content_excerpt"].fillna("").str.len().ge(10).all()))
    high = pd.read_csv(E6 / "A5_账号_高稳健桥梁_top20.csv", encoding="utf-8-sig", dtype={"account_id": str})
    ck("evidence_frame_is_top12_expH_lower", set(ev["account_id"].unique()) == set(high.head(12)["account_id"]), list(set(ev.account_id.unique()) - set(high.head(12).account_id)))
    ck("evidence_ai_disclosed", bool(ev["ai_assisted"].astype(bool).all()) and "单人" in str(ev["reviewer"].iloc[0]))
    # evidence rows belong to account/community in main network
    pair_members = set(zip(wide.index, ""))  # not needed
    ok_ev = True
    for r in ev.itertuples(index=False):
        if r.account_id not in wide.index or r.community not in wide.columns or wide.loc[r.account_id, r.community] <= 0:
            ok_ev = False; break
    ck("evidence_belongs_to_main_participation", ok_ev)

    # ---------- E5 ----------
    e5 = pd.read_csv(E5 / "E5_稳健性汇总.csv", encoding="utf-8-sig")
    ck("e5_scenarios", len(e5) >= 12 and "R0_main" in set(e5.scenario) and "R1_occurrences_m5" in set(e5.scenario))
    ck("e5_r1_inflation", int(e5.loc[e5.scenario == "R1_occurrences_m5", "N_active"].iloc[0]) == 30521)
    ck("e5_time_instability_recorded", int(e5.loc[e5.scenario == "R5_second_half", "supported_pairs"].iloc[0]) == 14)
    ck("e5_no_unrun_claims", all(k in json.loads((E5 / "E5_结果.json").read_text(encoding="utf-8"))["not_run"] for k in ["same_thread_co_presence", "direct_reply_extension", "A1_A2_A3_label_transfer"]))

    # ---------- 文件、图、V5、元数据 ----------
    figs = ["图1_门槛网格.png", "图2_原始计数_vs_Jaccard.png", "图3_社区共同活跃网络_A级.png", "图4_桥梁账号_有效广度与不确定性.png", "图5_内容证据样例主题.png", "图6_稳健性对照.png"]
    ck("figures_exist_nonempty", all((E6 / f).exists() and (E6 / f).stat().st_size > 10000 for f in figs))
    v5 = json.loads((E6 / "A5_V5交接contract.json").read_text(encoding="utf-8"))
    ck("v5_contract_boundaries", v5["directed"] is False and v5["source_role"] == "supplementary_reference" and v5["official_course_dataset"] is False and v5["relation_type"] == "cross_community_participation")
    ck("v5_forbids_directed_arrows", any("有向" in x for x in v5["forbidden"]))
    # V5 节点契约：必须指向含 community 字段的社区网络指标表，并覆盖所有社区对端点。
    nodes_rel = v5.get("nodes_file")
    nodes_path = E6 / str(nodes_rel)
    nodes = pd.read_csv(nodes_path, encoding="utf-8-sig") if nodes_path.exists() else pd.DataFrame()
    node_col = v5.get("node_id")
    edge_cols = v5.get("edge_ids", [])
    edges = pd.read_csv(E6 / v5["edges_file"], encoding="utf-8-sig")
    nodes_ok = node_col in nodes.columns and nodes[node_col].notna().all() and nodes[node_col].is_unique
    node_set = set(nodes[node_col].astype(str)) if nodes_ok else set()
    edge_endpoints = set(edges[edge_cols].to_numpy().ravel().astype(str).tolist())
    pair_endpoints = set(p["a"].astype(str)) | set(p["b"].astype(str))
    ck("v5_nodes_file_is_community_metrics", nodes_rel == "A5_社区网络指标.csv" and nodes_path.exists(), nodes_rel)
    ck("v5_node_id_field_unique_nonmissing", bool(nodes_ok) and node_col == "community" and len(nodes) == 23, node_col)
    ck("v5_nodes_cover_all_edge_endpoints", len(node_set) == 23 and len(edge_endpoints) == 23 and edge_endpoints <= node_set, sorted(edge_endpoints - node_set))
    ck("v5_nodes_equal_all_pair_endpoints", node_set == edge_endpoints == pair_endpoints, sorted(node_set ^ pair_endpoints))
    meta = json.loads((E6 / "A5_元数据.json").read_text(encoding="utf-8"))
    ck("metadata_counts", meta["counts"]["active_main_accounts"] == 19831 and meta["counts"]["pairs_supported"] == 96 and meta["counts"]["bridge_accounts"] == 4458)
    ck("report_exists", (ROOT / "报告.md").exists() and (ROOT / "README.md").exists() and (ROOT / "实验设计.md").exists())
    ck("no_direct_reply_claim_in_formal_pair", not any(x in p["claim_label"].str.cat(sep=" ") for x in ["互回复", "直接回复"]))

    passed = all(c["passed"] for c in checks)
    failed = [c for c in checks if not c["passed"]]
    result = {
        "analysis_version": "A5-v1.0", "verified_utc": datetime.now(timezone.utc).isoformat(),
        "passed": passed, "checks_total": len(checks), "checks_passed": sum(c["passed"] for c in checks),
        "failed": failed, "checks": checks,
        "key_numbers": {
            "unique_messages": 421310, "valid_message_authors": 96467, "active_accounts": 19831,
            "bridges": 4458, "supported_pairs": 96, "tier_A": 33, "tier_B": 16, "tier_C": 47,
            "evidence_messages": 110, "evidence_accounts": 12, "evidence_communities": 19,
        },
    }
    (E6 / "A5_验收.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "验收汇总.json").write_text(json.dumps({
        "analysis_version": "A5-v1.0", "verified_utc": result["verified_utc"], "passed": passed,
        "checks_total": len(checks), "checks_passed": result["checks_passed"], "failed": failed,
        "key_numbers": result["key_numbers"], "detail": "E6_正式分析与交付/A5_验收.json",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # master manifest: all deliverables/scripts/docs outside cache; exclude transient pycache and manifest itself
    exclude_names = {"产物清单_SHA256.csv"}
    rows = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if rel.parts and rel.parts[0] in {"cache", "__pycache__"}:
            continue
        if "__pycache__" in rel.parts or path.name in exclude_names or path.name.endswith(".pyc"):
            continue
        rows.append({"路径": rel.as_posix(), "字节": path.stat().st_size, "SHA256": sha256_file(path)})
    man = pd.DataFrame(rows)
    man.to_csv(ROOT / "产物清单_SHA256.csv", index=False, encoding="utf-8-sig")
    if not passed:
        for f in failed:
            print("FAILED:", f["check"], f["detail"])
        raise SystemExit(1)
    print(f"PASSED {result['checks_passed']}/{len(checks)} checks; manifest rows={len(man)}")
    print(json.dumps(result["key_numbers"], ensure_ascii=False))


if __name__ == "__main__":
    main()
