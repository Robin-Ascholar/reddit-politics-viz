"""A5 社区关系分析共享路径、口径与小型工具。

A5 主线：2024 补充参考语料的账号—社区跨社区参与网络。
注意：所有输出都是 supplementary_reference，不是课程指定语料，也不是直接回复网络。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from datetime import datetime, timezone

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
ROOT = REPO / "reports/A5"
RAW = REPO / "data/supplementary/binghamton_2024_election/raw/train-00000-of-00001.parquet"
RAW_MANIFEST = REPO / "data/supplementary/binghamton_2024_election/manifest.json"
QUALIFIED_MANIFEST = REPO / "data/supplementary/binghamton_2024_election/qualified/manifest.json"
CACHE = ROOT / "cache"
SEED = 20261221
B = 500
SOURCE_ID = "supplementary_binghamton_2024_election"
SOURCE_ROLE = "supplementary_reference"
VERSION = "A5-v1.0"
PERIOD_START_UTC = "2024-07-01T00:00:00+00:00"
PERIOD_END_UTC = "2024-12-01T00:00:00+00:00"
MAIN_M = 5
MAIN_R = 1

FINGERPRINT_NOTE = (
    "消息指纹 = SHA256(json.dumps([community, author, created_utc, 未改写 content], ensure_ascii=False))；"
    "帖子指纹 = SHA256(json.dumps([post.author, post.created_utc, post.title], ensure_ascii=False))。"
    "二者均为代理指纹，不是 Reddit 原生 ID。"
)


def ensure_dirs() -> None:
    for name in [
        "E0_数据口径与对账", "E1_关系类型与聚合", "E2_活跃门槛与支持量",
        "E3_社区对与零模型", "E4_桥梁账号与证据", "E5_稳健性",
        "E6_正式分析与交付", "cache",
    ]:
        (ROOT / name).mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=_json_default) + "\n", encoding="utf-8")


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if pd.isna(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (pd.Timestamp, datetime)):
        return o.isoformat()
    raise TypeError(type(o))


def account_id(author: str) -> str:
    """不可逆的展示 ID；原账号字符串只保留在 cache 的私有映射中。"""
    return "U_" + hashlib.sha256(("a5-account-v1|" + str(author)).encode("utf-8")).hexdigest()[:16]


def iso_utc(ts) -> str | None:
    if ts is None or pd.isna(ts):
        return None
    return datetime.fromtimestamp(float(ts), timezone.utc).isoformat()


def valid_author(value) -> bool:
    return isinstance(value, str) and value.strip() not in ["", "[deleted]", "[removed]"]


def read_csv(path: Path, **kw) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig", **kw)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_parquet(path: Path, **kw) -> pd.DataFrame:
    return pd.read_parquet(path, **kw)


def save_df(df: pd.DataFrame, path: Path, index: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=index, encoding="utf-8-sig")


def bh_fdr(pvalues: np.ndarray) -> np.ndarray:
    """Benjamini–Hochberg q-values; preserves input order; NaN stays NaN."""
    p = np.asarray(pvalues, dtype=float)
    q = np.full(p.shape, np.nan)
    ok = np.isfinite(p)
    vals = p[ok]
    n = len(vals)
    if n == 0:
        return q
    order = np.argsort(vals, kind="mergesort")
    ranked = vals[order]
    adj = ranked * n / np.arange(1, n + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    adj = np.clip(adj, 0, 1)
    out = np.empty(n)
    out[order] = adj
    q[ok] = out
    return q


def save_sha256_manifest(directory: Path, names: list[str], out_name: str = "产物清单_SHA256.csv") -> Path:
    rows = []
    for rel in names:
        p = directory / rel
        if p.is_file():
            rows.append({"路径": rel.replace("\\", "/"), "字节": p.stat().st_size, "SHA256": sha256_file(p)})
        else:
            raise FileNotFoundError(p)
    df = pd.DataFrame(rows).sort_values("路径")
    out = directory / out_name
    df.to_csv(out, index=False, encoding="utf-8-sig")
    return out


def copy_to(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
