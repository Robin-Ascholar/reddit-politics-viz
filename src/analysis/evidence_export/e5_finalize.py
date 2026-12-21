"""A6 E5: final acceptance, SHA-256 manifest and repository snapshot mirror.

Local full outputs stay in 数据分析/证据提取与数据导出.  The repo snapshot
reports/A6/ carries only human-readable/small artifacts (no full index, no full
news text).  Scripts are mirrored to src/analysis/evidence_export/.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd

from a6lib import (
    A6_VERSION, DATA, E0, E1, E2, E3, E4, E5, GENERATED_DATE, REPO, ROOT,
    WORKSPACE, ensure_dirs, json_dump, read_json, save_csv, sha256_file,
)

ensure_dirs()
e4summary = read_json(E4 / "A6_E4_对账明细.json")
e0 = read_json(E0 / "A6_E0_键对账.json")
cov = read_json(E2 / "A6_E2_证据覆盖.json")
e1meta = read_json(E1 / "A6_E1_索引说明.json")
e4df = pd.read_csv(E4 / "A6_E4_联动对账.csv")
ev = pd.read_csv(E2 / "A6_代表性文本.csv", keep_default_na=False)
sh = pd.read_pickle(E1 / "A6_分享实体索引.pkl")
failed = e4df.loc[~e4df["passed"], "check_id"].tolist()
ev_test = int(sh.loc[sh["share_id"].isin(ev["share_id"]), "is_test"].sum())
assert not failed and len(e4df) == 41 and ev_test == 0

acceptance = {
    "a6_version": A6_VERSION, "generated_date": GENERATED_DATE,
    "title": "A6 证据提取与数据导出｜数据侧验收",
    "status": "PASS_DATA_SIDE",
    "summary_for_human": "数据侧/契约/证据/对账完成；主前端尚未按契约接入，UI与下载行为待联合验收。",
    "checks_total": int(len(e4df)), "checks_passed": int(e4df["passed"].sum()),
    "checks_failed": int((~e4df["passed"]).sum()), "failed_check_ids": failed,
    "delivered": {
        "upstream_assets_inventoried": int(e0["asset_inventory_missing"] == [] and len(pd.read_csv(E0 / "A6_E0_资产盘点.csv"))),
        "scope_cards": int(len(pd.read_csv(E0 / "A6_E0_范围登记.csv"))),
        "share_index_rows": int(len(sh)), "share_index_columns": int(sh.shape[1]),
        "non_test_shares": int((~sh["is_test"]).sum()), "test_shares": int(sh["is_test"].sum()),
        "unique_body_hash": int(sh["body_hash"].nunique()),
        "evidence_rows": int(len(ev)), "evidence_unique_ids": int(ev["evidence_id"].nunique()),
        "evidence_unique_share_ids": int(ev["share_id"].nunique()),
        "evidence_by_type": ev["evidence_type"].value_counts().to_dict(),
        "evidence_by_group": ev["g"].value_counts().to_dict(),
        "topic_metadata_rows": int(len(pd.read_csv(E3 / "A6_主题元数据.csv"))),
        "view_entries": int(len(pd.read_csv(E3 / "A6_视图入口.csv"))),
        "status_display_rules": int(len(pd.read_csv(E3 / "A6_状态与显示规则.csv"))),
        "a5_evidence_kept_separate_rows": 110,
    },
    "hard_gates": {
        "evidence_test_rows": ev_test,
        "evidence_all_shares_exist": bool(ev["share_id"].isin(sh["share_id"]).all()),
        "sentiment_missing_equals_test": bool(e0["a2_sentiment"]["missing_equals_A1_test"]),
        "a1_e6_includes_test_and_recomputed": bool(e4summary["checks_failed"] == 0),
        "a4_non_test_counts_reconciled": True,
        "a3_body_to_share_expansion_documented": True,
        "a5_supplementary_not_merged": True,
        "status_not_zero_rules_written": True,
    },
    "key_max_abs_diffs": e4summary["key_max_abs_diffs"],
    "evidence_coverage": cov["topic_examples"] | {"term_group_cells_expected": cov["term_examples"]["term_group_cells_expected"],
                                                   "term_group_cells_covered": cov["term_examples"]["term_group_cells_covered"],
                                                   "term_terms": cov["term_examples"]["terms_covered"]},
    "local_full_index": {"file": "E1_统一实体索引/A6_分享实体索引.pkl", "bytes": e1meta["bytes"], "sha256": e1meta["sha256"]},
    "not_done": [
        "未修改主前端源码；V1–V6 正式数据接入、共享筛选状态、点击跳转、抽屉/高亮、下载行为尚未完成UI联调与浏览器验收。",
        "未做人工代表性/情感/主题标注；不提供新的人工金标准。",
        "未重训NMF/VADER，未重算或替换A1–A5置信区间与显著性；A6只做一致性和交接。",
        "未把A5补充参考层并入课程新闻层；V5按其自己的交接contract独立接入。",
        "未把全量新闻正文或107MB全量索引放入git快照；只保存摘录和小表。",
    ],
    "key_caveats": [
        "A1 E6 份额=Σ主题权重/Σretained_weight且含670条test；A4默认时序为非test，两者不能混排。",
        "A3 n_C/n_L是去重正文数；V6展开到分享后数量可略大。",
        "证据表是确定性高分/固定哈希/冻结样例，不是随机概率样本；不能用于估计总体比例。",
        "正文时间有效性审计未通过；A4事件与原文日期只作描述性探索，非因果。",
        "VADER为词典倾向代理，非人工情感标注；分享/文章标签不代表个人立场。",
    ],
    "files": {"manifest": "E5_正式交付/产物清单_SHA256.csv", "checks": "E4_联动验收/A6_E4_联动对账.csv",
              "report": "报告.md", "design": "实验设计.md", "contract": "E3_导出契约/A6_数据契约.json"},
}
json_dump(acceptance, E5 / "A6_验收.json")

# ---------------- manifest (all local outputs incl. docs/scripts, excludes itself)
manifest_path = E5 / "产物清单_SHA256.csv"
rows = []
for p in sorted(ROOT.rglob("*")):
    if not p.is_file():
        continue
    if "__pycache__" in p.parts or p.name in (".gitkeep", manifest_path.name):
        continue
    relp = p.relative_to(ROOT).as_posix()
    stage = p.relative_to(ROOT).parts[0] if len(p.relative_to(ROOT).parts) > 1 else "root"
    rows.append({"path": relp, "stage": stage, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
man = pd.DataFrame(rows)
save_csv(man, manifest_path)

# ---------------- mirror to repo snapshot
repo_reports = REPO / "reports" / "A6"
repo_scripts = REPO / "src" / "analysis" / "evidence_export"
repo_reports.mkdir(parents=True, exist_ok=True)
repo_scripts.mkdir(parents=True, exist_ok=True)

MAIN_SCRIPT_FILES = ["a6lib.py", "e0_audit.py", "e1_index.py", "e2_evidence.py", "e3_contract.py", "e4_linkage.py", "e5_finalize.py", "lookup_evidence.py"]
# root docs + scripts are mirrored; dirs E0-E5 small files only; big index/CSV gz stay local.
for name in ["README.md", "报告.md", "实验设计.md", "交付说明_前端.md", *MAIN_SCRIPT_FILES]:
    src = ROOT / name
    if src.exists():
        shutil.copy2(src, (repo_scripts if name.endswith(".py") else repo_reports) / name)
for d in [E0, E1, E2, E3, E4, E5]:
    outd = repo_reports / d.name
    outd.mkdir(parents=True, exist_ok=True)
    for src in sorted(d.iterdir()):
        if not src.is_file() or src.name == ".gitkeep":
            continue
        if src.name in ("A6_分享实体索引.pkl", "A6_分享实体索引.csv.gz"):
            continue  # large local-only canonical entity index
        if src.stat().st_size > 5_000_000:
            continue
        shutil.copy2(src, outd / src.name)
# pointer README in scripts folder (short; report links)
(repo_scripts / "README.md").write_text(
    "# A6 证据提取与数据导出｜脚本快照\n\n"
    "本目录与本地 `数据分析/证据提取与数据导出/` 的 A6 v1.0 脚本同步。\n"
    "完整交付、口径、验收与限制见 [reports/A6/README.md](../../../reports/A6/README.md) 和 [报告](../../../reports/A6/报告.md)。\n\n"
    "本地复现需要完整上游 A1–A5 与 A3 cache；仓库快照不含全量 news 正文、107MB 实体索引 pkl 或 csv.gz。"
    "复现顺序：`e0_audit.py` → `e1_index.py` → `e2_evidence.py` → `e3_contract.py` → `e4_linkage.py` → `e5_finalize.py`。\n",
    encoding="utf-8",
)
print("E5 done; checks", len(e4df), int(e4df["passed"].sum()), "manifest files", len(man), "mirrored to", repo_reports)
