"""E5：稳健性对照（消息单位、门槛、社区构成、自动化规则、时间半段、归一化指标）。"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from a5lib import ROOT, CACHE, ensure_dirs, write_json, save_df, read_json, SEED
import e2_thresholds as e2

E5 = ROOT / "E5_稳健性"


def summarize_scenario(name: str, category: str, res, base_pairs: set[str], base_bridge: set[str], main_j: pd.Series | None = None):
    pairs = res["pairs"]
    sup = pairs[(pairs["c_ab"] >= 10) & (pairs["n_a"] >= 30) & (pairs["n_b"] >= 30)].copy()
    sup["pair"] = sup["a"] + "--" + sup["b"]
    top10 = set(sup.sort_values(["jaccard", "c_ab"], ascending=[False, False]).head(10)["pair"])
    acct = res["acct"]
    top20 = set(acct[acct["k_u"] >= 2].sort_values(["exp_H_u", "W_u", "account_id"], ascending=[False, False, True]).head(20)["account_id"])
    if main_j is not None and len(sup):
        common = sup[sup["pair"].isin(main_j.index)]
        rho = float(spearmanr(common["jaccard"], main_j.loc[common["pair"]]).statistic) if len(common) >= 3 else np.nan
    else:
        rho = np.nan
    return {
        "scenario": name, "category": category, "N_active": int(len(res["wide"])),
        "bridges": int((res["acct"]["k_u"] >= 2).sum()),
        "communities": int(len(res["cols"])),
        "min_community_n": int(res["n"].min()),
        "supported_pairs": int(len(sup)),
        "top10_pair_overlap_with_main": len(top10 & base_pairs),
        "top20_bridge_overlap_with_main": len(top20 & base_bridge),
        "pair_jaccard_spearman_vs_main_common": rho,
        "top_pair": sup.sort_values(["jaccard", "c_ab"], ascending=[False, False]).iloc[0]["pair"] if len(sup) else "",
        "top_pair_jaccard": float(sup.sort_values(["jaccard", "c_ab"], ascending=[False, False]).iloc[0]["jaccard"]) if len(sup) else np.nan,
        "top10_pairs": ";".join(sorted(top10)),
    }


def main() -> None:
    ensure_dirs()
    e0 = read_json(ROOT / "E0_数据口径与对账" / "A5_E0_对账.json")
    e2.decision = read_json(ROOT / "E2_活跃门槛与支持量" / "E2_主门槛决定.json")
    e2.valid_message_total = int(e0["qualified_messages_authors_valid"]) + int(e0["qualified_messages_authors_invalid"])
    msgs = pd.read_parquet(CACHE / "messages_public.parquet", columns=["account_id", "community", "author_valid", "created_utc", "msg_key"])
    valid = msgs[msgs["author_valid"]].copy()
    bot_df = pd.read_csv(ROOT / "E2_活跃门槛与支持量" / "E2_已确认自动化账号.csv", encoding="utf-8-sig")
    bot_ids = set(bot_df["account_id"])
    preview = pd.read_csv(ROOT / "E2_活跃门槛与支持量" / "E2_名字候选机器人_不自动排除.csv", encoding="utf-8-sig", dtype={"account_id": str})
    name_ids = set(preview["account_id"])
    counts_all = valid.groupby(["account_id", "community"], sort=False).size().rename("w").reset_index()
    main_pairs = pd.read_csv(CACHE / "pairs_main_full.csv", encoding="utf-8-sig")
    ms = main_pairs[main_pairs["support_ok"]].copy()
    ms["pair"] = ms["a"] + "--" + ms["b"]
    base_pairs = set(ms.sort_values(["jaccard", "c_ab"], ascending=[False, False]).head(10)["pair"])
    main_j = ms.set_index("pair")["jaccard"]
    main_acct = pd.read_csv(CACHE / "main_accounts.csv", encoding="utf-8-sig", dtype={"account_id": str})
    base_bridge = set(main_acct[main_acct["k_u"] >= 2].sort_values(["exp_H_u", "W_u", "account_id"], ascending=[False, False, True]).head(20)["account_id"])
    main_res = e2.threshold_result(counts_all[~counts_all["account_id"].isin(bot_ids)], 5, 1)
    rows = []
    details = {}
    rows.append({"scenario": "R0_main", "category": "main", "N_active": int(len(main_res["wide"])),
                 "bridges": int((main_res["acct"]["k_u"] >= 2).sum()), "communities": len(main_res["cols"]),
                 "min_community_n": int(main_res["n"].min()), "supported_pairs": int(len(ms)),
                 "top10_pair_overlap_with_main": 10, "top20_bridge_overlap_with_main": 20,
                 "pair_jaccard_spearman_vs_main_common": 1.0,
                 "top_pair": ms.sort_values(["jaccard", "c_ab"], ascending=[False, False]).iloc[0]["pair"],
                 "top_pair_jaccard": float(ms.sort_values(["jaccard", "c_ab"], ascending=[False, False]).iloc[0]["jaccard"]),
                 "top10_pairs": ";".join(sorted(base_pairs))})

    # R1：同一 m=5,r=1，但用未去重的出现次数（出现次数是路径重复膨胀，仅作反例）
    raw = pd.read_csv(CACHE / "raw_occurrence_counts.csv", encoding="utf-8-sig", dtype={"account_id": str})
    raw = raw.rename(columns={"occurrences": "w"})
    raw = raw[~raw["account_id"].isin(bot_ids)]
    raw_res = e2.threshold_result(raw, 5, 1)
    rows.append(summarize_scenario("R1_occurrences_m5", "message_unit", raw_res, base_pairs, base_bridge, main_j))
    details["R1_occurrence"] = {"raw_occurrence_valid_authors": int(raw["account_id"].nunique()),
                                 "raw_occurrence_m5_active": int(len(raw_res["wide"])),
                                 "dedup_m5_active": int(len(main_res["wide"])),
                                 "note": "出现次数按路径重复放大；只作反例，不作主口径。"}

    # R2：门槛网格已在 E2 输出；这里把关键对照复制为稳健性摘要
    grid = pd.read_csv(ROOT / "E2_活跃门槛与支持量" / "E2_门槛网格.csv", encoding="utf-8-sig")
    for m, r in [(3, 1), (10, 1), (20, 1), (5, 2), (5, 3), (10, 2)]:
        g = grid[(grid["m"] == m) & (grid["r"] == r)]
        if len(g):
            rr = g.iloc[0]
            rows.append({"scenario": f"R2_m{m}_r{r}", "category": "threshold", "N_active": int(rr["eligible_accounts_with_edge"]),
                         "bridges": int(rr["bridges_k_ge2"]), "communities": int(rr["communities_covered"]),
                         "min_community_n": int(rr["min_community_n"]), "supported_pairs": int(rr["pairs_supported"]),
                         "top10_pair_overlap_with_main": int(rr["top10_pair_overlap_with_main"]),
                         "top20_bridge_overlap_with_main": int(rr["top20_bridge_overlap_with_main"]),
                         "pair_jaccard_spearman_vs_main_common": np.nan, "top_pair": "",
                         "top_pair_jaccard": np.nan, "top10_pairs": ""})

    # R3：社区构成敏感性（重新按保留社区计算账号活跃门槛）
    scenarios = {
        "R3_drop_politics": lambda c: c["community"].ne("politics"),
        "R3_drop_politics_destiny": lambda c: ~c["community"].isin(["politics", "destiny"]),
        "R3_drop_small_progressive": lambda c: c["community"].ne("progressive"),
    }
    top_pair_rows = []
    for name, mask in scenarios.items():
        c = counts_all[~counts_all["account_id"].isin(bot_ids)]
        c = c[mask(c)].copy()
        res = e2.threshold_result(c, 5, 1)
        row = summarize_scenario(name, "community_composition", res, base_pairs, base_bridge, main_j)
        rows.append(row)
        sup = res["pairs"]
        sup["pair"] = sup["a"] + "--" + sup["b"]
        sup = sup[(sup["c_ab"] >= 10) & (sup["n_a"] >= 30) & (sup["n_b"] >= 30)].sort_values(["jaccard", "c_ab"], ascending=[False, False]).head(10)
        for i, rr in enumerate(sup.itertuples(index=False), 1):
            top_pair_rows.append({"scenario": name, "rank": i, "pair": rr.pair, "c_ab": rr.c_ab,
                                  "n_a": rr.n_a, "n_b": rr.n_b, "jaccard": rr.jaccard, "lift": rr.lift})
    save_df(pd.DataFrame(top_pair_rows), E5 / "E5_R3_社区构成_场景top对.csv")

    # R4：自动化账号规则敏感性
    res_inc = e2.threshold_result(counts_all, 5, 1)
    rows.append(summarize_scenario("R4_include_confirmed_bots", "bot_rule", res_inc, base_pairs, base_bridge, main_j))
    res_noname = e2.threshold_result(counts_all[~counts_all["account_id"].isin(name_ids)], 5, 1)
    rows.append(summarize_scenario("R4_exclude_all_botlike_names", "bot_rule", res_noname, base_pairs, base_bridge, main_j))
    details["R4_bot"] = {
        "confirmed_bot_ids": sorted(bot_ids), "confirmed_bot_messages": int(counts_all[counts_all["account_id"].isin(bot_ids)]["w"].sum()),
        "name_candidate_n": int(len(name_ids)), "name_candidate_ids_in_main_eligible": sorted(set(name_ids) & set(main_acct["account_id"])),
        "note": "主口径只移除4个有模板/自述证据的自动账号；不按名字批量删普通账号。R4包含或全按名字删作为上下界敏感性。",
    }

    # R5：日历中点时间半段（每半段重新计算 m=5,r=1）
    valid_nb = valid[~valid["account_id"].isin(bot_ids)].copy()
    tmin, tmax = valid_nb["created_utc"].min(), valid_nb["created_utc"].max()
    mid = (float(tmin) + float(tmax)) / 2.0
    halfspecs = {
        "R5_first_half": valid_nb["created_utc"] < mid,
        "R5_second_half": valid_nb["created_utc"] >= mid,
    }
    for name, mask in halfspecs.items():
        c = valid_nb.loc[mask].groupby(["account_id", "community"], sort=False).size().rename("w").reset_index()
        res = e2.threshold_result(c, 5, 1)
        row = summarize_scenario(name, "time_half", res, base_pairs, base_bridge, main_j)
        rows.append(row)
        details.setdefault("R5_time", {})[name] = {"messages": int(mask.sum()), "N_active": int(len(res["wide"])),
                                                   "bridges": int((res["acct"]["k_u"] >= 2).sum())}
    details["R5_time"].update({
        "midpoint_utc": datetime.fromtimestamp(mid, timezone.utc).isoformat(),
        "first_start": datetime.fromtimestamp(float(tmin), timezone.utc).isoformat(),
        "last_end": datetime.fromtimestamp(float(tmax), timezone.utc).isoformat(),
        "post_election_2024_11_05_messages": int((valid_nb["created_utc"] >= datetime(2024, 11, 5, tzinfo=timezone.utc).timestamp()).sum()),
        "note": "选后仅3天，时间半段和中点仅作描述性稳定性，不构成 A4 式事件前后28天比较，也不作因果。",
    })

    summ = pd.DataFrame(rows)
    save_df(summ, E5 / "E5_稳健性汇总.csv")
    # R6 指标对照复制为 E5 可读入口
    r6 = pd.read_csv(ROOT / "E3_社区对与零模型" / "E3_指标排序比较.csv", encoding="utf-8-sig")
    save_df(r6, E5 / "E5_R6_指标对照.csv")
    out = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "main": {"N": int(len(main_res["wide"])), "bridges": int((main_res["acct"]["k_u"] >= 2).sum()),
                 "supported_pairs": int(len(ms)), "m": 5, "r": 1},
        "rows": summ.replace({np.nan: None}).to_dict("records"),
        "details": details,
        "not_run": {
            "same_thread_co_presence": "仅探索；无原生 thread/parent ID、路径非随机，未运行主网络。",
            "community_detection": "未作为主结论；阈值/零模型敏感且不能据此命名左右派。",
            "direct_reply_extension": "Arctic 探针仅494条出现、父节点不闭合，未建正式回复网络。",
            "A1_A2_A3_label_transfer": "未将 2009-2021 新闻标签迁移到 2024 评论。",
        },
    }
    write_json(E5 / "E5_结果.json", out)

    md = [
        "# E5 稳健性、构成敏感性与边界", "",
        "| 场景 | 类别 | N活跃 | 桥账号 | 支持对 | 前10社区对与主重叠 | 前20桥账号与主重叠 | Jaccard Spearman(共同对) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in summ.itertuples(index=False):
        rho = "" if pd.isna(r.pair_jaccard_spearman_vs_main_common) else f"{r.pair_jaccard_spearman_vs_main_common:.2f}"
        md.append(f"| {r.scenario} | {r.category} | {r.N_active:,} | {r.bridges:,} | {r.supported_pairs} | {r.top10_pair_overlap_with_main}/10 | {r.top20_bridge_overlap_with_main}/20 | {rho} |")
    md += [
        "", "## 读法与如实报告", "",
        f"- **R1 重复单位**：主口径去重消息 m=5 有 {len(main_res['wide']):,} 活跃账号；若把 818k 次路径出现直接当独立消息，m=5 会膨胀到 {len(raw_res['wide']):,} 活跃账号。出现次数口径只作反例，不能作主口径。",
        "- **R2 门槛**：m=1/3 更宽，会纳入大量低活跃账号并把桥梁/支持对改变；m=10/20 收紧后支持对和名单变少。主门槛 m=5 后续结论须同时按门槛稳定性看，不能只以单一名单为绝对。",
        "- **R3 社区构成**：去掉 politics 或 politics+destiny 后支持对/榜首会变化；见 `E5_R3_社区构成_场景top对.csv`，不能把含大社区体量的原始 c 当作跨场景不变的结构。",
        "- **R4 自动化**：主口径仅移除4个确认自动账号；把全部名字像 bot/robot 的104个候选都删会误删普通账号。包含自动账号也仅作边界对照。",
        f"- **R5 时间**：中点 {details['R5_time']['midpoint_utc']} 前后按同一 m=5,r=1 重算；选后（11-05 起）仅 {details['R5_time']['post_election_2024_11_05_messages']:,} 条去重有效消息（约3天），不做“选举前后28天”推断。半段网络的变化反映参与的时间不平稳，不能解释为事件效应。",
        "- **R6 归一化**：raw count / Jaccard / Lift 排名差异见 E3 与 `E5_R6_指标对照.csv`；结论必须保留两个零模型的不同含义。",
        "- **R7 未运行**：同帖共现、社区发现、直接回复网络、新闻标签迁移均未进入主实验；不是遗漏后被当作阴性，而是当前字段/设计不支持。",
        "", "**结论边界**：A5 是补充参考语料上的观察性跨社区参与描述；跨门槛/去大社区/时间去半可能改变排名，凡只在主口径出现的对/账号都只能作条件性线索，不能推断个人立场、政治影响或因果。",
    ]
    (E5 / "E5_说明.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(summ[["scenario", "category", "N_active", "bridges", "supported_pairs", "top10_pair_overlap_with_main", "top20_bridge_overlap_with_main", "pair_jaccard_spearman_vs_main_common"]].to_string(index=False))


if __name__ == "__main__":
    main()
