"""Check repository packaging and provenance without downloading large datasets.

Usage: python scripts/check_repository.py [--require-data]
The optional flag verifies the registered local data artifacts against their hashes.
"""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def repository_files():
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, stdout=subprocess.PIPE,
    )
    return sorted({Path(name) for name in result.stdout.decode().split("\0") if name})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-data", action="store_true")
    args = parser.parse_args()
    errors = []
    files = repository_files()
    for relative in files:
        path = ROOT / relative
        if not path.is_file():
            errors.append(f"Missing repository file: {relative}")
            continue
        if path.stat().st_size > 5 * 1024 * 1024:
            errors.append(f"Large file should be provided through a download script: {relative}")
        if path.suffix == ".py":
            try:
                ast.parse(path.read_text(encoding="utf-8"), filename=str(relative))
            except SyntaxError as error:
                errors.append(f"Python syntax: {relative}: {error}")
        if path.suffix == ".json":
            try:
                json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, UnicodeError) as error:
                errors.append(f"Invalid JSON: {relative}: {error}")

    registry = json.loads((ROOT / "data/registry.json").read_text(encoding="utf-8"))
    seen_ids = set()
    data_files = []
    for source in registry["sources"]:
        source_id = source["source_id"]
        if source_id in seen_ids:
            errors.append(f"Duplicate source_id: {source_id}")
        seen_ids.add(source_id)
        role = source["source_role"]
        expected_root = "data/course/" if role == "course_primary" else "data/supplementary/"
        if role not in ["course_primary", "supplementary_reference"]:
            errors.append(f"Unknown source_role: {source_id}")
        if source["platform"] != "Reddit" or not source["manifest"].startswith(expected_root):
            errors.append(f"Platform or source-directory mismatch: {source_id}")
        manifest_path = ROOT / source["manifest"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for key in ["source_id", "source_role", "official_course_dataset", "platform"]:
            if manifest.get(key) != source[key]:
                errors.append(f"Registry/manifest mismatch: {source_id}: {key}")
        if source["official_course_dataset"] != (role == "course_primary"):
            errors.append(f"Course designation mismatch: {source_id}")
        for parent in source.get("parent_source_ids", []):
            if parent not in {item["source_id"] for item in registry["sources"]}:
                errors.append(f"Unknown parent source: {parent}")
        artifacts = list(manifest.get("files", []))
        artifacts += [item for item in manifest.get("queries", []) if item.get("status") == "downloaded"]
        if "path" in manifest:
            artifacts.append(manifest)
        for item in artifacts:
            relative = item["path"]
            resolved = (ROOT / relative).resolve()
            if not resolved.is_relative_to(ROOT) or not relative.startswith(expected_root):
                errors.append(f"Artifact crosses source directory: {relative}")
            if not re.fullmatch(r"[a-f0-9]{64}", item.get("sha256", "")):
                errors.append(f"Missing SHA-256: {relative}")
            data_files.append(item)

    external_docs = {"DATASET_CARD.md", "API_README.md", "DOWNLOAD_LINKS.md"}
    link_count = 0
    for relative in files:
        path = ROOT / relative
        if path.suffix != ".md" or path.name in external_docs:
            continue
        for url in re.findall(r"\]\(([^)\n]+)\)", path.read_text(encoding="utf-8")):
            if url.startswith(("https:", "http:", "mailto:", "#")):
                continue
            target = (path.parent / unquote(urlsplit(url).path)).resolve()
            link_count += 1
            if not target.exists():
                errors.append(f"Broken local Markdown link: {relative}: {url}")
            elif target.is_relative_to(ROOT) and target.is_file() and target.relative_to(ROOT) not in files:
                errors.append(f"Link points to download-only file; document its path as code instead: {relative}: {url}")

    checked_data = 0
    if args.require_data:
        verified = set()
        for item in data_files:
            path = ROOT / item["path"]
            if not path.is_file():
                errors.append(f"Data not downloaded: {item['path']}")
                continue
            if path.stat().st_size != item["bytes"]:
                errors.append(f"Data size mismatch: {item['path']}")
                continue
            identity = (path.stat().st_dev, path.stat().st_ino, item["sha256"])
            if identity not in verified:
                digest = hashlib.sha256()
                with path.open("rb") as source:
                    for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
                        digest.update(chunk)
                if digest.hexdigest() != item["sha256"]:
                    errors.append(f"Data SHA-256 mismatch: {item['path']}")
                verified.add(identity)
            checked_data += 1

    if errors:
        print("Repository check failed:")
        for error in errors:
            print("-", error)
        raise SystemExit(1)
    print(f"PASS: {len(files)} repository files, {len(seen_ids)} separated sources, {link_count} local links")
    if args.require_data:
        print(f"PASS: {checked_data} local data artifacts verified by size and SHA-256")


if __name__ == "__main__":
    main()
