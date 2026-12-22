"""Body-fingerprint cluster bootstrap for WLO and document prevalence."""

from __future__ import annotations

import time

import numpy as np
from scipy import sparse
from scipy.stats import norm

from a3lib import PRIOR_PRIMARY, bh_q, wlo


def bootstrap_wlo(corpus, w_c, w_l, term_mask, prior=PRIOR_PRIMARY, B=500, seed=20261221, batch=15):
    """Jointly resample body-fingerprint clusters and recompute WLO.

    w_c/w_l are body-indexed nonnegative analysis weights (0/1 for the primary
    scope; fractional for source/quarter standardized scopes).  Resampling is
    over body-fingerprint clusters; fixed analysis weights are carried along.
    A body shared by both communities is one cluster and its counts enter both
    groups together.
    """
    idx = np.flatnonzero(term_mask)
    active = np.flatnonzero((w_c > 0) | (w_l > 0))
    n = len(active)
    cflag = np.asarray(w_c[active] > 0, dtype=bool)
    lflag = np.asarray(w_l[active] > 0, dtype=bool)
    cpos = np.flatnonzero(cflag)
    lpos = np.flatnonzero(lflag)
    cw = np.asarray(w_c[active][cpos], dtype=float)
    lw = np.asarray(w_l[active][lpos], dtype=float)
    X = corpus.X[active][:, idx].tocsr()
    Xc = X[cpos].tocsr().multiply(cw[:, None]).tocsr()
    Xl = X[lpos].tocsr().multiply(lw[:, None]).tocsr()
    Xbc = X[cpos].copy(); Xbc.data[:] = 1
    Xbc = Xbc.tocsr().multiply(cw[:, None]).tocsr()
    Xbl = X[lpos].copy(); Xbl.data[:] = 1
    Xbl = Xbl.tocsr().multiply(lw[:, None]).tocsr()
    tokens = corpus.body_tokens[active]
    rng = np.random.default_rng(seed)
    E = len(idx)
    delta_boot = np.empty((B, E), dtype=np.float32)
    dp_boot = np.empty((B, E), dtype=np.float32)
    probs = np.full(n, 1.0 / n, dtype=float)
    t0 = time.time()
    done = 0
    while done < B:
        b = min(batch, B - done)
        W = rng.multinomial(n, probs, size=b).astype(float)
        Yc = W[:, cpos] @ Xc
        Yl = W[:, lpos] @ Xl
        Wc = W[:, cpos]
        Wl = W[:, lpos]
        Nc = (Wc * cw) @ tokens[cpos]
        Nl = (Wl * lw) @ tokens[lpos]
        delta = np.empty((b, E), dtype=float)
        for j in range(b):
            delta[j], _ = wlo(Yc[j], Yl[j], Nc[j], Nl[j], prior)
        Pc = Wc @ Xbc
        Pl = Wl @ Xbl
        Mc = Wc @ cw
        Ml = Wl @ lw
        dp = Pc / Mc[:, None] - Pl / Ml[:, None]
        delta_boot[done:done + b] = delta.astype(np.float32)
        dp_boot[done:done + b] = dp.astype(np.float32)
        done += b
        if done % 100 == 0 or done == B:
            print(time.strftime("%H:%M:%S"), "bootstrap", done, "/", B, "sec", round(time.time() - t0, 1), flush=True)
    return delta_boot, dp_boot, idx


def boot_summary(point, boot):
    """Percentile interval, bootstrap SD, two-sided normal p and BH q."""
    lo = np.percentile(boot, 2.5, axis=0)
    hi = np.percentile(boot, 97.5, axis=0)
    se = np.std(boot, axis=0, ddof=1)
    z = point / np.where(se > 0, se, np.inf)
    p = 2 * norm.sf(np.abs(z))
    p = np.where(np.isfinite(p), p, 1.0)
    return lo, hi, se, p, bh_q(p)
