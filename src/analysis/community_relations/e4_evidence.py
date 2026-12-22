"""E4b：对固定抽样框的 110 条跨社区消息做单人/AI辅助内容审查，并汇总账号与证据说明。

说明：这是描述性的证据样例审查，不是全语料主题份额推断，也没有独立双人标注。
主题编码仅针对抽到的消息正文；不将 A1-A3 的 2009-2021 新闻标签套到 2024 评论。
"""
from __future__ import annotations

from datetime import datetime, timezone
import numpy as np
import pandas as pd

from a5lib import ROOT, CACHE, ensure_dirs, write_json, save_df, read_json

E4 = ROOT / "E4_桥梁账号与证据"
THEMES = {
    "E": "选举、候选人与竞选策略",
    "P": "政策、治理与对外事务",
    "I": "意识形态、身份与政治文化",
    "M": "媒体、舆论与社区规范",
    "O": "其他/低语境/纯链接",
}
# 复核时按证据账号帧名次（expH 下界从高到低）逐条阅读原始消息后的主类编码。
CODES_BY_RANK = {
    1: ["I","P","P","E","E","E","E","O","M","P","P"],
    2: ["E","O","E","E","O","E","E","E"],
    3: ["E","O","E","M","P","I","E","M","O","P","I"],
    4: ["E","E","P","O","P","P","O","M","E","O"],
    5: ["E","O","I","E","O","O","P","P"],
    6: ["I","P","P","M","I","I","E","P"],
    7: ["I","O","P","M","I","E","E","M"],
    8: ["E","E","E","E","I","M","I","O","O","E","I"],
    9: ["E","O","M","M","M","M","M","P","P","O","O"],
    10: ["P","I","P","P","E","I","P","P"],
    11: ["E","I","P","P","P","I","E"],
    12: ["P","I","M","E","P","O","P","M","O"],
}


def main() -> None:
    ensure_dirs()
    ev = pd.read_csv(CACHE / "evidence_candidates.csv", encoding="utf-8-sig", dtype={"account_id": str, "evidence_id": str})
    ev = ev.sort_values(["evidence_frame_rank", "evidence_id"]).reset_index(drop=True)
    codes = []
    for rank in range(1, 13):
        got = ev.loc[ev["evidence_frame_rank"] == rank, "evidence_id"].tolist()
        cc = CODES_BY_RANK[rank]
        assert len(got) == len(cc), (rank, len(got), len(cc), got)
        codes.extend(cc)
    assert len(codes) == len(ev) == 110
    ev["theme_code"] = codes
    ev["theme_label"] = ev["theme_code"].map(THEMES)
    ev["substantive_political"] = ev["theme_code"].ne("O")
    ev["reviewer"] = "A5助手（单人开放编码）"
    ev["ai_assisted"] = True
    ev["review_method"] = "按证据ID阅读消息正文做单主类内容编码；未做独立双人标注，不推断总体比例"
    ev["sampling_rule"] = (
        "抽样框：E4 主口径桥梁账号按 expH_ci_low 从高到低前12名（固定名次，非按内容挑选）；"
        "每个账号在每个社区从去重、无正文删除、text_len>=20 的消息中按 SHA256('A5-evidence-v1|'+msg_key) 排序取前2条；共110条。"
    )
    ts = pd.to_datetime(ev["created_utc"], unit="s", utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    ev["ts_utc"] = ts
    ev["content_excerpt"] = ev["content_clean"].str.slice(0, 500)
    ev["context_title_excerpt"] = ev["post_title"].fillna("").str.replace(r"\s+", " ", regex=True).str.slice(0, 180)
    out_cols = [
        "evidence_id", "evidence_frame_rank", "account_id", "community", "ts_utc", "created_utc",
        "thread_key", "msg_key", "text_len", "theme_code", "theme_label", "substantive_political",
        "content_excerpt", "context_title_excerpt", "reviewer", "ai_assisted", "review_method", "sampling_rule",
    ]
    out = ev[out_cols].copy()
    save_df(out, E4 / "E4_内容证据样本.csv")

    summ = (ev["theme_code"].value_counts().rename_axis("theme_code").reset_index(name="n"))
    summ["theme_label"] = summ["theme_code"].map(THEMES)
    summ["share_of_sample"] = summ["n"] / len(ev)
    summ["is_exploratory_sample_only"] = True
    summ = summ[["theme_code", "theme_label", "n", "share_of_sample", "is_exploratory_sample_only"]]
    save_df(summ, E4 / "E4_内容证据_分类汇总.csv")

    # 每个抽样账号的主题分布（仅说明样例，不推断人格）
    acct_rows = []
    for rank, g in ev.groupby("evidence_frame_rank"):
        r = g.iloc[0]
        row = {"evidence_frame_rank": int(rank), "account_id": r["account_id"], "n_reviewed": len(g),
               "communities_reviewed": g["community"].nunique(),
               "substantive_n": int(g["substantive_political"].sum())}
        vc = g["theme_code"].value_counts().to_dict()
        for c in THEMES:
            row[f"n_{c}"] = int(vc.get(c, 0))
        acct_rows.append(row)
    acct_summary = pd.DataFrame(acct_rows)
    save_df(acct_summary, E4 / "E4_内容证据_账号主题分布.csv")

    # 证据代表片段（只列短引用，不作总体推断；输出可读）
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "sampling_frame": "E4 bridge accounts ranked by expH_ci_low (message-resampling lower bound), top 12 fixed before reading content",
        "n_accounts": int(ev["account_id"].nunique()), "n_messages": int(len(ev)),
        "communities_represented": int(ev["community"].nunique()),
        "theme_counts": {THEMES[c]: int((ev["theme_code"] == c).sum()) for c in THEMES},
        "substantive_n": int(ev["substantive_political"].sum()),
        "non_substantive_n": int((~ev["substantive_political"]).sum()),
        "reviewer": "A5 assistant, single-reviewer AI-assisted open coding; no independent human double coding",
        "interpretation_limit": "只描述抽到的110条消息；不能外推为全部跨社区账号或全部评论的主题份额；不能由此推断个人政治立场或全部互动内容。",
        "sample_by_account": acct_summary.to_dict("records"),
        "notes": [
            "抽样以 E4 消息重抽样下界的稳健排序为依据，而非按内容/立场挑选；固定名次前12。",
            "每条主类互斥、共5类；O=其他/低语境/纯链接，不用于主题份额的正式估计。",
            "不含原始用户名；account_id 为单向哈希。",
        ],
    }
    write_json(E4 / "E4_内容证据_审查说明.json", report)

    # 证据样例的代表性引用（短文本，来自前几名；不是选择性用来概括全部）
    top_examples = ev[ev["substantive_political"]].head(12)[["evidence_id", "community", "theme_code", "theme_label", "content_excerpt"]]
    save_df(top_examples, E4 / "E4_内容证据_前12条可读样例.csv")

    md = [
        "# E4 桥梁账号与内容证据", "",
        "## 账号指标", "",
        "- 主口径：E2 冻结 m=5,r=1，确认自动化账号移除；N=19,831 活跃账号，其中 4,458 个在≥2社区出现。",
        "- 主分数 B2：`exp(H_u)=exp(-Σ p_uv ln p_uv)`；并列时按 W_u 与 account_id 排序。另有 k_u、W_u、cross_community_share=1−max_v p_uv、evenness=H/log k。",
        "- 消息重抽样（每个账号内按观测社区比例，B=500，seed=20261221+5）给 expH 的 95% 区间。它是观测消息组成的稳定性，不是来源抽样的总体 CI。",
        "- 重点：按 expH 点估计前20多为 W=5–16 的小样本账号，区间很宽；按 `expH_ci_low` 排序的前列更稳定（如 W=49、50、79、16、31 等）。因此点估计排名只能作候选，报告同时给出下界排名与不确定性，不把低 W 点估计当作稳定结论。",
        "- 账号指标之间 Top20 重合很低：expH 与 W 的 Spearman=−0.277、Top20 交集0；k 与 W 的 Top20 交集也为0。按总发言量、按社区数、按有效广度会得到不同榜单，不能把“高产”说成“最跨社区”。",
        "", "## 内容证据抽样与审查", "",
        f"- 固定抽样框：按 `expH_ci_low` 从高到低前12个桥梁账号（不按内容挑选）；每个账号在每个出现社区取2条合格消息（sha256 排序前2条），共 **{len(ev)} 条、{ev['community'].nunique()} 个社区**。",
        "- 人工/AI 辅助方式：A5助手按证据ID逐条阅读正文作单一主类开放编码；**没有独立双人标注，不是人工金标准，也不是全语料主题份额**。",
        "",
        "| 主类 | 条数 | 样本占比（不外推） |",
        "|---|---:|---:|",
    ]
    for r in summ.itertuples(index=False):
        md.append(f"| {r.theme_label} | {r.n} | {r.share_of_sample*100:.1f}% |")
    md += ["", "读法：这些跨社区活跃账号的样例发言覆盖 2024 竞选/候选人、政策与治理、身份与政治文化、媒体/社区规范等；这只能作为“他们在别的社区也在谈什么”的**证据样例**。"
           "不少消息是短回复、纯链接或低语境，不能把每一条都当实质政策讨论；更不能据抽样主题比例推断账号人格或全体跨社区用户。"]
    (E4 / "E4_说明.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(summ.to_string(index=False))
    print("account theme summary:\n", acct_summary.to_string(index=False))


if __name__ == "__main__":
    main()
