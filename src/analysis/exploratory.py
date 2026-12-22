"""Quality-aware EDA with explicit denominators and time/source-matched lexical baselines."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
import math
from pathlib import Path
import re
import shutil

import numpy as np

from src.preprocessing.common import ROOT, file_hash, fingerprint, load_json, run_cli, save_json
from src.preprocessing.derived import atomic_directory, inventory_manifest, rows, verify_inventory
from src.preprocessing.prepare_analysis import PACKAGES, READY_VERSION

COMMUNITIES = ("conservative", "liberal")
STOPWORDS = set("a an the and or but if as at by for from in into of on onto to up with without about above below between through during before after this that these those it its they them their we us our you your he him his she her i me my is am are was were be been being have has had do does did can could would should will shall may might must also than then there here where when which who whom what how why all any both each few more most other some such only own same so too very s t re ve ll d m www com http https html htm said says say mr ms new one two get got make made much many use used using like just even still way people time year years article read click share news".split())
# Keep no/not/never and apostrophe negations. This tokenizer is a diagnostic baseline only.
TOKEN = re.compile(r"[a-z]+(?:'[a-z]+)?")
URL = re.compile(r"https?://\S+", re.I)


def terms(text):
    text = URL.sub(" ", text).casefold().replace("’", "'")
    return {token for token in TOKEN.findall(text) if (len(token) >= 3 or token == "no") and token not in STOPWORDS}


def balanced_sample(records, cap=20, seed=42, match_domain=False, profile="recommended", month_cap=None, month_quotas=None):
    """Equal counts per shared month (and optionally host), unique content within cell."""
    groups, representatives = defaultdict(dict), {}
    for row in records:
        if not row["is_" + profile] or not row["date_utc"] or row["subreddit"] not in COMMUNITIES:
            continue
        if match_domain and not row["domain"]:
            continue
        identity = (row["date_utc"][:7], row["subreddit"], row["model_document_id"])
        old = representatives.get(identity)
        if old is None or row["record_id"] < old["record_id"]:
            representatives[identity] = row
    for row in representatives.values():
        cell = (row["date_utc"][:7], row["domain"] if match_domain else "all_hosts")
        key = (*cell, row["subreddit"])
        groups[key][row["model_document_id"]] = row
    cells = sorted({key[:2] for key in groups})
    allocated = None
    if match_domain and month_cap is not None:
        tickets = defaultdict(list)
        for cell in cells:
            quota = min(cap, *[len(groups[(*cell, community)]) for community in COMMUNITIES])
            for index in range(quota):
                tickets[cell[0]].append((fingerprint(seed, "domain_quota", *cell, index), cell))
        allocated = Counter()
        for candidates in tickets.values():
            allocated.update(cell for _, cell in sorted(candidates)[:month_cap])
    selected, balance = [], []
    for cell in cells:
        counts = [len(groups[(*cell, community)]) for community in COMMUNITIES]
        quota = min(cap, *counts)
        if allocated is not None:
            quota = min(quota, allocated[cell])
        if month_quotas is not None:
            quota = min(quota, month_quotas.get(cell[0], 0))
        if not quota:
            continue
        balance.append(dict(month=cell[0], domain=cell[1], conservative_candidates=counts[0],
                            liberal_candidates=counts[1], selected_per_community=quota))
        for community in COMMUNITIES:
            candidates = groups[(*cell, community)].values()
            ranked = sorted(candidates, key=lambda row: (fingerprint(seed, *cell, community, row["model_document_id"]), row["record_id"]))
            selected.extend(ranked[:quota])
    return selected, balance


def contrast(counts, sizes, minimum_df=5):
    result = []
    for word in sorted(set(counts["conservative"]) | set(counts["liberal"])):
        c, l = counts["conservative"][word], counts["liberal"][word]
        if c + l < minimum_df or not all(sizes[community] for community in COMMUNITIES):
            continue
        cp, lp = c / sizes["conservative"], l / sizes["liberal"]
        result.append(dict(term=word, conservative_df=c, liberal_df=l, conservative_n=sizes["conservative"], liberal_n=sizes["liberal"],
                           conservative_per_1000=1000 * cp, liberal_per_1000=1000 * lp,
                           delta_liberal_minus_conservative_per_1000=1000 * (lp - cp),
                           log2_ratio_smoothed=math.log2(((l + .5) / (sizes["liberal"] + 1)) / ((c + .5) / (sizes["conservative"] + 1)))))
    return sorted(result, key=lambda row: (-row["delta_liberal_minus_conservative_per_1000"], row["term"]))


def event_counts(records, events, keyword_matches=None):
    output = []
    keyword_matches = keyword_matches or {}
    for event in events:
        center = date.fromisoformat(event["date"])
        for width in [7, 14, 30]:
            for community in COMMUNITIES:
                counts = Counter()
                for row in records:
                    if row["subreddit"] != community or not row["date_utc"]:
                        continue
                    delta = (date.fromisoformat(row["date_utc"]) - center).days
                    phase = "day" if delta == 0 else "before" if -width <= delta < 0 else "after" if 0 < delta <= width else None
                    if phase:
                        counts[phase] += 1
                        counts[phase + "_recommended"] += int(row["is_recommended"])
                        counts[phase + "_keyword_screened"] += int(row["is_recommended"] and event["id"] in keyword_matches.get(row["model_document_id"], set()))
                output.append(dict(event_id=event["id"], date=event["date"], community=community, window_days=width,
                                   **{key: counts[key] for phase in ["before", "day", "after"] for key in [phase, phase + "_recommended", phase + "_keyword_screened"]},
                                   before_per_day=counts["before"] / width, after_per_day=counts["after"] / width,
                                   after_before_ratio=counts["after"] / counts["before"] if counts["before"] else None,
                                   recommended_after_before_ratio=counts["after_recommended"] / counts["before_recommended"] if counts["before_recommended"] else None))
    return output


def csv_file(path, data, fields=None):
    data = list(data)
    with Path(path).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or (list(data[0]) if data else ["no_rows"]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def top_terms(result, limit=20):
    positive = [row for row in result if row["delta_liberal_minus_conservative_per_1000"] > 0][:limit]
    negative = sorted((row for row in result if row["delta_liberal_minus_conservative_per_1000"] < 0),
                      key=lambda row: (row["delta_liberal_minus_conservative_per_1000"], row["term"]))[:limit]
    return positive + negative


def lexical_analysis(folder, cohorts, events, course):
    membership = defaultdict(Counter)
    sizes, frequencies = {}, {}
    for name, sample in cohorts.items():
        sizes[name] = Counter(row["subreddit"] for row in sample)
        frequencies[name] = {community: Counter() for community in COMMUNITIES}
        for row in sample:
            membership[row["model_document_id"]][(name, row["subreddit"])] += 1
    event_interest = defaultdict(set)
    for row in course:
        if row["is_recommended"] and row["date_utc"]:
            for event in events:
                if abs((date.fromisoformat(row["date_utc"]) - date.fromisoformat(event["date"])).days) <= 30:
                    event_interest[row["model_document_id"]].add(event["id"])
    patterns = {event["id"]: re.compile(r"\b(?:" + "|".join(re.escape(term) for term in event["screening_terms"]) + r")\b", re.I) for event in events}
    matches = defaultdict(set)
    current, current_terms, seen = None, set(), set()

    def finish():
        if current in membership:
            seen.add(current)
            for (name, community), multiplicity in membership[current].items():
                frequencies[name][community].update({word: multiplicity for word in current_terms})

    for row in rows(folder / "model_chunks.parquet", columns=["model_document_id", "text"]):
        if current != row["model_document_id"]:
            finish()
            current, current_terms = row["model_document_id"], set()
        if current in membership:
            current_terms.update(terms(row["text"]))
        for event_id in event_interest.get(current, ()):
            if event_id not in matches[current] and patterns[event_id].search(row["text"]):
                matches[current].add(event_id)
    finish()
    if seen != set(membership):
        raise ValueError("Some sampled model documents have no chunks")
    contrasts = {name: contrast(frequencies[name], sizes[name]) for name in cohorts}
    stability = []
    for name in ["time_matched_seed2026", "time_domain_matched", "time_matched_strict"]:
        reference = "source_control_reference" if name == "time_domain_matched" else "time_matched"
        first = {row["term"] for row in top_terms(contrasts[reference], 20)}
        other = {row["term"] for row in top_terms(contrasts[name], 20)}
        stability.append(dict(reference=reference, comparison=name, reference_terms=len(first), comparison_terms=len(other),
                              shared_terms=len(first & other), jaccard=len(first & other) / len(first | other) if first | other else None))
    return contrasts, matches, stability


def figures(stage, course, monthly, domain_table, events, lexical):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"svg.hashsalt": "reddit-preprocessing-v1", "font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    colors = {"conservative": "#ba5141", "liberal": "#347db4"}

    def save(fig, name):
        fig.tight_layout()
        fig.savefig(stage / name, metadata={"Date": None}, bbox_inches="tight")
        svg = stage / name
        svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")
        fig.savefig(stage / name.replace(".svg", ".png"), dpi=140, bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    for community in COMMUNITIES:
        data = [row for row in monthly if row["community"] == community]
        dates = [date.fromisoformat(row["month"] + "-01") for row in data]
        values = [row["all_records"] for row in data]
        axes[0].plot(dates, values, color=colors[community], label=community.title())
        total = sum(values)
        axes[1].plot(dates, [100 * value / total for value in values], color=colors[community])
    axes[0].set(yscale="symlog", ylabel="Observed records (symlog)", title="Course corpus: observed coverage, not a Reddit activity census")
    axes[0].legend()
    axes[1].set(ylabel="% of each community's corpus", xlabel="UTC month")
    save(fig, "coverage.svg")

    fig, ax = plt.subplots(figsize=(9, 4))
    for community in COMMUNITIES:
        values = sorted(row["word_count"] for row in course if row["subreddit"] == community and row["canonical_text_eligible"])
        if values:
            ax.plot(values, np.arange(1, len(values) + 1) / len(values), label=community.title(), color=colors[community])
    for threshold in [50, 100000]:
        ax.axvline(threshold, color="#777777", linestyle="--", linewidth=.8)
    ax.set(xscale="log", xlabel="Whitespace words per source record (log scale)", ylabel="Cumulative fraction", title="Length distribution and recommended article thresholds")
    ax.legend()
    save(fig, "lengths.svg")

    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharex=True)
    for ax, community in zip(axes, COMMUNITIES):
        data = sorted((row for row in domain_table if row["community"] == community and row["domain"] != "(missing)"), key=lambda row: -row["recommended_records"])[:10]
        ax.barh([row["domain"] for row in data][::-1], [100 * row["share_among_recommended"] for row in data][::-1], color=colors[community])
        ax.set(title=community.title(), xlabel="% of recommended source records")
    save(fig, "sources.svg")

    fig, ax = plt.subplots(figsize=(10, 4.5))
    data = [row for row in events if row["window_days"] == 30]
    labels, values, bar_colors = [], [], []
    for row in data:
        labels.append(row["event_id"] + " / " + row["community"])
        values.append(row["after_before_ratio"] if row["after_before_ratio"] is not None else float("nan"))
        bar_colors.append(colors[row["community"]])
    ax.barh(labels[::-1], values[::-1], color=bar_colors[::-1])
    ax.axvline(1, color="#555555", linestyle="--")
    ax.set(xlabel="Observed after / before count ratio (30 days each)", title="Candidate event windows; no causal or topic-specific claim")
    save(fig, "events.svg")

    fig, ax = plt.subplots(figsize=(9, 6))
    data = top_terms(lexical, 10)
    data = sorted(data, key=lambda row: row["delta_liberal_minus_conservative_per_1000"])
    if data:
        values = [row["delta_liberal_minus_conservative_per_1000"] for row in data]
        ax.barh([row["term"] for row in data], values, color=[colors["liberal"] if value > 0 else colors["conservative"] for value in values])
    ax.axvline(0, color="#555555", linewidth=.8)
    ax.set(xlabel="Document prevalence difference per 1,000 sample units (L - C)", title="Same-month, equal-count lexical baseline; topics not controlled")
    save(fig, "terms.svg")


def render_report(summary):
    c = summary["course"]
    lines = ["# 预处理质量与前期探索分析", "", "本报告由真实处理包自动生成。统计按来源独立计算；这是描述性分析与数据适用性检查，不替代最终主题/情感模型，也不等同于课程要求的交互发现。", "",
             "## 质量评价与改进", "", "来源追溯、原始记录保留和自动完整性检查已有明确保障。新增模型输入层排除可识别模板/错误页，修复残留 HTML，提供三档长度规则和完整分块。没有人工金标准，不能给出可信的清洗准确率或宣称数据完全无噪声。", "",
             "| 来源 | 全量来源记录 | 推荐输入记录 | 推荐不同模型正文 | 模型分块 |", "| --- | ---: | ---: | ---: | ---: |"]
    for name, info in summary["packages"].items():
        lines.append(f"| {name} | {info['canonical_records']:,} | {info['record_profiles']['recommended']:,} | {info['recommended_model_documents']:,} | {info['model_chunks']:,} |")
    lines += ["", "质量动作按来源记录计数；下列标记可重叠，不能相加当作删除数。", "",
              "| 来源 | 模板页 | 残留HTML处理 | 编码修复 | 已知页尾移除 | 评论界面移除 | 严重乱码 | 高重复警报 |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, info in summary["packages"].items():
        flags = info["quality_flags"]
        values = [flags.get(key, 0) for key in ["unexpanded_search_template", "residual_html_fixed", "mojibake_repaired", "known_footer_removed", "known_comment_widget_removed", "severe_encoding_corruption", "high_sampled_repetition"]]
        lines.append("| " + name + " | " + " | ".join(f"{value:,}" for value in values) + " |")
    lines += ["", f"课程推荐档隔离 {c['excluded_records']:,} 条来源观察，占 {c['excluded_record_share']:.2%}；这些观察占候选模型文本空白词数的 {c['excluded_word_share']:.2%}。因此只看记录保留率会低估异常长页面和重复页面对文本计算量的影响。词数按来源观察加权，不等于模型 token 数，也不等于不同新闻的词数。", ""]
    lines += ["", "文章模型层另移除两类精确匹配的末尾网站声明，以及经多个固定提示共同确认的 WordPress 登录/通知、Insticator 评论界面及其后内容。这些规则不用于评论或序列化消息，不因普通正文出现 commenting 等单词而截断。8 个针对性上下文复核包含 5 个已确认界面与 3 个保留对照，见[模板复核记录](网页界面模板复核.csv)。正文与评论混合但缺少可靠边界的页面仍需人工裁定。", "",
              "推荐规则：课程文章为 50–100000 个空白分词；评论、帖子标题和序列化消息保留短文本，最低 1 词。三档规则都排除已识别模板页、纯错误页、纯 URL 和严重编码损坏；推荐/严格档还隔离高重复文本。严格档进一步收紧长度。分块默认 384 词、重叠 48 词；不代表某个模型的 token 长度限制，必须用所选分词器再次校验。超长异常正文保留在基础包和复核队列中。", "",
              "相同模型正文及规范化后同一文章 URL 被分到同一个训练/验证/测试组，减少已知内容泄漏；仍不能保证语义近重复全部识别，也不适用于未经另行设计的未来预测评估。人工抽查 CSV 已生成，学生本人验收尚未由本程序完成。", "",
              "## 发现 1：社区规模和时间构成影响直接比较", "",
              f"课程全量 Conservative / Liberal 数量比为 {c['raw_size_ratio']:.2f}。推荐正文记录在 {c['shared_months']} 个共同月份可构成配对样本；按月每组最多 20 个不同正文，最终各取 {c['time_matched_per_community']:,} 个社区—月份—正文样本单位。直接比较全量词次数会混入数量和时间构成差异。", "",
              "![时间覆盖](figures/preprocessing/coverage.svg)", "",
              "同月配平使用共同月份且两组等量，不能代表全站活动比例，也不能据此将社区标签推广为个人政治立场。", "",
              "## 发现 2：网页来源构成是用词差异的重要混杂因素", ""]
    for community, item in c["domains"].items():
        lines.append(f"- {community} 的最大来源主机为 `{item['top_domain']}`，占推荐记录的 {item['top_share']:.2%}；已知来源的 HHI 为 {item['hhi_known_domains']:.4f}，对应有效主机数约 {item['effective_domains']:.1f}。")
    lines += ["", "这里统计 URL 主机，不猜测媒体所属公司或政治倾向；共享新闻来源和同一话题尚未完全控制。另提供月份×来源主机同时配平的对照，便于判断词汇差异对来源构成的敏感程度。", "",
              "![来源构成](figures/preprocessing/sources.svg)", "",
              "## 发现 3：事件窗口结论需要筛选口径和窗口稳健性", "",
              "以下为 UTC 前后各 30 天，均不含事件当天；数量来自语料观察，不是 Reddit 全站发帖率。关键词命中仅表示候选文本，不能等同于已验证的事件主题或因果效应。", "",
              "| 事件 | 社区 | 前30天全量 | 后30天全量 | 后/前 | 推荐文本前/后 | 关键词候选前/后 |", "| --- | --- | ---: | ---: | ---: | --- | --- |"]
    for row in summary["event_windows"]:
        if row["window_days"] == 30:
            ratio = f"{row['after_before_ratio']:.3f}" if row["after_before_ratio"] is not None else "缺少前期分母"
            lines.append(f"| {row['event_id']} | {row['community']} | {row['before']} | {row['after']} | {ratio} | {row['before_recommended']}/{row['after_recommended']} | {row['before_keyword_screened']}/{row['after_keyword_screened']} |")
    lines += ["", "![事件窗口](figures/preprocessing/events.svg)", "",
              "7、14、30 天三档窗口的全部统计见 events.csv；两组原始变化量不可直接相减来推断政治差异，时间字段语义和采集覆盖仍需向数据提供方确认。", "",
              "## 用词探索与稳定性", "", "统计单位是每个社区—月份内的不同模型正文；一个词在该样本单位中出现一次或多次均计一次，报告每千样本单位的文档出现率。只在探索分词时小写化和使用固定英文功能词表，保留 no/not/never 等否定词，不改写模型正文。该英文单词基线不是完整语义或语言鉴定，不计算显著性或个人政治标签。编码修复配置见 [ftfy 官方说明](https://ftfy.readthedocs.io/en/latest/config.html)：关闭空格字节猜测、丢失字节替换和不一致 UTF-8 子串修复。", "",
              "![按月配平的用词探索](figures/preprocessing/terms.svg)", "",
              "来源对照的基准组与控制组具有完全相同的每月、每社区样本量；控制组还对齐当月新闻主机构成。该设计减少样本规模和时间权重差异，不构成因果识别。", "",
              "| 基准 | 对照 | 参考Top词数 | 对照Top词数 | 交集 | Jaccard |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in summary["lexical_stability"]:
        score = f"{row['jaccard']:.3f}" if row["jaccard"] is not None else "无可比较词"
        lines.append(f"| {row['reference']} | {row['comparison']} | {row['reference_terms']} | {row['comparison_terms']} | {row['shared_terms']} | {score} |")
    lines += ["", "这些词反映样本、时间、新闻来源和话题的共同影响。图中的 commenting、please、follow 等词仍可能包含网站界面或评论区文字，不能将其直接解释为社区政治语言特征。已确认的两类界面已清理，其他没有可靠边界的网页残留没有靠删除通用词来掩盖。最终回答“同一话题下用词和情感差异”，还需要负责分析的同学完成主题模型/词嵌入、同话题筛选及情感验证。", "",
              "## 长度、共享内容和互动缺口", "",
              f"推荐课程正文中，{c['shared_model_documents']:,} 个模型正文同时出现在两社区。共享内容是新闻分享重合，不是用户回复边；跨月重复出现仍保留对应观察。", "",
              "![长度分布](figures/preprocessing/lengths.svg)", "",
              f"存档样本的 {summary['interaction']['comments']} 条评论中，{summary['interaction']['resolved_parents']} 条找到直接父节点，只有 {summary['interaction']['resolved_with_both_authors']} 条双方作者有效。完整跨倾向互动排名仍缺数据；不能用评论计数、消息序列或共享文章推导不存在的用户回复关系。", "",
              "## 复现与交接", "", "```bash", "python -m pip install -r requirements-analysis.txt", "python -m src.preprocessing.prepare_analysis --source all", "python -m src.analysis.exploratory", "python -m src.analysis.verify_handoff", "```", "",
              "已有输出默认拒绝覆盖；明确重跑时加 --overwrite。来源包及大文件在 data/processed/analysis_ready/，探索产物在 data/processed/exploratory/。可提交的聚合 CSV 在 reports/tables/preprocessing/，图在 reports/figures/preprocessing/。抽查样本含正文片段，仅保留在本地处理包。", "",
              "关键表：[来源构成](tables/preprocessing/domains.csv)、[事件窗口](tables/preprocessing/events.csv)、[配平记录数](tables/preprocessing/sampling_balance.csv)、[用词对照](tables/preprocessing/top_terms.csv)、[规则敏感性](tables/preprocessing/policy_sensitivity.csv)。统计口径与接手步骤见[分析交接说明](../docs/analysis-handoff.md)。"]
    return "\n".join(lines) + "\n"


def analyze(root, overwrite=False):
    root = Path(root).resolve()
    folders = {key: root / "data/processed/analysis_ready" / key for key in PACKAGES}
    parents = {key: verify_inventory(folder) for key, folder in folders.items()}
    if any(parent.get("pipeline_version") != READY_VERSION for parent in parents.values()):
        raise ValueError("Prepared package versions differ; finish rebuilding all derived sources")
    packages = {key: load_json(folder / "summary.json") for key, folder in folders.items()}
    course = list(rows(folders["course"] / "record_index.parquet"))
    if {row["subreddit"] for row in course} != set(COMMUNITIES):
        raise ValueError("Expected the two registered course communities")
    events = load_json(Path(__file__).with_name("events.json"))
    monthly_counts, domains = defaultdict(Counter), defaultdict(Counter)
    sensitivity, community_table = [], []
    for key, folder in folders.items():
        info = packages[key]
        for community, counts in info["by_community"].items():
            sensitivity.append(dict(source=key, community=community, records=counts["records"], canonical_eligible=counts["canonical_text_eligible"],
                                    lenient=counts["lenient"], recommended=counts["recommended"], strict=counts["strict"],
                                    recommended_retention=counts["recommended"] / counts["records"] if counts["records"] else None))
    for row in course:
        if row["date_utc"]:
            counts = monthly_counts[(row["date_utc"][:7], row["subreddit"])]
            counts.update(all_records=1, canonical_eligible=int(row["canonical_text_eligible"]), recommended=int(row["is_recommended"]), strict=int(row["is_strict"]))
        counts = domains[(row["subreddit"], row["domain"] or "(missing)")]
        counts.update(all_records=1, recommended_records=int(row["is_recommended"]))
    months = sorted({month for month, _ in monthly_counts})
    if months:
        first, last = date.fromisoformat(months[0] + "-01"), date.fromisoformat(months[-1] + "-01")
        months = []
        while first <= last:
            months.append(first.strftime("%Y-%m"))
            first = date(first.year + int(first.month == 12), 1 if first.month == 12 else first.month + 1, 1)
    monthly = [dict(month=month, community=community, **{name: monthly_counts[(month, community)][name] for name in ["all_records", "canonical_eligible", "recommended", "strict"]}) for month in months for community in COMMUNITIES]
    recommended_totals = Counter(row["subreddit"] for row in course if row["is_recommended"])
    domain_table = [dict(community=community, domain=domain, **dict(counts), share_among_recommended=counts["recommended_records"] / recommended_totals[community] if recommended_totals[community] else 0)
                    for (community, domain), counts in sorted(domains.items())]
    domain_summary = {}
    for community in COMMUNITIES:
        data = sorted((row for row in domain_table if row["community"] == community and row["domain"] != "(missing)"), key=lambda row: -row["recommended_records"])
        total = sum(row["recommended_records"] for row in data)
        hhi = sum((row["recommended_records"] / total) ** 2 for row in data) if total else 0
        domain_summary[community] = dict(top_domain=data[0]["domain"] if data else None, top_share=data[0]["share_among_recommended"] if data else 0,
                                         hhi_known_domains=hhi, effective_domains=1 / hhi if hhi else 0)
        lengths = [row["word_count"] for row in course if row["subreddit"] == community and row["is_recommended"]]
        community_table.append(dict(community=community, recommended_records=len(lengths), median_words=float(np.median(lengths)) if lengths else None,
                                    p95_words=int(np.percentile(lengths, 95, method="inverted_cdf")) if lengths else None, **domain_summary[community]))
    time_sample, time_balance = balanced_sample(course)
    domain_sample, domain_balance = balanced_sample(course, cap=5, match_domain=True, month_cap=20)
    domain_month_quotas = Counter(row["date_utc"][:7] for row in domain_sample if row["subreddit"] == "conservative")
    domain_reference, _ = balanced_sample(course, month_quotas=domain_month_quotas)
    second_sample, _ = balanced_sample(course, seed=2026)
    strict_sample, _ = balanced_sample(course, profile="strict")
    cohorts = {"time_matched": time_sample, "time_matched_seed2026": second_sample, "time_domain_matched": domain_sample,
               "source_control_reference": domain_reference, "time_matched_strict": strict_sample}
    print("LEXICAL COHORTS:", {key: len(value) for key, value in cohorts.items()}, flush=True)
    lexical, keyword_matches, stability = lexical_analysis(folders["course"], cohorts, events, course)
    windows = event_counts(course, events, keyword_matches)
    canonical_arctic = root / "data/processed" / PACKAGES["arctic"]
    verify_inventory(canonical_arctic)
    relation_rows = list(rows(canonical_arctic / "comment_relations.parquet", ["parent_resolved", "author", "parent_author"]))
    interaction = dict(comments=len(relation_rows), resolved_parents=sum(row["parent_resolved"] for row in relation_rows),
                       resolved_with_both_authors=sum(row["parent_resolved"] and row["author"] is not None and row["parent_author"] is not None for row in relation_rows))
    raw_totals = Counter(row["subreddit"] for row in course)
    shared = defaultdict(set)
    for row in course:
        if row["is_recommended"]:
            shared[row["model_document_id"]].add(row["subreddit"])
    summary = dict(packages=packages, course=dict(raw_size_ratio=raw_totals["conservative"] / raw_totals["liberal"],
                    shared_months=len(time_balance), time_matched_per_community=len(time_sample) // 2,
                    time_domain_matched_per_community=len(domain_sample) // 2, domains=domain_summary,
                    shared_model_documents=sum(len(value) > 1 for value in shared.values()),
                    excluded_records=sum(not row["is_recommended"] for row in course),
                    excluded_record_share=sum(not row["is_recommended"] for row in course) / len(course),
                    excluded_word_share=sum(row["word_count"] for row in course if not row["is_recommended"]) / sum(row["word_count"] for row in course)),
                   event_windows=windows, lexical_stability=stability, interaction=interaction)
    destination = root / "data/processed/exploratory"
    with atomic_directory(destination, overwrite) as stage:
        csv_file(stage / "monthly_counts.csv", monthly)
        csv_file(stage / "domains.csv", domain_table)
        csv_file(stage / "events.csv", windows)
        csv_file(stage / "community_summary.csv", community_table)
        csv_file(stage / "policy_sensitivity.csv", sensitivity)
        csv_file(stage / "sampling_balance.csv", [{"cohort": "time_matched", **row} for row in time_balance] + [{"cohort": "time_domain_matched", **row} for row in domain_balance])
        csv_file(stage / "lexical_stability.csv", stability)
        csv_file(stage / "top_terms.csv", [{"cohort": name, **row} for name, result in lexical.items() for row in top_terms(result, 25)])
        # Record IDs remain local; group/month/model identity is available for every selected sample.
        csv_file(stage / "sample_members.csv", [{"cohort": name, "record_id": row["record_id"], "model_document_id": row["model_document_id"], "community": row["subreddit"], "month": row["date_utc"][:7], "domain": row["domain"]} for name, sample in cohorts.items() for row in sample])
        save_json(stage / "summary.json", summary)
        figures(stage, course, monthly, domain_table, windows, lexical["time_matched"])
        inventory_manifest(stage, kind="exploratory", source_role="source_separated_descriptive_analysis",
                           parents={key: {"path": str(folder.relative_to(root)), "manifest_sha256": file_hash(folder / "manifest.json")} for key, folder in folders.items()},
                           canonical_relation_input={"path": str((canonical_arctic / "comment_relations.parquet").relative_to(root)),
                                                     "sha256": file_hash(canonical_arctic / "comment_relations.parquet")},
                           config={"time_seed": 42, "stability_seed": 2026, "time_month_cap": 20, "month_domain_cap": 5,
                                   "domain_control": "max 20 paired units per month, max 5 per host; reference has exactly the same month/community counts",
                                   "event_definitions": events, "event_day_policy": "separate; exclude from before/after windows", "windows_days": [7, 14, 30],
                                   "lexical_unit": "community-month-model-content; host also matched in the host-controlled cohort",
                                   "lexical_measure": "per-1000 document prevalence, not token frequency or significance",
                                   "stopwords": sorted(STOPWORDS), "minimum_combined_document_frequency": 5,
                                   "event_keyword_screening": "any listed whole word; candidate retrieval, not validated topic labels"})
        verify_inventory(stage)
    report_dir = root / "reports"
    for directory in [report_dir / "tables/preprocessing", report_dir / "figures/preprocessing"]:
        directory.mkdir(parents=True, exist_ok=True)
    for path in destination.glob("*.csv"):
        if path.name != "sample_members.csv":
            shutil.copyfile(path, report_dir / "tables/preprocessing" / path.name)
    for path in destination.glob("*.svg"):
        shutil.copyfile(path, report_dir / "figures/preprocessing" / path.name)
    (report_dir / "预处理质量与探索性分析.md").write_text(render_report(summary), encoding="utf-8")
    print("PASS EDA:", destination, flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    analyze(args.root, args.overwrite)


if __name__ == "__main__":
    run_cli(main)
