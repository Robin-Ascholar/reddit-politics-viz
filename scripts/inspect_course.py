"""Stream all downloaded records and report corpus size, schema and date coverage.

Usage: python scripts/inspect_course.py
This is a data inspection, not text cleaning, topic modeling or sentiment analysis.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/course/raw/reddit_ideology_v1"
DEST = ROOT / "data/course/inspection/reddit_ideology_v1"
EVENTS = [
    ("2016 年美国总统选举", "2016-11-08"),
    ("2020 年美国总统选举", "2020-11-03"),
    ("2021 年美国国会山事件", "2021-01-06"),
]


def iter_records(path):
    """Strictly decode a top-level JSON array without loading a GB file into RAM."""
    decoder = json.JSONDecoder()
    with path.open(encoding="utf-8-sig") as source:
        buffer = ""
        position = 0
        eof = False

        def ensure_character():
            nonlocal buffer, position, eof
            while True:
                while position < len(buffer) and buffer[position].isspace():
                    position += 1
                if position < len(buffer):
                    return buffer[position]
                if eof:
                    raise ValueError(f"Unexpected end of JSON array: {path}")
                buffer = buffer[position:] + source.read(1024 * 1024)
                position = 0
                if not buffer:
                    eof = True

        if ensure_character() != "[":
            raise ValueError(f"Expected top-level JSON array: {path}")
        position += 1
        first = True
        while True:
            character = ensure_character()
            if character == "]":
                position += 1
                if (buffer[position:] + source.read()).strip():
                    raise ValueError(f"Trailing data: {path}")
                return
            if not first:
                if character != ",":
                    raise ValueError(f"Expected array separator: {path}")
                position += 1
                ensure_character()
            while True:
                try:
                    record, end = decoder.raw_decode(buffer, position)
                    break
                except json.JSONDecodeError:
                    extra = source.read(1024 * 1024)
                    if not extra:
                        raise
                    buffer = buffer[position:] + extra
                    position = 0
            if not isinstance(record, dict):
                raise ValueError(f"Expected object record: {path}")
            yield record
            position = end
            first = False
            if position >= 1024 * 1024:
                buffer = buffer[position:]
                position = 0


def quantile(values, fraction):
    return values[round((len(values) - 1) * fraction)] if values else None


def scan(path):
    fields = Counter()
    types = {}
    nonempty = Counter()
    dates = Counter()
    words = []
    url_set = set()
    text_set = set()
    labels = Counter()
    samples = []
    count = valid_dates = invalid_dates = with_text = 0
    comment_positive = 0
    min_timestamp = max_timestamp = None
    for record in iter_records(path):
        count += 1
        fields.update(record.keys())
        for key, value in record.items():
            types.setdefault(key, Counter())[type(value).__name__] += 1
            if value is not None and value != "" and value != [] and value != {}:
                nonempty[key] += 1
        text = record.get("articles", record.get("text", ""))
        if isinstance(text, str) and text.strip():
            with_text += 1
            words.append(len(text.split()))
            text_set.add(hashlib.sha256(text.encode()).digest())
        if isinstance(record.get("urls"), str) and record["urls"].strip():
            url_set.add(record["urls"])
        if "new_label" in record:
            labels[str(record["new_label"])] += 1
        try:
            if float(record.get("num_comments", 0)) > 0:
                comment_positive += 1
        except (TypeError, ValueError):
            pass
        if "created_utc" in record:
            try:
                timestamp = float(record["created_utc"])
                date = datetime.fromtimestamp(timestamp, timezone.utc)
                if not 1990 <= date.year <= 2026:
                    raise ValueError("Implausible timestamp")
                dates[date.strftime("%Y-%m-%d")] += 1
                valid_dates += 1
                min_timestamp = timestamp if min_timestamp is None else min(timestamp, min_timestamp)
                max_timestamp = timestamp if max_timestamp is None else max(timestamp, max_timestamp)
            except (TypeError, ValueError, OverflowError, OSError):
                invalid_dates += 1
        if len(samples) < 2:
            samples.append({key: value[:500] + "… [截断]" if isinstance(value, str) and len(value) > 500 else value
                            for key, value in record.items()})
        if count % 50000 == 0:
            print("SCANNED", str(path.relative_to(ROOT)), count, flush=True)
    words.sort()
    summary = {
        "path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size,
        "records": count, "records_with_nonempty_text": with_text,
        "unique_exact_texts": len(text_set), "unique_exact_urls": len(url_set),
        "fields_present": dict(fields), "fields_nonempty": dict(nonempty),
        "field_types": {key: dict(value) for key, value in types.items()},
        "valid_timestamps": valid_dates, "invalid_timestamps": invalid_dates,
        "first_timestamp_utc": datetime.fromtimestamp(min_timestamp, timezone.utc).isoformat() if min_timestamp is not None else None,
        "last_timestamp_utc": datetime.fromtimestamp(max_timestamp, timezone.utc).isoformat() if max_timestamp is not None else None,
        "text_whitespace_words": {
            "total": sum(words), "min": words[0] if words else None,
            "p50": quantile(words, 0.5), "p95": quantile(words, 0.95),
            "max": words[-1] if words else None,
            "records_at_least_100_words": sum(value >= 100 for value in words),
            "records_over_10000_words": sum(value > 10000 for value in words),
            "records_over_100000_words": sum(value > 100000 for value in words),
        },
        "records_with_positive_comment_count": comment_positive,
        "annotation_labels": dict(labels),
    }
    return summary, dates, samples, url_set, text_set


def write_report(output):
    raw = {row["community"]: row for row in output["files"] if row["collection"] == "all_articles"}
    total = output["totals_by_collection_do_not_add"]["all_articles"]
    n_left, n_right = raw["Liberal"]["records"], raw["Conservative"]["records"]
    lines = [
        "# Reddit 语料下载与数据可用性检查", "",
        "检查日期：2026-12-13。对课程指定的 **v1** 数据逐条扫描，未进行文本清洗、主题建模或情感分析。", "",
        "**结论：前两个必答问题在总体规模和候选事件样本量上有数据基础；第三个问题缺少用户与互动关系，无法仅凭这份语料完成。** 第一个问题的同话题样本充足性，还需清洗和话题划分后确认。", "",
        "来源：[Reddit Ideology Database v1](https://data.mendeley.com/datasets/2tdr9sjd83/1)，DOI `10.17632/2tdr9sjd83.1`，作者 Kamalakkannan Ravi、Adan Vela，许可 CC BY 4.0。", "",
        "## 已下载的规模", "",
        "| 版本 | Liberal 记录数 | Conservative 记录数 | 合计 | 用途 |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    labels = {"all_articles": ("原始版", "主体语料及时间分析"), "class_balanced": ("类别平衡版", "比较或开发时的现成子集"), "annotated": ("人工标注版", "仅含 id、text、new_label；标注意义需另核对")}
    for collection, (name, purpose) in labels.items():
        counts = {row["community"]: row["records"] for row in output["files"] if row["collection"] == collection}
        lines.append(f"| {name} | {counts['Liberal']:,} | {counts['Conservative']:,} | {sum(counts.values()):,} | {purpose} |")
    lines += [
        "", "三版存在抽样与派生关系，不能把记录数相加当成独立语料。两版的 Liberal 文件字节完全一致，保存为两个路径但共用同一份磁盘内容。", "",
        f"原始版共 **{total:,} 条**，Conservative 约为 Liberal 的 **{n_right / n_left:.2f} 倍**；直接比较词频、主题数或活跃度前需处理组间规模差异。", "",
        f"六个源文件均已下载并通过源站 SHA-256 校验；去除相同文件后的下载量为 **{json.loads((SOURCE / 'manifest.json').read_text())['unique_download_bytes'] / 1e9:.3f} GB**（十进制）。", "",
        "## 原始版的字段与时间覆盖", "",
        "| 社区 | 最早时间（UTC） | 最晚时间（UTC） | 有效时间戳 | 非空正文 | ≥100 空白分词的正文 |",
        "| --- | --- | --- | ---: | ---: | ---: |",
    ]
    for community in ["Liberal", "Conservative"]:
        row = raw[community]
        lines.append(f"| {community} | {row['first_timestamp_utc']} | {row['last_timestamp_utc']} | {row['valid_timestamps']:,} | {row['records_with_nonempty_text']:,} | {row['text_whitespace_words']['records_at_least_100_words']:,} |")
    lines += ["", "原始版全量扫描得到的字段：", ""]
    for community, row in raw.items():
        lines.append(f"- {community}：`" + "`、`".join(row["fields_present"]) + "`。")
    lines += [
        "", "`articles` 是外链新闻正文，`urls` 是新闻网址，`created_utc` 是数据提供的时间字段，`num_upvotes` / `num_comments` 是计数。`Frequency` 的定义需核对作者说明，不能自行解释为互动次数。", "",
        "正文有极短记录和异常长记录，非空不代表可直接用于分析；空白分词数仅用于描述规模，并非清洗后的有效词数。", "",
        "## 候选事件前后的实际记录数", "",
        "下表按 UTC 日历日统计，事发日前 30 天与后 30 天均不包含事发当天。这是时间覆盖检查，并不表示窗口内所有文章都讨论该事件。", "",
        "| 候选事件 | 社区 | 前 30 天 | 当天 | 后 30 天 |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for event in output["candidate_event_windows_utc"]:
        for community in ["Liberal", "Conservative"]:
            counts = event["counts"][community]
            lines.append(f"| {event['event']}（{event['date_utc']}） | {community} | {counts['before_30_days']:,} | {counts['event_day']:,} | {counts['after_30_days']:,} |")
    lines += [
        "", "## 对三个必答问题的判断", "",
        "| 必答问题 | 数据量与字段判断 | 能支持的范围 |",
        "| --- | --- | --- |",
        "| 同话题下群体用词和情感差异 | 总体文章量足够开展分析；话题内数量待验证 | 可比较两个来源社区分享的新闻文本，不能直接当成用户评论或个人政治立场 |",
        "| 2–3 个重大事件前后的话题与活跃度 | 时间字段存在，候选事件前后都有数据，详见上表 | 可分析语料内新闻分享记录的时间变化；这不是全站活动普查，平衡版不能直接代表真实发帖量 |",
        "| 跨倾向互动最多的用户或社区及其话题 | 无作者标识、帖子/评论 ID、父回复关系或实际评论文本 | 评论数量不能还原谁回复谁，也不能识别跨社区用户；仅这份语料不足以完成该题 |",
        "", "这里的 Liberal / Conservative 是文件对应的来源社区，不是逐个用户经过验证的政治倾向标签。", "",
        "## 交给预处理同学的检查点", "",
        "- 保留原始文件不变，从原始版另做清洗；先处理空正文、抓取噪声、异常长文和重复文章。",
        "- 原始版组间规模差异较大。主题/用词比较与活跃度分析需要各自明确抽样和归一化口径。",
        "- 先核验时间字段的具体语义与语料收集口径；事件窗口内需再筛选相关话题。",
        "- `num_upvotes` 等字段存在类型不一致的可能，完整类型计数见 summary.json。",
        "- 第三个问题的数据缺口已经确认，本次未补采其他来源。", "",
        "## 文件入口与复现", "",
        "- [下载清单与 SHA-256](../data/course/raw/reddit_ideology_v1/manifest.json)",
        "- [完整检查统计](../data/course/inspection/reddit_ideology_v1/summary.json)",
        "- [逐月数量](../data/course/inspection/reddit_ideology_v1/monthly_counts.csv)",
        "- [逐日数量](../data/course/inspection/reddit_ideology_v1/daily_counts.csv)",
        "- 截断记录示例：`data/course/inspection/reddit_ideology_v1/sample_records_truncated.json`（检查后本地生成）", "",
        "在 `reddit-politics-viz/` 目录运行：", "", "```bash",
        "python src/collection/download_course.py", "python scripts/inspect_course.py", "```", "",
    ]
    (ROOT / "reports/Reddit语料数据可用性检查.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((SOURCE / "manifest.json").read_text())
    summaries, samples, daily, raw_urls, raw_texts = [], {}, {}, {}, {}
    for item in manifest["files"]:
        path = ROOT / item["path"]
        summary, dates, examples, urls, texts = scan(path)
        collection, community = path.parent.name, path.stem
        summary.update(collection=collection, community=community)
        summaries.append(summary)
        samples[f"{collection}/{community}"] = examples
        if collection == "all_articles":
            daily[community], raw_urls[community], raw_texts[community] = dates, urls, texts
        print("FILE COMPLETE", collection, community, summary["records"], flush=True)

    events = []
    for name, date in EVENTS:
        center = datetime.strptime(date, "%Y-%m-%d")
        counts = {}
        for community, days in daily.items():
            counts[community] = {
                "before_30_days": sum(days[(center - timedelta(days=i)).strftime("%Y-%m-%d")] for i in range(1, 31)),
                "event_day": days[date],
                "after_30_days": sum(days[(center + timedelta(days=i)).strftime("%Y-%m-%d")] for i in range(1, 31)),
                "before_7_days": sum(days[(center - timedelta(days=i)).strftime("%Y-%m-%d")] for i in range(1, 8)),
                "after_7_days": sum(days[(center + timedelta(days=i)).strftime("%Y-%m-%d")] for i in range(1, 8)),
            }
        events.append({"event": name, "date_utc": date, "counts": counts})

    totals = {name: sum(row["records"] for row in summaries if row["collection"] == name)
              for name in ("all_articles", "class_balanced", "annotated")}
    overlap = {
        "shared_exact_urls_across_communities": len(raw_urls["Liberal"] & raw_urls["Conservative"]),
        "unique_exact_urls_combined": len(raw_urls["Liberal"] | raw_urls["Conservative"]),
        "shared_exact_texts_across_communities": len(raw_texts["Liberal"] & raw_texts["Conservative"]),
        "unique_exact_texts_combined": len(raw_texts["Liberal"] | raw_texts["Conservative"]),
    }
    output = {
        "source_url": manifest["source_url"], "version": manifest["version"],
        "inspection_date": "2026-12-13", "all_records_scanned": True,
        "totals_by_collection_do_not_add": totals, "files": summaries,
        "raw_cross_community_overlap": overlap, "candidate_event_windows_utc": events,
        "notes": [
            "Raw, balanced and annotated collections overlap; never add their row counts as independent samples.",
            "Whitespace word counts are descriptive, not cleaned English tokens.",
            "File names identify source subreddit, not verified individual user ideology.",
            "Counts describe the supplied article corpus, not all Reddit posts or comments.",
            "Annotation Yes/No meanings require the authors' documentation; they are not assumed to be ideology labels.",
        ],
    }
    (DEST / "summary.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    (DEST / "sample_records_truncated.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2) + "\n")
    monthly = {community: Counter() for community in daily}
    for community, days in daily.items():
        for date, value in days.items():
            monthly[community][date[:7]] += value
    for filename, data, unit in [("daily_counts.csv", daily, "date_utc"), ("monthly_counts.csv", monthly, "month_utc")]:
        dates = sorted(set().union(*(values.keys() for values in data.values())))
        with (DEST / filename).open("w", newline="", encoding="utf-8-sig") as target:
            writer = csv.writer(target)
            writer.writerow([unit, "Liberal", "Conservative", "total"])
            for date in dates:
                left, right = data["Liberal"][date], data["Conservative"][date]
                writer.writerow([date, left, right, left + right])
    write_report(output)
    print(json.dumps({"totals": totals, "overlap": overlap, "events": events}, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
