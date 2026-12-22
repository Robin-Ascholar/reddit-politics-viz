"""Render static V3 scientific figures and a report from verified aggregates."""

import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

from src.analysis.lexical import GROUPS
from src.preprocessing.common import ROOT, load_json
from src.preprocessing.derived import verify_inventory


def report(root=ROOT):
    root = Path(root)
    public = root / "data/exports/v3"
    cache = root / "data/processed/lexical/course"
    verify_inventory(public)
    verify_inventory(cache)
    metadata = load_json(public / "metadata.json")
    terms = load_json(public / "term_comparison.json")
    with (public / "sensitivity.csv").open(encoding="utf-8", newline="") as stream:
        sensitivity = list(csv.DictReader(stream))
    diagnostic = load_json(public / "diagnostics.json") if (public / "diagnostics.json").exists() else None
    if diagnostic:
        with (public / "stress_sensitivity.csv").open(encoding="utf-8", newline="") as stream:
            sensitivity.extend(csv.DictReader(stream))
    unique_models, source_counts = defaultdict(set), defaultdict(Counter)
    with (cache / "sample_members.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            unique_models[row["cohort"], row["subreddit"]].add(row["model_document_id"])
            source_counts[row["cohort"], row["subreddit"]][row["domain"] or "(missing)"] += 1
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"svg.hashsalt": "v3-lexical-1", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False})
    figure_dir = root / "reports/figures/v3"
    figure_dir.mkdir(parents=True, exist_ok=True)
    chosen = [r for sign in [-1, 1] for r in [row for row in terms if row["zScore"] * sign > 0][:12]]
    chosen.sort(key=lambda r: r["zScore"])
    fig, ax = plt.subplots(figsize=(10, 7))
    ax.barh([r["term"] for r in chosen], [r["zScore"] for r in chosen],
            color=["#1677ff" if r["zScore"] > 0 else "#cf3339" for r in chosen])
    ax.axvline(0, color="#555555", linewidth=.8)
    ax.set(xlabel="Weighted log-odds z-score (negative: conservative; positive: liberal)",
           title=f"V3 trial: {metadata['primary_cohort']}; not human-validated findings")
    fig.tight_layout()
    fig.savefig(figure_dir / "weighted-log-odds.svg", metadata={"Date": None})
    plt.close(fig)
    compared = [row for row in sensitivity if row["comparison"] != metadata["primary_cohort"] and row["top40_jaccard"]]
    fig, ax = plt.subplots(figsize=(11, 6))
    ax.barh([r["comparison"] for r in compared][::-1], [float(r["top40_jaccard"]) for r in compared][::-1], color="#567d9b")
    ax.set(xlim=(0, 1.02), xlabel="Top-20 per direction term-set Jaccard", title="V3 sensitivity; descriptive ranking overlap, not confidence")
    fig.tight_layout()
    fig.savefig(figure_dir / "sensitivity.svg", metadata={"Date": None})
    plt.close(fig)
    lines = ["# V3 差异词统计与交接", "", "本报告由真实课程语料生成；当前为可核查的试算交付，分析负责人尚未确认参数，不作为已经验证的政治结论。", "",
             "## 本次完成", "", "- 固化 S1–S4 停用词快照，S3 作为试算默认，保留政治人物姓名。", "- 从完整模型正文统计原始词频与文档出现次数；校验分块重叠、正文指纹和输入文件哈希。",
             "- 对两社区完成时间配平、来源配平、严格质量档、换种子和全量去重对照。", "- 交付与新版 V3 字段一致的 JSON、CSV、参数清单、敏感性结果及独立验收工具。", "",
             "## 统计规模", "", "| 队列 | 自由派样本单位 | 保守派样本单位 | 自由派不同正文 | 保守派不同正文 | 可评分词数 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, summary in metadata["cohorts"].items():
        lines.append(f"| {name} | {summary['document_totals'].get('liberal', 0):,} | {summary['document_totals'].get('conservative', 0):,} | {len(unique_models[name, 'liberal']):,} | {len(unique_models[name, 'conservative']):,} | {summary['eligible_terms']:,} |")
    lines += ["", "时间配平队列的单位是社区—月份—正文；同一正文在不同月份可以各出现一次，不能把样本单位数称为全局去重文章数。全量对照才按社区—正文去重；跨社区共享正文分别计入双方。来源对照还匹配主机，主机不等同于媒体机构。", "",
              "## 五项对接口径", "", "1. 试算采用 Monroe 等（2008）两组加权 Log-Odds；正文词频作输入，共享先验取当前队列两组的合并词频分布。试算先验总强度为 1000，另比较 100 与 10000；这一选择待分析负责人确认。输出同时保留未标准化的平滑 logOdds 与标准化 zScore。",
              "2. 正值为自由派方向，负值为保守派方向；按前端既有口径提供 |z|≥2 与 |z|≥3。它们是探索性筛选档位，不是经过多重检验校正的显著性结论。",
              "3. docRate = docFreq / docTotal；同一样本正文内重复出现只贡献一次 docFreq。每万词频次分母为去停用词后、DF 筛选前的全部词次数；不是基础包的空白词数或模型 tokenizer 数。",
              "4. S1 为通用词，S2 加新闻模板词，S3 加媒体词，S4 再加人物姓名。词表来自分析分支脚本和固定版本 scikit-learn；分词规则与冻结 E3 一致。S3 内含 no/not/never 等否定词，不应复用于情感模型输入清洗。",
              "5. 离线交付；主文件只含每方向最多 50 个偏好词和最多 10 个中性候选。前端“全部”表示全部交付候选，不表示完整词表。完整计数及全部评分 CSV 保存在本地忽略目录。", "",
              "当前没有按主题筛选；没有读取人工标注或模型预测。一个静态 JSON 不会随全局时间或主题筛选重新计算，前端需明确其统计范围。", "",
              "## 稳健性比较", "", "Top 集合按正负方向各取 20 个词，Jaccard 衡量词集重合度；它不是准确率。来源控制应重点读取最后一行，它使用逐月、逐社区样本量完全相同的参考队列。", "",
              "| 比较 | 可评分词数 | Top 集合 Jaccard |", "| --- | ---: | ---: |"]
    for row in sensitivity:
        value = f"{float(row['top40_jaccard']):.3f}" if row["top40_jaccard"] else "不可计算"
        lines.append(f"| {row['comparison']} | {int(row['eligible_terms']):,} | {value} |")
    lines += ["", "![差异词试算](figures/v3/weighted-log-odds.svg)", "", "![敏感性比较](figures/v3/sensitivity.svg)", "", "## 首批需要读原文核验的候选", "",
              "以下只展示分数与频率，不能据此认定作者立场、因果关系或主题标签正确。", "", "| 词 | zScore | 自由派出现率 | 保守派出现率 |", "| --- | ---: | ---: | ---: |"]
    for row in terms[:20]:
        lines.append(f"| {row['term']} | {row['zScore']:.2f} | {row['liberal']['docRate']:.2%} | {row['conservative']['docRate']:.2%} |")
    if diagnostic:
        with (public / "term_diagnostics.csv").open(encoding="utf-8", newline="") as stream:
            concentration = list(csv.DictReader(stream))
        lines += ["", "## 单篇贡献与重复词压力核验", "",
                  f"重新重构主样本的 {diagnostic['primary_model_documents']:,} 个不同正文后，完整词频、文档频次与原缓存一致。{len(terms)} 个交付候选中，{diagnostic['concentration_candidate_terms']} 个至少在一组有 20% 以上词频来自同一正文；{diagnostic['coverage_direction_conflict_terms']} 个词的评分方向与文档出现率差值方向相反。20% 是核验触发条件，不是剔除规则，方向相反也不自动意味着程序错误。", "",
                  "| 候选词 | 社区 | 单一正文贡献次数 | 占该组词频 |", "| --- | --- | ---: | ---: |"]
        chosen = sorted((r for r in concentration if r["concentration_review_candidate"] == "True" and abs(float(r["zScore"])) >= 2), key=lambda r: -abs(float(r["zScore"])))[:10]
        for row in chosen:
            lines.append(f"| {row['term']} | {row['community']} | {row['maximum_single_content_count']} | {float(row['maximum_single_content_share']):.2%} |")
        with (root / "data/processed/lexical/diagnostics/highest_contribution_contexts.csv").open(encoding="utf-8", newline="") as stream:
            contexts = list(csv.DictReader(stream))
        for item in contexts:
            if item["term"] == "june" and item["domain"] == "acecomments.mu.nu" and "posted by" in item["excerpt"].lower():
                lines += ["", f"上下文案例：{item['community']} 的 june 最高贡献正文来自 acecomments.mu.nu，共 {int(item['content_word_count']):,} 个空白词；其中 june 出现 {item['content_term_count']} 次，片段可见带日期的 `Posted by` 评论记录。应核验新闻正文与评论串的抓取边界。"]
            if item["term"] == "thurmond" and item["domain"] == "en.wikipedia.org":
                lines += ["", f"上下文案例：{item['community']} 的 thurmond 最高贡献正文来自 en.wikipedia.org，共 {int(item['content_word_count']):,} 个空白词，目标词出现 {item['content_term_count']} 次。应核验百科长文与新闻正文的比较范围。"]
        lines += ["", "未自动删文，也未将 AI 查看标记为学生人工核验。每篇每词封顶 1 次/5 次后重新计算分母和评分，用于检查重复词影响，结果已列入上面的敏感性表。该对照改变了统计单位，不能悄悄替换主方法。正式结论仍需上下文复核和同主题对照。", ""]
    lines += ["", "## 质量限制及后续工作", "", "- 上述分数可能反映新闻来源、年代、转载、网页模板或特定事件，不直接代表社区用户的语言。课程数据是社区分享的新闻正文。",
              "- 仅按有记录的月份、来源和资格统计；不能把样本当成 Reddit 全站活动普查，也不混入 2024 补充样本。",
              "- 关键词警报只是待核验候选，不能因为正文出现 subscribe、javascript 等词就自动删除。", ""]
    lines += [f"  - `{signal}`：在全量入选不同正文中出现 {number:,} 篇。" for signal, number in sorted(metadata["quality_signals"]["documents_by_signal"].items())]
    lines += ["", "本地 `data/processed/lexical/course/quality_signal_examples.csv` 提供少量原文上下文，状态均为待人工确认，不把 AI 判断当作本人阅读结果。",
              "", "仍待完成：分析负责人确认方法与参数；人工核验高分词上下文；交付最终文章级主题映射后开展同主题比较；前端接入真实文件并展示试算状态和统计范围。", "",
              "## 交付与复现", "", "- [主 JSON](../data/exports/v3/term_comparison.json)、[同内容 CSV](../data/exports/v3/term_comparison.csv)。",
              "- [参数及来源](../data/exports/v3/metadata.json)、[敏感性结果](../data/exports/v3/sensitivity.csv)、[逐月分母](../data/exports/v3/monthly_denominators.csv)。",
              "- [接收方说明](../docs/v3-lexical-handoff.md)，含完整命令、接口和未决口径。", "",
              "方法依据：[Monroe 等（2008）原文](https://languagelog.ldc.upenn.edu/myl/Monroe.pdf)，doi:10.1093/pan/mpn018。没有声称本项目试算参数是原文给出的通用最优值。", ""]
    target = root / "reports/V3差异词统计与交接.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    print("V3 report:", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    report(parser.parse_args().root)
