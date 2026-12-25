"""Package both A7 point sets for the static frontend. Run before staging."""
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src/frontend/public/data/a7"


def main():
    pending = []
    hashes = None
    for method in ("pca", "umap"):
        folder = ROOT / method
        src = folder / "a7_news_points.json"
        dst = folder / (src.name + ".gz")
        manifest = folder / "a7_manifest.json"
        meta = json.loads(manifest.read_bytes())
        raw = src.read_bytes() if src.exists() else gzip.decompress(dst.read_bytes())
        data = json.loads(raw)
        ids = {p["bodyHash"] for p in data["points"]}
        if (data["projection"] != method or data["source"] != "index"
                or not ids or len(ids) != len(data["points"])
                or len(ids) != data["count"]
                or len(ids) != meta["qualityChecks"]["metrics"]["points"]
                or (hashes is not None and ids != hashes)):
            raise ValueError(f"Inconsistent A7 points: {method}")
        hashes = ids
        if src.name not in meta["files"] and dst.name not in meta["files"]:
            raise ValueError(f"Missing file entry: {manifest}")
        if dst.exists() and gzip.decompress(dst.read_bytes()) != raw:
            raise ValueError(f"Different data already exists: {dst}")
        if not dst.exists():
            dst.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
        if gzip.decompress(dst.read_bytes()) != raw:
            raise ValueError(f"Verification failed: {dst}")
        print(f"{method}: {len(ids)} points, {len(raw)} -> {dst.stat().st_size} bytes, verified")
        pending.append((src, dst, manifest))
    for src, dst, manifest in pending:
        old = manifest.read_bytes()
        new = old.replace(b'"a7_news_points.json"', b'"a7_news_points.json.gz"')
        if dst.name not in json.loads(new)["files"]:
            raise ValueError(f"Check manifest: {manifest}")
        if old != new:
            manifest.write_bytes(new)
    for src, _, _ in pending:
        src.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
