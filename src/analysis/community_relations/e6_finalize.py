"""E6：把 E0–E5 结果收口为正式表、主要发现、元数据与 V5 交接契约。"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import numpy as np
import pandas as pd
import networkx as nx

from a5lib import ROOT, CACHE, ensure_dirs, write_json, read_json, save_df, copy_to, VERSION, SEED

E6 = ROOT / "E6_正式分析与交付"


def main() -> None:
    ensure_dirs()
    pairs = pd.read_csv(CACHE / "pairs_main_full.csv", encoding="utf-8-sig")
    e2 = read_json(ROOT / "E2_活跃门槛与支持量" / "E2_主门槛决定.json")
    e0 = read_json(ROOT / "E0_数据口径与对账" / "A5_E0_对账.json")
    e3 = read_json(ROOT / "E3_社区对与零模型" / "E3_零模型与指标比较.json")
    e4 = read_json(ROOT / "E4_桥梁账号与证据" / "E4_账号指标决定.json")
    e5 = read_json(ROOT / "E5_稳健性" / "E5_结果.json")
    acct = pd.read_csv(CACHE / "accounts_e4_metrics.csv", encoding="utf-8-sig", dtype={"account_id": str})
    wide = pd.read_parquet(CACHE / "main_counts_matrix.parquet")
    N = len(wide)

    # -------- 社区对正式表与分级 --------
    p = pairs.copy()
    p["N_active"] = N
    p["tier"] = np.select(
        [p["signal_both_baselines"].astype(bool) & p["support_ok"].astype(bool),
         p["config_enriched"].astype(bool) & p["support_ok"].astype(bool)],
        ["A_双基线一致", "B_仅配置零模型"], default="C_描述性未校准",
    )
    p.loc[~p["support_ok"].astype(bool), "tier"] = "NA_低支持"
    tier_label = {
        "A_双基线一致": "共同活跃相对集中；边际独立(Lift)与度数保持零模型均支持（A级描述性候选）",
        "B_仅配置零模型": "相对度数保持随机有正信号；相对边际独立未富集或不确定（B级条件性）",
        "C_描述性未校准": "有描述性 Jaccard 重叠，但配置零模型校正后不支持高于随机（C级探索/阴性）",
        "NA_低支持": "低支持：c<10 或任一社区 n<30；不进入默认排名或结论",
    }
    p["claim_label"] = p["tier"].map(tier_label)
    # 便于前端/报告的主排序：A/B 在前，再按 Jaccard；低支持置底且不隐藏
    tier_order = {"A_双基线一致": 0, "B_仅配置零模型": 1, "C_描述性未校准": 2, "NA_低支持": 3}
    p["tier_order"] = p["tier"].map(tier_order)
    p = p.sort_values(["tier_order", "jaccard", "c_ab"], ascending=[True, False, False]).reset_index(drop=True)
    pair_cols = [
        "a", "b", "pair", "N_active", "n_a", "n_b", "c_ab", "expected_c", "c_null_mean", "c_null_sd",
        "c_ci_low", "c_ci_high", "jaccard", "jaccard_ci_low", "jaccard_ci_high",
        "lift", "lift_ci_low", "lift_ci_high",
        "p_hypergeom_two_sided", "q_BH_hypergeom", "config_excess", "p_config_upper",
        "p_config_two_sided", "q_BH_config", "support_ok", "support_status",
        "config_enriched", "independence_enriched", "independence_below", "signal_both_baselines",
        "tier", "tier_order", "claim_label",
    ]
    p_out = p[pair_cols].copy()
    p_out["support_ok"] = p_out["support_ok"].astype(bool)
    for c in ["config_enriched", "independence_enriched", "independence_below", "signal_both_baselines"]:
        p_out[c] = p_out[c].astype(bool)
    save_df(p_out, E6 / "A5_社区对_共参与.csv")
    save_df(p_out[p_out["tier"] == "A_双基线一致"].head(20), E6 / "A5_社区对_A级_top20.csv")
    save_df(p_out[p_out["tier"] == "B_仅配置零模型"], E6 / "A5_社区对_B级_条件性.csv")
    save_df(p_out[p_out["tier"] == "NA_低支持"], E6 / "A5_社区对_低支持.csv")

    # -------- 账号正式表 --------
    acct_out = acct.copy()
    acct_out["eligible_main"] = True
    acct_out["bot_confirmed_excluded"] = True
    # 清理重复/派生列名，保持可读
    cols_order = [
        "account_id", "W_u", "k_u", "H_u", "exp_H_u", "expH_ci_low", "expH_ci_high", "expH_ci_width",
        "cross_community_share", "evenness_H_logk", "primary_community", "max_share",
        "expected_k_global_message_null", "k_excess_vs_global_null", "bridge_k_ge2",
        "rank_expH", "rank_expH_lower", "rank_k", "rank_W", "rank_cross_share",
        "eligible_main", "bot_confirmed_excluded",
    ]
    acct_out = acct_out[cols_order].copy()
    save_df(acct_out, E6 / "A5_账号_主口径.csv")
    br = acct_out[acct_out["bridge_k_ge2"]].sort_values(["exp_H_u", "W_u", "account_id"], ascending=[False, False, True]).reset_index(drop=True)
    br["bridge_rank_expH"] = np.arange(1, len(br) + 1)
    br["rank_expH_lower"] = br["expH_ci_low"].rank(ascending=False, method="min").astype(int)
    save_df(br, E6 / "A5_账号_桥梁.csv")
    stable = br.sort_values(["expH_ci_low", "exp_H_u", "W_u", "account_id"], ascending=[False, False, False, True]).head(20).reset_index(drop=True)
    stable.insert(0, "robust_frame_rank", np.arange(1, len(stable) + 1))
    save_df(stable, E6 / "A5_账号_高稳健桥梁_top20.csv")

    long = wide.reset_index().melt(id_vars="account_id", var_name="community", value_name="w_uv")
    long = long[long["w_uv"] > 0].copy()
    keys = acct_out[["account_id", "W_u", "k_u", "exp_H_u", "expH_ci_low", "expH_ci_high", "bridge_k_ge2", "primary_community"]]
    long = long.merge(keys, on="account_id", how="left")
    long["w_uv"] = long["w_uv"].astype(int)
    save_df(long.sort_values(["account_id", "community"]), E6 / "A5_账号社区_参与长表.csv")

    # -------- 复用其它正式交付 --------
    copy_to(ROOT / "E4_桥梁账号与证据" / "E4_内容证据样本.csv", E6 / "A5_内容证据样本.csv")
    copy_to(ROOT / "E3_社区对与零模型" / "E3_社区网络指标_探索.csv", E6 / "A5_社区网络指标.csv")
    copy_to(ROOT / "E1_关系类型与聚合" / "E1_关系类型判定.csv", E6 / "A5_关系类型判定.csv")
    copy_to(ROOT / "E4_桥梁账号与证据" / "E4_内容证据_分类汇总.csv", E6 / "A5_内容证据_分类汇总.csv")

    # -------- 主要发现（只写有产物支持且带等级的句子） --------
    a = p_out[p_out["tier"] == "A_双基线一致"].copy()
    a = a.sort_values(["jaccard", "lift"], ascending=False)
    topa = a.iloc[0]
    top3 = a.head(3)
    raw_top = p_out[p_out["support_ok"]].sort_values("c_ab", ascending=False).head(10)
    cond = p_out[p_out["tier"] == "B_仅配置零模型"].sort_values("jaccard", ascending=False)
    stable_top = stable.iloc[0]
    findings = [
        {"finding_id": "F1", "tier": "数据边界", "statement": f"课程指定语料没有作者/回复关系字段，不能建真实互动网络；A5 唯一主关系为 2024 补充参考语料去重后的账号—社区跨社区参与。E0：173,471 行/818,542 次出现 → 421,310 条唯一消息指纹、96,467 个有效消息作者；补充数据与课程语料未合并。",
         "evidence": "E0_数据口径与对账/A5_E0_对账.json; E1_关系类型与聚合/E1_口径决定.json"},
        {"finding_id": "F2", "tier": "A", "statement": f"按 m=5,r=1 冻结主口径，N={N:,} 个活跃账号、4,458 个跨≥2社区账号、96/253 个支持社区对。Jaccard 最高且两基线均支持的为 {topa['pair']}：c={int(topa['c_ab'])}，Jaccard={topa['jaccard']:.3f} [{topa['jaccard_ci_low']:.3f},{topa['jaccard_ci_high']:.3f}]，Lift={topa['lift']:.2f} [{topa['lift_ci_low']:.2f},{topa['lift_ci_high']:.2f}]，配置 q={topa['q_BH_config']:.4g}。",
         "evidence": "E6_正式分析与交付/A5_社区对_A级_top20.csv"},
        {"finding_id": "F3", "tier": "A/B", "statement": f"原始共同账号数不能单独代表相对关系：raw c 前十与 Jaccard 前十只重合 3/10，Spearman={e3['rank_correlations'][0]['spearman_rho']:.2f}；raw 前十有 5 对 Lift<1。democrats–politics 与 destiny–neoliberal 属 B 级条件性：Jaccard较高但相对边际独立不富集或 CI 跨1，配置零模型却支持其高于度数保持随机；结论依赖基线定义。",
         "evidence": "E3_社区对与零模型/E3_指标排序比较.csv; E6_正式分析与交付/A5_社区对_B级_条件性.csv"},
        {"finding_id": "F4", "tier": "A级候选（需不确定性）", "statement": f"4,458/19,831 (22.5%) 活跃账号跨≥2社区；按有效广度 expH 的点估计前列多为 W≤16 的小样本账号，区间很宽；按 expH 下界最稳的是 {stable_top['account_id']}（W={int(stable_top['W_u'])}, k={int(stable_top['k_u'])}, expH={stable_top['exp_H_u']:.2f}，95%区间 [{stable_top['expH_ci_low']:.2f},{stable_top['expH_ci_high']:.2f}]）。expH 与总消息量 W 的 Spearman=-0.277、Top20 交集=0：高产不等于跨社区广。",
         "evidence": "E4_桥梁账号与证据/E4_桥梁账号_top50.csv; E6_正式分析与交付/A5_账号_高稳健桥梁_top20.csv"},
        {"finding_id": "F5", "tier": "C（证据样例）", "statement": "固定抽样框：expH 下界前12个桥梁账号，每个账号在出现社区最多取2条去重正文，共110条/19社区。单人AI辅助编码中91条为实质政治内容：选举/候选人31、政策/治理28、身份/政治文化17、媒体/社区规范15；19条为其他/低语境/纯链接。只作样例证据，不外推全语料主题份额或人格。",
         "evidence": "E4_桥梁账号与证据/E4_内容证据样本.csv; E4_桥梁账号与证据/E4_内容证据_分类汇总.csv"},
        {"finding_id": "F6", "tier": "稳健性限制", "statement": f"主结果对社区构成与时间不稳定：去掉 politics 后支持对 73、Top10社区对重合8/10、Top20桥账号重合11/20；日历后半段仅5,000活跃账号/505桥梁，Top10对重合3/10、Top20账号重合3/20；选后仅3天（16,149条有效去重消息），不能做选举事件效应或因果叙述。主结论应限于去重口径与主门槛下的描述性模式。",
         "evidence": "E5_稳健性/E5_稳健性汇总.csv"},
    ]
    save_df(pd.DataFrame(findings), E6 / "A5_主要发现.csv")

    # -------- V5 机器可读交接契约 --------
    v5 = {
        "contract_version": "A5-V5-1.0", "mode_id": "supplementary_cross_community_participation_v1",
        "display_name": "补充参考·跨社区参与（探索）", "source_id": e0["source_id"], "source_role": "supplementary_reference",
        "official_course_dataset": False, "period_utc": [e0["qualified_min_utc"], e0["qualified_max_utc"]],
        "relation_type": "cross_community_participation", "directed": False, "graph_type": "undirected community projection of account-community bipartite graph",
        "nodes_file": "A5_社区网络指标.csv", "edges_file": "A5_社区对_共参与.csv", "evidence_file": "A5_内容证据样本.csv",
        "node_id": "community", "edge_ids": ["a", "b"], "matrix_symmetry": "symmetric; canonical rows use a<b; V5 may mirror values for display only",
        "weight_fields": {"primary_effect": "jaccard", "volume": "c_ab", "margin_reference": "lift", "degree_preserving_reference": "c_null_mean", "uncertainty": "jaccard_ci_low/jaccard_ci_high"},
        "default_filter": "support_ok == true; default highlight tier A_双基线一致; low support rows must show status not zero estimate",
        "required_tooltips": ["{a} ↔ {b}", "共同活跃账号 c_ab={c_ab}（n_a={n_a}, n_b={n_b}, N={N_active}）", "Jaccard={jaccard} [CI]", "Lift={lift} [CI] / 配置零模型均值={c_null_mean}", "分级={tier}；source=supplementary_reference；2024-07-01至2024-11-08", "共同活跃≠直接回复、不是跨政治倾向、不是因果"],
        "forbidden": ["有向箭头（共同活跃无向）", "互动次数/回复次数", "把 raw c 当主排序", "把补充数据写成课程主数据", "把A级候选写成人格/立场/因果"],
        "empty_state_course_only": "课程指定语料缺少作者、回复/引用关系字段，不能估计真实社区互动网络；不展示模拟 reference。",
        "legacy_type_note": "现有 V5 的 reference/reply 类型只能保持空并解释数据未提供；participation 层按无向共同活跃重命名与改画法。",
        "script_entry": "e6_finalize.py / make_figures.py / verify_outputs.py",
    }
    write_json(E6 / "A5_V5交接contract.json", v5)

    meta = {
        "analysis_version": VERSION, "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_id": e0["source_id"], "source_role": "supplementary_reference", "official_course_dataset": False,
        "raw_sha256": e0["raw_sha256"], "period_utc": [e0["qualified_min_utc"], e0["qualified_max_utc"]],
        "counts": {
            "raw_rows": e0["raw_rows"], "raw_occurrences": e0["raw_occurrences"],
            "qualified_rows": e0["qualified_rows"], "qualified_occurrences": e0["qualified_occurrences"],
            "qualified_unique_messages": e0["qualified_unique_messages"], "qualified_unique_posts": e0["qualified_unique_posts"],
            "valid_message_authors": e0["qualified_valid_message_authors"],
            "active_main_accounts": N, "bridge_accounts": int((acct["bridge_k_ge2"]).sum()),
            "pairs_total": int(len(p_out)), "pairs_supported": int(p_out["support_ok"].sum()),
            "tier_counts_supported": {k: int(v) for k, v in p_out.loc[p_out["support_ok"], "tier"].value_counts().items()},
            "evidence_sample_messages": 110, "evidence_sample_accounts": 12, "evidence_sample_communities": 19,
        },
        "thresholds": {"main_m": 5, "main_r": 1, "support_rule": "c_ab>=10 且 n_a>=30 且 n_b>=30", "grid_had": {"m": [1,3,5,10,20,50], "r": [1,2,3]}, "bot_confirmed_authors": e2["confirmed_bot_authors"], "name_candidate_bots_not_auto_excluded": 104},
        "uncertainty": {"bootstrap_unit": "account cluster; N accounts resampled with replacement; B=500", "seed": SEED, "ci": "2.5/97.5 percentile", "config_null_B": 200, "config_null_seed": SEED + 3, "config_null_trades_factor": 5, "config_null_p": "two-sided smoothed (1+count)/(B+1), min resolution 0.004975 one-sided", "account_expH_interval": "message-level multinomial within each account, B=500, seed=SEED+5; conditional on observed messages"},
        "formulas": {
            "w_uv": "账号 u 在社区 v 的去重消息指纹数", "W_u": "Σ_v w_uv", "k_u": "w_uv>0 的社区数",
            "H_u": "-Σ p_uv ln p_uv; p_uv=w_uv/W_u", "expH": "exp(H_u)", "cross_community_share": "1 - max_v p_uv",
            "jaccard": "c_ab/(n_a+n_b-c_ab)", "expected_independence": "n_a*n_b/N", "lift": "c_ab/expected_independence",
            "config_null": "curveball row exchanges preserving each account's community count and each community's account count",
            "two_baselines": "hypergeometric/Lift = marginal independent; config = degree/sequence-preserving random. Different expected values; both reported.",
        },
        "deviations_from_design": [
            "补充 Parquet 原文件初查时本地未保留；由源镜像重新下载并 SHA-256 与 manifest 核对后恢复到 reddit-politics-viz 的输入路径，所有 A5 输出仍在 A5 目录。",
            "原预想按名字 bot/robot 自动排除；E0 发现104个候选里多数是普通讨论账号，E2改为只移除4个有自动模板/自述证据的账号，其余保留主口径，R4做包含/全删敏感性。",
            "账号级 expH 的置信区间用账号内消息多项重抽样，而不是账号整簇重抽样：后者对固定账号属性只会复制同一排名，无法表达排名可靠性；社区对 c/Jaccard/Lift 仍用账号整簇重抽样。",
            "证据抽样框改用 expH CI 下界前12（稳健），而非点估计前12；因为点估计前列多为 W=5–16 的低支持账号。抽样不按内容/立场选择。",
            "同帖共现、社区发现仅探索且本次未运行；直接回复网络不构造；未把A1/A2/A3新闻标签迁移到2024评论。",
            "证据内容编码为单人AI辅助开放编码，未取得独立双人人工一致性；仅作探索性样例，不作总体比例。",
        ],
        "software": {"python": "3.11.9", "numpy": np.__version__, "pandas": pd.__version__, "networkx": nx.__version__},
        "limitations": [
            "补充2024数据是 supplementary_reference，不是课程指定语料，采样/路径形成机制未完全清楚，非全站普查。",
            "无原生 comment/post ID、parent_id；跨社区参与不是直接回复，不是跨倾向互动，不能推个人政治立场或因果。",
            "共同活跃与配置零模型显著受账号/社区度数与阈值影响；时间后段样本骤减，跨期稳定性差。",
            "内容证据样本为固定小样本、单人AI辅助编码，不能外推总体主题份额。",
        ],
    }
    write_json(E6 / "A5_元数据.json", meta)
    print("tiers:\n", p_out.loc[p_out["support_ok"], "tier"].value_counts().to_string())
    print("formal files written")
    print(findings[1]["statement"])
    print(findings[2]["statement"])
    print(findings[3]["statement"])


if __name__ == "__main__":
    main()
