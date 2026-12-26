"""Export the reviewed 2024 cross-camp participation slice for the frontend.

Run from the repository root with the environment used for review_messages.py
(Python 3.11 + pyarrow 14 here). Reads the A5 frozen tables, the qualified 2024
parquet, the reviewed message annotations and the community evidence sheet.
Only aggregates are written; no account, body, reason or comment identifier is
included in the public JSON.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import json

from review_messages import (
    A5,
    PAIRS,
    REVIEW,
    ROOT,
    TOPICS,
    extract,
    labels as read_labels,
    read_table,
    summarize,
)

OUT = ROOT / "src/frontend/public/data/cross_participation_2024.json"

# Scope notes from reports/A5/message_review/README.md. Kept here so the
# frontend can explain every code without shipping any message text.
TOPIC_SCOPE = {
    "E": "选举、竞选、民调、投票、候选人形象、提名、竞选资金",
    "P": "经济与民生、税收、住房、教育贷款、移民政策、公共治理",
    "I": "意识形态、党派认同、民主制度、性别、族群及身份争议",
    "M": "媒体报道、消息可信度、平台审核、传播与社区规则",
    "S": "社会文化、生活方式、群体行为和社会规范",
    "F": "外交、国际冲突、外国干预",
    "J": "法律责任、司法程序、判例与执法合法性",
    "V": "政治暴力、枪击、威胁、安保与应对",
    "O": "明确的闲聊、致谢或其他非主题内容，单独使用",
    "U": "指代或含义无法确定，单独使用",
}

# Only community-level direction candidates with a high/medium-confidence,
# two-party-comparable direction enter the cross-camp comparison. This yields
# exactly the two pairs actually reviewed message by message.
INCLUDED_DIRECTIONS = ("自由派方向", "保守方向")
INCLUDED_CONFIDENCE = {"高", "中"}


def canonical_pair(a, b):
    return "--".join(sorted((a, b)))


def topic_counter(codes):
    counter = Counter()
    for code_string in codes:
        counter.update(set(code_string))
    return {code: counter[code] for code in TOPICS if counter[code]}


def group_metrics(items, codes):
    communities = defaultdict(list)
    for key, item in items:
        communities[item["community"]].append((key, item))
    rows = []
    for community in sorted(communities):
        group = communities[community]
        title_matches = sum(
            item["body"].strip() == item["contexts"][0][0].strip()
            for _, item in group
        )
        code_list = [codes[key] for key, _ in group]
        rows.append(
            {
                "community": community,
                "messages": len(group),
                "accounts": len({item["account"] for _, item in group}),
                "title_matches": title_matches,
                "multi_label_messages": sum(len(set(c)) > 1 for c in code_list),
                "topics": topic_counter(code_list),
            }
        )
    return rows


def main():
    rows, _ = extract()
    keys = {key for key, _ in rows}
    if len(rows) != 173 or len(keys) != 173:
        raise ValueError("Unexpected A5 review sample size")

    codes = read_labels(REVIEW / "annotations.csv", keys)
    if codes.keys() != keys:
        raise ValueError("Annotations do not cover exactly the reconstructed sample")

    # Recompute the published summary from annotations and require an exact match.
    summary_rows = summarize(rows, codes)
    published_summary = read_table(REVIEW / "summary.csv")
    expected = [{k: str(v) for k, v in row.items()} for row in summary_rows]
    if expected != published_summary:
        raise ValueError("Published message_review/summary.csv differs from annotations")

    communities = read_table(REVIEW / "communities.csv")
    participation_communities = {
        row["community"]
        for row in read_table(A5 / "A5_账号社区_参与长表.csv")
    }
    if len(communities) != 23 or {c["community"] for c in communities} != participation_communities:
        raise ValueError("Unexpected community evidence coverage")

    labels_map = {c["community"]: c["candidate"] for c in communities}
    directional = {
        direction: sorted(
            c["community"]
            for c in communities
            if c["candidate"] == direction and c["confidence"] in INCLUDED_CONFIDENCE
        )
        for direction in INCLUDED_DIRECTIONS
    }
    included = sorted(c for direction in INCLUDED_DIRECTIONS for c in directional[direction])
    if set(included) != {"conservative", "democrats", "republican"}:
        raise ValueError(f"Unexpected directional candidates: {included}")
    derived_pairs = {
        canonical_pair(a, b)
        for a in directional["自由派方向"]
        for b in directional["保守方向"]
    }
    reviewed_pairs = {canonical_pair(a, b) for a, b in PAIRS}
    if derived_pairs != reviewed_pairs:
        raise ValueError("Reviewed pair set differs from the revealed direction candidates")

    edges = {row["pair"]: row for row in read_table(A5 / "A5_社区对_共参与.csv")}
    first_to_pair = {
        a: canonical_pair(a, b) for a, b in PAIRS
    }  # conservative -> conservative--democrats, republican -> democrats--republican
    pair_to_first = {pair_name: first for first, pair_name in first_to_pair.items()}

    # The reviewer's pair column is the first (conservative/republican) side.
    pair_members = defaultdict(list)
    for key, item in rows:
        pair_name = first_to_pair.get(item["pair"])
        if pair_name is None:
            raise ValueError(f"Unexpected pair label in reviewed rows: {item['pair']}")
        pair_members[pair_name].append((key, item))
    if set(pair_members) != derived_pairs:
        raise ValueError("Reconstructed pairs differ from the reviewed pairs")

    account_sets = {}
    result_pairs = []
    for pair_name in sorted(pair_members, key=lambda p: -len(pair_members[p])):
        items = pair_members[pair_name]
        edge = edges[pair_name]
        accounts = {item["account"] for _, item in items}
        account_sets[pair_name] = accounts
        messages = len(items)
        if len(accounts) != int(edge["c_ab"]):
            raise ValueError(f"Shared-account count differs from A5 for {pair_name}")
        summary_pair = pair_to_first[pair_name]
        if messages != [
            r for r in summary_rows
            if r["pair"] == summary_pair and r["community"] == "all"
        ][0]["messages"]:
            raise ValueError(f"Message count differs from summary for {pair_name}")

        pair_codes = [codes[key] for key, _ in items]
        title_matches = sum(
            item["body"].strip() == item["contexts"][0][0].strip() for _, item in items
        )
        multi_label = sum(len(set(c)) > 1 for c in pair_codes)

        daily = Counter()
        for key, item in items:
            day = datetime.fromtimestamp(item["timestamp"], timezone.utc).strftime("%Y-%m-%d")
            for code in set(codes[key]):
                daily[(day, item["community"], code)] += 1

        a, b = pair_name.split("--")
        for key, item in items:
            if item["community"] not in (a, b):
                raise ValueError(f"Community outside pair {pair_name}: {item['community']}")

        result_pairs.append(
            {
                "pair": pair_name,
                "a": a,
                "b": b,
                "shared_accounts": len(accounts),
                "jaccard": float(edge["jaccard"]),
                "support": edge["support_status"],
                "messages": messages,
                "title_matches": title_matches,
                "multi_label_messages": multi_label,
                "topics": topic_counter(pair_codes),
                "by_community": group_metrics(items, codes),
                "daily": [
                    {"date": date, "community": community, "topic": code, "message_count": count}
                    for (date, community, code), count in sorted(daily.items())
                ],
            }
        )

    union_accounts = set().union(*account_sets.values()) if account_sets else set()
    if len(union_accounts) != 21:
        raise ValueError(f"Unexpected union of shared accounts: {len(union_accounts)}")
    if len(union_accounts) != sum(len(s) for s in account_sets.values()):
        raise ValueError("Reviewed pairs overlap in accounts; a dedup rule is required")

    evidence = []
    for c in communities:
        evidence.append(
            {
                "community": c["community"],
                "candidate": c["candidate"],
                "confidence": c["confidence"],
                "evidence_2024": c["evidence_2024"],
                "source": c["source"],
                "distinct_titles": int(c["distinct_titles"]),
                "trump_titles": int(c["trump_titles"]),
                "harris_titles": int(c["harris_titles"]),
                "review_status": c["review_status"],
                "in_directional_comparison": c["community"] in included,
            }
        )

    review_status = json.loads((REVIEW / "status.json").read_text(encoding="utf8"))
    out = {
        "schema_version": 2,
        "source": "A5 supplementary_reference",
        "period_utc": review_status["period_utc"],
        "method": (
            "2024 补充参考层。社区方向仅采用方向证据置信度为高/中的 3/23 个候选："
            "保守方向 conservative、republican；自由派方向 democrats。"
            "socialism（左翼非两党，高）与 progressive（进步派候选，低）不并入两党方向对照；"
            "其余 18 个未分类。全部方向与逐条主题均为待独立复核的候选，不代表成员个人立场。"
            "话题由 AI 辅助逐条阅读正文、标题及同串前文进行语境多标签编码（独立复核待完成）。"
        ),
        "counting": (
            "共同活跃账号为全期在两社区均发过消息的主样本账号；消息为这些账号在两社区的去重消息，"
            "日期为消息 UTC 日期。话题按逐条编码的代码多标签计数，每条每类最多一次；"
            "O（其他）与 U（语境不足）互斥，均单独使用。跨类别、跨社区对不可直接相加。"
        ),
        "direct_replies": None,
        "limitation": (
            "社区方向候选待独立复核，不代表成员个人立场；仅 conservative↔democrats 达到 A5 "
            "支持门槛，democrats↔republican 为低支持仅供探索。原始语料缺少原生父节点 ID，"
            "尝试从 Arctic Shift 补采未取得可核验记录；direct_replies 不可观测，"
            "共同参与账号与消息不是直接回复。"
        ),
        "review": review_status,
        "classification": {
            "status": "provisional_pending_second_review",
            "included_directions": list(INCLUDED_DIRECTIONS),
            "included_communities": included,
            "included_count": len(included),
            "candidate_count": sum(c["candidate"] != "未分类" for c in communities),
            "unclassified_count": sum(c["candidate"] == "未分类" for c in communities),
            "rule": "仅纳入高/中置信的两党方向候选；其他方向线索和未分类社区不参与跨阵营组合。",
        },
        "topic_taxonomy": dict(TOPICS),
        "topic_definitions": TOPIC_SCOPE,
        "labels": labels_map,
        "communities": evidence,
        "unique_shared_accounts": len(union_accounts),
        "pairs": result_pairs,
    }

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size} bytes)")
    for pair in result_pairs:
        print(pair["pair"], pair["shared_accounts"], pair["messages"], pair["topics"])


if __name__ == "__main__":
    main()
