"""Render a validated local package as a shareable aggregate Markdown report."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path

import pyarrow.parquet as pq

from .common import load_json, run_cli
from .validate_processed import validate_package


def summarize_records(directory, table):
    """Scan small columns only; return aggregates without text or identities."""
    words, documents, communities = [], {}, {}
    types, metrics = Counter(), defaultdict(Counter)
    dates = {}
    columns = ["subreddit", "record_type", "document_id", "word_count", "is_text_eligible",
               "date_utc", "author", "num_upvotes", "num_comments", "score"]
    for batch in pq.ParquetFile(Path(directory) / table).iter_batches(batch_size=4096, columns=columns):
        for row in batch.to_pylist():
            community = row["subreddit"]
            if community not in communities:
                communities[community] = 1 << len(communities)
            types[row["record_type"]] += 1
            if row["document_id"]:
                entry = documents.setdefault(row["document_id"], [0, 0])
                entry[0] += 1
                entry[1] |= communities[community]
            if row["is_text_eligible"]:
                words.append(row["word_count"])
            if row["date_utc"]:
                previous = dates.setdefault(community, [row["date_utc"], row["date_utc"]])
                previous[0] = min(previous[0], row["date_utc"])
                previous[1] = max(previous[1], row["date_utc"])
            for name in ["num_upvotes", "num_comments", "score"]:
                value = row[name]
                metrics[name]["null"] += int(value is None)
                metrics[name]["zero"] += int(value == 0)
                metrics[name]["negative"] += int(value is not None and value < 0)
            metrics["author"]["null"] += int(row["author"] is None)
    words.sort()
    quantiles = {label: words[max(0, math.ceil(fraction * len(words)) - 1)] if words else None
                 for label, fraction in [("p50", .5), ("p95", .95), ("p99", .99), ("max", 1)]}
    shared = [count for count, mask in documents.values() if mask.bit_count() > 1]
    return dict(record_types=dict(types), eligible_word_counts={"records": len(words), **quantiles,
                "under_20_words": sum(value < 20 for value in words),
                "over_100000_words": sum(value > 100000 for value in words)},
                content_links={"distinct_documents": len(documents),
                               "records_with_document": sum(count for count, _ in documents.values()),
                               "repeat_content_observations": sum(count - 1 for count, _ in documents.values()),
                               "cross_community_documents": len(shared),
                               "records_linked_to_cross_community_documents": sum(shared)},
                time_coverage_by_community=dict(sorted(dates.items())),
                nullable_fields={key: dict(value) for key, value in metrics.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, help="Markdown destination; defaults to stdout")
    args = parser.parse_args()
    quality = validate_package(args.directory)
    manifest = load_json(args.directory / "manifest.json")
    table = "records.parquet" if "records.parquet" in quality["table_rows"] else "messages.parquet"
    audit = summarize_records(args.directory, table)
    if "comment_relations.parquet" in quality["table_rows"]:
        relations = pq.read_table(args.directory / "comment_relations.parquet",
                                  columns=["parent_resolved", "author", "parent_author"]).to_pylist()
        authored = [row for row in relations if row["parent_resolved"] and
                    row["author"] is not None and row["parent_author"] is not None]
        audit["reply_coverage"] = {
            "comments": len(relations),
            "resolved_parent_records": sum(row["parent_resolved"] for row in relations),
            "resolved_with_both_authors": len(authored),
            "self_replies_with_both_authors": sum(row["author"] == row["parent_author"] for row in authored),
            "distinct_directed_author_pairs_in_sample": len({(row["author"], row["parent_author"]) for row in authored}),
        }
    lines = ["# 预处理质量报告", "", f"来源：`{manifest['source_id']}`；角色：`{manifest['source_role']}`。", "",
             "本报告来自通过校验的本地处理包；只包含聚合统计，不包含原文或用户清单。", "",
             "## 输入与输出", "", "| 输出文件 | 行数及单位 |", "| --- | ---: |"]
    for name, count in quality["table_rows"].items():
        lines.append(f"| `{name}` | {count:,}；`{manifest['record_units'][name]}` |")
    lines += ["", "records 是来源记录；documents 是清洗正文指纹；messages 是消息身份代理；paths 是序列化路径；path_messages 是消息出现关系；posts 是帖子元数据代理；comment_relations 是评论父节点解析记录。各表不能相加计为独立样本。", "",
              "## 主记录表质量", "", "| 社区 | 记录数 | 可做文本分析 | 有效时间 |", "| --- | ---: | ---: | ---: |"]
    for community, counts in quality["by_community"].items():
        lines.append(f"| {community} | {counts['records']:,} | {counts['text_eligible']:,} | {counts['time_eligible']:,} |")
    lines += ["", "## 质量标记", "", "标记可重叠，不能相加作为删除条数。来源记录默认保留，文本资格与时间资格分别统计。", "",
              "| 标记 | 主表记录数 |", "| --- | ---: |"]
    for flag, count in quality["flags_overlap_do_not_sum"].items():
        lines.append(f"| `{flag}` | {count:,} |")
    lines += ["", "## 文本长度、共享内容与缺失值", "",
              "以下长度仅统计文本合格的主表记录，分位数采用 nearest-rank；单位为空白分词数。短于 20 词是描述统计，不额外排除。重复内容仍保留各次来源观察，共享正文只在同一来源包内比较。缺失字段保持 null，不能当作 0。", "",
              "```json", json.dumps(audit, ensure_ascii=False, indent=2), "```"]
    if quality.get("query_statuses"):
        lines += ["", "## 存档请求覆盖", "", "失败请求与回退的小窗口样本分别保留，空返回不代表整个社区没有活动。", "",
                  "| 社区 | 类型 | UTC 窗口（含起点、不含终点） | 上限 | 状态 |", "| --- | --- | --- | ---: | --- |"]
        for item in quality["query_statuses"]:
            query = item["query"]
            lines.append(f"| {query['subreddit']} | {item['kind']} | {query.get('after', '')} 至 {query.get('before', '')} | {query.get('limit', '')} | {item['status']} |")
    lines += ["", "## 输入校验", "", "| 输入文件 | 字节数 | SHA-256 |", "| --- | ---: | --- |"]
    for item in manifest["inputs"]:
        lines.append(f"| `{item['path']}` | {item['bytes']:,} | `{item['sha256']}` |")
    lines += ["", "## 参数与计数", "", "```json", json.dumps({"config": manifest["config"], "sampling": manifest["sampling"],
               "time_range_utc": manifest["time_range_utc"], "additional_counts": {k:v for k,v in quality.items() if k not in {"counts", "table_rows", "by_community", "flags_overlap_do_not_sum", "sampling", "query_statuses"}}}, ensure_ascii=False, indent=2), "```", "", "## 限制", ""]
    lines.extend("- " + limitation for limitation in manifest["limitations"])
    text = "\n".join(lines) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print("WROTE", args.output)
    else:
        print(text, end="")


if __name__ == "__main__":
    run_cli(main)
