"""E3：社区对归一化比较（raw count / Jaccard / Lift）与度数保持二部图零模型。

零模型：curveball 式双边交换，保持每个账号的社区度数与每个社区的账号数；
记录所有社区对的共同活跃账号数零分布。NetworkX 仅用于无向投影与探索性中心性。
"""
from __future__ import annotations

import itertools
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import networkx as nx
from scipy.stats import spearmanr, kendalltau

from a5lib import ROOT, CACHE, ensure_dirs, write_json, save_df, read_json, bh_fdr, SEED

E3 = ROOT / "E3_社区对与零模型"
B_NULL = 200
TRADES_FACTOR = 5


def curveball(adj: list[set[int]], trades: int, rng: np.random.Generator) -> None:
    """Curveball trade on two rows; preserves every row sum and column sum."""
    n = len(adj)
    for _ in range(trades):
        u = int(rng.integers(n))
        v = int(rng.integers(n - 1))
        if v >= u:
            v += 1
        a, b = adj[u], adj[v]
        if a == b or not a or not b:
            continue
        d1, d2 = a - b, b - a
        if not d1 and not d2:
            continue
        both = a & b
        pool = list(d1) + list(d2)
        rng.shuffle(pool)
        k1 = len(d1)
        adj[u] = both | set(pool[:k1])
        adj[v] = both | set(pool[k1:])


def top_set(series: pd.Series, pairs: pd.Series, k: int = 10, largest: bool = True) -> set[str]:
    order = series.sort_values(ascending=not largest).index[:k]
    return set(pairs.loc[order])


def main() -> None:
    ensure_dirs()
    wide = pd.read_parquet(CACHE / "main_counts_matrix.parquet")
    cols = list(wide.columns)
    M = (wide.to_numpy() > 0).astype(np.int8)
    N, K = M.shape
    E = int(M.sum())
    pairs = pd.read_csv(CACHE / "pairs_main_bootstrap.csv", encoding="utf-8-sig")
    assert len(pairs) == K * (K - 1) // 2
    # canonical pair order from the same column order as main_counts_matrix
    comb = list(itertools.combinations(range(K), 2))
    canon = pd.DataFrame({"a": [cols[i] for i, j in comb], "b": [cols[j] for i, j in comb]})
    # E2 的 pairs 是同一构建顺序；重新按 canonical 排序以安全地对齐零模型
    pair_key = pairs.set_index(["a", "b"])
    pairs_c = canon.merge(pair_key.reset_index(), on=["a", "b"], how="left")
    assert len(pairs_c) == len(pairs) and pairs_c["c_ab"].notna().all()

    # 0-1 membership rows -> curveball adjacency
    base_adj = [set(np.flatnonzero(M[i]).tolist()) for i in range(N)]
    row_sums = M.sum(axis=1).astype(int)
    col_sums = M.sum(axis=0).astype(int)
    upper = np.triu_indices(K, 1)
    null_file = CACHE / "null_config_pairs.npz"
    reuse_null = "--reuse-null" in sys.argv and null_file.exists()
    if reuse_null:
        old = np.load(null_file)
        c_null = old["c_null"]
        assert int(old["B_NULL"]) == B_NULL and int(old["seed"]) == SEED + 3
        assert int(old["trades_factor"]) == TRADES_FACTOR and int(old["edge_count"]) == E
        print("reusing existing zero-model null draws", null_file, flush=True)
    else:
        rng = np.random.default_rng(SEED + 3)
        c_null = np.empty((B_NULL, len(comb)), dtype=np.int16)
        for b in range(B_NULL):
            adj = [s.copy() for s in base_adj]
            curveball(adj, TRADES_FACTOR * E, rng)
            # preserve degree sequences exactly
            Mnull = np.zeros((N, K), dtype=np.int8)
            for i, s in enumerate(adj):
                if s:
                    Mnull[i, list(s)] = 1
            assert np.array_equal(Mnull.sum(axis=1), row_sums), "row degrees changed"
            assert np.array_equal(Mnull.sum(axis=0), col_sums), "column degrees changed"
            Cn = Mnull.T.astype(np.int32) @ Mnull.astype(np.int32)
            c_null[b] = Cn[upper]
            if (b + 1) % 25 == 0:
                print("curveball replicate", b + 1, "/", B_NULL, flush=True)
        np.savez_compressed(null_file, c_null=c_null, B_NULL=B_NULL,
                            trades_factor=TRADES_FACTOR, edge_count=E, seed=SEED + 3)
    obs = pairs_c["c_ab"].to_numpy()
    null_mean = c_null.mean(axis=0)
    null_sd = c_null.std(axis=0, ddof=1)
    # 对 enrichment / depletion 均用平滑的双侧置换 p
    upper_p = (1 + (c_null >= obs[None, :]).sum(axis=0)) / (B_NULL + 1)
    lower_p = (1 + (c_null <= obs[None, :]).sum(axis=0)) / (B_NULL + 1)
    p_cfg = np.minimum(1.0, 2 * np.minimum(upper_p, lower_p))
    pairs_c["c_null_mean"] = null_mean
    pairs_c["c_null_sd"] = null_sd
    pairs_c["p_config_two_sided"] = p_cfg
    pairs_c["p_config_upper"] = upper_p
    pairs_c["config_excess"] = obs - null_mean
    pairs_c["q_BH_config"] = np.nan
    ok = pairs_c["support_ok"].astype(bool).to_numpy()
    pairs_c.loc[ok, "q_BH_config"] = bh_fdr(p_cfg[ok])

    # 指标/排序比较（只在支持量内的主比较族）
    sup = pairs_c[pairs_c["support_ok"]].copy()
    metrics = {
        "raw_c": sup["c_ab"].astype(float),
        "jaccard": sup["jaccard"].astype(float),
        "lift": sup["lift"].astype(float),
    }
    pnames = list(metrics)
    rank_comp = []
    for i in range(len(pnames)):
        for j in range(i + 1, len(pnames)):
            a, b = pnames[i], pnames[j]
            rho = spearmanr(metrics[a], metrics[b]).statistic
            tau = kendalltau(metrics[a], metrics[b]).statistic
            ta, tb = top_set(metrics[a], sup["pair"], 10), top_set(metrics[b], sup["pair"], 10)
            rank_comp.append({
                "metric_a": a, "metric_b": b, "spearman_rho": float(rho), "kendall_tau": float(tau),
                "top10_overlap": len(ta & tb), "top10_jaccard": len(ta & tb) / len(ta | tb),
                "top10_a": ";".join(sorted(ta)), "top10_b": ";".join(sorted(tb)),
            })
    rank_comp = pd.DataFrame(rank_comp)
    save_df(rank_comp, E3 / "E3_指标排序比较.csv")

    # raw 前十里有多少其实 Lift<1（原始体量大但低于规模基线）
    top_raw = sup.sort_values("c_ab", ascending=False).head(10)
    raw_top_lift_below1 = int((top_raw["lift"] < 1).sum())
    raw_top_profile = top_raw[[
        "pair", "c_ab", "n_a", "n_b", "expected_c", "jaccard", "lift", "lift_ci_low", "lift_ci_high",
        "q_BH_hypergeom", "c_null_mean", "p_config_two_sided", "q_BH_config",
    ]]
    save_df(raw_top_profile, E3 / "E3_raw_count前十_规模检查.csv")

    # 两个基线回答不同问题，不能混为一谈：
    #   Lift CI 相对“边际独立混合”（超几何/独立性基线）；
    #   config 零模型固定账号度数与社区规模，常给出更低的期望共同账号数。
    sup["jaccard_ci_gt0"] = sup["jaccard_ci_low"] > 0
    sup["config_enriched"] = (sup["config_excess"] > 0) & (sup["q_BH_config"] < 0.05)
    sup["independence_enriched"] = sup["lift_ci_low"] > 1
    sup["independence_below"] = sup["lift_ci_high"] < 1
    sup["signal_both_baselines"] = sup["config_enriched"] & sup["independence_enriched"] & sup["jaccard_ci_gt0"]
    # 只按 Jaccard 排序；config q 作为零模型支持，Lift 两者都列但不作唯一裁决。
    strong = sup[sup["config_enriched"] & sup["jaccard_ci_gt0"]].sort_values(["jaccard", "c_ab"], ascending=False)
    save_df(strong, E3 / "E3_配置零模型正信号候选.csv")

    # NetworkX：无向投影、中心性（仅探索性摘要）
    G = nx.Graph()
    for c, n in zip(cols, M.sum(axis=0).astype(int)):
        G.add_node(c, n_active=int(n))
    for r in pairs_c.itertuples(index=False):
        if r.c_ab > 0:
            G.add_edge(r.a, r.b, weight=int(r.c_ab), jaccard=float(r.jaccard),
                       lift=float(r.lift) if np.isfinite(r.lift) else None)
    deg = dict(G.degree())
    eig = nx.eigenvector_centrality_numpy(G, weight="jaccard")
    pr = nx.pagerank(G, weight="jaccard")
    net_rows = []
    for c in cols:
        inc = [r for r in pairs_c.itertuples(index=False) if r.a == c or r.b == c]
        net_rows.append({
            "community": c, "n_active": int(M[:, cols.index(c)].sum()),
            "degree_with_shared": int(deg.get(c, 0)),
            "strength_raw_c": int(sum(r.c_ab for r in inc)),
            "strength_jaccard": float(sum(r.jaccard for r in inc)),
            "mean_lift_supported": float(np.mean([r.lift for r in inc if r.support_ok and np.isfinite(r.lift)])) if any(r.support_ok for r in inc) else np.nan,
            "eigenvector_jaccard_exploratory": float(eig[c]),
            "pagerank_jaccard_exploratory": float(pr[c]),
        })
    net = pd.DataFrame(net_rows).sort_values("strength_jaccard", ascending=False)
    save_df(net, E3 / "E3_社区网络指标_探索.csv")

    # 配置零模型校准诊断：观测 c 平均是否与零均值同量级、零 sd
    diag = {
        "B_NULL": B_NULL, "trades_factor": TRADES_FACTOR, "trades_per_null": int(TRADES_FACTOR * E),
        "row_degrees_preserved_assert": True, "col_degrees_preserved_assert": True,
        "observed_c_mean_all_pairs": float(obs.mean()), "config_null_mean_all_pairs": float(null_mean.mean()),
        "config_null_sd_median": float(np.median(null_sd)),
        "supported_pairs": int(ok.sum()),
        "config_enriched_supported": int(sup["config_enriched"].sum()),
        "signal_both_baselines_supported": int(sup["signal_both_baselines"].sum()),
        "independence_enriched_but_not_config_enough": int((sup["independence_enriched"] & ~sup["config_enriched"]).sum()),
        "config_enriched_but_lift_ci_not_above_1": int((sup["config_enriched"] & ~sup["independence_enriched"]).sum()),
        "independence_below_supported": int(sup["independence_below"].sum()),
        "raw_top10_lift_below_1": raw_top_lift_below1,
        "note_two_baselines": "超几何期望=n_a*n_b/N 假设边际独立；curveball 保持每个账号的观测社区度数与社区规模，单社区账号不能同时出现在两社区，故配置零模型期望通常更低。两者都报告，不混为同一基线。",
        "rank_correlations": rank_comp.to_dict("records"),
        "top10_jaccard_by_metric": {
            m: sorted(top_set(metrics[m], sup["pair"], 10)) for m in pnames
        },
        "networkx_version": nx.__version__,
    }
    write_json(E3 / "E3_零模型与指标比较.json", diag)

    for col in ["config_enriched", "independence_enriched", "independence_below", "signal_both_baselines"]:
        pairs_c[col] = pairs_c["pair"].map(sup.set_index("pair")[col]).fillna(False).astype(bool)
    save_df(pairs_c, E3 / "E3_社区对_归一化与零模型.csv")
    pairs_c.to_csv(CACHE / "pairs_main_full.csv", index=False, encoding="utf-8-sig")
    save_df(raw_top_profile, E3 / "E3_raw_count前十_规模检查.csv")
    write_json(E3 / "E3_配置零模型设置.json", {
        "method": "curveball-style pair-row exchanges on 0/1 account-community matrix",
        "preserves": "account community degree (row sum) and community active-account count (column sum)",
        "B_NULL": B_NULL, "trades_factor": TRADES_FACTOR, "trades_per_null": int(TRADES_FACTOR * E),
        "seed": SEED + 3, "p_smoothing": "(1 + count)/(B+1)",
        "note": "零模型描述给定度数序列下的共同活跃随机基线；不修复来源选择或社区语义，不把 p 当因果。",
    })

    md = [
        "# E3 社区对归一化与配置零模型", "",
        f"- 主口径 N={N:,} 有效账号、K={K} 社区、去重账号—社区边 {E:,}；支持社区对 {int(ok.sum())}/{len(pairs_c)}。",
        f"- 配置零模型：curveball 双边交换，每条随机网络 {TRADES_FACTOR}×边数 = {TRADES_FACTOR*E:,} 次交换，B_NULL={B_NULL}，seed={SEED+3}；行列度数逐步断言不变。",
        f"- raw c 排名前十中有 {raw_top_lift_below1} 对 Lift<1；因此 raw 共同账号数只作体量，不作主排序。",
        f"- 配置零模型下超出随机基线的支持对 {int(sup['config_enriched'].sum())}；其中 Lift 的 95% CI 也整个高于 1 的 **双基线一致**信号 {int(sup['signal_both_baselines'].sum())} 对。Jaccard 最高的是 `{strong.iloc[0]['pair'] if len(strong) else '无'}`（{strong.iloc[0]['jaccard']:.3f}）。",
        "- **两个基线不同**：超几何/Lift 以 `n_a n_b/N` 为边际独立期望；curveball 固定每个账号的观测度数与社区规模（大多数账号只在一个社区，不能同时出现在两社区），所以配置零模型期望通常更低。`Lift<1` 但配置零模型显著高于随机并不矛盾；结论必须同时显示两个基线。",
        "", "## 指标排序比较（支持量内）", "",
        "| A | B | Spearman | top10 交集 |", "|---|---|---:|---:|",
    ]
    for r in rank_comp.itertuples(index=False):
        md.append(f"| {r.metric_a} | {r.metric_b} | {r.spearman_rho:.3f} | {int(r.top10_overlap)}/10 |")
    md += ["", "## Jaccard 最高且配置零模型富集", "",
           "| 社区对 | c_ab | Jaccard [95% CI] | Lift [95% CI] | 配置 p | 双基线一致 |", "|---|---:|---|---|---:|:---:|"]
    for r in strong.head(15).itertuples(index=False):
        md.append(f"| {r.pair} | {r.c_ab} | {r.jaccard:.3f} [{r.jaccard_ci_low:.3f}, {r.jaccard_ci_high:.3f}] | {r.lift:.2f} [{r.lift_ci_low:.2f}, {r.lift_ci_high:.2f}] | {r.p_config_two_sided:.3g} | {'是' if bool(r.signal_both_baselines) else '否'} |")
    md += ["", "`Lift` 不高于 1、但配置零模型超过随机的对，只能写“在固定度数的随机混合基线之上有重叠信号，但相对边际独立没有富集”，不能写成无条件的关系更强或更弱。中心性（NetworkX）仅探索性，不作为政治影响或因果结论。"]
    (E3 / "E3_说明.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(rank_comp[["metric_a", "metric_b", "spearman_rho", "top10_overlap"]].to_string(index=False))
    print("raw top10 lift<1:", raw_top_lift_below1)
    print(strong.head(15)[["pair", "c_ab", "jaccard", "jaccard_ci_low", "jaccard_ci_high", "lift", "lift_ci_low", "lift_ci_high", "p_config_two_sided", "q_BH_config"]].to_string(index=False))
    print("both baselines", int(sup["signal_both_baselines"].sum()), "config enriched", int(sup["config_enriched"].sum()), "independence below", int(sup["independence_below"].sum()))
    print(sup[sup["independence_below"] & sup["config_enriched"]][["pair", "c_ab", "jaccard", "lift", "lift_ci_low", "lift_ci_high", "q_BH_config"]].sort_values("jaccard", ascending=False).head(12).to_string(index=False))


if __name__ == "__main__":
    main()
