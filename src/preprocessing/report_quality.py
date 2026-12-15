"""Render a validated local package as a shareable aggregate Markdown report."""

import argparse
import json
from pathlib import Path

from .common import load_json, run_cli
from .validate_processed import validate_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, help="Markdown destination; defaults to stdout")
    args = parser.parse_args()
    quality = validate_package(args.directory)
    manifest = load_json(args.directory / "manifest.json")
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
