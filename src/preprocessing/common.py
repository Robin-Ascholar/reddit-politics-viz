"""Shared, offline preprocessing primitives. Raw inputs are always read-only."""

from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import html
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import unicodedata

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
VERSION = "1.0.0"
REMOVED = {"[deleted]", "[removed]"}
RECORD_UNITS = {
    "records.parquet": "source_record (article/post/comment; inspect record_type)",
    "documents.parquet": "cleaned_content_fingerprint",
    "text_sample.parquet": "sampled_source_article_record",
    "messages.parquet": "message_fingerprint_proxy",
    "paths.parquet": "serialized_conversation_path",
    "path_messages.parquet": "message_occurrence_in_path",
    "posts.parquet": "post_metadata_fingerprint_proxy",
    "record_occurrences.parquet": "query_record_occurrence",
    "comment_relations.parquet": "unique_comment_parent_resolution_attempt",
}
RECORD_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("source_role", pa.string()), ("platform", pa.string()),
    ("record_type", pa.string()), ("record_id", pa.string()), ("id_kind", pa.string()),
    ("native_id", pa.string()), ("source_file", pa.string()), ("source_sha256", pa.string()),
    ("source_row", pa.int64()), ("subreddit", pa.string()),
    ("created_utc", pa.int64()), ("date_utc", pa.string()), ("text_kind", pa.string()),
    ("url", pa.string()), ("text_raw", pa.string()), ("text", pa.string()),
    ("document_id", pa.string()), ("word_count", pa.int64()),
    ("author_raw", pa.string()), ("author", pa.string()),
    ("num_upvotes", pa.int64()), ("num_comments", pa.int64()), ("score", pa.int64()),
    ("quality_flags", pa.list_(pa.string())),
    ("is_text_eligible", pa.bool_()), ("is_time_eligible", pa.bool_()),
    ("metadata_json", pa.string()),
])
DOCUMENT_SCHEMA = pa.schema([
    ("source_id", pa.string()), ("source_role", pa.string()), ("document_id", pa.string()),
    ("text_kind", pa.string()), ("text", pa.string()), ("word_count", pa.int64()),
    ("is_text_eligible", pa.bool_()),
])


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(*parts):
    return hashlib.sha256(canonical(parts).encode()).hexdigest()


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def inside(root, relative):
    path = (Path(root) / relative).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError(f"Path escapes repository: {relative}")
    return path


def verified_input(root, item):
    path = inside(root, item["path"])
    if not path.is_file():
        raise FileNotFoundError(f"Missing input: {path}. Restore the published snapshot with python scripts/download_release_data.py, or copy matching files from the collector.")
    if path.stat().st_size != item["bytes"] or file_hash(path) != item["sha256"]:
        raise ValueError(f"Input size/SHA-256 mismatch: {item['path']}")
    return {"path": item["path"], "bytes": item["bytes"], "sha256": item["sha256"]}


def source_entry(root, source_id):
    sources = load_json(Path(root) / "data/registry.json")["sources"]
    return next(item for item in sources if item["source_id"] == source_id)


def iter_records(path, chunk_size=65536):
    """Incrementally decode a strict top-level array of objects, not JSONL."""
    decoder = json.JSONDecoder(parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    with Path(path).open(encoding="utf-8-sig") as stream:
        buffer, position, eof = "", 0, False

        def character():
            nonlocal buffer, position, eof
            while True:
                while position < len(buffer) and buffer[position].isspace():
                    position += 1
                if position < len(buffer):
                    return buffer[position]
                if eof:
                    raise ValueError(f"Unexpected end of JSON array: {path}")
                buffer = stream.read(chunk_size)
                position = 0
                eof = not buffer

        if character() != "[":
            raise ValueError(f"Expected a JSON array: {path}")
        position += 1
        if character() == "]":
            position += 1
        else:
            while True:
                character()
                while True:
                    try:
                        row, end = decoder.raw_decode(buffer, position)
                        break
                    except json.JSONDecodeError as error:
                        extra = stream.read(chunk_size)
                        if not extra:
                            raise ValueError(f"Incomplete or invalid JSON object: {path}") from error
                        buffer, position = buffer[position:] + extra, 0
                if not isinstance(row, dict):
                    raise ValueError(f"Expected an object record: {path}")
                position = end
                yield row
                delimiter = character()
                position += 1
                if delimiter == "]":
                    break
                if delimiter != "," or character() == "]":
                    raise ValueError(f"Invalid JSON array separator: {path}")
        if (buffer[position:] + stream.read()).strip():
            raise ValueError(f"Trailing content after JSON array: {path}")


class _TextHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        elif tag in {"br", "p", "div", "li", "article", "section"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in {"p", "div", "li", "article", "section"}:
            self.parts.append(" ")

    def handle_data(self, value):
        if not self.hidden:
            self.parts.append(value)


def clean_text(value):
    flags = []
    if value is None:
        return "", ["missing_text"]
    if not isinstance(value, str):
        return "", ["invalid_text_type"]
    text = unicodedata.normalize("NFC", value)
    # Parse actual markup, rather than deleting every '<...>' expression.
    if re.search(r"</?(?:html|body|p|div|br|script|style|article|section)\b[^>]*>", text, re.I):
        parser = _TextHTML()
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
        flags.append("html_markup")
    text = html.unescape(text)
    text = "".join(" " if unicodedata.category(char) in {"Cc", "Cf"} else char for char in text)
    return " ".join(text.split()), flags


def nullable_integer(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        if isinstance(value, str):
            if not re.fullmatch(r"[+-]?\d+", value.strip()):
                return None
            result = int(value)
        elif isinstance(value, float):
            if not math.isfinite(value) or not value.is_integer():
                return None
            result = int(value)
        else:
            result = value
        return result if -(2**63) <= result < 2**63 else None
    except (ValueError, OverflowError):
        return None


def timestamp(value):
    result = nullable_integer(value)
    if result is None or not 631152000 <= result < 4102444800:  # [1990, 2100), UTC seconds
        return None
    return result


def author_name(value):
    if not isinstance(value, str) or not value.strip() or value.strip().lower() in REMOVED:
        return None
    return value.strip().lower()


def make_record(source, item, row_number, record_id, record_type, text_kind, text_raw,
                subreddit, created_utc, config, author=None, native_id=None, url=None,
                metrics=None, metadata=None, id_kind="source_row_proxy"):
    text, flags = clean_text(text_raw)
    words = len(text.split())
    if not text:
        flags.append("empty_text")
    if text.lower() in REMOVED:
        flags.append("removed_text")
    if words < config["min_words"]:
        flags.append("short_text")
    if words > config["max_words"]:
        flags.append("long_text")
    created = timestamp(created_utc)
    if created is None:
        flags.append("invalid_time")
    normalized = {}
    for name, value in (metrics or {}).items():
        normalized[name] = nullable_integer(value)
        if value is not None and normalized[name] is None:
            flags.append("invalid_" + name)
    if author is not None and author_name(author) is None:
        flags.append("unusable_author")
    if id_kind != "native_reddit":
        flags.append("proxy_identity")
    eligible = bool(text) and text.lower() not in REMOVED and words >= config["min_words"]
    eligible = eligible and not (config["exclude_long_text"] and words > config["max_words"])
    return dict(
        source_id=source["source_id"], source_role=source["source_role"], platform="Reddit",
        record_type=record_type, record_id=record_id, id_kind=id_kind, native_id=native_id,
        source_file=item["path"], source_sha256=item["sha256"], source_row=row_number,
        subreddit=subreddit.lower(), created_utc=created,
        date_utc=datetime.fromtimestamp(created, timezone.utc).strftime("%Y-%m-%d") if created is not None else None,
        text_kind=text_kind, url=url if isinstance(url, str) else None,
        text_raw=text_raw if isinstance(text_raw, str) else None, text=text,
        document_id="doc_" + fingerprint(source["source_id"], text_kind, text) if text and text.lower() not in REMOVED else None,
        word_count=words, author_raw=author if isinstance(author, str) else None,
        author=author_name(author), num_upvotes=normalized.get("num_upvotes"),
        num_comments=normalized.get("num_comments"), score=normalized.get("score"),
        quality_flags=sorted(set(flags)), is_text_eligible=eligible,
        is_time_eligible=created is not None, metadata_json=canonical(metadata or {}),
    )


class Sink:
    def __init__(self, path, schema):
        self.schema, self.rows, self.count, self.bytes = schema, [], 0, 0
        self.writer = pq.ParquetWriter(path, schema, compression="zstd", use_dictionary=False)
        self.closed = False

    def add(self, row):
        self.rows.append(row)
        self.count += 1
        self.bytes += sum(len(value.encode()) for value in row.values() if isinstance(value, str))
        if len(self.rows) >= 256 or self.bytes >= 4 * 1024 * 1024:
            self.flush()

    def flush(self):
        if self.rows:
            self.writer.write_table(pa.Table.from_pylist(self.rows, schema=self.schema))
            self.rows, self.bytes = [], 0

    def close(self):
        if not self.closed:
            self.flush()
            self.writer.close()
            self.closed = True


class Index:
    """Disk-backed identities keep large text corpora out of Python dictionaries."""
    def __init__(self, path):
        self.connection = sqlite3.connect(path)
        self.connection.execute("CREATE TABLE identities (namespace TEXT, key TEXT, value TEXT, PRIMARY KEY(namespace,key))")

    def first(self, namespace, key, value=""):
        return self.connection.execute("INSERT OR IGNORE INTO identities VALUES (?,?,?)", (namespace, key, value)).rowcount == 1

    def get(self, namespace, key):
        row = self.connection.execute("SELECT value FROM identities WHERE namespace=? AND key=?", (namespace, key)).fetchone()
        return row[0] if row else None

    def close(self):
        self.connection.close()


class Statistics:
    def __init__(self):
        self.counts = Counter(records=0, text_eligible=0, time_eligible=0)
        self.flags = Counter()
        self.communities = defaultdict(Counter)
        self.daily = defaultdict(Counter)
        self.minimum = self.maximum = None

    def add(self, row):
        self.counts.update(records=1, text_eligible=int(row["is_text_eligible"]), time_eligible=int(row["is_time_eligible"]))
        self.flags.update(row["quality_flags"])
        self.communities[row["subreddit"]].update(records=1, text_eligible=int(row["is_text_eligible"]), time_eligible=int(row["is_time_eligible"]))
        if row["created_utc"] is not None:
            time = row["created_utc"]
            self.minimum = time if self.minimum is None else min(time, self.minimum)
            self.maximum = time if self.maximum is None else max(time, self.maximum)
            self.daily[(row["subreddit"], row["record_type"], row["date_utc"])].update(records=1, text_eligible=int(row["is_text_eligible"]))

    def report(self):
        return {"counts": dict(self.counts), "flags_overlap_do_not_sum": dict(sorted(self.flags.items())),
                "by_community": {key: dict(value) for key, value in sorted(self.communities.items())}}


class Package:
    def __init__(self, root, destination, source, config, overwrite):
        self.root, self.source, self.config = Path(root).resolve(), source, config
        self.output = inside(self.root, destination)
        if self.output.exists() and not overwrite:
            raise FileExistsError(f"Output exists: {self.output}; use --overwrite to replace a generated package.")
        self.output.parent.mkdir(parents=True, exist_ok=True)
        self.staging = Path(tempfile.mkdtemp(prefix="." + self.output.name + "-", dir=self.output.parent))
        self.index = Index(self.staging / "identities.sqlite")
        self.sinks, self.inputs, self.parents = {}, [], []
        self.stats, self.finished = Statistics(), False

    def sink(self, name, schema):
        self.sinks[name] = Sink(self.staging / name, schema)
        return self.sinks[name]

    def document(self, row):
        if row["document_id"] and self.index.first("document", row["document_id"]):
            self.sinks["documents.parquet"].add({key: row[key] for key in DOCUMENT_SCHEMA.names})

    def finish(self, extra, limitations):
        import csv
        for sink in self.sinks.values():
            sink.close()
        for item in self.inputs:
            verified_input(self.root, item)
        for item in self.parents:
            if file_hash(inside(self.root, item["path"])) != item["sha256"]:
                raise ValueError("Input manifest changed during preprocessing")
        with (self.staging / "daily_counts.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["subreddit", "record_type", "date_utc", "records", "text_eligible"])
            for key, counts in sorted(self.stats.daily.items()):
                writer.writerow([*key, counts["records"], counts["text_eligible"]])
        quality = self.stats.report()
        quality.update(extra)
        quality["table_rows"] = {name: sink.count for name, sink in self.sinks.items()}
        save_json(self.staging / "quality_report.json", quality)
        self.index.close()
        (self.staging / "identities.sqlite").unlink()
        artifacts = [{"path": path.name, "bytes": path.stat().st_size, "sha256": file_hash(path),
                      **({"rows": self.sinks[path.name].count} if path.name in self.sinks else {})}
                     for path in sorted(self.staging.iterdir())]
        manifest = dict(schema_version=1, pipeline_version=VERSION, source_id=self.source["source_id"],
                        source_role=self.source["source_role"], platform="Reddit", source_url=self.source.get("source_url"),
                        record_type=extra["record_types"], parent_manifests=self.parents,
                        inputs=self.inputs, config=self.config,
                        time_range_utc={"first": self.stats.minimum, "last": self.stats.maximum, "timezone": "UTC"},
                        sampling=extra["sampling"], record_count=quality["table_rows"],
                        record_units={name: RECORD_UNITS[name] for name in self.sinks},
                        time_range_basis="Primary record table only; separate from parent/path coverage",
                        artifacts=artifacts, limitations=limitations)
        save_json(self.staging / "manifest.json", manifest)
        # Validate the complete staged package before publishing it.
        from .validate_processed import validate_package
        print(f"VALIDATING: {self.output.name}; checking output hashes, schemas, counts and joins", flush=True)
        validate_package(self.staging, root=self.root)
        backup = self.output.with_name(self.output.name + ".previous")
        if backup.exists():
            raise FileExistsError(f"Unresolved previous output: {backup}")
        if self.output.exists():
            self.output.rename(backup)
        try:
            self.staging.rename(self.output)
        except BaseException:
            if backup.exists():
                backup.rename(self.output)
            raise
        self.finished = True
        if backup.exists():
            shutil.rmtree(backup)
        return quality

    def parent(self, path):
        relative = str(Path(path).relative_to(self.root))
        self.parents.append({"path": relative, "sha256": file_hash(path)})

    def close(self):
        for sink in self.sinks.values():
            sink.close()
        try:
            self.index.close()
        finally:
            if not self.finished:
                shutil.rmtree(self.staging, ignore_errors=True)


@contextmanager
def package(*args, **kwargs):
    value = Package(*args, **kwargs)
    try:
        yield value
    finally:
        value.close()


def add_arguments(parser):
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root (also supports isolated fixtures)")
    parser.add_argument("--overwrite", action="store_true", help="Replace only the generated package after validation")
    parser.add_argument("--min-words", type=int, default=1)
    parser.add_argument("--max-words", type=int, default=100000, help="Long-text warning threshold")
    parser.add_argument("--exclude-long-text", action="store_true", help="Exclude flagged long texts from text analysis only")


def configuration(args):
    if not 1 <= args.min_words <= args.max_words:
        raise ValueError("Require 1 <= min-words <= max-words")
    return {"min_words": args.min_words, "max_words": args.max_words,
            "exclude_long_text": args.exclude_long_text,
            "cleaning": "NFC, HTML text extraction where markup is detected, HTML entities, control characters, whitespace; preserve case/punctuation/negation",
            "document_identity": "SHA256(source_id, text_kind, cleaned case-sensitive text); never deletes source observations"}


def run_cli(function):
    try:
        function()
    except (ValueError, FileNotFoundError, FileExistsError, StopIteration) as error:
        raise SystemExit(f"ERROR: {error}") from error
