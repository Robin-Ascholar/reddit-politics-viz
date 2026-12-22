"""A6 E0: inventory upstream assets, register scopes and reconcile keys.

Read-only on A1-A5.  Writes E0_数据口径与对账/.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd

from a6lib import (
    A1_E3, A1_E6, A1_E7, A1_F, A2, A3_CACHE, A3_E5, A4_CACHE, A4_E6, A5_E6,
    A6_VERSION, DATA, E0, GROUPS, ROOT, SOURCE_ID, TOPIC_IDS, ensure_dirs,
    json_dump, save_csv, sha256_file,
)

ensure_dirs()


def nrows(path: Path) -> int | None:
    if path.suffix.lower() != ".csv":
        return None
    with open(path, "r", encoding="utf-8-sig") as f:
        return sum(1 for _ in f) - 1


# ---------------------------------------------------------------- inventory
assets = [
    # module, asset id, relative path (from 数据分析), unit, role in A6
    ("A1", "A1_record_index", A1_F / "记录索引.csv", "分享记录", "统一索引主键/来源/时间/正文指纹/split"),
    ("A1", "A1_weights", A1_F / "权重.csv", "唯一正文（按 id）", "13 个展示主题聚合权重与 retained"),
    ("A1", "A1_labels", A1_F / "标签.csv", "唯一正文（按 id）", "M6 离散标签与 primary"),
    ("A1", "A1_topic_metadata", A1_E3 / "13个展示主题.csv", "主题", "13 主题标签、完整名称、上级类别"),
    ("A1", "A1_topic_overall", A1_E6 / "关注份额.csv", "主题×群体", "关注份额与涉及率基准（含 test）"),
    ("A1", "A1_quarter", A1_E6 / "季度.csv", "季度×群体", "A1 冻结季度基准（含 test，非默认前端时序）"),
    ("A1", "A1_pair_examples", A1_E7 / "代表报道.csv", "代表报道", "议题对证据（权重乘积排序）"),
    ("A2", "A2_sentiment", A2 / "正式V4.csv", "分享记录", "VADER 情感分数/标签；test 缺失即隔离"),
    ("A2", "A2_link", A2 / "正式联动.csv", "分享记录", "日期/来源/主题字符串/情感对账"),
    ("A2", "A2_distribution", A2 / "正式分布.csv", "主题×群体", "V4 分布对账基准"),
    ("A2", "A2_quarter", A2 / "正式季度.csv", "主题×季度×群体", "V4 季度表（含 eligible 低支持）"),
    ("A3", "A3_overall_natural", A3_E5 / "E5_总体_全部合格词.csv", "词项", "V3 自然构成总体估计与支持门槛"),
    ("A3", "A3_top30_natural_C", A3_E5 / "E5_总体Top30_保守派C_原始自然构成.csv", "词项", "V3 主榜 C 侧证据抽取框"),
    ("A3", "A3_top30_natural_L", A3_E5 / "E5_总体Top30_自由派L_原始自然构成.csv", "词项", "V3 主榜 L 侧证据抽取框"),
    ("A3", "A3_top30_source_C", A3_E5 / "E5_源平衡Top30_保守派C.csv", "词项", "V3 来源平衡 C 侧证据抽取框"),
    ("A3", "A3_top30_source_L", A3_E5 / "E5_源平衡Top30_自由派L.csv", "词项", "V3 来源平衡 L 侧证据抽取框"),
    ("A3", "A3_topic_top", A3_E5 / "E5_分主题主榜_bootstrap.csv", "主题×方向×词项", "V3 分主题候选（按需查询，不预生成全部原文）"),
    ("A3", "A3_existing_evidence", A3_E5 / "E5_证据样本.csv", "词项×原文片段", "A3 原 240 条审计样例；A6 按统一规则重建词项证据"),
    ("A3", "A3_scope_meta", A3_E5 / "scope_meta.csv", "口径", "A3 自然/来源平衡分母与支持门槛"),
    ("A4", "A4_activity", A4_E6 / "A4_时间序列_活动量.csv", "粒度×群体", "V1 活动量与相对变化权利提示"),
    ("A4", "A4_activity_theme", A4_E6 / "A4_时间序列_主题.csv", "粒度×群体×主题", "V2 非 test 主题份额（默认交互时序）"),
    ("A4", "A4_event_topic", A4_E6 / "A4_事件变化_主题.csv", "事件×期间×群体×主题", "V2 事件主题变化、CI、tier/status"),
    ("A4", "A4_event_windows", A4_E6 / "A4_事件窗口_汇总.csv", "事件×宽度×期间", "V1/V2 事件窗口边界与分母对账"),
    ("A4", "A4_event_examples", A4_E6 / "A4_事件证据样本.csv", "事件×期间×主题×群体", "V1/V2 事件原文示例"),
    ("A4", "A4_event_list", A4_E6 / "A4_事件清单.csv", "事件", "事件 ID、角色与内容时间有效性标志"),
    ("A4", "A4_metadata", A4_E6 / "A4_元数据.json", "元数据", "版本、覆盖、状态阈值"),
    ("A5", "A5_contract", A5_E6 / "A5_V5交接contract.json", "契约", "V5 补充层模式、来源、边界"),
    ("A5", "A5_pairs", A5_E6 / "A5_社区对_共参与.csv", "社区对", "V5 无向共同活跃（supplementary_reference）"),
    ("A5", "A5_network", A5_E6 / "A5_社区网络指标.csv", "社区", "V5 节点表"),
    ("A5", "A5_evidence", A5_E6 / "A5_内容证据样本.csv", "证据消息", "V5 补充层证据；不与课程新闻证据混表"),
    ("A5", "A5_metadata", A5_E6 / "A5_元数据.json", "元数据", "版本与限制"),
]
inv_rows = []
missing = []
for module, asset_id, path, unit, role in assets:
    exists = path.exists()
    if not exists:
        missing.append(str(path))
    inv_rows.append({
        "asset_id": asset_id, "module": module, "path": path.relative_to(DATA).as_posix(),
        "unit": unit, "role_in_A6": role, "exists": exists,
        "rows": nrows(path) if exists else None,
        "bytes": path.stat().st_size if exists else None,
        "sha256": None,
    })
inv = pd.DataFrame(inv_rows)
save_csv(inv, E0 / "A6_E0_资产盘点.csv")

# ---------------------------------------------------------------- key audit
idx = pd.read_csv(A1_F / "记录索引.csv")
key = idx["g"] + ":" + idx["idx"].astype(str)
v4 = pd.read_csv(A2 / "正式V4.csv", usecols=["docId", "hash", "sentiment", "score", "reason", "model", "input"])
link = pd.read_csv(A2 / "正式联动.csv", usecols=["docId", "g", "date", "source", "topics", "sentiment"])
b = pd.read_pickle(A3_CACHE / "bodies_primary.pkl")
a4meta = __import__("json").loads((A4_E6 / "A4_元数据.json").read_text(encoding="utf-8"))
a5c = __import__("json").loads((A5_E6 / "A5_V5交接contract.json").read_text(encoding="utf-8"))
a5ev = pd.read_csv(A5_E6 / "A5_内容证据样本.csv")
a5pairs = pd.read_csv(A5_E6 / "A5_社区对_共参与.csv")

checks = {
    "a6_version": A6_VERSION,
    "a1_record_index": {
        "rows": int(len(idx)),
        "unique_share_id_g_colon_idx": int(key.nunique()),
        "unique_article_id": int(idx["id"].nunique()),
        "unique_body_hash": int(idx["hash"].nunique()),
        "split_counts": idx["split"].value_counts().to_dict(),
        "group_counts": idx["g"].value_counts().to_dict(),
        "non_test_shares": int((idx["split"] != "test").sum()),
        "test_shares": int((idx["split"] == "test").sum()),
        "non_test_unique_bodies": int(idx.loc[idx["split"] != "test", "hash"].nunique()),
    },
    "a2_sentiment": {
        "rows": int(len(v4)),
        "docId_order_equal_A1_record_index": bool((v4["docId"].values == key.values).all()),
        "hash_equal_A1": bool((v4["hash"].values == idx["hash"].values).all()),
        "missing_sentiment": int(v4["sentiment"].isna().sum()),
        "missing_equals_A1_test": bool((v4["sentiment"].isna().values == (idx["split"] == "test").values).all()),
        "missing_reason_values": v4.loc[v4["sentiment"].isna(), "reason"].fillna("<NA>").value_counts().to_dict(),
        "sentiment_counts": v4["sentiment"].value_counts(dropna=False).to_dict(),
        "link_rows": int(len(link)),
        "link_docId_equal_V4": bool((link["docId"].values == v4["docId"].values).all()),
        "link_sentiment_equal_V4": bool((link["sentiment"].fillna("").values == v4["sentiment"].fillna("").values).all()),
        "model": sorted(v4["model"].dropna().unique().tolist()),
        "input_scheme": sorted(v4["input"].dropna().unique().tolist()),
    },
    "a3_body_scope": {
        "bodies_primary_rows": int(len(b)),
        "unique_body_id": int(b["body_id"].nunique()),
        "unique_hashes": int(b["hash"].nunique()),
        "split_counts": b["split"].value_counts().to_dict(),
        "bodies_non_test_rows": int((b["split"] != "test").sum()),
        "non_test_share_rows_minus_body_group_rows": int((idx["split"] != "test").sum() - (b["split"] != "test").sum()),
        "note": "A3 bodies_primary 是去重后的 正文×社区 行；非test 的49条组内重复分享被折叠。",
    },
    "a4_time_scope": {
        "metadata_non_test_shares": a4meta.get("non_test_shares"),
        "metadata_non_test_bodies": a4meta.get("non_test_bodies"),
        "metadata_test_isolated_shares": a4meta.get("test_isolated_shares"),
        "metadata_content_time_valid": a4meta.get("content_time_valid"),
        "metadata_main_period": a4meta.get("main_period"),
        "metadata_event_primary": a4meta.get("event_primary"),
    },
    "a5_supplementary_scope": {
        "mode_id": a5c.get("mode_id"),
        "source_id": a5c.get("source_id"),
        "source_role": a5c.get("source_role"),
        "official_course_dataset": a5c.get("official_course_dataset"),
        "period_utc": a5c.get("period_utc"),
        "evidence_rows": int(len(a5ev)),
        "evidence_unique_msg_key": int(a5ev["msg_key"].nunique()),
        "evidence_accounts": int(a5ev["account_id"].nunique()),
        "evidence_communities": int(a5ev["community"].nunique()),
        "pair_rows": int(len(a5pairs)),
        "pair_support_ok": int(a5pairs["support_ok"].sum()),
    },
    "asset_inventory_missing": missing,
}
json_dump(checks, E0 / "A6_E0_键对账.json")

# ---------------------------------------------------------------- scope registry
scope_rows = [
    dict(scope_id="A1_E4_article_labels", owner="A1", source_id=SOURCE_ID, source_role="course_primary",
         unit="唯一正文 article（按 id/hash；跨社区同正文只一份标签）", population="219,851 篇；含 train/valid/test/outside",
         test_policy="全部正文均有冻结推断；test 不用于任何证据展示或评价调参", default_frontend_scope=False,
         denominator="正文级标签独立；M6=τ0.15 且≥最高权重0.4，最多3项，允许无标签；不按分享数加权",
         caveat="M6 不是人工金标准；测试集微平均F1约0.546，精确率高于召回率；标签数有限会低估共现。"),
    dict(scope_id="A1_E6_topic_shares_all", owner="A1", source_id=SOURCE_ID, source_role="course_primary",
         unit="分享记录 article_share", population="220,832 条分享（含670 test；199,030 C + 21,802 L）",
         test_policy="包含 test；仅作冻结总体/季度基准；不得直接与 A2/A3/A4 的非test数值混排", default_frontend_scope=False,
         denominator="组内主题关注份额=Σ(该组该主题聚合权重)/Σ(该组retained_weight)，是权重和之比，不是逐篇比例的等权平均；未保留权重不进分母；涉及率=有该M6标签的分享数/该组全部分享数",
         caveat="与 A4 非test时序相差甚微但定义不同；默认V2交互请用 A4_时间序列_主题，不能把A1 E6值当非test值。"),
    dict(scope_id="A2_VADER_nontest", owner="A2", source_id=SOURCE_ID, source_role="course_primary",
         unit="分享记录 article_share", population="220,162 条非test分享；670 test 的情绪字段显式缺失",
         test_policy="严格隔离：test 的 sentiment 为空且 reason=test_isolated；非test全部有VADER标签", default_frontend_scope=True,
         denominator="情感比例分母=当前格内有有效标签的分享数（非test时等于分享数）；不把缺失计作中性；零有效分母→暂无数据",
         caveat="VADER-lexicon-3.3.2 + word_mean_0.25 是词典倾向代理，非RoBERTa、非人工验证、非分享者态度；有否定义/语境限制。"),
    dict(scope_id="A3_overall_dev_natural", owner="A3", source_id=SOURCE_ID, source_role="course_primary",
         unit="去重正文（社区×正文；一个正文在两组各出现时各保留一行）", population="非test：C 198,642 篇正文、L 21,471 篇（合计220,113正文×社区行；219,191篇唯一正文）",
         test_policy="严格排除670条test分享及其正文", default_frontend_scope=True,
         denominator="WLO δ=C-L，先验0.005；T1a词项规则 lower [a-z]{2,}去通用停用词；双侧正文支持均≥20且出现率≥0.05%；表内 n_C/n_L 是正文数，不是分享数",
         caveat="49条组内重复分享被折叠；同一正文跨社区不是独立副本；关键词跳转V6会展开到分享级，命中分享数可能大于n_C，不能直接判为不一致。"),
    dict(scope_id="A3_R3_source_balanced_common_sources", owner="A3", source_id=SOURCE_ID, source_role="course_primary",
         unit="去重正文（来源平衡加权）", population="96个共同来源；加权后 C 88,060 / L 15,146 个正文×社区行",
         test_policy="strict non-test", default_frontend_scope=False,
         denominator="共同来源内按来源等权并重加权；功效下降，支持门槛与自然口径不同；数值不与其他口径合并",
         caveat="来源平衡是构成敏感性对照，不称真值；只作V3可选口径。"),
    dict(scope_id="A4_time_series_nontest", owner="A4", source_id=SOURCE_ID, source_role="course_primary",
         unit="分享记录 article_share", population="220,162 条非test分享；V1日/周/月/季；V2月/季主题",
         test_policy="strict non-test，证据不得回连test", default_frontend_scope=True,
         denominator="活动量 n_shares（去重分享）/ n_bodies（唯一正文）；主题份额仍为Σ主题权重/Σretained_weight；状态阈值 n<30 insufficient、30–99 exploratory、100–199 event_ok、≥200 primary",
         caveat="正文快照时间审计未通过（正文相关时间探索）；分享UTC时间用于V1/V2；事件窗口仅描述性，不因果；状态不得显示为0。"),
    dict(scope_id="A4_event_window_nontest", owner="A4", source_id=SOURCE_ID, source_role="course_primary",
         unit="分享记录 / 事件窗口", population="6个主事件+1个背景事件；宽度7/14/28/56天，事件日归响应期",
         test_policy="strict non-test", default_frontend_scope=True,
         denominator="UTC半开区间 [start,end)；前窗 [event-w,event)、后窗 [event,event+w)；检查双侧分母",
         caveat="探针词是H1跨模块探索性联动；A3正文级证据只在窗口过滤后描述，不沿用总体CI；低支持/相对变化分母不足需显式状态；A4证据样本为权重高分示例。"),
    dict(scope_id="A5_supplementary_participation", owner="A5", source_id=a5c.get("source_id"), source_role="supplementary_reference",
         unit="去重消息/账号-社区二部图的无向社区投影", population="2024-07-01至2024-11-08补充参考；421,310条唯一消息，主门槛后账号等指标见A5", test_policy="不适用；与课程新闻不共享split，禁止并入",
         default_frontend_scope=False, denominator="N_active=有效账号集合；Jaccard=c_ab/|A∪B|；Lift相对配置零模型；低支持support_ok=false不显示为0关系",
         caveat="不是有向回复/因果/政治倾向；V5为独立补充模式，默认主课程视图显示关系字段缺口；A5证据是补充消息样例，与课程新闻不混表。"),
    dict(scope_id="A6_share_entity_index", owner="A6", source_id=SOURCE_ID, source_role="course_primary",
         unit="分享记录 article_share；body_hash为正文指纹", population="220,832条全量索引；默认查询 is_test=false（220,162条）",
         test_policy="保留test行以对账，但统一设置 is_test 与 default_visible=false；证据表仅非test", default_frontend_scope=True,
         denominator="每行=一条分享；正文级指标需按hash去重；A1权重/retained原值不重新归一化；原始count与比例分列",
         caveat="本索引是统一实体层，不重算上游CI/显著性或状态；分析值仍以各模块最终表为准。"),
    dict(scope_id="A6_representative_evidence", owner="A6", source_id=SOURCE_ID, source_role="course_primary",
         unit="证据行 = 原文片段 + 回连键；正文约420或词窗±170字符", population="仅非test；覆盖主题/词项/事件/议题对；A5另表",
         test_policy="strict non-test；无test证据", default_frontend_scope=False,
         denominator="不估计总体参数；证据抽取框是确定性高分/固定哈希示例，不得当随机代表性样本计算比例",
         caveat="只导出短摘录与hash，不导出全量正文；原始URL可能失效；点击只是回到原文核对，不是人工标注。"),
]
save_csv(pd.DataFrame(scope_rows), E0 / "A6_E0_范围登记.csv")

# ---------------------------------------------------------------- markdown note
md = [
    "# A6 E0 数据口径与对账\n",
    f"版本 {A6_VERSION}。只读取 A1–A5 冻结产物；未改上游文件。\n",
    "## 最重要的口径事实\n",
    f"- 统一主键：`share_id = g:idx`（例 `C:1`），{checks['a1_record_index']['rows']:,} 条分享；{checks['a1_record_index']['unique_article_id']:,} 个文章 id，{checks['a1_record_index']['unique_body_hash']:,} 个正文 hash。",
    f"- split：{checks['a1_record_index']['split_counts']}；非test {checks['a1_record_index']['non_test_shares']:,} 条分享 / {checks['a1_record_index']['non_test_unique_bodies']:,} 篇唯一正文；test 670 条。",
    "- A2 的缺失情感 670 条与 A1 test 670 条完全一致，缺失原因全部 `test_isolated`；非test全部有VADER标签。",
    f"- A3 `bodies_primary` 是 正文×社区 行：{checks['a3_body_scope']['bodies_primary_rows']:,} 行，{checks['a3_body_scope']['unique_body_id']:,} 个 body_id；非test分享比正文×社区行多 {checks['a3_body_scope']['non_test_share_rows_minus_body_group_rows']} 条，是组内重复分享折叠，不是丢数据。",
    "- A1 E6 的份额是**权重和之比**（Σ主题权重 / Σretained_weight），不是逐篇比例平均；它包含 test，与 A2/A3/A4 非test结果不能混排。默认V2交互时序应使用 A4 非test表。",
    "- A5 是补充参考语料的跨社区参与层：source_role=`supplementary_reference`，与课程新闻不共享主键、不能合并计数。",
    "\n## 文件\n",
    "- `A6_E0_资产盘点.csv`：上游资产清单、行数、用途。\n- `A6_E0_范围登记.csv`：可引用的口径卡；所有下游/前端读表先看此表。\n- `A6_E0_键对账.json`：键、split、缺失与来源隔离对账。",
]
(E0 / "A6_E0_说明.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("E0 done", checks["a1_record_index"]["rows"], "assets", len(inv), "missing", len(missing))
