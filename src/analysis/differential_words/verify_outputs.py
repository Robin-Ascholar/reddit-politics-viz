"""Final QA: check deliverable invariants and write a SHA-256 artifact manifest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from a3lib import E5, ROOT


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def main():
    checks = {}
    raw = pd.read_csv(E5 / "E5_总体_全部合格词.csv", keep_default_na=False)
    src = pd.read_csv(E5 / "E5_源平衡_全部合格词.csv", keep_default_na=False)
    topics = pd.read_csv(E5 / "E5_分主题_全部合格词_bootstrap.csv", keep_default_na=False)
    ev = pd.read_csv(E5 / "E5_证据样本.csv", keep_default_na=False)
    audit = pd.read_csv(E5 / "E5_人工审查_Top60.csv", keep_default_na=False)
    checks["overall_rows_21411_unique"] = len(raw) == 21411 and raw.term.is_unique
    checks["source_rows_16871"] = len(src) == 16871
    checks["topic_rows_13_topics"] = topics.topic.nunique() == 13 and len(topics) > 50000
    checks["evidence_240"] = len(ev) == 240
    checks["audit_60"] = len(audit) == 60 and audit.term.nunique() == 60
    checks["all_interval_ordered"] = bool((raw.ci_low <= raw.delta).all() and (raw.delta <= raw.ci_high).all())
    checks["source_interval_ordered"] = bool((src.ci_low <= src.delta).all() and (src.delta <= src.ci_high).all())
    checks["all_probability_range"] = bool(raw.q_BH.between(0, 1).all() and raw.prev_C.between(0, 1).all())
    acc = json.loads((E5 / "E5_验收.json").read_text(encoding="utf-8"))
    checks["e5_acceptance_all_passed"] = acc["all_passed"] is True
    checks["figures_exist"] = all((ROOT / p).exists() and (ROOT / p).stat().st_size > 10000 for p in [
        "E5_正式分析与交付/图1_原始Top词审计.png",
        "E4_构成敏感性/图2_来源与时间敏感性.png",
        "E5_正式分析与交付/图3_来源平衡稳健示例词.png",
    ])
    for p in ("README.md", "报告.md"):
        txt = (ROOT / p).read_text(encoding="utf-8")
        checks[f"{p}_no_replacement_char"] = "\ufffd" not in txt
    (ROOT / "验收汇总.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    if not all(checks.values()):
        raise AssertionError(checks)
    # Manifest of results/code/docs.  The 1.7 GB regenerable cache is listed
    # separately with sizes only, not hashed, to keep this check fast.
    rows = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel == "产物清单_SHA256.csv" or rel.startswith("cache/") or rel.startswith("__pycache__/") or rel.endswith(".log"):
            continue
        rows.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256(p)})
    pd.DataFrame(rows).to_csv(ROOT / "产物清单_SHA256.csv", index=False, encoding="utf-8-sig")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    print("manifest files", len(rows))


if __name__ == "__main__":
    main()
