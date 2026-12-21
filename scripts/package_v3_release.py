"""Package all V3 counts and AI-assisted annotation artifacts for GitHub Releases.

No credentials or network writes. Large ZIPs remain outside normal Git history.
Run in the repository root with: python scripts/package_v3_release.py
"""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analysis.verify_lexical import verify
from src.preprocessing.common import file_hash, load_json, save_json
from src.preprocessing.derived import verify_inventory

TAG = "v3-lexical-2026-12-21"
URL = "https://github.com/Robin-Ascholar/reddit-politics-viz/releases"


def archive(path, entries, source_commit, description):
    names = [name for name, _ in entries]
    if len(names) != len(set(names)) or "bundle_manifest.json" in names or "README.md" in names:
        raise ValueError("Duplicate archive entries")
    manifest = dict(schema_version=1, status="exploratory_pending_analysis_confirmation", source_commit=source_commit,
                    files=[dict(path=name, bytes=file.stat().st_size, sha256=file_hash(file)) for name, file in entries])
    with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=6) as bundle:
        for name, file in entries:
            entry = ZipInfo(name, date_time=(2026, 12, 21, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            bundle.writestr(entry, file.read_bytes())
        for name, value in [("bundle_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"), ("README.md", description)]:
            entry = ZipInfo(name, date_time=(2026, 12, 21, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            bundle.writestr(entry, value.encode())
    with ZipFile(path) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("ZIP integrity failed")
        for item in manifest["files"]:
            value = bundle.read(item["path"])
            if len(value) != item["bytes"] or hashlib.sha256(value).hexdigest() != item["sha256"]:
                raise ValueError("Packaged size/hash mismatch")
    return dict(asset_name=path.name, bytes=path.stat().st_size, sha256=file_hash(path),
                download_url=f"{URL}/download/{TAG}/{path.name}", files=len(entries))


def main():
    verify(ROOT)
    source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    output = ROOT / ".data-release/handoff"
    output.mkdir(parents=True, exist_ok=True)
    packages = []
    source_files = [p for p in (ROOT / "data/exports/v3").iterdir() if p.is_file()]
    source_files += list((ROOT / "src/analysis/resources").glob("*"))
    source_files += [ROOT / name for name in ["src/analysis/lexical.py", "src/analysis/lexical_diagnostics.py", "src/analysis/verify_lexical.py",
                    "src/analysis/lexical_report.py", "tests/test_lexical.py", "scripts/package_v3_release.py", "docs/v3-lexical-handoff.md",
                    "reports/V3差异词统计与交接.md", "reports/figures/v3/weighted-log-odds.svg", "reports/figures/v3/sensitivity.svg"]]
    packages.append(archive(output / "v3-lexical-trial-2026-12-21.zip", [(str(p.relative_to(ROOT)), p) for p in sorted(source_files)], source_commit,
                            "# V3 真实词汇试算交付\n\n先读 docs/v3-lexical-handoff.md 和 reports/V3差异词统计与交接.md。\n本包含小型聚合、图表、代码及配置。先验和 S3 待分析组确认，人工上下文核验待完成。\n复现需要同版本原仓库及 analysis_ready/course 输入；完整计数另见 full-counts ZIP。\n"))
    counts_files = []
    for directory in [ROOT / "data/processed/lexical/course", ROOT / "data/processed/lexical/diagnostics"]:
        verify_inventory(directory)
        counts_files.extend(p for p in directory.iterdir() if p.is_file())
    packages.append(archive(output / "v3-lexical-full-counts-2026-12-21.zip", [(str(p.relative_to(ROOT)), p) for p in sorted(counts_files)], source_commit,
                            "# V3 完整计数与诊断\n\n包含完整词频 Parquet、全部评分 CSV、样本成员、质量警报、最高贡献正文片段及压力测试。\n按 data/ 路径放回同版本仓库后可运行 python -m src.analysis.verify_lexical。\n片段仅为 AI 辅助待核验材料，不是人工验收结果。模型正文输入另见 preprocess-2026-12-20-v1.2 Release。\n"))
    audit_path = ROOT / "reports/annotation/B-ai-assisted-audit.json"
    audit = load_json(audit_path)
    annotation = ROOT / "主题发现人工标注交付包"
    backup = ROOT / ".data-release/annotation-b-2026-12-21/B.original.csv"
    for path, expected in [(annotation / "A.csv", audit["input_A_sha256"]), (annotation / "B.csv", audit["output_B_sha256"]), (backup, audit["input_B_sha256"])]:
        if file_hash(path) != expected:
            raise ValueError("Annotation changed since audited version; review before packaging")
    entries = [(str(p.relative_to(ROOT)), p) for p in sorted(annotation.iterdir()) if p.is_file()]
    entries += [(str(audit_path.relative_to(ROOT)), audit_path), ("annotation_originals/B.original.csv", backup)]
    packages.append(archive(output / "topic-annotation-ai-assisted-2026-12-21.zip", entries, source_commit,
                            "# 主题标注材料\n\nB 为 AI 辅助填写的 60 行初稿，不能作为独立人工一致性验证；本人复核待完成。A 保持原始未填写版本。\n包含主题表、原说明、AI 逐行依据、校验记录与原始空白 B 备份。\n"))
    directory = ROOT / "data/releases" / TAG
    directory.mkdir(parents=True, exist_ok=True)
    old = load_json(ROOT / "data/releases/preprocess-2026-12-20-v1.2/manifest.json")
    manifest = dict(schema_version=1, tag=TAG, status="exploratory_pending_analysis_confirmation", source_commit=source_commit,
                    release_url=f"{URL}/tag/{TAG}", packages=packages,
                    existing_model_input_release=f"{URL}/tag/preprocess-2026-12-20-v1.2",
                    existing_model_input_packages=old["packages"], existing_raw_data_release=f"{URL}/tag/data-2026-12-15",
                    notes="All newly generated V3 count caches are included. Source code and annotations are also committed to preprocess/data-pipeline. No environment, credentials or transfer logs are distributed.")
    save_json(directory / "manifest.json", manifest)
    (directory / "SHA256SUMS").write_text("".join(f"{p['sha256']}  {p['asset_name']}\n" for p in packages), encoding="utf-8")
    for item in packages:
        print("PACKAGED", item["asset_name"], item["bytes"], "bytes", item["files"], "files")
    print("RELEASE MANIFEST", directory / "manifest.json")


if __name__ == "__main__":
    main()
