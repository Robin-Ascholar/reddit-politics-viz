"""A6 evidence extraction and export: shared paths and helpers.

Local working copy.  All A1-A5 frozen products are treated as read-only.
Run scripts with ``python -X utf8`` from any directory.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent
WORKSPACE = DATA.parent
REPO = WORKSPACE / "reddit-politics-viz"

# Upstream frozen work (read-only).
A1 = DATA / "主题发现"
A1_F = A1 / "E4 多标签阈值实验" / "frozen_v1"
A1_E3 = A1 / "E3 主题数量选择实验" / "E3_frozen_v1"
A1_E6 = A1 / "E6 社区议题关注与演化分析" / "frozen_v1"
A1_E7 = A1 / "E7 社区议题关联结构分析" / "frozen_v1"
A2 = DATA / "情感分析"
A3 = DATA / "差异词分析"
A3_E5 = A3 / "E5_正式分析与交付"
A3_CACHE = A3 / "cache"
A4 = DATA / "时间与事件分析"
A4_E6 = A4 / "E6_正式分析与交付"
A4_CACHE = A4 / "cache"
A5 = DATA / "社区关系分析"
A5_E6 = A5 / "E6_正式分析与交付"

# A6 output directories.
E0 = ROOT / "E0_数据口径与对账"
E1 = ROOT / "E1_统一实体索引"
E2 = ROOT / "E2_代表性文本"
E3 = ROOT / "E3_导出契约"
E4 = ROOT / "E4_联动验收"
E5 = ROOT / "E5_正式交付"
OUT_DIRS = [E0, E1, E2, E3, E4, E5]

TOPIC_IDS = [f"T{i:02d}" for i in range(1, 14)]
GROUPS = ["C", "L"]
GROUP_LABEL = {"C": "Conservative", "L": "Liberal"}
SOURCE_ID = "course_reddit_ideology_v1"
SOURCE_ROLE = "course_primary"
A6_VERSION = "A6-v1.0"
GENERATED_DATE = "2026-12-21"

# Shared index field semantics.  The full JSON contract is written by E3.
SHARE_INDEX_DTYPES = {
    "share_id": "string", "g": "string", "idx": "int64", "article_id": "int64",
    "hash": "string", "created_utc": "int64", "date_utc": "string",
    "quarter": "string", "year": "int64", "source": "string", "url": "string",
    "raw_words": "int64", "split": "string", "is_test": "bool",
    "body_id": "int64", "token_count": "int64", "share_count_body": "int64",
    "topics": "string", "primary_topic": "string", "n_topics": "int64",
    "retained_weight": "float64", "sum_topic_weight": "float64",
    "sentiment": "string", "sentiment_score": "float64",
    "sentiment_method": "string", "sentiment_input": "string",
    "sentiment_reason": "string",
}


def ensure_dirs() -> None:
    for d in OUT_DIRS:
        d.mkdir(parents=True, exist_ok=True)


def save_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig", float_format="%.9g")


def json_dump(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: Path) -> str:
    return path.resolve().relative_to(WORKSPACE.resolve()).as_posix()


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def term_pattern(term: str) -> re.Pattern:
    """Same lowercase alphabetic tokenisation boundary as A3 T1a-v1.

    A token is [a-z]{2,}; evidence matching is case-insensitive on the raw
    text but must not be embedded in a longer alphabetic word.
    """
    return re.compile(r"(?i)(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])")


def excerpt(text: str, term: str | None = None, radius: int = 170, lead: int = 420) -> tuple[str, int | None]:
    """Return a whitespace-normalised excerpt and the match offset (or None).

    For a term, the window is centred on the first boundary-respecting match
    in the raw text.  For topic/pair/event exemplars the lead of the body is
    returned.  Excerpts are display evidence, never substitutes for full text.
    """
    if term is None:
        s = normalize_ws(text)
        return s[:lead], None
    m = term_pattern(term).search(text or "")
    if not m:
        return "", None
    raw = (text or "")
    snip = normalize_ws(raw[max(0, m.start() - radius): m.end() + radius])
    return snip, m.start()
