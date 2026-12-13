"""Download the course-specified Reddit Ideology Database v1 without altering it.

Usage: python src/collection/download_course.py
Only the Python standard library is required. Downloads resume and are SHA-256 checked.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "data" / "course" / "raw" / "reddit_ideology_v1"
DATASET = "2tdr9sjd83"
VERSION = 1
BASE = f"https://data.mendeley.com/public-api/datasets/{DATASET}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Referer": f"https://data.mendeley.com/datasets/{DATASET}/{VERSION}",
    "Accept": "application/vnd.mendeley-public-dataset.1+json",
}
FOLDERS = {
    "All articles": "all_articles",
    "Class balanced articles": "class_balanced",
    "Annotated articles": "annotated",
}


def get_json(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as response:
                return json.load(response)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(path, item):
    return (path.exists() and path.stat().st_size == item["bytes"]
            and sha256(path) == item["sha256"])


def download_large(item):
    """Fetch missing byte ranges in parallel; retain interrupted range downloads."""
    path = ROOT / item["path"]
    prefix = path.with_suffix(path.suffix + ".part")
    plan_path = path.with_suffix(path.suffix + ".ranges.json")
    if plan_path.exists():
        plan = json.loads(plan_path.read_text())
    else:
        offset = prefix.stat().st_size if prefix.exists() else 0
        remaining = item["bytes"] - offset
        block = max(1, (remaining + 5) // 6)
        plan = {"prefix_bytes": offset, "ranges": [
            [start, min(start + block, item["bytes"]) - 1]
            for start in range(offset, item["bytes"], block)
        ]}
        save_json(plan_path, plan)

    def fetch_range(pair):
        start, end = pair
        part = path.with_suffix(f".json.range-{start}")
        expected = end - start + 1
        for attempt in range(5):
            try:
                offset = part.stat().st_size if part.exists() else 0
                if offset > expected:
                    part.unlink()
                    offset = 0
                if offset == expected:
                    return part
                headers = dict(HEADERS)
                headers["Range"] = f"bytes={start + offset}-{end}"
                headers["Accept"] = "*/*"
                request = urllib.request.Request(item["download_url"] + "?download=1", headers=headers)
                with urllib.request.urlopen(request, timeout=120) as response:
                    expected_range = f"bytes {start + offset}-{end}/{item['bytes']}"
                    if response.status != 206 or response.headers.get("Content-Range") != expected_range:
                        raise ValueError("Unexpected byte-range response")
                    last_report = time.monotonic()
                    with part.open("ab") as target:
                        for chunk in iter(lambda: response.read(1024 * 1024), b""):
                            target.write(chunk)
                            offset += len(chunk)
                            if time.monotonic() - last_report >= 20:
                                print(f"RANGE {start}: {offset / 1e6:.1f}/{expected / 1e6:.1f} MB", flush=True)
                                last_report = time.monotonic()
                if part.stat().st_size != expected:
                    raise ValueError("Incomplete byte range")
                return part
            except Exception as error:
                print("RANGE RETRY", start, type(error).__name__, flush=True)
                if attempt == 4:
                    raise
                time.sleep(2 ** attempt)

    with ThreadPoolExecutor(max_workers=6) as pool:
        parts = list(pool.map(fetch_range, plan["ranges"]))
    assembled = path.with_suffix(".json.assembled")
    with assembled.open("wb") as target:
        if plan["prefix_bytes"]:
            with prefix.open("rb") as source:
                remaining = plan["prefix_bytes"]
                while remaining:
                    chunk = source.read(min(4 * 1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("Incomplete retained prefix")
                    target.write(chunk)
                    remaining -= len(chunk)
        for part in parts:
            with part.open("rb") as source:
                for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
                    target.write(chunk)
    if not verify(assembled, item):
        raise ValueError("Assembled file SHA-256 mismatch")
    assembled.replace(path)
    for temporary in [prefix, plan_path, *parts]:
        temporary.unlink(missing_ok=True)
    print("SAVED", item["path"], item["bytes"], "SHA-256 OK", flush=True)


def download(item):
    path = ROOT / item["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if verify(path, item):
        print("VERIFIED", item["path"], flush=True)
        return
    if item["bytes"] >= 1024 ** 3:
        download_large(item)
        return
    partial = path.with_suffix(path.suffix + ".part")
    for attempt in range(5):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            if offset > item["bytes"]:
                partial.unlink()
                offset = 0
            if offset < item["bytes"]:
                headers = dict(HEADERS)
                headers["Accept"] = "*/*"
                if offset:
                    headers["Range"] = f"bytes={offset}-"
                request = urllib.request.Request(item["download_url"] + "?download=1", headers=headers)
                with urllib.request.urlopen(request, timeout=120) as response:
                    if offset and response.status == 206:
                        if not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                            raise ValueError("Server resumed from an unexpected offset")
                    elif response.status == 200:
                        offset = 0
                    else:
                        raise ValueError(f"Unexpected HTTP status {response.status}")
                    mode = "ab" if offset else "wb"
                    last_report = time.monotonic()
                    with partial.open(mode) as target:
                        for chunk in iter(lambda: response.read(1024 * 1024), b""):
                            target.write(chunk)
                            offset += len(chunk)
                            if time.monotonic() - last_report >= 15:
                                print(f"PROGRESS {item['path']}: {offset / 1e6:.1f}/{item['bytes'] / 1e6:.1f} MB", flush=True)
                                last_report = time.monotonic()
            if not verify(partial, item):
                partial.unlink(missing_ok=True)
                raise ValueError("Size or SHA-256 mismatch; restarting")
            partial.replace(path)
            print("SAVED", item["path"], item["bytes"], "SHA-256 OK", flush=True)
            return
        except Exception as error:
            print("RETRY", item["path"], type(error).__name__, str(error)[:120], flush=True)
            if attempt == 4:
                raise
            time.sleep(min(2 ** attempt, 8))


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    snapshot = get_json(BASE + f"/snapshot/{VERSION}")
    folders = get_json(BASE + f"/folders/{VERSION}")
    save_json(DEST / "dataset_metadata.json", snapshot)
    save_json(DEST / "folders_metadata.json", folders)
    items = []
    listings = []
    for folder in folders:
        query = urllib.parse.urlencode({"folder_id": folder["id"], "version": VERSION, "$start": 0, "$limit": 1000})
        files = get_json(BASE + "/files?" + query)
        listings.append({"folder": folder, "files": files})
        for source in files:
            details = source["content_details"]
            items.append({
                "path": str((DEST / FOLDERS[folder["name"]] / source["filename"]).relative_to(ROOT)),
                "collection": folder["name"], "file_id": source["id"],
                "bytes": details["size"], "sha256": details["sha256_hash"],
                "download_url": details["download_url"],
            })
    save_json(DEST / "files_metadata.json", listings)
    # Identical files appear in raw and balanced collections. Keep both source paths,
    # but fetch their bytes only once; a hard link avoids duplicate storage.
    canonical = {}
    for item in items:
        digest = item["sha256"]
        if digest in canonical:
            item["identical_to"] = canonical[digest]["path"]
        else:
            canonical[digest] = item
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(download, sorted(canonical.values(), key=lambda item: item["bytes"])))
    for item in items:
        if "identical_to" in item:
            path = ROOT / item["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            if not verify(path, item):
                path.unlink(missing_ok=True)
                os.link(ROOT / item["identical_to"], path)
            print("IDENTICAL", item["path"], "=", item["identical_to"], flush=True)
    manifest = {
        "source_id": "course_reddit_ideology_v1", "source_role": "course_primary",
        "official_course_dataset": True, "platform": "Reddit",
        "dataset": "Reddit Ideology Database", "version": VERSION,
        "doi": "10.17632/2tdr9sjd83.1",
        "source_url": f"https://data.mendeley.com/datasets/{DATASET}/{VERSION}",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "license": "CC BY 4.0", "files": items,
        "unique_download_bytes": sum(item["bytes"] for item in canonical.values()),
        "all_checksums_verified": True,
    }
    save_json(DEST / "manifest.json", manifest)
    print("COMPLETE", manifest["unique_download_bytes"], "unique bytes", flush=True)


if __name__ == "__main__":
    main()
