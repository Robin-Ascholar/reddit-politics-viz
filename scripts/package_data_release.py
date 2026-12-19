"""Package the exact local data snapshot for GitHub Releases, separated by source.

Usage: python scripts/package_data_release.py --tag data-2026-12-15
Archives contain only registered data artifacts; original metadata stays in Git.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "Robin-Ascholar/reddit-politics-viz"


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", default="data-2026-12-15")
    args = parser.parse_args()
    if not args.tag or any(character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_." for character in args.tag):
        parser.error("Use a simple release tag without path separators")
    destination = ROOT / ".data-release" / args.tag
    destination.mkdir(parents=True, exist_ok=True)
    metadata_dir = ROOT / "data/releases" / args.tag
    metadata_dir.mkdir(parents=True, exist_ok=True)
    definitions = [
        ("course", "course_primary", "course-reddit-ideology-v1.zip", ["data/course/raw/reddit_ideology_v1/manifest.json"]),
        ("reddit-2024", "supplementary_reference", "supplementary-reddit-2024.zip", [
            "data/supplementary/binghamton_2024_election/manifest.json",
            "data/supplementary/binghamton_2024_election/qualified/manifest.json",
        ]),
        ("arctic", "supplementary_reference", "supplementary-reddit-2025-2026-samples.zip", ["data/supplementary/arctic_shift_probes/manifest.json"]),
    ]
    packages = []
    verified = set()
    for package_id, role, filename, manifests in definitions:
        artifacts = []
        source_ids = []
        for relative in manifests:
            manifest = json.loads((ROOT / relative).read_text())
            assert manifest["source_role"] == role
            source_ids.append(manifest["source_id"])
            items = list(manifest.get("files", []))
            items += [item for item in manifest.get("queries", []) if item.get("status") == "downloaded"]
            if "path" in manifest:
                items.append(manifest)
            for item in items:
                path = ROOT / item["path"]
                if not path.is_file() or path.stat().st_size != item["bytes"]:
                    raise ValueError(f"Missing or wrong-sized data artifact: {path}")
                identity = (path.stat().st_dev, path.stat().st_ino, item["sha256"])
                if identity not in verified:
                    if sha256(path) != item["sha256"]:
                        raise ValueError(f"Data SHA-256 mismatch: {path}")
                    verified.add(identity)
                artifacts.append({"path": item["path"], "bytes": item["bytes"], "sha256": item["sha256"]})
        archive = destination / filename
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True) as output:
            for item in artifacts:
                print("PACKING", package_id, item["path"], flush=True)
                output.write(ROOT / item["path"], arcname=item["path"])
        record = {
            "package_id": package_id, "source_role": role, "platform": "Reddit",
            "source_ids": source_ids, "parent_manifests": manifests,
            "asset_name": filename, "bytes": archive.stat().st_size, "sha256": sha256(archive),
            "download_url": f"https://github.com/{REPOSITORY}/releases/download/{args.tag}/{filename}",
            "artifacts": artifacts,
        }
        packages.append(record)
        print("PACKAGED", filename, record["bytes"], record["sha256"], flush=True)
    manifest = {
        "schema_version": 1, "release_tag": args.tag, "repository": REPOSITORY,
        "release_url": f"https://github.com/{REPOSITORY}/releases/tag/{args.tag}",
        "packaged_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_note": "Exact local snapshot collected on 2026-12-13. Publishing on 2026-12-15 does not change the records' time coverage.",
        "separation_policy": "Course data and reference data remain separate; subsets are not additional independent observations.",
        "packages": packages,
    }
    content = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    (metadata_dir / "manifest.json").write_text(content)
    (destination / "release-manifest.json").write_text(content)
    sums = "".join(f"{item['sha256']}  {item['asset_name']}\n" for item in packages)
    (metadata_dir / "SHA256SUMS").write_text(sums)
    (destination / "SHA256SUMS").write_text(sums)
    print("RELEASE PACKAGES READY", destination, flush=True)


if __name__ == "__main__":
    main()
