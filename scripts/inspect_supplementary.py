"""Inspect reference Reddit sources without touching the course-provided corpus.

Usage: python scripts/inspect_supplementary.py
Requires pyarrow. Outputs contain aggregate statistics, not inferred ideology labels.
"""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data/supplementary"
CUTOFF = datetime(2022, 1, 1, tzinfo=timezone.utc).timestamp()


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat() if timestamp is not None else None


def valid_author(value):
    return isinstance(value, str) and value.strip() not in ["", "[deleted]", "[removed]"]


def file_digest(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def inspect_hf():
    source = DEST / "binghamton_2024_election"
    manifest = json.loads((source / "manifest.json").read_text())
    conversations = Counter()
    occurrences = Counter()
    unique_counts = Counter()
    roles = Counter()
    lengths = Counter()
    fields = Counter()
    post_fingerprints = defaultdict(set)
    author_communities = defaultdict(set)
    community_authors = defaultdict(set)
    seen_messages = set()
    daily_unique = Counter()
    minimum = maximum = None
    missing_timestamps = before_cutoff = 0
    removed_occurrences = removed_unique = 0
    schema = None
    qualified = source / "qualified/2024_07_to_11.parquet"
    qualified.parent.mkdir(parents=True, exist_ok=True)
    partial = qualified.with_suffix(".parquet.part")
    writer = None
    qualified_rows = qualified_messages = rejected_rows = 0
    qualified_communities = Counter()
    qualified_minimum = qualified_maximum = None
    start_2024 = datetime(2024, 7, 1, tzinfo=timezone.utc).timestamp()
    end_2024 = datetime(2024, 12, 1, tzinfo=timezone.utc).timestamp()
    for item in manifest["files"]:
        parquet = pq.ParquetFile(ROOT / item["path"])
        schema = str(parquet.schema_arrow)
        if writer is None:
            writer = pq.ParquetWriter(partial, parquet.schema_arrow, compression="zstd")
        for batch in parquet.iter_batches(batch_size=1024):
            qualified_mask = []
            for row in batch.to_pylist():
                meta = row.get("metadata") or {}
                community = ((meta.get("subreddit") or {}).get("name") or "UNKNOWN").lower()
                conversations[community] += 1
                post = meta.get("post") or {}
                post_key = json.dumps([post.get(key) for key in ["author", "created_utc", "title"]], ensure_ascii=False)
                post_fingerprints[community].add(hashlib.sha256(post_key.encode()).digest())
                messages = row.get("conversations") or []
                timestamps_in_row = [post.get("created_utc")] + [(message.get("metadata") or {}).get("created_utc") for message in messages]
                qualifies = bool(messages) and all(isinstance(value, (int, float)) and start_2024 <= value < end_2024 for value in timestamps_in_row)
                qualified_mask.append(qualifies)
                if qualifies:
                    qualified_rows += 1
                    qualified_messages += len(messages)
                    qualified_communities[community] += 1
                    low, high = min(timestamps_in_row), max(timestamps_in_row)
                    qualified_minimum = low if qualified_minimum is None else min(qualified_minimum, low)
                    qualified_maximum = high if qualified_maximum is None else max(qualified_maximum, high)
                else:
                    rejected_rows += 1
                lengths[len(messages)] += 1
                for message in messages:
                    occurrences[community] += 1
                    roles[str(message.get("role"))] += 1
                    m = message.get("metadata") or {}
                    fields.update(m.keys())
                    content = message.get("content") or ""
                    removed = content.strip() in ["", "[deleted]", "[removed]"]
                    removed_occurrences += int(removed)
                    timestamp = m.get("created_utc")
                    if isinstance(timestamp, (int, float)):
                        minimum = timestamp if minimum is None else min(minimum, timestamp)
                        maximum = timestamp if maximum is None else max(maximum, timestamp)
                        before_cutoff += int(timestamp < CUTOFF)
                    else:
                        missing_timestamps += 1
                    author = m.get("author")
                    if valid_author(author):
                        author_communities[author].add(community)
                        community_authors[community].add(author)
                    fingerprint = hashlib.sha256(json.dumps([community, author, timestamp, content], ensure_ascii=False).encode()).digest()
                    if fingerprint not in seen_messages:
                        seen_messages.add(fingerprint)
                        unique_counts[community] += 1
                        removed_unique += int(removed)
                        if isinstance(timestamp, (int, float)):
                            day = datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d")
                            daily_unique[community, day] += 1
            writer.write_batch(batch.filter(pa.array(qualified_mask, type=pa.bool_())))
            print("HF INSPECTED ROWS", sum(conversations.values()), flush=True) if sum(conversations.values()) % 10240 == 0 else None
    writer.close()
    partial.replace(qualified)
    qualified_manifest = {
        "source_id": manifest["source_id"] + "_qualified_2024_07_to_11",
        "source_role": "supplementary_reference", "official_course_dataset": False, "platform": "Reddit",
        "parent_manifest": str((source / "manifest.json").relative_to(ROOT)),
        "parent_revision": manifest["revision"],
        "filter": "Retain a conversation only if post timestamp and every message timestamp are present and in [2024-07-01T00:00:00Z, 2024-12-01T00:00:00Z). Preserve original columns and values.",
        "path": str(qualified.relative_to(ROOT)), "bytes": qualified.stat().st_size,
        "sha256": file_digest(qualified), "conversation_rows": qualified_rows,
        "message_occurrences": qualified_messages, "rejected_conversation_rows": rejected_rows,
        "conversation_rows_by_community": dict(qualified_communities),
        "first_timestamp_utc": iso(qualified_minimum), "last_timestamp_utc": iso(qualified_maximum),
        "all_retained_timestamps_after_2021": True,
        "note": "Derived subset of the raw reference file, not additional independent data. Still lacks original Reddit IDs and parent IDs.",
    }
    save_json(source / "qualified/manifest.json", qualified_manifest)
    output = {
        "source_id": manifest["source_id"], "source_role": "supplementary_reference", "platform": "Reddit",
        "official_course_dataset": False, "all_local_parquet_rows_scanned": True,
        "source_url": manifest["source_url"], "revision": manifest["revision"],
        "conversation_rows": sum(conversations.values()), "communities": len(conversations),
        "conversation_rows_by_community": dict(conversations),
        "message_occurrences": sum(occurrences.values()), "message_occurrences_by_community": dict(occurrences),
        "unique_message_fingerprints": len(seen_messages), "unique_message_fingerprints_by_community": dict(unique_counts),
        "unique_post_fingerprints": sum(len(values) for values in post_fingerprints.values()),
        "unique_valid_author_strings": len(author_communities),
        "author_strings_seen_in_multiple_communities": sum(len(values) > 1 for values in author_communities.values()),
        "message_first_timestamp_utc": iso(minimum), "message_last_timestamp_utc": iso(maximum),
        "message_occurrences_missing_timestamp": missing_timestamps,
        "message_occurrences_before_2022": before_cutoff,
        "message_metadata_field_occurrences": dict(fields), "serialization_roles": dict(roles),
        "conversation_length_distribution": dict(lengths),
        "empty_or_removed_message_occurrences": removed_occurrences,
        "empty_or_removed_unique_message_fingerprints": removed_unique,
        "original_post_comment_ids_available": False, "parent_ids_available": False,
        "qualified_subset": qualified_manifest,
        "deduplication_note": "Fingerprints use community, author, timestamp and exact text (posts: author, timestamp, title). These are proxies, not verified Reddit IDs.",
        "eligibility": {
            "reddit_only_as_documented_by_publisher": True,
            "political_discussion_topic_as_documented_by_publisher": True,
            "all_observed_valid_message_timestamps_after_2021": before_cutoff == 0 and minimum is not None,
            "course_source_subreddits_present": {"Liberal": "liberal" in conversations, "Conservative": "conservative" in conversations},
            "course_designated_dataset": False,
        },
        "limitations": [
            "Rows are serialized conversation paths, not independent posts; repeated messages occur across rows.",
            "Community identity is not a verified ideology label for every participant.",
            "No original Reddit post/comment IDs or parent IDs are provided, so exact reply-network reconstruction is not established.",
            "Cross-community participation is not equivalent to cross-ideology interaction.",
            "user/assistant roles are serialization labels and must not be treated as ideological or participant-identity labels.",
            "Not a complete Reddit activity census; source card lacks a detailed sampling/selection procedure.",
        ],
    }
    inspection = source / "inspection"
    save_json(inspection / "summary.json", output)
    (inspection / "schema.txt").write_text(schema, encoding="utf-8")
    with (inspection / "community_counts.csv").open("w", newline="", encoding="utf-8-sig") as target:
        writer = csv.writer(target)
        writer.writerow(["subreddit", "conversation_rows", "message_occurrences", "unique_message_fingerprints", "unique_post_fingerprints", "valid_author_strings"])
        for community, count in conversations.most_common():
            writer.writerow([community, count, occurrences[community], unique_counts[community], len(post_fingerprints[community]), len(community_authors[community])])
    with (inspection / "daily_unique_message_fingerprints.csv").open("w", newline="", encoding="utf-8-sig") as target:
        writer = csv.writer(target)
        writer.writerow(["subreddit", "date_utc", "unique_message_fingerprints"])
        writer.writerows([community, day, count] for (community, day), count in sorted(daily_unique.items()))
    return output


def inspect_arctic():
    source = DEST / "arctic_shift_probes"
    manifest = json.loads((source / "manifest.json").read_text())
    results = []
    for query in manifest["queries"]:
        item = {key: query[key] for key in ["path", "kind", "query", "status", "sampling"]}
        if query["status"] != "downloaded":
            item.update(http_status=query.get("http_status"), error_body=query.get("error_body", query.get("error")))
            results.append(item)
            continue
        records = json.loads((ROOT / query["path"]).read_text())["data"]
        timestamps = [record["created_utc"] for record in records if isinstance(record.get("created_utc"), (int, float))]
        fields = Counter(key for record in records for key in record)
        expected_community = query["query"]["subreddit"].lower()
        after = datetime.fromisoformat(query["query"]["after"]).replace(tzinfo=timezone.utc).timestamp()
        before = datetime.fromisoformat(query["query"]["before"]).replace(tzinfo=timezone.utc).timestamp()
        item.update(
            records=len(records), unique_ids=len({record.get("id") for record in records}),
            first_timestamp_utc=iso(min(timestamps)) if timestamps else None,
            last_timestamp_utc=iso(max(timestamps)) if timestamps else None,
            records_outside_requested_window=sum(not after <= timestamp < before for timestamp in timestamps),
            records_from_wrong_community=sum(record.get("subreddit", "").lower() != expected_community for record in records),
            records_before_2022=sum(timestamp < CUTOFF for timestamp in timestamps),
            fields_present=dict(fields),
            records_with_valid_author=sum(valid_author(record.get("author")) for record in records),
            records_with_parent_id=sum(bool(record.get("parent_id")) for record in records),
            records_with_link_id=sum(bool(record.get("link_id")) for record in records),
            records_with_nonremoved_text=sum((record.get("body") if query["kind"] == "comments" else record.get("selftext") or record.get("title") or "").strip() not in ["", "[removed]", "[deleted]"] for record in records),
        )
        results.append(item)
    output = {
        "source_id": manifest["source_id"], "source_role": "supplementary_reference",
        "platform": "Reddit", "official_course_dataset": False,
        "successful_queries": sum(item["status"] == "downloaded" for item in results),
        "failed_queries": sum(item["status"] != "downloaded" for item in results),
        "downloaded_record_occurrences": sum(item.get("records", 0) for item in results),
        "queries": results,
        "limitations": ["Availability probes are capped, not random, not comprehensive, and not suitable for comparing activity levels.",
                       "Timeouts are query failures, not proof that records do not exist.",
                       "ID/author/parent fields show a possible collection route; full parent coverage and data sufficiency are not established."],
    }
    save_json(source / "inspection/summary.json", output)
    return output


def write_reference_report(hf, arctic):
    subset = hf["qualified_subset"]
    lines = [
        "# 2021 年之后的 Reddit 补充参考语料", "",
        "核验日期：2026-12-13。仅收集 Reddit 平台相关数据，均标为 `supplementary_reference`，不是课程指定的 Reddit Ideology Database，也未与指定语料合并。", "",
        "本次验证的是平台、政治讨论主题、实际时间和字段可用性；补充来源的采样、社区与标签口径不等同于指定数据库，不能把它们称为课程原始数据。", "",
        "## 与课程指定语料分开保存", "",
        "| 类别 | 目录 | 状态 |",
        "| --- | --- | --- |",
        "| 课程指定语料 | `data/course/raw/reddit_ideology_v1/` | 原文件保持原样，226,010 条主体记录 |",
        "| 2024 大选补充语料 | `data/supplementary/binghamton_2024_election/` | 已完整下载原始 Parquet，另导出时间合格子集 |",
        "| 2025/2026 存档参考样本 | `data/supplementary/arctic_shift_probes/` | 已做限定数量、限定窗口的真实请求验证 |", "",
        "各来源使用独立目录、manifest、统计与 source_id。任何表或后续系统若同时展示，必须显式保留来源标签并分别统计；本次没有生成跨来源合并数据。", "",
        "## 参考来源 A：2024 年政治讨论", "",
        "发布者：[BinghamtonUniversity / 2024-election-subreddit-threads-173k](https://huggingface.co/datasets/BinghamtonUniversity/2024-election-subreddit-threads-173k)。原始文件约 157.9 MB，已按仓库固定 revision 下载，并通过仓库 LFS SHA-256 校验。数据卡声明来自 23 个 Reddit 社区；本地扫描也得到 23 个社区。数据卡声明 MIT，原卡保存在源目录。", "",
        f"- 原文件：**{hf['conversation_rows']:,} 行对话路径**，包含 **{hf['message_occurrences']:,} 次消息出现**。同一帖子或消息可能在多条路径重复出现，不能当作这么多独立帖子。",
        f"- 按社区、作者、时间、文本作指纹代理去重后，消息为 **{hf['unique_message_fingerprints']:,}**；按帖子作者、时间、标题估算的帖子指纹为 **{hf['unique_post_fingerprints']:,}**。这些是代理计数，原数据没有原生帖子/评论 ID。",
        f"- 原文件实际消息时间：`{hf['message_first_timestamp_utc']}` 至 `{hf['message_last_timestamp_utc']}`。",
        f"- 名称虽写 2024，扫描仍发现 **{hf['message_occurrences_before_2022']:,} 次消息出现**的时间戳早于 2022 年。因此不能直接认定原文件所有内容都是 2021 年之后。", "",
        "### 已导出的严格时间子集", "",
        "筛选条件：每条对话的帖子时间、所有消息时间都必须存在，并全部位于 **2024-07-01 00:00:00 UTC 至 2024-12-01 00:00:00 UTC（不含上界）**。保留原列及值，不拼接其他来源。", "",
        f"- 保留 **{subset['conversation_rows']:,} 行对话**、**{subset['message_occurrences']:,} 次消息出现**；排除 **{subset['rejected_conversation_rows']:,} 行**。",
        f"- 实际时间范围：`{subset['first_timestamp_utc']}` 至 `{subset['last_timestamp_utc']}`。",
        "- 时间合格子集：`data/supplementary/binghamton_2024_election/qualified/2024_07_to_11.parquet`（检查后本地生成）",
        "- [子集规则、来源、数量和 SHA-256](../data/supplementary/binghamton_2024_election/qualified/manifest.json)", "",
        "### 适用范围与限制", "",
        "| 必答方向 | 可提供的参考 | 仍缺少什么 |",
        "| --- | --- | --- |",
        "| 群体用词和情感 | 近期政治社区的实际讨论文本、作者、时间及分数 | 需确定比较社区和政治倾向的操作定义；社区不等于每个人的立场 |",
        "| 事件前后变化 | 2024 年中后期的讨论记录 | 11 月 5 日选举后的记录仅延续至 11 月 8 日，不能做完整前后 30 天比较；也不是完整活动普查 |",
        "| 跨社区参与和互动 | 作者字符串可用于探索跨社区参与 | 没有原生 id、parent_id、link_id，不能据此声称精确恢复回复网络；路径的原始采样过程也需进一步查证 |", "",
        "包含 r/Conservative、r/democrats、r/republican、r/neoliberal 等，但**没有 r/Liberal**；不能直接替代指定数据库的同名两社区比较。`role=user/assistant` 是序列化格式标签，不能当作政治阵营、身份或 AI 生成判据。", "",
        "话题和群体分布不均衡，完整社区数量表见 [community_counts.csv](../data/supplementary/binghamton_2024_election/inspection/community_counts.csv)。", "",
        "## 参考来源 B：2025/2026 年同名社区存档", "",
        "来源：[Arctic Shift 项目](https://github.com/ArthurHeitmann/arctic_shift)、[API 文档](https://github.com/ArthurHeitmann/arctic_shift/blob/master/api/README.md)。实际请求只选 r/Liberal、r/Conservative，与指定语料的来源社区名称对应。", "",
        f"共 **{arctic['successful_queries']} 个成功请求**（包括空结果），保存 **{arctic['downloaded_record_occurrences']:,} 条记录出现**；另有 **{arctic['failed_queries']} 个请求超时失败**，均保留错误记录。失败不表示该时间段没有数据。", "",
        "| 查询样本 | 类型 | 返回数 | 实际最早时间（UTC） | 实际最晚时间（UTC） |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for query in arctic["queries"]:
        if query["status"] != "downloaded":
            continue
        label = f"{query['query']['after']} r/{query['query']['subreddit']}"
        lines.append(f"| {label} | {query['kind']} | {query['records']} | {query['first_timestamp_utc'] or '无返回记录'} | {query['last_timestamp_utc'] or '无返回记录'} |")
    lines += [
        "", "请求一般取时间窗口中最早 100 条；部分超时请求另做首日最多 25 条的降序验证，实际参数和采样方向逐项写在 manifest 中。样本不能代表整个时间段，也不能据返回数量比较两个社区的真实活跃度。", "",
        "对返回记录逐条检查：时间均在请求窗口内、均晚于 2021 年、社区均与请求相符。评论样本实际含 `id`、`author`、`created_utc`、`body`、`parent_id`、`link_id`；帖子样本含 `id`、`author`、`created_utc`、`title`、`selftext` 等。", "",
        "这说明近期 Reddit 帖子与评论确实可取得，也有补充互动关系字段的途径。但当前仅完成取样验证，尚未采集完整事件窗口或补齐父节点，不能声称第三个必答问题的数据已经齐备。", "",
        "## 入口与复现", "",
        "- [补充来源登记表](../data/supplementary/source_catalog.json)",
        "- [2024 原文件下载清单](../data/supplementary/binghamton_2024_election/manifest.json)",
        "- [2024 全量检查统计](../data/supplementary/binghamton_2024_election/inspection/summary.json)",
        "- [2025/2026 样本请求与错误记录](../data/supplementary/arctic_shift_probes/manifest.json)",
        "- [2025/2026 样本字段检查](../data/supplementary/arctic_shift_probes/inspection/summary.json)", "",
        "在 `reddit-politics-viz/` 运行；下载使用 Python 标准库，Parquet 检查与导出依赖 pyarrow：", "", "```bash",
        "python src/collection/collect_supplementary.py", "python scripts/inspect_supplementary.py", "```", "",
    ]
    (ROOT / "reports/Reddit近期补充语料核验.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    hf = inspect_hf()
    arctic = inspect_arctic()
    write_reference_report(hf, arctic)
    print(json.dumps({"hf": {key: hf[key] for key in ["conversation_rows", "communities", "message_occurrences", "unique_message_fingerprints", "unique_post_fingerprints", "unique_valid_author_strings", "message_first_timestamp_utc", "message_last_timestamp_utc", "message_occurrences_before_2022"]},
                      "arctic": {key: arctic[key] for key in ["successful_queries", "failed_queries", "downloaded_record_occurrences"]}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
