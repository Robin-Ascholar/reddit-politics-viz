"""A6 on-demand V3 term evidence lookup (same T1a/token boundary as A3).

Usage:
  python -X utf8 lookup_evidence.py --term follow [--limit 2] [--out some.csv]

Reads the canonical E1 index and A3 local cache only; does not change any
frozen table.  Returns deterministic occurrence examples and the A3 support
status.  The precomputed A6_代表性文本.csv covers the official top-30 lists;
this helper covers any other eligible term on demand.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import joblib
import pandas as pd
from scipy import sparse

from a6lib import A3_CACHE, A3_E5, E1, SOURCE_ID, excerpt, save_csv, term_pattern

ap = argparse.ArgumentParser()
ap.add_argument("--term", required=True, help="lowercase English term, [a-z]{2,} as A3 T1a")
ap.add_argument("--limit", type=int, default=2)
ap.add_argument("--out", default="", help="optional CSV output path")
args = ap.parse_args()
term = args.term.strip().lower()
if not re.fullmatch(r"[a-z]{2,}", term):
    raise SystemExit("term must be [a-z]{2,} (A3 T1a token rule)")

nat = pd.read_csv(A3_E5 / "E5_总体_全部合格词.csv")
row = nat[nat["term"] == term]
eligible = len(row) > 0
info = {"term": term, "source_id": SOURCE_ID, "in_A3_natural_eligible": bool(eligible)}
if eligible:
    r = row.iloc[0]
    info.update({"n_C": int(r["n_C"]), "n_L": int(r["n_L"]), "support_tier": str(r["support_tier"]),
                 "wlo_main": bool(r["wlo_main"]), "direction": str(r["direction"]),
                 "delta": float(r["delta"]), "q_BH": float(r["q_BH"])})
else:
    info["note"] = "not in A3 natural eligible table (low support/below gate or vocab absent); do NOT assign overall WLO estimates"

vocab = joblib.load(A3_CACHE / "t1_vocab.joblib")
vj = {str(w): j for j, w in enumerate(vocab)}
rows = []
if term in vj:
    X = sparse.load_npz(A3_CACHE / "t1_counts.npz").tocsc()
    j = vj[term]
    col = X.getcol(j)
    nz = set(col.indices.tolist())
    tf = dict(zip(col.indices.tolist(), col.data.tolist()))
    b = pd.read_pickle(A3_CACHE / "bodies_primary.pkl")
    bdev = b[b["split"].ne("test")]
    texts = joblib.load(A3_CACHE / "texts.joblib")
    sh = pd.read_pickle(E1 / "A6_分享实体索引.pkl").set_index("share_id", drop=True)
    for g in ["C", "L"]:
        cand = bdev[(bdev["g"] == g) & (bdev["body_id"].isin(nz))].copy()
        cand["_h"] = cand["hash"]
        ordered = cand.sort_values(["_h", "docId"], ascending=[True, True])
        picked, used_hash, used_src = [], set(), set()
        for allow_same_source in (False, True):
            for rr in ordered.to_dict("records"):
                if len(picked) >= args.limit:
                    break
                if rr["hash"] in used_hash:
                    continue
                if not allow_same_source and (rr.get("source") or "") in used_src:
                    continue
                picked.append(rr); used_hash.add(rr["hash"]); used_src.add(rr.get("source") or "")
            if len(picked) >= args.limit:
                break
        for k, rr in enumerate(picked, start=1):
            bid = int(rr["body_id"])
            ex, pos = excerpt(texts[bid], term=term, radius=170)
            s = sh.loc[rr["docId"]]
            rows.append({"term": term, "g": g, "rank": k, "docId": rr["docId"], "body_hash": rr["hash"],
                         "body_id": bid, "date_utc": str(s["date_utc"]), "source": str(s["source"]),
                         "topics": str(s["topics"]), "sentiment": "" if pd.isna(s["sentiment"]) else str(s["sentiment"]),
                         "term_count_in_body": int(tf[bid]), "excerpt": ex, "match_ok": bool(pos is not None),
                         "selection_rule": "non-test; group; T1a count>0; hash ascending; prefer distinct source; illustrative, not random"})
out = pd.DataFrame(rows)
info["evidence_rows"] = int(len(out))
info["groups"] = out["g"].value_counts().to_dict() if len(out) else {}
if args.out:
    save_csv(out, Path(args.out))
    info["out"] = str(Path(args.out))
else:
    info["rows"] = rows
print(json.dumps(info, ensure_ascii=False, indent=2))
