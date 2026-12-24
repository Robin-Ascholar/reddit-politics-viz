"""Verified inputs and atomic publication for derived, source-separated packages."""

from contextlib import contextmanager
from pathlib import Path
import shutil
import tempfile

import pyarrow.parquet as pq

from .common import file_hash, inside, load_json, save_json, verified_input


def verify_inventory(directory):
    directory = Path(directory).resolve()
    manifest = load_json(directory / "manifest.json")
    names = set()
    for item in manifest["artifacts"]:
        name = item["path"]
        if name in names or Path(name).name != name:
            raise ValueError("Duplicate or nonlocal artifact")
        names.add(name)
        path = inside(directory, name)
        if not path.is_file() or path.stat().st_size != item["bytes"] or file_hash(path) != item["sha256"]:
            raise ValueError(f"Artifact hash/size mismatch: {path}")
        if path.suffix == ".parquet" and pq.ParquetFile(path).metadata.num_rows != item["rows"]:
            raise ValueError(f"Artifact row count mismatch: {path}")
    actual = {path.name for path in directory.iterdir() if path.name != "manifest.json"}
    if actual != names:
        raise ValueError("Package contains missing or unregistered artifacts")
    return manifest


def verify_parent(directory, root, verify_raw=True):
    manifest = verify_inventory(directory)
    if verify_raw:
        for item in manifest["inputs"]:
            verified_input(root, item)
        for item in manifest["parent_manifests"]:
            if file_hash(inside(root, item["path"])) != item["sha256"]:
                raise ValueError("Canonical parent manifest changed")
    return manifest


@contextmanager
def atomic_directory(destination, overwrite=False):
    destination = Path(destination).resolve()
    if destination.exists() and not overwrite:
        raise FileExistsError(f"Output exists: {destination}; use --overwrite after inspecting it")
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="." + destination.name + "-", dir=destination.parent))
    backup = destination.with_name(destination.name + ".previous")
    try:
        yield stage
        if backup.exists():
            raise FileExistsError(f"Unresolved previous output: {backup}")
        if destination.exists():
            destination.rename(backup)
        try:
            stage.rename(destination)
        except BaseException:
            if backup.exists():
                backup.rename(destination)
            raise
        if backup.exists():
            shutil.rmtree(backup)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def inventory_manifest(stage, **metadata):
    artifacts = []
    for path in sorted(Path(stage).iterdir()):
        if path.name == "manifest.json":
            continue
        item = dict(path=path.name, bytes=path.stat().st_size, sha256=file_hash(path))
        if path.suffix == ".parquet":
            item["rows"] = pq.ParquetFile(path).metadata.num_rows
        artifacts.append(item)
    save_json(Path(stage) / "manifest.json", dict(schema_version=1, artifacts=artifacts, **metadata))


def rows(path, columns=None, batch_size=256):
    for batch in pq.ParquetFile(path).iter_batches(batch_size=batch_size, columns=columns):
        yield from batch.to_pylist()
