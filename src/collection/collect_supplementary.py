"""Collect Reddit-only reference sources separately from the course corpus.

The 2024 election Parquet is downloaded in full at a pinned repository revision.
Arctic Shift requests are bounded schema/availability probes, not complete corpora.
Usage: python src/collection/collect_supplementary.py
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "data/supplementary"
HF_ID = "BinghamtonUniversity/2024-election-subreddit-threads-173k"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; VisualizationCourseDataInspection/1.0)"}
ARCTIC_BASE = "https://arctic-shift.photon-reddit.com"


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def get_bytes(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code not in [429, 500, 502, 503, 504] or attempt == 3:
                raise
            time.sleep(2 ** attempt)
        except (TimeoutError, urllib.error.URLError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(4 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def collect_hf():
    dest = DEST / "binghamton_2024_election"
    dest.mkdir(parents=True, exist_ok=True)
    previous_manifest = dest / "manifest.json"
    pinned_revision = json.loads(previous_manifest.read_text())["revision"] if previous_manifest.exists() else None
    metadata_url = f"https://huggingface.co/api/datasets/{HF_ID}" + (f"/revision/{pinned_revision}" if pinned_revision else "")
    metadata = json.loads(get_bytes(metadata_url))
    revision = metadata["sha"]
    listings_url = f"https://huggingface.co/api/datasets/{HF_ID}/tree/{revision}?recursive=true&expand=false"
    listing = json.loads(get_bytes(listings_url))
    save_json(dest / "dataset_metadata.json", metadata)
    save_json(dest / "files_metadata.json", listing)
    card = get_bytes(f"https://huggingface.co/datasets/{HF_ID}/resolve/{revision}/README.md")
    (dest / "DATASET_CARD.md").write_bytes(card)
    files = []
    for item in listing:
        if not item["path"].endswith(".parquet"):
            continue
        path = dest / "raw" / Path(item["path"]).name
        path.parent.mkdir(parents=True, exist_ok=True)
        expected_hash = item["lfs"]["oid"]
        url = f"https://huggingface.co/datasets/{HF_ID}/resolve/{revision}/{item['path']}?download=true"
        if not (path.exists() and path.stat().st_size == item["size"] and digest(path) == expected_hash):
            partial = path.with_suffix(".parquet.part")
            for attempt in range(4):
                try:
                    offset = partial.stat().st_size if partial.exists() else 0
                    headers = dict(HEADERS)
                    if offset:
                        headers["Range"] = f"bytes={offset}-"
                    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as response:
                        if response.status == 200:
                            offset = 0
                        elif response.status != 206 or not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                            raise ValueError("Unexpected download response")
                        last = time.monotonic()
                        with partial.open("ab" if offset else "wb") as target:
                            for chunk in iter(lambda: response.read(1024 * 1024), b""):
                                target.write(chunk)
                                offset += len(chunk)
                                if time.monotonic() - last >= 15:
                                    print(f"HF PROGRESS {offset / 1e6:.1f}/{item['size'] / 1e6:.1f} MB", flush=True)
                                    last = time.monotonic()
                    if partial.stat().st_size != item["size"] or digest(partial) != expected_hash:
                        partial.unlink(missing_ok=True)
                        raise ValueError("File size or SHA-256 mismatch")
                    partial.replace(path)
                    break
                except Exception as error:
                    print("HF RETRY", type(error).__name__, flush=True)
                    if attempt == 3:
                        raise
                    time.sleep(2 ** attempt)
        files.append({"path": str(path.relative_to(ROOT)), "repository_path": item["path"],
                      "source_url": url, "bytes": item["size"], "sha256": expected_hash,
                      "checksum_verified": True})
        print("HF SAVED", path.name, item["size"], "SHA-256 OK", flush=True)
    manifest = {
        "source_id": "supplementary_binghamton_2024_election", "platform": "Reddit",
        "source_role": "supplementary_reference", "official_course_dataset": False,
        "source_url": f"https://huggingface.co/datasets/{HF_ID}", "revision": revision,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "download_scope": "All Parquet data files at the pinned revision; not a census of Reddit",
        "provider_claimed_period": "July 2024–November 2024 (about one week after the US election)",
        "files": files,
    }
    save_json(dest / "manifest.json", manifest)
    return manifest


def collect_arctic():
    dest = DEST / "arctic_shift_probes"
    (dest / "raw").mkdir(parents=True, exist_ok=True)
    docs = {
        "API_README.md": "https://raw.githubusercontent.com/ArthurHeitmann/arctic_shift/master/api/README.md",
        "DOWNLOAD_LINKS.md": "https://raw.githubusercontent.com/ArthurHeitmann/arctic_shift/master/download_links.md",
    }
    for filename, url in docs.items():
        (dest / filename).write_bytes(get_bytes(url))
    queries = []
    # Exact same two source communities as the course corpus, with newer windows.
    for label, after, before in [("2025_01", "2025-01-01", "2025-02-01"), ("2026_10", "2026-10-01", "2026-11-01")]:
        for community in ["Liberal", "Conservative"]:
            for kind in ["posts", "comments"]:
                params = {"subreddit": community, "after": after, "before": before,
                          "limit": 100, "sort": "asc"}
                url = ARCTIC_BASE + f"/api/{kind}/search?" + urllib.parse.urlencode(params)
                filename = f"{label}_{community}_{kind}.json"
                path = dest / "raw" / filename
                item = {"query": params, "kind": kind, "source_url": url,
                        "path": str(path.relative_to(ROOT)), "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                        "sampling": "First up to 100 archived records sorted ascending within the time window; not random or complete"}
                if path.exists():
                    existing = json.loads(path.read_text())
                    item.update(status="downloaded", records=len(existing["data"]), bytes=path.stat().st_size, sha256=digest(path))
                    queries.append(item)
                    print("ARCTIC RETAINED", filename, item["records"], flush=True)
                    continue
                try:
                    content = get_bytes(url)
                    data = json.loads(content)
                    if not isinstance(data.get("data"), list):
                        raise ValueError("Unexpected API payload")
                    path.write_bytes(content)
                    item.update(status="downloaded", records=len(data["data"]), bytes=len(content), sha256=digest(path))
                    print("ARCTIC SAVED", filename, item["records"], flush=True)
                except urllib.error.HTTPError as error:
                    message = error.read().decode("utf-8", errors="replace")[:2000]
                    item.update(status="failed", http_status=error.code, error_body=message)
                    print("ARCTIC FAILED", filename, error.code, message[:200], flush=True)
                    if error.code == 422 and "Timeout" in message:
                        # Retain the failed full-month request, and make one smaller,
                        # separately identified probe rather than treating it as no data.
                        time.sleep(4)
                        fallback = {**params, "before": after[:8] + "02", "limit": 25, "sort": "desc"}
                        fallback_url = ARCTIC_BASE + f"/api/{kind}/search?" + urllib.parse.urlencode(fallback)
                        fallback_path = path.with_name(path.stem + "_fallback_day1.json")
                        extra = {"query": fallback, "kind": kind, "source_url": fallback_url,
                                 "path": str(fallback_path.relative_to(ROOT)),
                                 "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                                 "sampling": "Up to 25 latest archived records in the first UTC day of the requested month; not random or complete",
                                 "fallback_for": item["path"]}
                        try:
                            content = get_bytes(fallback_url)
                            data = json.loads(content)
                            if not isinstance(data.get("data"), list):
                                raise ValueError("Unexpected API payload")
                            fallback_path.write_bytes(content)
                            extra.update(status="downloaded", records=len(data["data"]), bytes=len(content), sha256=digest(fallback_path))
                            print("ARCTIC FALLBACK SAVED", fallback_path.name, extra["records"], flush=True)
                        except urllib.error.HTTPError as fallback_error:
                            extra.update(status="failed", http_status=fallback_error.code,
                                         error_body=fallback_error.read().decode("utf-8", errors="replace")[:2000])
                        except Exception as fallback_error:
                            extra.update(status="failed", error=str(fallback_error)[:500])
                        queries.append(extra)
                except Exception as error:
                    item.update(status="failed", error=str(error)[:500])
                    print("ARCTIC FAILED", filename, type(error).__name__, flush=True)
                queries.append(item)
    manifest = {
        "source_id": "supplementary_arctic_shift_probes", "platform": "Reddit",
        "source_role": "supplementary_reference", "official_course_dataset": False,
        "source_url": "https://github.com/ArthurHeitmann/arctic_shift",
        "download_scope": "Bounded availability/schema probes only; failed queries are retained as failures",
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(), "queries": queries,
    }
    save_json(dest / "manifest.json", manifest)
    return manifest


def main():
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {"binghamton_2024_election": pool.submit(collect_hf), "arctic_shift_probes": pool.submit(collect_arctic)}
        results = {name: job.result() for name, job in jobs.items()}
    save_json(DEST / "source_catalog.json", {
        "source_role": "supplementary_reference", "official_course_dataset": False,
        "must_not_merge_with_course_corpus": True,
        "sources": [{"source_id": value["source_id"], "source_url": value["source_url"],
                     "manifest": f"data/supplementary/{name}/manifest.json"} for name, value in results.items()],
    })
    print("SUPPLEMENTARY COLLECTION COMPLETE", flush=True)


if __name__ == "__main__":
    main()
