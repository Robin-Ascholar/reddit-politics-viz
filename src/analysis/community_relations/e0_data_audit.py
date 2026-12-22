"""E0：恢复并校验 2024 补充数据，重建消息/帖子代理指纹，输出审计索引。

运行（需要 pyarrow）：
    python -X utf8 e0_data_audit.py
输出只写 A5 目录；原始数据仍归属 reddit-politics-viz 的 supplementary_reference。
"""
from __future__ import annotations

import json
import hashlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from a5lib import (
    ROOT, REPO, RAW, RAW_MANIFEST, CACHE, ensure_dirs, sha256_file, write_json,
    account_id, valid_author, iso_utc, FINGERPRINT_NOTE, SOURCE_ID, SOURCE_ROLE,
    PERIOD_START_UTC, PERIOD_END_UTC,
)

E0_DIR = ROOT / "E0_数据口径与对账"


def main() -> None:
    ensure_dirs()
    manifest = json.loads(RAW_MANIFEST.read_text(encoding="utf-8"))
    expected = manifest["files"][0]["sha256"]
    actual = sha256_file(RAW)
    assert actual == expected, (actual, expected)
    start = datetime.fromisoformat(PERIOD_START_UTC).timestamp()
    end = datetime.fromisoformat(PERIOD_END_UTC).timestamp()
    cutoff_2022 = datetime(2022, 1, 1, tzinfo=timezone.utc).timestamp()

    pf = pq.ParquetFile(RAW)
    seen_all_msgs: set[bytes] = set()
    seen_all_posts: set[bytes] = set()
    seen_qual_msgs: set[bytes] = set()
    seen_qual_posts: set[bytes] = set()

    msg_rows = []       # public index, no raw author / no body
    msg_full = []       # private cache: account string + text
    post_rows = []
    raw_occ = Counter()  # qualified valid-author message occurrences (for R1 sensitivity)

    stats = Counter()
    qual_rows_by_comm = Counter()
    raw_rows_by_comm = Counter()
    raw_occ_by_comm = Counter()
    qual_occ_by_comm = Counter()
    raw_unique_by_comm = Counter()
    qual_unique_by_comm = Counter()
    post_by_comm = Counter()
    role_counts_raw = Counter()
    role_counts_qual = Counter()
    min_all_ts = max_all_ts = None
    min_qual_ts = max_qual_ts = None
    author_to_id: dict[str, str] = {}

    def aid(author: str) -> str:
        v = author_to_id.get(author)
        if v is None:
            v = account_id(author)
            author_to_id[author] = v
        return v

    n_rows = 0
    for batch in pf.iter_batches(batch_size=1024):
        for row in batch.to_pylist():
            n_rows += 1
            meta = row["metadata"]
            comm = (meta["subreddit"]["name"] or "UNKNOWN").lower()
            post = meta["post"]
            messages = row.get("conversations") or []
            raw_rows_by_comm[comm] += 1
            stats["raw_rows"] += 1
            stats["raw_occurrences"] += len(messages)
            raw_occ_by_comm[comm] += len(messages)
            times = [post.get("created_utc")] + [
                (m.get("metadata") or {}).get("created_utc") for m in messages
            ]
            valid_times = [x for x in times if isinstance(x, (int, float))]
            if valid_times:
                lo, hi = min(valid_times), max(valid_times)
                min_all_ts = lo if min_all_ts is None else min(min_all_ts, lo)
                max_all_ts = hi if max_all_ts is None else max(max_all_ts, hi)
                stats["occurrences_before_2022"] += sum(x < cutoff_2022 for x in valid_times)
            stats["missing_timestamps"] += sum(not isinstance(x, (int, float)) for x in times[1:])
            stats["empty_rows"] += int(bool(messages) is False)

            post_key = json.dumps(
                [post.get("author"), post.get("created_utc"), post.get("title")],
                ensure_ascii=False,
            )
            post_digest = hashlib.sha256(post_key.encode()).digest()
            if post_digest not in seen_all_posts:
                seen_all_posts.add(post_digest)

            qualifies = bool(messages) and all(
                isinstance(x, (int, float)) and start <= x < end for x in times
            )
            if qualifies:
                stats["qualified_rows"] += 1
                stats["qualified_occurrences"] += len(messages)
                qual_rows_by_comm[comm] += 1
                qual_occ_by_comm[comm] += len(messages)
                lo, hi = min(times), max(times)
                min_qual_ts = lo if min_qual_ts is None else min(min_qual_ts, lo)
                max_qual_ts = hi if max_qual_ts is None else max(max_qual_ts, hi)
                thread_key = "P_" + post_digest.hex()[:16]
                if post_digest not in seen_qual_posts:
                    seen_qual_posts.add(post_digest)
                    post_by_comm[comm] += 1
                    pauthor = post.get("author")
                    pvalid = valid_author(pauthor)
                    post_rows.append({
                        "thread_key": thread_key,
                        "community": comm,
                        "post_author_id": aid(pauthor) if pvalid else None,
                        "post_author_valid": bool(pvalid),
                        "post_created_utc": int(post["created_utc"]),
                        "post_ts_utc": iso_utc(post["created_utc"]),
                        "post_title_len": len(post.get("title") or ""),
                        "post_title": (post.get("title") or ""),
                    })

            for m in messages:
                md = m.get("metadata") or {}
                author = md.get("author")
                role = str(m.get("role"))
                role_counts_raw[role] += 1
                ts = md.get("created_utc")
                content = m.get("content") or ""
                fp = hashlib.sha256(
                    json.dumps([comm, author, ts, content], ensure_ascii=False).encode()
                ).digest()
                is_new_all = fp not in seen_all_msgs
                if is_new_all:
                    seen_all_msgs.add(fp)
                    raw_unique_by_comm[comm] += 1
                if not qualifies:
                    continue
                role_counts_qual[role] += 1
                is_valid = valid_author(author)
                if is_valid:
                    raw_occ[(aid(author), comm)] += 1
                if fp in seen_qual_msgs:
                    continue
                seen_qual_msgs.add(fp)
                qual_unique_by_comm[comm] += 1
                removed = content.strip() in ["", "[deleted]", "[removed]"]
                stats["removed_unique_messages"] += int(removed)
                mkey = fp.hex()[:20]
                a = aid(author) if is_valid else None
                msg_rows.append({
                    "msg_key": mkey,
                    "community": comm,
                    "account_id": a,
                    "author_valid": bool(is_valid),
                    "created_utc": int(ts) if isinstance(ts, (int, float)) else None,
                    "ts_utc": iso_utc(ts),
                    "thread_key": "P_" + post_digest.hex()[:16],
                    "removed_or_empty": bool(removed),
                    "text_len": len(content),
                })
                msg_full.append({
                    "msg_key": mkey,
                    "community": comm,
                    "author": author,
                    "account_id": a,
                    "author_valid": bool(is_valid),
                    "created_utc": int(ts) if isinstance(ts, (int, float)) else None,
                    "thread_key": "P_" + post_digest.hex()[:16],
                    "removed_or_empty": bool(removed),
                    "text_len": len(content),
                    "role_serialization_only": role,
                    "content": content,
                })

    assert n_rows == 173713, n_rows
    assert stats["qualified_rows"] == 173471, stats["qualified_rows"]
    assert stats["qualified_occurrences"] == 818542, stats["qualified_occurrences"]
    assert len(seen_all_msgs) == 421996, len(seen_all_msgs)
    assert len(seen_qual_msgs) == 421310, len(seen_qual_msgs)
    assert len(seen_all_posts) == 17309, len(seen_all_posts)
    assert len(seen_qual_posts) == 17280, len(seen_qual_posts)

    msgs = pd.DataFrame(msg_rows)
    full = pd.DataFrame(msg_full)
    posts = pd.DataFrame(post_rows)

    # 账号级 E0 描述（仅有效账号字符串；主分析包含 automod/机器人候选，E2 再另立规则）
    valid = msgs[msgs["author_valid"]].copy()
    acct = (
        valid.groupby("account_id", sort=False)
        .agg(
            W_e0=("msg_key", "size"),
            k_e0=("community", "nunique"),
            first_utc=("created_utc", "min"),
            last_utc=("created_utc", "max"),
            n_removed=("removed_or_empty", "sum"),
        )
        .reset_index()
    )
    acct["first_ts_utc"] = acct["first_utc"].map(iso_utc)
    acct["last_ts_utc"] = acct["last_utc"].map(iso_utc)
    mapping = pd.DataFrame({"account_id": list(author_to_id.values()), "author": list(author_to_id.keys())})
    mapping = mapping.merge(acct[["account_id", "W_e0", "k_e0"]], on="account_id", how="left")
    mapping["lower"] = mapping["author"].str.lower()

    # 自动化账号候选预查：仅用于 E2 的固定规则，不是最终名单
    bot_mask = (
        mapping["lower"].eq("automoderator")
        | mapping["lower"].str.endswith("bot")
        | mapping["lower"].str.contains("moderator", regex=False)
    )
    bot_preview = mapping.loc[bot_mask, ["account_id", "author", "W_e0", "k_e0"]].copy()
    bot_preview["rule_preview"] = np.where(
        bot_preview["author"].str.lower().eq("automoderator"), "name=automoderator",
        np.where(bot_preview["author"].str.lower().str.endswith("bot"), "name ends with bot", "contains moderator"),
    )
    bot_preview = bot_preview.sort_values(["k_e0", "W_e0"], ascending=False)

    # 保存完整缓存（私有：含账号原文，仅本地分析使用）
    full.to_parquet(CACHE / "messages_full.parquet", index=False, compression="zstd")
    msgs.to_parquet(CACHE / "messages_public.parquet", index=False, compression="zstd")
    posts.to_parquet(CACHE / "posts_full.parquet", index=False, compression="zstd")
    mapping.to_csv(CACHE / "account_mapping_private.csv", index=False, encoding="utf-8-sig")
    acct.to_csv(CACHE / "account_summary_e0.csv", index=False, encoding="utf-8-sig")
    bot_preview.to_csv(CACHE / "bot_preview.csv", index=False, encoding="utf-8-sig")
    rawocc = pd.DataFrame(
        [{"account_id": a, "community": c, "occurrences": n} for (a, c), n in raw_occ.items()]
    )
    rawocc.to_csv(CACHE / "raw_occurrence_counts.csv", index=False, encoding="utf-8-sig")

    # 公开 E0 产物（不含原始账号字符串与正文）
    pub = msgs[["msg_key", "community", "account_id", "author_valid", "created_utc", "ts_utc",
                "thread_key", "removed_or_empty", "text_len"]].copy()
    pub.to_parquet(E0_DIR / "A5_消息索引.parquet", index=False, compression="zstd")
    pub.to_csv(E0_DIR / "A5_消息索引.csv.gz", index=False, encoding="utf-8-sig", compression="gzip")
    posts[["thread_key", "community", "post_author_id", "post_author_valid", "post_created_utc",
           "post_ts_utc", "post_title_len"]].to_csv(
        E0_DIR / "A5_帖子代理索引.csv", index=False, encoding="utf-8-sig"
    )
    acct.to_csv(E0_DIR / "A5_账号_ E0描述.csv".replace("_ ", "_"), index=False, encoding="utf-8-sig")
    bot_preview.drop(columns=["author"]).to_csv(E0_DIR / "A5_机器人候选_预查.csv", index=False, encoding="utf-8-sig")

    comm_tbl = pd.DataFrame({
        "community": sorted(raw_rows_by_comm),
    })
    comm_tbl["raw_rows"] = comm_tbl["community"].map(raw_rows_by_comm)
    comm_tbl["qualified_rows"] = comm_tbl["community"].map(qual_rows_by_comm)
    comm_tbl["raw_occurrences"] = comm_tbl["community"].map(raw_occ_by_comm)
    comm_tbl["qualified_occurrences"] = comm_tbl["community"].map(qual_occ_by_comm)
    comm_tbl["raw_unique_messages"] = comm_tbl["community"].map(raw_unique_by_comm)
    comm_tbl["qualified_unique_messages"] = comm_tbl["community"].map(qual_unique_by_comm)
    comm_tbl["qualified_unique_posts"] = comm_tbl["community"].map(post_by_comm)
    comm_tbl["valid_message_authors"] = comm_tbl["community"].map(
        valid.groupby("community")["account_id"].nunique()
    ).fillna(0).astype(int)
    comm_tbl = comm_tbl.sort_values("qualified_unique_messages", ascending=False)
    comm_tbl.to_csv(E0_DIR / "A5_E0_社区对账.csv", index=False, encoding="utf-8-sig")

    # 关系类型可用性（字段级事实，不是从结果反推）
    rel_rows = [
        {
            "relation_type": "direct_reply", "required_fields": "child_author,parent_id 或 parent_author,parent_comment_id,child_text",
            "available_in_2024_supp": False, "available_in_arctic_probe": "partial_sample_only",
            "available_in_course_primary": False, "direction": "directed", "supported_now": False,
            "allowed_claim": "无；不可从同帖/同社区推断回复对象",
            "reason": "2024 数据无原生评论 ID、parent_id、link_id；Arctic 仅有 494 条记录出现且父节点不闭合",
        },
        {
            "relation_type": "cross_community_reference", "required_fields": "explicit outbound/reference URL or referent in text + author + target community",
            "available_in_2024_supp": False, "available_in_arctic_probe": "not_audited", "available_in_course_primary": False,
            "direction": "directed", "supported_now": False,
            "allowed_claim": "无；课程数据的分享 URL 不是对另一社区的引用声明",
            "reason": "没有可核验的引用字段；不得用同发一篇文章替代",
        },
        {
            "relation_type": "cross_community_participation", "required_fields": "author,subreddit.name,created_utc,content",
            "available_in_2024_supp": True, "available_in_arctic_probe": "not_used", "available_in_course_primary": False,
            "direction": "undirected", "supported_now": True,
            "allowed_claim": "补充参考语料中去重后同一账号在哪些社区发言、哪些社区共享活跃账号；非回复、非跨倾向、非因果",
            "reason": "真实字段派生、可逐条回查；是 A5 唯一主关系",
        },
        {
            "relation_type": "same_thread_co_presence", "required_fields": "thread/path membership of authors",
            "available_in_2024_supp": "proxy_only", "available_in_arctic_probe": "not_audited", "available_in_course_primary": False,
            "direction": "undirected", "supported_now": "exploratory_only",
            "allowed_claim": "所选路径内同帖出现（探索），不是直接回复、不是互动对象",
            "reason": "只有对话路径代理，非原生帖子/父节点，重复路径和巨型帖共现结构",
        },
        {
            "relation_type": "course_content_co_sharing", "required_fields": "community,url,正文指纹",
            "available_in_2024_supp": False, "available_in_arctic_probe": False, "available_in_course_primary": True,
            "direction": "undirected_content_overlap", "supported_now": "content_only_not_A5_V5_interaction",
            "allowed_claim": "两个来源社区是否分享同一新闻正文/来源（内容重合）；不是人物互动",
            "reason": "课程语料无作者/评论/回复关系字段；不进入 V5 互动层",
        },
        {
            "relation_type": "user_sequence_transition", "required_fields": "author,timestamp-ordered sequence of community activity",
            "available_in_2024_supp": "derivable_proxy_only", "available_in_arctic_probe": "not_used", "available_in_course_primary": False,
            "direction": "directed_behavioral_sequence", "supported_now": "excluded",
            "allowed_claim": "不作互动结论；排序相邻只表示观测时间顺序，不是注意流或回复",
            "reason": "采样窗口外的活动不可见，不能将观测顺序解释为社区间转移因果",
        },
    ]
    pd.DataFrame(rel_rows).to_csv(E0_DIR / "A5_关系类型可用性.csv", index=False, encoding="utf-8-sig")

    vals = np.sort(acct["W_e0"].to_numpy())
    qs = {str(p): int(vals[min(len(vals) - 1, int((len(vals) - 1) * p))]) for p in [0.5, 0.75, 0.9, 0.95, 0.99, 0.999]}
    kdist = acct["k_e0"].value_counts().sort_index().to_dict()

    summary = {
        "source_id": SOURCE_ID, "source_role": SOURCE_ROLE, "official_course_dataset": False,
        "raw_path": str(RAW.relative_to(REPO.parent)).replace("\\", "/"),
        "raw_bytes": RAW.stat().st_size, "raw_sha256": actual,
        "raw_manifest_sha256": expected, "hash_verified": True,
        "raw_rows": int(stats["raw_rows"]), "raw_occurrences": int(stats["raw_occurrences"]),
        "raw_unique_messages": len(seen_all_msgs), "raw_unique_posts": len(seen_all_posts),
        "raw_empty_rows": int(stats["empty_rows"]),
        "raw_occurrences_before_2022": int(stats["occurrences_before_2022"]),
        "raw_missing_message_timestamps": int(stats["missing_timestamps"]),
        "qualified_rows": int(stats["qualified_rows"]), "qualified_occurrences": int(stats["qualified_occurrences"]),
        "qualified_unique_messages": len(seen_qual_msgs), "qualified_unique_posts": len(seen_qual_posts),
        "qualified_removed_or_empty_unique_messages": int(stats["removed_unique_messages"]),
        "qualified_valid_message_authors": int(acct["account_id"].nunique()),
        "qualified_author_communities_ge2": int((acct["k_e0"] >= 2).sum()),
        "qualified_author_k_distribution": {str(k): int(v) for k, v in kdist.items()},
        "qualified_author_message_count_quantiles": qs,
        "valid_post_authors": int(posts.loc[posts["post_author_valid"], "post_author_id"].nunique()),
        "valid_post_authors_that_also_message": int(posts.loc[posts["post_author_valid"], "post_author_id"].dropna().isin(set(acct["account_id"])).sum()),
        "wall_clock_min_utc": iso_utc(min_all_ts), "wall_clock_max_utc": iso_utc(max_all_ts),
        "qualified_min_utc": iso_utc(min_qual_ts), "qualified_max_utc": iso_utc(max_qual_ts),
        "raw_role_counts_serialization_only": dict(role_counts_raw),
        "qualified_role_counts_serialization_only": dict(role_counts_qual),
        "raw_occurrences_in_qualified_valid_authors": int(sum(raw_occ.values())),
        "qualified_messages_authors_valid": int(valid.shape[0]),
        "qualified_messages_authors_invalid": int((~msgs["author_valid"]).sum()),
        "qualified_messages_removed_author_valid": int(valid["removed_or_empty"].sum()),
        "bots_preview_count": int(len(bot_preview)),
        "bots_preview": bot_preview[["account_id", "author", "W_e0", "k_e0", "rule_preview"]].to_dict("records"),
    }
    write_json(E0_DIR / "A5_E0_对账.json", summary)

    definition = {
        "analysis_version": "A5-v1.0", "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_id": SOURCE_ID, "source_role": SOURCE_ROLE, "official_course_dataset": False,
        "derived_from": str(RAW_MANIFEST.relative_to(REPO.parent)).replace("\\", "/"),
        "raw_sha256": actual, "time_filter_utc": "[2024-07-01T00:00:00Z, 2024-12-01T00:00:00Z)",
        "filter_rule": "保留 conversations 非空且 post.created_utc 与全部 message.created_utc 存在并落在半开区间的行；不修改原列值。",
        "fingerprint_rule": FINGERPRINT_NOTE,
        "dedup_unit": "消息使用代理指纹全局去重（不按对话路径重复计数）；主分析单位为去重消息，不是出现次数或独立帖子数。",
        "author_rule": "账号为原始 author 字符串；空、[deleted]、[removed] 视为无效，不作为账号；展示用 account_id 是单向哈希，缓存保留本地映射。",
        "activity_rule": "主活动计数=该有效账号在某社区发表的唯一消息指纹数；内容被删/空但账号有效时保留为活动（不用于内容证据）；是否含机器人由 E2 固定规则另测。",
        "root_post_rule": "帖子指纹只用于 thread_proxy 和上下文；主计数不将根帖作者再加到消息计数上（E0 观察到有效根帖作者全部也出现在消息作者中，是否正文重复由后续证据审查只读处理）。",
        "cross_source_rule": "不与课程指定语料合并；不将 2024 subreddit 映射为课程 C/L；不传播 A1/A2/A3 的新闻标签到 2024 评论。",
        "initial_thresholds_not_frozen": {"m_activity": [1, 3, 5, 10, 20, 50], "r_per_community": [1, 2, 3], "provisional_main_m": 5, "provisional_main_r": 1},
        "claim_boundary": "描述性共同活跃，不是直接回复、跨政治倾向、因果影响或全站普查。",
        "downstream_inputs": {
            "full_messages_cache": "cache/messages_full.parquet",
            "public_messages": "E0_数据口径与对账/A5_消息索引.parquet",
            "account_summary": "cache/account_summary_e0.csv",
            "raw_occurrence_counts": "cache/raw_occurrence_counts.csv",
        },
    }
    write_json(E0_DIR / "A5_数据口径.json", definition)

    md = [
        "# A5 E0：数据口径与对账摘要", "",
        f"- 输入：{SOURCE_ID}（supplementary_reference；非课程指定语料），原始 Parquet SHA-256 与 manifest 一致。",
        f"- 原始全文件：{stats['raw_rows']:,} 行 / {stats['raw_occurrences']:,} 次消息出现；按同一代理指纹去重后的全文件消息 {len(seen_all_msgs):,}、帖子 {len(seen_all_posts):,}。",
        f"- 严格时间子集：{stats['qualified_rows']:,} 行 / {stats['qualified_occurrences']:,} 次出现；去重消息 **{len(seen_qual_msgs):,}**、帖子代理 **{len(seen_qual_posts):,}**。",
        f"- 有效消息账号字符串：**{acct['account_id'].nunique():,}**；其中 k≥2 社区 {int((acct['k_e0']>=2).sum()):,}，k 分布 {kdist}。",
        f"- 每个有效账号的去重消息数：中位 {qs['0.5']}，P75 {qs['0.75']}，P90 {qs['0.9']}，P99 {qs['0.99']}，P99.9 {qs['0.999']}。",
        f"- 唯一消息中正文空或被删/移除的 {int(stats['removed_unique_messages'])} 条；有效作者被删文本消息 {int(valid['removed_or_empty'].sum())} 条（仅计入活动，不作内容证据）。",
        f"- 严格执行过滤后没有 2022 前时间戳；有效根帖作者 {posts.loc[posts['post_author_valid'],'post_author_id'].nunique():,} 个，均可在消息作者中找到。",
        f"- 自动化账号候选预查（仅预查，E2 再冻结）：{len(bot_preview)} 个，包含 AutoModerator/RemindMeBot 等。",
        "",
        "**口径**：消息以 `(community, author, created_utc, exact content)` SHA-256 指纹去重；路径行、出现次数均不能当独立样本。主网络只用去重后的有效账号—社区参与消息，E2 固定门槛。",
        "",
        "公开索引不含账号原文或正文；`cache/` 的完整表仅用于本地回查与证据抽取。",
    ]
    (E0_DIR / "A5_E0_摘要.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(json.dumps({k: summary[k] for k in [
        "raw_rows", "raw_occurrences", "raw_unique_messages", "raw_unique_posts",
        "qualified_rows", "qualified_occurrences", "qualified_unique_messages",
        "qualified_unique_posts", "qualified_valid_message_authors", "qualified_author_communities_ge2",
        "qualified_author_message_count_quantiles", "qualified_messages_removed_author_valid",
        "qualified_role_counts_serialization_only", "bots_preview_count",
    ]}, ensure_ascii=False, indent=2))
    print("bot preview:", bot_preview[["author", "W_e0", "k_e0", "rule_preview"]].to_dict("records"))


if __name__ == "__main__":
    main()
