"""Download the project's exact published data snapshot and restore original paths.

Usage: python scripts/download_release_data.py [--dataset all|course|reddit-2024|arctic]
Uses only Python's standard library. Course/reference files remain separate.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "data/releases/data-2026-12-15/manifest.json"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def matches(path, item):
    return path.is_file() and path.stat().st_size == item["bytes"] and sha256(path) == item["sha256"]


def download(item, cache):
    archive = cache / item["asset_name"]
    if matches(archive, item):
        return archive
    partial = archive.with_suffix(archive.suffix + ".part")
    for attempt in range(4):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            if offset > item["bytes"]:
                partial.unlink()
                offset = 0
            if offset < item["bytes"]:
                headers = {"User-Agent": "reddit-politics-viz-data-download/1.0"}
                if offset:
                    headers["Range"] = f"bytes={offset}-"
                request = urllib.request.Request(item["download_url"], headers=headers)
                with urllib.request.urlopen(request, timeout=120) as response:
                    if response.status == 200:
                        offset = 0
                    elif response.status != 206 or not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                        raise ValueError("Unexpected partial download response")
                    last = time.monotonic()
                    with partial.open("ab" if offset else "wb") as target:
                        for chunk in iter(lambda: response.read(1024 * 1024), b""):
                            target.write(chunk)
                            offset += len(chunk)
                            if time.monotonic() - last >= 15:
                                print(f"DOWNLOAD {item['asset_name']}: {offset / 1e6:.1f}/{item['bytes'] / 1e6:.1f} MB", flush=True)
                                last = time.monotonic()
            if not matches(partial, item):
                partial.unlink(missing_ok=True)
                raise ValueError("Release archive size or SHA-256 mismatch")
            partial.replace(archive)
            return archive
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def restore(item, archive, output_root, overwrite=False):
    expected = {artifact["path"]: artifact for artifact in item["artifacts"]}
    allowed = "data/course/" if item["source_role"] == "course_primary" else "data/supplementary/"
    with zipfile.ZipFile(archive) as source:
        if set(source.namelist()) != set(expected) or len(source.namelist()) != len(expected):
            raise ValueError("Unexpected files in release archive")
        for name, artifact in expected.items():
            path = (output_root / name).resolve()
            if not path.is_relative_to(output_root) or not name.startswith(allowed):
                raise ValueError(f"Archive file crosses source boundary: {name}")
            if matches(path, artifact):
                print("ALREADY VERIFIED", name, flush=True)
                continue
            if path.exists() and not overwrite:
                raise FileExistsError(f"Existing file differs: {name}; inspect it before using --overwrite")
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(path.suffix + ".part")
            with source.open(name) as incoming, temporary.open("wb") as target:
                shutil.copyfileobj(incoming, target, 4 * 1024 * 1024)
            if not matches(temporary, artifact):
                temporary.unlink(missing_ok=True)
                raise ValueError(f"Extracted data SHA-256 mismatch: {name}")
            temporary.replace(path)
            print("RESTORED", name, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=["all", "course", "reddit-2024", "arctic"], default="all")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".data-release/downloads")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    metadata = json.loads(args.manifest.read_text())
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    output_root = args.output_root.resolve()
    for package in metadata["packages"]:
        if args.dataset not in ["all", package["package_id"]]:
            continue
        local_cache = args.cache_dir / package["asset_name"]
        if all(matches(output_root / item["path"], item) for item in package["artifacts"]):
            print("DATASET ALREADY VERIFIED", package["package_id"], flush=True)
            continue
        archive = local_cache if matches(local_cache, package) else download(package, args.cache_dir)
        restore(package, archive, output_root, args.overwrite)
    print("Selected release data restored and verified.", flush=True)


if __name__ == "__main__":
    main()
