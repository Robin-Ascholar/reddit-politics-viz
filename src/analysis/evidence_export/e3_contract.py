"""A6 E3: unified export contract, view entry map, topic metadata and display rules."""
from __future__ import annotations

import os

import pandas as pd

from a6lib import (
    A1_E3, A1_E6, A2, A3_E5, A4_E6, A5_E6, DATA, E1, E2, E3, E4, TOPIC_IDS,
    A6_VERSION, GENERATED_DATE, SOURCE_ID, ensure_dirs, json_dump, read_json,
    save_csv,
)

ensure_dirs()

# ---------------------------------------------------------------- topic metadata
tmeta = pd.read_csv(A1_E3 / "13个展示主题.csv")
share = pd.read_csv(A1_E6 / "关注份额.csv")
tmeta["topic_id"] = tmeta["二级编号"].astype(str)
assert tmeta["topic_id"].tolist() == TOPIC_IDS or set(tmeta["topic_id"]) == set(TOPIC_IDS)
sh2 = share.rename(columns={
    "C": "share_C", "L": "share_L", "gap": "gap_C_minus_L",
    "C_equal": "share_C_equal_source", "L_equal": "share_L_equal_source", "gap_equal": "gap_equal_C_minus_L",
    "rateC": "rate_C", "rateL": "rate_L", "C_lo": "share_C_ci_low", "C_hi": "share_C_ci_high",
    "L_lo": "share_L_ci_low", "L_hi": "share_L_ci_high", "gap_lo": "gap_ci_low", "gap_hi": "gap_ci_high",
    "rankC": "rank_C", "rankL": "rank_L",
})
tmeta["_topic_key"] = tmeta["topic_id"] + " " + tmeta["完整名称"].astype(str)
tm = tmeta.merge(sh2, left_on="_topic_key", right_on="topic", how="left", validate="one_to_one")
assert tm["share_C"].notna().all()
for c in ["share_C", "share_L", "gap_C_minus_L", "share_C_equal_source", "share_L_equal_source",
          "gap_equal_C_minus_L", "rate_C", "rate_L"]:
    tm[c + "_pct"] = tm[c] * 100.0
out_tm = tm[["topic_id", "展示主题", "完整名称", "一级类别", "原编号", "原主题",
             "share_C", "share_L", "gap_C_minus_L", "share_C_equal_source", "share_L_equal_source",
             "gap_equal_C_minus_L", "rate_C", "rate_L",
             "share_C_pct", "share_L_pct", "gap_C_minus_L_pct", "share_C_equal_source_pct",
             "share_L_equal_source_pct", "gap_equal_C_minus_L_pct", "rate_C_pct", "rate_L_pct",
             "share_C_ci_low", "share_C_ci_high", "share_L_ci_low", "share_L_ci_high",
             "gap_ci_low", "gap_ci_high", "rank_C", "rank_L"]].rename(columns={
                 "展示主题": "label", "完整名称": "full_name", "一级类别": "category", "原编号": "source_component_ids", "原主题": "source_component_description",
             })
out_tm.insert(0, "topic_version", "A1_frozen_v1")
out_tm["share_scope"] = "A1_E6_topic_shares_all_includes_670_test"
out_tm["gap_direction"] = "C_minus_L"
out_tm["weight_denominator"] = "sum_topic_weight / sum_retained_weight within group"
out_tm["caveat"] = "A1 E6 includes test and is not the non-test A4 interactive series; C_equal/L_equal are equal-quarter source-comparison weights, not source-reweighted causal estimates."
save_csv(out_tm, E3 / "A6_主题元数据.csv")

# ---------------------------------------------------------------- view entry map
VIEWS = [
    {
        "view": "V1", "view_name": "讨论热度时间趋势", "primary_module": "A4",
        "primary_files": "时间与事件分析/E6_正式分析与交付/A4_时间序列_活动量.csv;时间与事件分析/E6_正式分析与交付/A4_事件窗口_汇总.csv;时间与事件分析/E6_正式分析与交付/A4_事件清单.csv",
        "grain": "day/week/month/quarter × g；事件7/14/28/56天×before/after", "unit": "分享数 n_shares / 唯一正文数 n_bodies",
        "default_scope": "A4_time_series_nontest", "test_policy": "strict_non_test",
        "evidence_types": "event_window_example; 其余按当前筛选 share_id→V6",
        "evidence_entry": "A6_代表性文本.csv + E1 统一索引；日期/群体筛选后用同一 share_id 列表跳V6",
        "status_fields": "status; rel_change_allowed", "low_support_rule": "status=insufficient/exploratory时显示对应等级；相对变化分母不足 rel_change_allowed=false 显示不可计算，不写0%",
        "caveat": "V1活动量用分享UTC时间；正文内容时间有效性审计未通过；不将活动量等同于公众意见强度。",
    },
    {
        "view": "V2", "view_name": "主题演化与事件对比", "primary_module": "A4",
        "primary_files": "时间与事件分析/E6_正式分析与交付/A4_时间序列_主题.csv;时间与事件分析/E6_正式分析与交付/A4_事件变化_主题.csv;时间与事件分析/E6_正式分析与交付/A4_事件窗口_汇总.csv",
        "grain": "month/quarter × g × topic_id；事件×期间×g×topic；另 A1_E6 只作冻结基准", "unit": "13主题连续权重份额；可同时展示 A1 涉及率",
        "default_scope": "A4_time_series_nontest", "test_policy": "strict_non_test",
        "evidence_types": "topic_highweight_example; event_window_example; topic_pair_highweight_example; 其余按筛选→V6",
        "evidence_entry": "A6_代表性文本.csv（topic_id/g或event_id/phase）；A1_主题元数据.csv；A1_E6仅基准",
        "status_fields": "A4 status/topic_support/tier；A1 E6季度 low n", "low_support_rule": "A4 status四级显示；topic_support低命中不显示为0份额；事件tier A/B/C只表示证据分级，不表示因果",
        "caveat": "份额分母=该组该格Σ主题权重/Σretained_weight；A1 E6含test且是冻结基准，不与非test A4混排；多标签涉及率可>100%，不能与份额相加。",
    },
    {
        "view": "V3", "view_name": "差异词分析", "primary_module": "A3",
        "primary_files": "差异词分析/E5_正式分析与交付/E5_总体_全部合格词.csv;差异词分析/E5_正式分析与交付/E5_源平衡_全部合格词.csv;差异词分析/E5_正式分析与交付/E5_分主题主榜_bootstrap.csv;差异词分析/E5_正式分析与交付/E5_证据样本.csv",
        "grain": "词项 × 口径(natural/R3) × 可选topic × 方向C/L", "unit": "WLO δ=C-L；文档出现率 prev_C/prev_L；正文数 n_C/n_L；500次正文簇自助法CI/q",
        "default_scope": "A3_overall_dev_natural 或 A3_R3_source_balanced_common_sources（显式切换）", "test_policy": "strict_non_test",
        "evidence_types": "term_occurrence_example; 任意合格词可按同一T1a规则按需查询",
        "evidence_entry": "A6_代表性文本.csv 中term_occurrence_example（官方两种口径Top30并集，每词每组最多2篇）；其它词运行 lookup_evidence.py 或按body_hash回E1",
        "status_fields": "support_tier; wlo_main; q_BH; prev_fdr_sig; both_direction_concordant", "low_support_rule": "未过双侧支持门槛/未预计算的分主题或筛选交集显示样本不足或未预计算，不沿用总体CI/显著性",
        "caveat": "自然构成是观察到的社区媒体生态；来源平衡是构成敏感性对照，不是真值；仅test命中或低支持分别说明。V3命中正文数n_C/n_L不等于V6分享列表数。",
    },
    {
        "view": "V4", "view_name": "情感分布", "primary_module": "A2",
        "primary_files": "情感分析/正式分布.csv;情感分析/正式季度.csv;情感分析/正式V4.csv",
        "grain": "topic×g；topic×季度×g", "unit": "有效标签分享数 n 及 negative/neutral/positive 比例",
        "default_scope": "A2_VADER_nontest", "test_policy": "strict_non_test（670 test字段缺失且reason=test_isolated）",
        "evidence_types": "按当前 sentiment/g/topic 筛选 share_id→V6（不预置词典情感代表文本）",
        "evidence_entry": "A6_分享实体索引.parquet 按 sentiment、g、topics、date筛选→V6；不把VADER极值当人工金标",
        "status_fields": "eligible; n; negative_pct/neutral_pct/positive_pct", "low_support_rule": "eligible=false显示低支持；n=0/null比例显示暂无数据，不补中性；不得把缺失当0",
        "caveat": "VADER词表代理不是RoBERTa/人工金标，不推断分享者态度；区间不能跨筛选直接复用；比例分母为当前格有效标签数。",
    },
    {
        "view": "V5", "view_name": "跨社区参与关系（补充参考）", "primary_module": "A5",
        "primary_files": "社区关系分析/E6_正式分析与交付/A5_社区对_共参与.csv;社区关系分析/E6_正式分析与交付/A5_社区网络指标.csv;社区关系分析/E6_正式分析与交付/A5_内容证据样本.csv;社区关系分析/E6_正式分析与交付/A5_V5交接contract.json",
        "grain": "无向社区对 a<b；节点=社区", "unit": "共同活跃账号 c_ab；无向Jaccard为主效应；Lift/配置零模型为对照",
        "default_scope": "A5_supplementary_participation", "test_policy": "不适用；独立补充层，不与课程新闻合并",
        "evidence_types": "A5内容证据样本（补充消息层，独立表）",
        "evidence_entry": "A5_内容证据样本.csv 按 account_id/msg_key/thread_key；A6不将其并入A6_代表性文本.csv",
        "status_fields": "support_ok; support_status; tier; claim_label", "low_support_rule": "support_ok=false显示低支持状态，不显示0关系；A/ B /C分级只作描述/条件性，不作有向互动或因果",
        "caveat": "source_id=supplementary_binghamton_2024_election，source_role=supplementary_reference，2024补充语料；对称共同活跃≠直接回复/引用，课程主视图无此关系字段。",
    },
    {
        "view": "V6", "view_name": "统一原文证据与导出", "primary_module": "A6",
        "primary_files": "证据提取与数据导出/E1_统一实体索引/A6_分享实体索引.pkl;证据提取与数据导出/E1_统一实体索引/A6_分享实体索引.csv.gz;证据提取与数据导出/E2_代表性文本/A6_代表性文本.csv",
        "grain": "分享记录（默认非test）或证据行", "unit": "分享数；正文hash去重数；证据行仅示例",
        "default_scope": "A6_share_entity_index (is_test=false)", "test_policy": "strict_non_test证据和显示；全量索引保留test仅对账",
        "evidence_types": "全部课程新闻证据类型 + 按全局筛选后的分享清单",
        "evidence_entry": "证据行 share_id/body_hash→E1；关键词可按term_example→body_hash扩展到同hash的组内分享；CSV按当前筛选非test记录导出",
        "status_fields": "is_test; default_visible; topics; sentiment; evidence_type", "low_support_rule": "零匹配与仅test匹配分开；仅test命中提示隔离未展示；不以模拟记录填充；证据不代表总体比例",
        "caveat": "摘录仅用于原文核验，不是完整正文；URL可能失效；V6局部搜索不改全局筛选；导出保留来源身份/版本/记录单位。",
    },
]
save_csv(pd.DataFrame(VIEWS), E3 / "A6_视图入口.csv")

# status/display rules
rules = [
    ("A4", "status", "insufficient", "样本不足", "可展示计数，不解释份额/变化", "不得当成0或空白缺失值", "n<30"),
    ("A4", "status", "exploratory", "探索性", "可标注上下文，不作主要结论", "不得称稳健事件效应", "30<=n<100"),
    ("A4", "status", "event_ok", "事件窗口可用", "事件描述性比较", "不得越过tier/稳健性升级", "100<=n<200"),
    ("A4", "status", "primary", "主口径样本量", "可作主要描述性结果", "仍非因果；内容时间有效性限制继续适用", "n>=200"),
    ("A4", "rel_change_allowed", "false", "相对变化不可计算", "显示原因（分母不足/分母0）", "不写0%或inf", "baseline n>=100且share>=2pp才允许"),
    ("A1", "quarter nC/nL", "<30", "低样本季度", "保留原始但需提示", "不用于趋势结论", "A1 E6季度含test；默认V2改用A4"),
    ("A3", "support_tier", "primary_T1a", "双侧支持合格", "按wlo_main/q_BH展示主检验", "自然榜Top不能当无污染政治词云", "双侧正文>=20且出现率>=0.05%"),
    ("A3", "wlo_main", "false", "未通过主检验", "可展示为弱/不显著，按需查全部合格词", "不得标成显著差异词", "总体21,411合格词中8,433通过；源平衡另表"),
    ("A3", "support", "低支持或未预计算组合", "样本不足/未预计算", "说明缺什么、改用较粗范围", "不沿用总体CI/显著性", "新筛选子集需重新估计或不展示推断"),
    ("A2", "eligible", "false", "低支持", "可展示原始计数和标签", "不显示为总体情感比例结论", "主题-季度低样本"),
    ("A2", "sentiment", "missing/test_isolated", "测试集隔离", "显示隔离说明", "不当成中性/缺失比例分母", "670条；与A1 test完全相同"),
    ("A5", "support_ok", "false", "低支持关系", "显示状态和原因", "不显示Jaccard=0关系", "253对中96对support_ok=true"),
    ("A5", "source_role", "supplementary_reference", "补充参考·非课程主数据", "独立V5模式，标注来源与2024期间", "不并入课程新闻计数/趋势", "无原生回复ID，只做无向共同活跃"),
    ("A6", "is_test", "true", "测试集隔离", "仅对账/核验排除范围", "不进入证据表、不展示为命中0", "索引保留670条；sentiment缺失"),
]
rules_df = pd.DataFrame(rules, columns=["module", "status_field", "value_or_condition", "display_label",
                                        "allowed_use", "forbidden_use", "note"])
save_csv(rules_df, E3 / "A6_状态与显示规则.csv")

# evidence field dictionary
ev = pd.read_csv(E2 / "A6_代表性文本.csv")
ev_notes = {
    "evidence_id": "证据行稳定ID（类型+主题/词/事件/对+群体+序号）",
    "evidence_type": "topic_highweight_example / term_occurrence_example / event_window_example / topic_pair_highweight_example",
    "origin_module": "该证据的冻结上游：A1/A3/A4（A5在独立表）",
    "view_refs": "主要对应的前端视图",
    "scope_ref": "证据协议/证据抽取框（不是推断口径）",
    "origin_ref": "上游表/规则来源",
    "g": "社区分组 C/L",
    "topic_id": "单个13主题编号；词项/议题对证据为空",
    "pair_a": "议题对A（Txx）；仅topic_pair_highweight_example",
    "pair_b": "议题对B（Txx）",
    "term": "小写T1a词项；仅term_occurrence_example",
    "event_id": "事件日期ID（如2016-11-08）",
    "phase": "事件前/后窗 before/after",
    "rank": "在证据抽取组内的1起始序号",
    "origin_rank": "词项在A3官方Top榜中的名次（口径:方向#名次）；其它类型可为空",
    "score_name": "用于抽取/排序的模型分名称，不是推断效应量",
    "score_value": "对应分值",
    "share_id": "代表分享 g:idx；回连E1统一索引与A4窗口",
    "body_hash": "正文指纹；跨社区去重键",
    "body_id": "A3 T1矩阵行号",
    "date_utc": "该代表分享的UTC日期（正文实际时间不可靠）",
    "source": "新闻来源站点",
    "url": "原始URL，可能失效",
    "topics": "该分享的M6标签字符串",
    "sentiment": "该分享的A2 VADER标签；A6证据均非test故有值",
    "term_count_in_body": "词项在该正文的T1a出现次数；非词项证据为空",
    "excerpt": "显示摘录：词项为±170字符窗，其他为首段约420字符；非完整正文",
    "excerpt_chars": "摘录字符数",
    "excerpt_rule": "摘录规则",
    "selection_rule": "可复核的确定性抽取规则；不可当随机抽样",
    "caveat": "该证据的推断限制",
}
ed = pd.DataFrame([{"field": c, "meaning": ev_notes[c], "dtype": str(ev[c].dtype),
                    "nullable": bool(ev[c].isna().any())} for c in ev.columns])
save_csv(ed, E3 / "A6_证据字段字典.csv")

# ---------------------------------------------------------------- machine-readable contract
scope_reg = pd.read_csv(E4.parent / "E0_数据口径与对账" / "A6_E0_范围登记.csv")
contract = {
    "contract_version": "A6-export-1.0", "a6_version": A6_VERSION, "generated_date": GENERATED_DATE,
    "title": "证据提取与数据导出统一契约（课程新闻层 + 独立补充层）",
    "source_ids": {"course_primary": SOURCE_ID,
                   "supplementary_reference": "supplementary_binghamton_2024_election"},
    "canonical_entity": {
        "file_local": "数据分析/证据提取与数据导出/E1_统一实体索引/A6_分享实体索引.pkl",
        "csv_gz_local": "数据分析/证据提取与数据导出/E1_统一实体索引/A6_分享实体索引.csv.gz",
        "grain": "article_share = one Reddit share of one news body",
        "primary_key": "share_id", "body_key": "body_hash", "body_matrix_key": "body_id",
        "record_type": "article_share", "rows_all": 220832, "rows_default_nontest": 220162,
        "record_counts_distinct": {"share": "COUNT(DISTINCT share_id) with filters",
                                    "unique_body": "COUNT(DISTINCT body_hash) within group/filter",
                                    "article_label": "one M6 label set per article_id/body; A3 body×group row"},
        "default_query": "is_test == false", "fields_dictionary": "A6_E1_字段字典.csv",
        "index_metadata": "A6_E1_索引说明.json",
    },
    "scope_registry": {"file": "A6_E0_范围登记.csv",
                       "rule": "each numeric table carries its owner/scope; never average or add across scope ids without explicit recalc"},
    "topic_metadata": {"file": "A6_主题元数据.csv", "topic_version": "A1_frozen_v1",
                       "n_topics": 13, "n_categories": 5, "gap_direction": "C_minus_L",
                       "share_denominator": "sum_topic_weight / sum_retained_weight within group cell; NOT unweighted mean of article proportions",
                       "note": "A1 E6 overall share includes test; default V2 interactive series is A4 non-test"},
    "evidence_protocol": {
        "file": "A6_代表性文本.csv", "rows": int(len(ev)), "primary_key": "evidence_id",
        "types": {
            "topic_highweight_example": {"origin": "A1", "views": ["V2"], "selection": "non-test, M6 topic hit; top aggregated topic weight; up to 3 distinct bodies, prefer distinct source"},
            "term_occurrence_example": {"origin": "A3", "views": ["V3"], "selection": "union of A3 natural & source-balanced top30 C/L (115 terms); non-test body with T1a count>0; fixed hash order up to 2/group, prefer distinct source; any eligible term on demand"},
            "event_window_example": {"origin": "A4", "views": ["V1", "V2"], "selection": "fixed A4 evidence frame: top-3 significant topics per primary event by |Δpp|, top-3 by topic weight each before/after example; A6 only adds excerpts"},
            "topic_pair_highweight_example": {"origin": "A1 E7", "views": ["V2", "V6"], "selection": "frozen representative reports ordered by product of two topic weights; A6 filters test(0 found), keeps order, adds excerpt"},
        },
        "all_rows_nontest": True, "not_probability_sample": True,
        "use": "illustration and drill-down only; never estimate prevalence, effect or uncertainty from the evidence table",
        "a5_layer": {"views": ["V5"], "file": "数据分析/社区关系分析/E6_正式分析与交付/A5_内容证据样本.csv",
                     "source_role": "supplementary_reference", "rows": 110, "separate": True,
                     "rule": "msg_key/account/community/time; comment/conversation evidence only; do not merge with news evidence"},
    },
    "views": {v["view"]: {k: val for k, val in v.items() if k not in ("view",)} for v in VIEWS},
    "status_and_display_rules": {"file": "A6_状态与显示规则.csv", "rule": "status is not point estimate; low support/zero denominator/test isolated are distinct UI states"},
    "test_isolation": {"split_column": "split", "flag": "is_test", "default_visible": "default_visible==true",
                       "test_shares": 670, "nontest_shares": 220162,
                       "sentiment_missing_reason": "test_isolated", "evidence_must_be_nontest": True,
                       "rule": "filter default_visible==true for UI/evidence; keep full index only for reconciliation; if query only matches test say isolated, not 0"},
    "linkage_contract": {
        "V1_to_V6": "take A4 window_start_utc/window_end_utc half-open [start,end), g, non-test; select E1 shares by date_utc/created_utc then V6; n must equal A4 nC/nL",
        "V2_to_V6": "topic filter uses M6 topics string contains Txx (not primary only); topic examples use topic_id/g; for weight-ranked share list sort E1 shares by Txx desc but do not re-estimate shares from example rows",
        "V3_to_V6": "term(T1a) -> body_hash via A3 T1 matrix/X or lookup_evidence.py -> all shares with those hashes and current group/date filters; unique body count = A3 n_C/n_L; share list count may be larger due to repeated shares; filter keyword is token not substring",
        "V4_to_V6": "sentiment label + g + optional topics/date filter -> E1 shares; denominator valid labels only; test null reason isolated",
        "V5_to_evidence": "use A5 contract and A5 evidence only; independent supplementary mode",
        "V6_to_others": "share_id links topic weights/labels to A1, sentiment to A2, body_hash to A3, date to A4; evidence_id/source_ref records claim context",
        "general": "Each view filters its own dimension only as documented by that view; cross-filter recalculations are new estimates unless upstream provides the exact cell; do not reuse population/overall CIs",
    },
    "export_rules": {
        "required_identity_fields": ["source_id", "source_role", "record_type", "share_id", "body_hash"],
        "csv_encoding": "UTF-8 with BOM (Excel friendly); quote/escape text; neutralise leading = + - @ in untrusted cells on UI export",
        "do_not_export": ["full news corpus texts", "test rows in evidence", "supplementary counts inside course counts", "mock data as real evidence"],
        "full_text_location": "A3 cache local only; A6 exports only short excerpts",
    },
}
json_dump(contract, E3 / "A6_数据契约.json")

# check referenced upstream paths exist (except local full index which exists now)
missing_refs = []
for v in VIEWS:
    for ref in v["primary_files"].split(";"):
        p = DATA / ref.split("(")[0]
        if not p.exists():
            missing_refs.append(ref)
if missing_refs:
    raise SystemExit(f"missing referenced files: {missing_refs}")
print("E3 done; topics", len(out_tm), "views", len(VIEWS), "evidence rows", len(ev))
