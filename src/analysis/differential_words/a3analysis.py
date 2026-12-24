"""Corpus-level aggregation helpers shared by E1–E5."""

from __future__ import annotations

import gc
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import sparse

from a3lib import eligibility


@dataclass
class Corpus:
    X: sparse.csr_matrix
    vocab: list[str]
    meta: pd.DataFrame

    def __post_init__(self):
        self.n_bodies = self.X.shape[0]
        self.vocab_arr = np.asarray(self.vocab, dtype=object)
        self.body_tokens = np.zeros(self.n_bodies, dtype=np.int64)
        self.body_tokens[self.meta["body_id"].to_numpy()] = self.meta["token_count"].to_numpy()
        self._bin = None
        self.active_dev = np.zeros(self.n_bodies, dtype=bool)
        self.active_dev[self.meta.loc[self.meta["split"] != "test", "body_id"].unique()] = True

    @property
    def B(self) -> sparse.csr_matrix:
        """Binary document-presence matrix (one per body)."""
        if self._bin is None:
            self._bin = self.X.copy()
            self._bin.data[:] = 1
            # int8 would be enough, but float32 keeps sparse matmul fast.
            self._bin = self._bin.astype(np.float32)
        return self._bin

    def rows(self, g: str, mask=None) -> pd.DataFrame:
        m = self.meta["g"].eq(g)
        if mask is not None:
            m &= mask
        return self.meta.loc[m]

    def weights(self, g: str, mask=None, column: str | None = None) -> np.ndarray:
        """Return a body-indexed weight vector for one group."""
        rows = self.rows(g, mask)
        w = np.zeros(self.n_bodies, dtype=float)
        vals = np.ones(len(rows), dtype=float) if column is None else rows[column].to_numpy(dtype=float)
        # One canonical row per (g, hash), so no accumulation is needed.
        w[rows["body_id"].to_numpy()] = vals
        return w

    def stats(self, w_c: np.ndarray, w_l: np.ndarray, binary=False):
        """Return weighted term counts and effective token/doc totals."""
        M = self.B if binary else self.X
        y_c = np.asarray(M.T.dot(w_c)).ravel()
        y_l = np.asarray(M.T.dot(w_l)).ravel()
        if binary:
            # For weighted binary counts, the "total" is the weighted number
            # of documents, not the token count.
            n_c = float(w_c.sum())
            n_l = float(w_l.sum())
        else:
            n_c = float(w_c @ self.body_tokens)
            n_l = float(w_l @ self.body_tokens)
        return y_c, y_l, n_c, n_l

    def primary_dev(self, mask=None):
        mask2 = self.meta["split"].ne("test")
        if mask is not None:
            mask2 &= mask
        wc = self.weights("C", mask2)
        wl = self.weights("L", mask2)
        y_c, y_l, n_c, n_l = self.stats(wc, wl, binary=False)
        n_cw, n_lw, _, _ = self.stats(wc, wl, binary=True)
        m_c, m_l = float(wc.sum()), float(wl.sum())
        return {
            "y_c": y_c, "y_l": y_l, "n_c": n_c, "n_l": n_l,
            "n_cw": n_cw, "n_lw": n_lw, "m_c": m_c, "m_l": m_l,
            "w_c": wc, "w_l": wl,
        }

    def weighted_primary(self, w_c, w_l):
        """Weighted token counts plus (unweighted presence for reporting)."""
        y_c, y_l, n_c, n_l = self.stats(w_c, w_l, binary=False)
        n_cw, n_lw, _, _ = self.stats(w_c, w_l, binary=True)
        m_c, m_l = float(w_c.sum()), float(w_l.sum())
        return {
            "y_c": y_c, "y_l": y_l, "n_c": n_c, "n_l": n_l,
            "n_cw": n_cw, "n_lw": n_lw, "m_c": m_c, "m_l": m_l,
            "w_c": w_c, "w_l": w_l,
        }

    def term_rows(self, mask_terms, st: dict | None = None):
        """Compact table of term counts/rates; call only on shortlisted terms."""
        idx = np.flatnonzero(mask_terms)
        if st is None:
            st = self.primary_dev()
        return pd.DataFrame({
            "term": self.vocab_arr[idx],
            "y_C": st["y_c"][idx].astype(np.int64),
            "y_L": st["y_l"][idx].astype(np.int64),
            "n_C": st["n_cw"][idx].astype(np.int64),
            "n_L": st["n_lw"][idx].astype(np.int64),
            "prev_C": st["n_cw"][idx] / st["m_c"],
            "prev_L": st["n_lw"][idx] / st["m_l"],
        })


def load_corpus(load_matrix_fn):
    X, vocab, meta = load_matrix_fn()
    return Corpus(X=X, vocab=vocab, meta=meta)


def bh_from_boot(delta, boot, eps=1e-300):
    """Two-sided normal p-values from body-cluster bootstrap SD."""
    from scipy.stats import norm
    from a3lib import bh_q

    se = np.nanstd(boot, axis=0, ddof=1)
    p = 2 * norm.sf(np.abs(delta) / np.where(se > 0, se, np.inf))
    p = np.where(np.isfinite(p), p, 1.0)
    return p, bh_q(p), se
