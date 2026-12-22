"""E4 evidence sampling only: fixed frame = top12 by expH bootstrap lower bound; deterministic message sample."""
from pathlib import Path
import hashlib, numpy as np, pandas as pd
from a5lib import ROOT
CACHE = ROOT / "cache"
E4 = ROOT / "E4_桥梁账号与证据"
acct = pd.read_csv(CACHE / "accounts_e4_metrics.csv", encoding="utf-8-sig", dtype={"account_id": str})
br = acct[acct["bridge_k_ge2"] == True].copy()
br = br.sort_values(["expH_ci_low", "exp_H_u", "W_u", "account_id"], ascending=[False, False, False, True]).reset_index(drop=True)
frame = br.head(12).copy()
frame["evidence_frame_rank"] = np.arange(1, len(frame) + 1)
print("FRAME")
print(frame[["evidence_frame_rank", "account_id", "W_u", "k_u", "exp_H_u", "expH_ci_low", "expH_ci_high"]].to_string(index=False))
full = pd.read_parquet(CACHE / "messages_full.parquet", columns=["msg_key","community","account_id","author_valid","created_utc","thread_key","removed_or_empty","text_len","content"])
full = full[full["account_id"].isin(set(frame["account_id"])) & full["author_valid"] & ~full["removed_or_empty"] & (full["text_len"] >= 20)].copy()
full = full.merge(frame[["account_id", "evidence_frame_rank"]], on="account_id", how="left")
full["select_hash"] = full["msg_key"].map(lambda s: int(hashlib.sha256(("A5-evidence-v1|" + s).encode()).hexdigest()[:12], 16))
full = full.sort_values(["evidence_frame_rank", "community", "select_hash"])
sel = full.groupby(["account_id", "community"], sort=False).head(2).copy()
post = pd.read_parquet(CACHE / "posts_full.parquet", columns=["thread_key", "post_title"])
sel = sel.merge(post, on="thread_key", how="left")
sel["content_clean"] = sel["content"].str.replace(r"\s+", " ", regex=True).str.strip()
sel = sel.sort_values(["evidence_frame_rank", "community", "select_hash"])
sel = sel.reset_index(drop=True)
sel["evidence_id"] = [f"{int(r):02d}-{int((sel.iloc[:i+1]['evidence_frame_rank'] == r).sum()):02d}" for i, r in enumerate(sel["evidence_frame_rank"])]
sel.to_csv(CACHE / "evidence_candidates.csv", index=False, encoding="utf-8-sig")
print("selected rows", len(sel), "by community:")
print(sel.groupby("community").size().sort_values(ascending=False).to_string())
print("per account:")
print(sel.groupby(["evidence_frame_rank","account_id"]).size().to_string())
