"""E4：桥梁账号候选指标、消息重抽样区间与排序比较（证据审查另由 e4_evidence.py 生成）。"""
from __future__ import annotations

from datetime import datetime, timezone
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from a5lib import ROOT, CACHE, ensure_dirs, write_json, save_df, SEED

E4 = ROOT / "E4_桥梁账号与证据"
B_ACC = 500


def exp_h_vec(counts: np.ndarray) -> np.ndarray:
    """counts shape (..., k)."""
    W = counts.sum(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = counts / W[..., None]
        H = -np.sum(np.where(p > 0, p * np.log(p), 0.0), axis=-1)
    return np.exp(H), H


def main() -> None:
    ensure_dirs()
    wide = pd.read_parquet(CACHE / "main_counts_matrix.parquet")
    acct = pd.read_csv(CACHE / "main_accounts.csv", encoding="utf-8-sig", dtype={"account_id": str})
    M = wide.to_numpy(dtype=np.int32)
    W = M.sum(axis=1)
    K = M.shape[1]
    expH, H = exp_h_vec(M.astype(float))
    k = (M > 0).sum(axis=1)
    max_share = M.max(axis=1) / W
    p_global = M.sum(axis=0) / M.sum()
    # 简单占位基线：给定 W 条消息按全局消息份额独立落到社区时，期望覆盖多少社区。
    # 仅探索性描述，不保留账号固定社区偏好；不能当作严格显著性检验。
    exp_k_global = np.empty(len(W))
    for i, w in enumerate(W):
        exp_k_global[i] = np.sum(1.0 - (1.0 - p_global) ** int(w))
    out = acct[["account_id", "W_u", "k_u", "exp_H_u", "primary_community", "max_share"]].copy()
    out["H_u"] = H
    out["evenness_H_logk"] = np.where(k > 1, H / np.log(np.maximum(k, 1)), np.nan)
    out["cross_community_share"] = 1.0 - max_share
    out["expected_k_global_message_null"] = exp_k_global
    out["k_excess_vs_global_null"] = k - exp_k_global
    out["bridge_k_ge2"] = k >= 2

    rng = np.random.default_rng(SEED + 5)
    lo = np.full(len(W), np.nan)
    hi = np.full(len(W), np.nan)
    for i in np.flatnonzero(k >= 2):
        row = M[i, M[i] > 0].astype(float)
        wsum = int(row.sum())
        p = row / wsum
        sims = rng.multinomial(wsum, p, size=B_ACC)  # message-level resampling within the observed account
        e_sim, _ = exp_h_vec(sims.astype(float))
        lo[i], hi[i] = np.percentile(e_sim, [2.5, 97.5])
    # k=1 accounts: expH 恒为1
    lo[k == 1] = 1.0
    hi[k == 1] = 1.0
    out["expH_ci_low"] = lo
    out["expH_ci_high"] = hi
    out["expH_ci_width"] = hi - lo
    out = out.rename(columns={"W_u": "W_u", "exp_H_u": "exp_H_u"})
    out["rank_expH"] = out["exp_H_u"].where(out["bridge_k_ge2"]).rank(ascending=False, method="min")
    out["rank_expH_lower"] = out["expH_ci_low"].where(out["bridge_k_ge2"]).rank(ascending=False, method="min")
    out["rank_k"] = out["k_u"].where(out["bridge_k_ge2"]).rank(ascending=False, method="min")
    out["rank_W"] = out["W_u"].where(out["bridge_k_ge2"]).rank(ascending=False, method="min")
    out["rank_cross_share"] = out["cross_community_share"].where(out["bridge_k_ge2"]).rank(ascending=False, method="min")
    save_df(out, E4 / "E4_账号指标全表.csv")
    out.to_csv(CACHE / "accounts_e4_metrics.csv", index=False, encoding="utf-8-sig")

    br = out[out["bridge_k_ge2"]].copy()
    # 主要按点估计 exp(H)；下界排序用于稳健说明，不替换 B2 主指标。
    br = br.sort_values(["exp_H_u", "W_u", "account_id"], ascending=[False, False, True]).reset_index(drop=True)
    br["bridge_rank_expH"] = np.arange(1, len(br) + 1)
    br["rank_lower_among_bridges"] = br["expH_ci_low"].rank(ascending=False, method="min").astype(int)
    top50 = br.head(50).copy()
    cols = ["bridge_rank_expH", "account_id", "W_u", "k_u", "exp_H_u", "expH_ci_low", "expH_ci_high",
            "cross_community_share", "evenness_H_logk", "primary_community", "max_share", "rank_lower_among_bridges",
            "expected_k_global_message_null", "k_excess_vs_global_null"]
    save_df(top50[cols], E4 / "E4_桥梁账号_top50.csv")

    metrics = ["exp_H_u", "k_u", "W_u", "cross_community_share", "expH_ci_low"]
    comp = []
    for i in range(len(metrics)):
        for j in range(i + 1, len(metrics)):
            a, b = metrics[i], metrics[j]
            rho = spearmanr(br[a], br[b]).statistic
            ta = set(br.nlargest(20, a)["account_id"]); tb = set(br.nlargest(20, b)["account_id"])
            comp.append({"metric_a": a, "metric_b": b, "spearman_rho": float(rho),
                         "top20_overlap": len(ta & tb), "top20_jaccard": len(ta & tb) / len(ta | tb)})
    comp = pd.DataFrame(comp)
    save_df(comp, E4 / "E4_账号指标排序比较.csv")

    # 按门槛内的分位数摘要
    qs = {m: {str(q): float(br[m].quantile(q)) for q in [0, 0.25, 0.5, 0.75, 0.9, 0.99, 1]} for m in ["W_u", "k_u", "exp_H_u", "cross_community_share", "expH_ci_low"]}
    decisions = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "unit": "去重消息 + 账号；main m=5,r=1, confirmed bots excluded",
        "bridge_count": int(len(br)), "active_accounts": int(len(out)),
        "primary_account_score": "exp_H_u = exp(-sum_v p_uv ln p_uv), p_uv=w_uv/W_u; ties by W then account_id",
        "supporting_scores": ["k_u", "W_u", "cross_community_share", "evenness_H_logk"],
        "null_adjusted_exploratory": "expected_k_global_message_null (独立消息落点占位基线), k_excess_vs_global_null",
        "uncertainty": f"account内消息多项重抽样 B={B_ACC} seed={SEED+5}; 仅描述已观测消息组成的稳定性，不修复来源选择；k=1恒为1",
        "rank_interpretation": "描述性排名，不是对自然人/政治立场的推断；点估计前列须结合 expH_ci_low、阈值/时间去半敏感性。",
        "shrinkage_or_lower_bound_used_as_primary": False,
        "top20_metric_overlap": comp.to_dict("records"),
        "bridge_distribution": qs,
        "A1_A2_A3_labels_used_on_2024_comments": False,
    }
    write_json(E4 / "E4_账号指标决定.json", decisions)

    print("top20 by expH among bridges:")
    print(top50.head(20)[["account_id", "W_u", "k_u", "exp_H_u", "expH_ci_low", "expH_ci_high", "cross_community_share", "primary_community"]].to_string(index=False))
    print("rank comparison:")
    print(comp.to_string(index=False))
    print("bridge distributions:", qs)
    print("top expH lower-bound rank top15:")
    print(br.sort_values("expH_ci_low", ascending=False).head(15)[["account_id", "W_u", "k_u", "exp_H_u", "expH_ci_low", "expH_ci_high"]].to_string(index=False))


if __name__ == "__main__":
    main()
