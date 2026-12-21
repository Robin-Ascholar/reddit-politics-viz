"""Shared constants and statistics for A3 differential-word experiments.

All scripts in this directory use the same tokenization, support gate and WLO
definition.  Run them with Python 3.11 (numpy, pandas, scipy, sklearn, joblib).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import norm


REPO = Path(__file__).resolve().parents[3]
ROOT = REPO / "reports" / "A3"
DATA = REPO.parent / "数据分析"
WORKSPACE = DATA.parent
FROZEN = DATA / "主题发现" / "E4 多标签阈值实验" / "frozen_v1"
LINK = DATA / "情感分析" / "正式联动.csv"
RAW = REPO / "data" / "course" / "raw" / "reddit_ideology_v1" / "all_articles"
CACHE = ROOT / "cache"

E0 = ROOT / "E0_数据口径"
E1 = ROOT / "E1_分数选择"
E2 = ROOT / "E2_词项与支持量"
E3 = ROOT / "E3_稳定性"
E4 = ROOT / "E4_构成敏感性"
E5 = ROOT / "E5_正式分析与交付"

# English alphabetic tokens of length >= 2.  Apostrophes split possessives;
# one-letter fragments are not words for this analysis.
TOKEN_RE = re.compile(r"[a-z]{2,}")

# Frozen primary support gate (chosen in E2 from this grid).
SUPPORT_GRID = {
    "low": (10, 0.00025),
    "primary": (20, 0.0005),
    "high": (50, 0.0010),
}
PRIOR_GRID = [0.0005, 0.002, 0.005, 0.01, 0.02]  # fraction of combined tokens
PRIOR_PRIMARY = 0.005
BOOTSTRAP_B = 500
SEED = 20261221
NEGATIONS = {"not", "no", "nor", "neither", "never", "without", "cannot", "none"}

# Frozen after E5 context audit of raw T1 top terms: unambiguously website
# chrome / subscription / HTML residue.  These tokens stay in all token
# denominators; like ordinary stop words they are hidden from the candidate
# vocabulary in T1a (E2 onward).  This is a whole-token exclusion, so some
# substantive occurrences of e.g. "signing" or "donation" are also removed;
# the final report records that limitation and keeps raw T1 results.
WEB_CHROME = {
    "advertisement", "advertisements", "com", "pic", "amp",
    "newsletter", "newsletters", "recaptcha", "subscribe", "unsubscribe",
    "subscribing", "paywalls", "promotional", "inbox", "browse", "archive",
    "podcasts", "messages", "edt", "sep", "commenting", "trending", "thank",
    "curated", "inexpensive", "occasional", "signing", "reader", "readers",
    "memberships", "donate",
}


def stopwords() -> set[str]:
    """General English stop words, preserving negation and common contractions."""
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    words = {str(x).lower() for x in ENGLISH_STOP_WORDS}
    words -= NEGATIONS
    # sklearn's list contains some apostrophe forms but not every split stem
    # produced by the alphabetic tokenizer.  These are closed-class fragments.
    words |= {
        "don", "doesn", "didn", "isn", "aren", "wasn", "weren", "won",
        "wouldn", "couldn", "shouldn", "hasn", "haven", "hadn", "ain",
        "aren", "needn", "mustn", "mightn", "shan", "let", "im", "ive",
        "id", "youre", "youve", "youll", "youd", "theyre", "theyve",
        "theyll", "theyd", "weve", "hes", "shes",
        "its", "thats", "whats", "whos", "heres", "theres",
    }
    return words


def save_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig", float_format="%.9g")


def read_csv(path: Path, **kw) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False, **kw)


def bh_q(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values (NaN stays NaN)."""
    p = np.asarray(p, dtype=float)
    q = np.full(p.shape, np.nan)
    ok = np.isfinite(p)
    vals = p[ok]
    n = len(vals)
    if not n:
        return q
    order = np.argsort(vals, kind="stable")
    ranked = vals[order] * n / (np.arange(n) + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(ranked, 0, 1)
    q[ok] = out
    return q


def wlo(y_c, y_l, n_c, n_l, prior_fraction: float):
    """Weighted log-odds with a frequency-weighted informative Dirichlet prior.

    y_* are term counts, n_* are total token counts.  The returned delta is
    C minus L; positive values mean more characteristic of C.
    """
    y_c = np.asarray(y_c, dtype=float)
    y_l = np.asarray(y_l, dtype=float)
    n_c = float(n_c)
    n_l = float(n_l)
    a0 = float(prior_fraction) * (n_c + n_l)
    pooled = (y_c + y_l) / (n_c + n_l)
    a = a0 * pooled
    # Guard only against a degenerate denominator; it does not occur for
    # candidate terms, which are far rarer than the prior mass.
    eps = 1e-12
    theta_c = np.log(np.maximum(y_c + a, eps) / np.maximum(n_c + a0 - y_c - a, eps))
    theta_l = np.log(np.maximum(y_l + a, eps) / np.maximum(n_l + a0 - y_l - a, eps))
    return theta_c - theta_l, a


def wlo_variance(y_c, y_l, n_c, n_l, prior_fraction: float, a=None):
    """Monroe-style analytic variance (reported for E1/E3 only as screening)."""
    if a is None:
        _, a = wlo(y_c, y_l, n_c, n_l, prior_fraction)
    y_c = np.asarray(y_c, dtype=float)
    y_l = np.asarray(y_l, dtype=float)
    a0 = float(prior_fraction) * (n_c + n_l)
    eps = 1e-12
    return (
        1.0 / np.maximum(y_c + a, eps)
        + 1.0 / np.maximum(n_c + a0 - y_c - a, eps)
        + 1.0 / np.maximum(y_l + a, eps)
        + 1.0 / np.maximum(n_l + a0 - y_l - a, eps)
    )


def simple_logodds_add(y_c, y_l, n_c, n_l, add=0.5):
    y_c = np.asarray(y_c, dtype=float)
    y_l = np.asarray(y_l, dtype=float)
    return np.log((y_c + add) / (n_c - y_c + add)) - np.log((y_l + add) / (n_l - y_l + add))


def eligibility(n_c, n_l, m_c, m_l, level="primary"):
    """Both-side document-count and prevalence gate."""
    min_docs, min_prev = SUPPORT_GRID[level]
    n_c = np.asarray(n_c)
    n_l = np.asarray(n_l)
    return (
        (n_c >= min_docs)
        & (n_l >= min_docs)
        & (n_c / m_c >= min_prev)
        & (n_l / m_l >= min_prev)
    )


def direction_text(delta: float) -> str:
    return "C" if delta > 0 else "L"


def jaccard(a, b) -> float:
    a, b = set(map(str, a)), set(map(str, b))
    return len(a & b) / len(a | b) if (a or b) else float("nan")


def json_dump(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def load_matrix():
    """Load the sparse T1 document-term matrix and row-aligned indexes."""
    import joblib

    cachedir = CACHE
    X = sparse.load_npz(cachedir / "t1_counts.npz").tocsr()
    vocab = joblib.load(cachedir / "t1_vocab.joblib")
    meta = pd.read_pickle(cachedir / "bodies_primary.pkl")
    return X, vocab, meta
