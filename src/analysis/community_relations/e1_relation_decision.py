"""E1：比较候选关系类型，冻结 A5 的主关系与统计单位（不做任何模型训练）。"""
from __future__ import annotations

from datetime import datetime, timezone
import pandas as pd
from a5lib import ROOT, ensure_dirs, read_json, write_json, save_df

E0 = ROOT / "E0_数据口径与对账"
E1 = ROOT / "E1_关系类型与聚合"


def main() -> None:
    ensure_dirs()
    rel = pd.read_csv(E0 / "A5_关系类型可用性.csv", encoding="utf-8-sig")
    e0 = read_json(E0 / "A5_E0_对账.json")
    rows = []
    for r in rel.itertuples(index=False):
        if r.relation_type == "cross_community_participation":
            verdict = "PRIMARY"
            reason = "有 author/community/time/正文四类字段；去重后可建立账号—社区二部图，边可回连证据。"
            scope = "supplementary_reference 2024；不进入 course_primary；非直接回复"
        elif r.relation_type == "same_thread_co_presence":
            verdict = "EXPLORATORY_ONLY_NOT_RUN"
            reason = "只有对话路径代理、无原生 thread/parent ID；重复路径、非随机采样、巨型帖会形成大团。"
            scope = "不进入正式 E2–E6 主网络；E5 列为未运行探索项"
        elif r.relation_type == "direct_reply":
            verdict = "UNSUPPORTED_STOP"
            reason = "现有两份数据均无可用 parent_id/原生评论 ID；Arctic 仅 494 条记录出现且父节点不闭合。"
            scope = "仅可在将来补采后另立实验，不可由参与/同帖推断"
        elif r.relation_type == "cross_community_reference":
            verdict = "UNSUPPORTED_STOP"
            reason = "没有可核验引用字段；课程数据的 URL 是分享链接而非对另一社区的引用。"
            scope = "不进入 V5"
        elif r.relation_type == "course_content_co_sharing":
            verdict = "CONTENT_ONLY_EXCLUDED_FROM_V5"
            reason = "课程语料只能证明两个来源社区分享相同新闻/来源，不能证明任何人物关系。"
            scope = "不属于 A5 互动层；仅作为来源隔离说明"
        else:
            verdict = "EXCLUDED"
            reason = "观测序列不等于回复或注意流；窗口外活动不可见。"
            scope = "不进入 V5"
        rows.append({
            "relation_type": r.relation_type, "direction": r.direction,
            "supported_now": r.supported_now, "verdict": verdict,
            "decision_reason": reason, "scope": scope,
        })
    out = pd.DataFrame(rows)
    save_df(out, E1 / "E1_关系类型判定.csv")

    decision = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "primary_relation": "cross_community_participation",
        "primary_direction": "undirected",
        "primary_source": "supplementary_binghamton_2024_election qualified [2024-07-01, 2024-12-01) UTC",
        "primary_node_A": "account_id（原始 author 字符串的单向哈希；观测账号，不是自然人/政治身份）",
        "primary_node_B": "subreddit（23 个，原始社区名小写）",
        "primary_edge": "w_uv = 账号 u 在社区 v 的去重消息指纹数；主拓扑是否 w>=r，权重用于有效广度",
        "primary_node_weight": "W_u = 该账号全部有效性保留的去重消息数；主门槛 W_u>=m",
        "primary_bridge_definition": "在至少 2 个社区满足每社区 w>=r 的合格账号（主候选 m=5,r=1，由 E2 校准后冻结）",
        "primary_eligibility_rule": "author 非空/[deleted]/[removed]；E0 有效消息作者 96,467；E2 再冻结已确认自动账号清理规则",
        "no_reply_network": True,
        "not_ideology": True,
        "A1_A4_tags_not_transferred": True,
        "decisions": [
            "先看字段覆盖，再选关系类型；不因 NetworkX 能画图而造边。",
            "直接回复/跨社区引用：当前不可建；同帖共现只列探索不运行。",
            "跨社区参与是唯一主关系；输出必须始终显示 supplementary_reference 与时间范围。",
            "所有频数按去重消息指纹，不按对话路径行或出现次数。",
        ],
        "supporting_e0": {
            "qualified_rows": e0["qualified_rows"], "qualified_occurrences": e0["qualified_occurrences"],
            "qualified_unique_messages": e0["qualified_unique_messages"],
            "valid_message_authors": e0["qualified_valid_message_authors"],
            "authors_ge2_communities": e0["qualified_author_communities_ge2"],
            "raw_has_parent_id": False, "supplementary_has_parent_id": False,
            "arctic_probe_records_present": 494,
        },
        "not_run_optional": ["same_thread_co_presence network", "community detection/clustering", "direct_reply extension"],
    }
    write_json(E1 / "E1_口径决定.json", decision)

    md = [
        "# E1 关系类型与聚合口径", "",
        "| 关系 | 判定 | 原因 |", "|---|---|---|",
    ]
    for r in rows:
        md.append(f"| {r['relation_type']} | {r['verdict']} | {r['decision_reason']} |")
    md += [
        "", "**主关系**：`cross_community_participation`，在 2024 补充参考语料上建立**账号—社区二部图**。"
        "社区共同活跃网络是其二部图投影，边对称，不是有向引用。",
        "", "**主单位**：去重消息指纹；不是路径行、不是出现次数。**不运行**同帖共现主网络；不做社区聚类命名；回复网络等待补采。",
    ]
    (E1 / "E1_说明.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(out[["relation_type", "direction", "verdict"]].to_string(index=False))


if __name__ == "__main__":
    main()
