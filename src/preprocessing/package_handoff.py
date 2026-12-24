"""Create local, source-separated handoff ZIPs; does not publish or push files."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

import pyarrow.parquet as pq

from .common import ROOT, Sink, file_hash, load_json, run_cli
from .derived import rows, verify_inventory
from .prepare_analysis import PACKAGES, READY_VERSION

ATTRIBUTES = ["source_id", "source_role", "record_id", "record_type", "native_id", "author", "subreddit",
              "created_utc", "date_utc", "url", "num_upvotes", "num_comments", "score", "source_file",
              "source_sha256", "source_row", "quality_flags", "is_time_eligible"]


def verify_archive(path, manifest_name):
    with zipfile.ZipFile(path) as archive:
        metadata = json.loads(archive.read(manifest_name))
        if len(archive.namelist()) != len(metadata["members"]) + 1 or set(archive.namelist()) != {manifest_name, *[item["path"] for item in metadata["members"]]}:
            raise ValueError("Unexpected bundle members")
        for item in metadata["members"]:
            with archive.open(item["path"]) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if archive.getinfo(item["path"]).file_size != item["bytes"] or digest != item["sha256"]:
                raise ValueError("Bundle member size/hash mismatch")
    return metadata


def package(root, key, output_dir, overwrite=False):
    root, output_dir = Path(root).resolve(), Path(output_dir).resolve()
    ready = root / "data/processed/analysis_ready" / key
    manifest = verify_inventory(ready)
    if manifest.get("pipeline_version") != READY_VERSION:
        raise ValueError("Prepared input version differs from this code; rebuild the derived layer")
    canonical = root / "data/processed" / PACKAGES[key]
    parent = verify_inventory(canonical)
    if file_hash(canonical / "manifest.json") != manifest["parent_package"]["manifest_sha256"]:
        raise ValueError("Canonical package does not match prepared inputs")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / (key + "-analysis-handoff-v" + READY_VERSION.rsplit(".", 1)[0] + ".zip")
    if output.exists() and not overwrite:
        raise FileExistsError(f"Bundle exists: {output}; use --overwrite")
    archive_base = "data/processed/analysis_handoff/" + key + "/"
    with tempfile.TemporaryDirectory(prefix="reddit-handoff-") as temporary:
        attributes = Path(temporary) / "observation_attributes.parquet"
        primary = "messages.parquet" if "messages.parquet" in parent["record_count"] else "records.parquet"
        schema = pq.ParquetFile(canonical / primary).schema_arrow
        import pyarrow as pa
        sink = Sink(attributes, pa.schema([schema.field(name) for name in ATTRIBUTES]))
        try:
            for row in rows(canonical / primary, ATTRIBUTES):
                sink.add(row)
        finally:
            sink.close()
        members = [(path, str(path.relative_to(root)), "prepared_model_input") for path in sorted(ready.iterdir())]
        members += [(attributes, archive_base + attributes.name, "source_observation_attributes"),
                    (canonical / "manifest.json", archive_base + "canonical_manifest.json", "provenance")]
        for name in ["paths.parquet", "path_messages.parquet", "posts.parquet", "comment_relations.parquet"]:
            if (canonical / name).exists():
                members.append((canonical / name, archive_base + name, "source_structure"))
        metadata = dict(schema_version=1, source_id=manifest["source_id"], source_role=manifest["source_role"],
                        analysis_ready_manifest_sha256=file_hash(ready / "manifest.json"),
                        note="Extract at repository root after pulling code. Original large raw/full-text packages remain available through the published source snapshot.",
                        members=[dict(path=name, bytes=path.stat().st_size, sha256=file_hash(path), role=role) for path, name, role in members])
        manifest_name = archive_base + "bundle_manifest.json"
        partial = output.with_suffix(".zip.part")
        try:
            with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
                for path, name, _ in members:
                    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                    info.external_attr = 0o644 << 16
                    with path.open("rb") as source, archive.open(info, "w", force_zip64=True) as target:
                        shutil.copyfileobj(source, target, 4 * 1024 * 1024)
                archive.writestr(zipfile.ZipInfo(manifest_name, (1980, 1, 1, 0, 0, 0)), json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2))
            verify_archive(partial, manifest_name)
            if file_hash(ready / "manifest.json") != metadata["analysis_ready_manifest_sha256"]:
                raise ValueError("Prepared package changed during packaging")
            partial.replace(output)
        finally:
            partial.unlink(missing_ok=True)
    print("PACKAGED", key, output.stat().st_size, "bytes", output, flush=True)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--source", choices=["all", *PACKAGES], default="all")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    output_dir = args.output_dir or args.root / ".data-release/handoff"
    paths = [package(args.root, key, output_dir, args.overwrite) for key in PACKAGES if args.source in {"all", key}]
    existing = sorted(output_dir.glob("*-analysis-handoff-v" + READY_VERSION.rsplit(".", 1)[0] + ".zip"))
    (output_dir / "SHA256SUMS").write_text("".join(f"{file_hash(path)}  {path.name}\n" for path in existing), encoding="utf-8")


if __name__ == "__main__":
    run_cli(main)
