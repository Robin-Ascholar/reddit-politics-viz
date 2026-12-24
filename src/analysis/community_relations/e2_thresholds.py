"""E2：活跃门槛网格、自动化账号规则、支持量与账号簇 bootstrap。

主口径候选在 E2 运行前固定为 m=5, r=1；网格结果用于核验该候选是否可用并写明最终冻结值。
"""
from __future__ import annotations

import itertools
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.stats import hypergeom

from a5lib import (
    ROOT, CACHE, ensure_dirs, write_json, read_json, save_df, bh_fdr,
    SEED, B, MAIN_M, MAIN_R,
)

E2 = ROOT / "E2_活跃门槛与支持量"
# 预探只发现“名字像机器人”的候选；人工抽查 104 个候选的消息后，仅将下列
# 实际自动生成模板/自述 bot 的账号作为已确认自动化账号从主口径移除。
# 其他以 robot/bot 结尾的普通讨论账号保留，避免按名字误删人类。
CONFIRMED_BOT_AUTHORS = {
    "AutoModerator": "自动版务/自动回复模板（消息自述 I am a bot / automoderator）",
    "RemindMeBot": "RemindMe 自动提醒服务模板",
    "SokkaHaikuBot": "自动 Sokka-Haiku 模板",
    "AmputatorBot": "自动 AMP 链接修正模板",
}


def exp_h_from_matrix(M: np.ndarray) -> np.ndarray:
    W = M.sum(axis=1)
    P = np.divide(M, W[:, None], out=np.zeros_like(M, dtype=float), where=W[:, None] > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        H = -np.nansum(np.where(P > 0, P * np.log(P), 0.0), axis=1)
    return np.exp(H)


def threshold_result(counts: pd.DataFrame, m: int, r: int):
    total = counts.groupby("account_id")["w"].sum()
    eligible_ids = total.index[total >= m]
    d = counts[counts["account_id"].isin(eligible_ids) & (counts["w"] >= r)].copy()
    if d.empty:
        return None
    deg = d.groupby("account_id")["community"].nunique()
    ids = deg.index.to_numpy()
    cols = sorted(d["community"].unique())
    wide = d.pivot_table(index="account_id", columns="community", values="w", aggfunc="sum", fill_value=0)
    wide = wide.reindex(index=ids, columns=cols, fill_value=0)
    M = wide.to_numpy(dtype=float)
    expH = exp_h_from_matrix(M)
    W = M.sum(axis=1)
    member = (M > 0).astype(np.int8)
    n = member.sum(axis=0).astype(int)
    C = member.T.astype(int) @ member.astype(int)
    K = len(cols)
    pair_rows = []
    for i in range(K):
        for j in range(i + 1, K):
            c = int(C[i, j])
            jac = c / (n[i] + n[j] - c) if c else 0.0
            lift = c * len(ids) / (n[i] * n[j]) if c else np.nan
            pair_rows.append((cols[i], cols[j], int(n[i]), int(n[j]), c, jac, lift))
    pairs = pd.DataFrame(pair_rows, columns=["a", "b", "n_a", "n_b", "c_ab", "jaccard", "lift"])
    supported = pairs[(pairs["c_ab"] >= 10) & (pairs["n_a"] >= 30) & (pairs["n_b"] >= 30)].copy()
    top_pairs = supported.sort_values(["jaccard", "c_ab"], ascending=[False, False]).head(10)["a"].str.cat(
        supported.sort_values(["jaccard", "c_ab"], ascending=[False, False]).head(10)["b"], sep="--"
    ).tolist()
    acct = pd.DataFrame({
        "account_id": ids,
        "W_u": W,
        "k_u": member.sum(axis=1).astype(int),
        "exp_H_u": expH,
    })
    top_bridge = acct.loc[acct["k_u"] >= 2].sort_values(["exp_H_u", "W_u", "account_id"], ascending=[False, False, True]).head(20)
    return {
        "m": m, "r": r, "eligible_accounts_with_edge": int(len(ids)),
        "total_unique_messages_eligible": int(W.sum()),
        "coverage_of_valid_messages": float(W.sum() / valid_message_total),
        "bridges_k_ge2": int((member.sum(axis=1) >= 2).sum()),
        "communities_covered": K,
        "min_community_n": int(n.min()), "median_community_n": float(np.median(n)),
        "max_community_n": int(n.max()),
        "pairs_supported": int(len(supported)),
        "wide": wide, "M": M, "cols": cols, "n": n, "pairs": pairs, "acct": acct,
        "top_bridge": top_bridge, "top_pairs": top_pairs,
        "deg": deg,
    }


def bootstrap_main(wide: pd.DataFrame, cols: list[str], n_rounds: int = B, seed: int = SEED):
    """账号整簇 bootstrap：抽账号，保留账号全部社区计数。"""
    counts = wide.to_numpy(dtype=np.int32)
    N = counts.shape[0]
    K = counts.shape[1]
    member = (counts > 0).astype(np.int32)
    rng = np.random.default_rng(seed)
    pair_idx = list(itertools.combinations(range(K), 2))
    p = len(pair_idx)
    c_boot = np.empty((n_rounds, p), dtype=np.int32)
    n_boot = np.empty((n_rounds, K), dtype=np.int32)
    for b in range(n_rounds):
        # 每个账号作为整簇；多项分布与有放回抽 N 个账号等价
        mult = rng.multinomial(N, np.full(N, 1.0 / N))
        nb = mult @ member
        Cb = (member * mult[:, None]).T @ member
        n_boot[b] = nb
        for z, (i, j) in enumerate(pair_idx):
            c_boot[b, z] = Cb[i, j]
    ia = np.array([i for i, j in pair_idx])
    ib = np.array([j for i, j in pair_idx])
    na_b = n_boot[:, ia].astype(float)
    nb_b = n_boot[:, ib].astype(float)
    cb = c_boot.astype(float)
    jac_b = np.divide(cb, na_b + nb_b - cb, out=np.zeros_like(cb), where=(na_b + nb_b - cb) > 0)
    lift_b = np.full_like(cb, np.nan, dtype=float)
    np.divide(cb * N, na_b * nb_b, out=lift_b, where=(na_b * nb_b) > 0)
    lift_b[cb == 0] = np.nan
    return pair_idx, c_boot, jac_b, lift_b, n_boot


def main() -> None:
    ensure_dirs()
    global valid_message_total
    msgs = pd.read_parquet(CACHE / "messages_public.parquet", columns=["account_id", "community", "author_valid"])
    valid_message_total = int(msgs.loc[msgs["author_valid"]].shape[0])
    counts = (
        msgs.loc[msgs["author_valid"]]
        .groupby(["account_id", "community"], sort=False).size().rename("w").reset_index()
    )
    mapping = pd.read_csv(CACHE / "account_mapping_private.csv", encoding="utf-8-sig", dtype=str)
    bot_rows = []
    bot_ids = set()
    for name, basis in CONFIRMED_BOT_AUTHORS.items():
        row = mapping[mapping["author"] == name]
        if len(row) == 0:
            continue
        aid = row.iloc[0]["account_id"]
        bot_ids.add(aid)
        w = counts.loc[counts["account_id"] == aid, "w"].sum()
        k = counts.loc[counts["account_id"] == aid, "community"].nunique()
        bot_rows.append({"author": name, "account_id": aid, "W_e0": int(w), "k_e0": int(k),
                         "rule": "confirmed_automated_template", "basis": basis})
    bot_df = pd.DataFrame(bot_rows)
    save_df(bot_df, E2 / "E2_已确认自动化账号.csv")
    # 仅名字候选（未确认）另存供 R4 敏感性，不进入主口径
    preview = pd.read_csv(CACHE / "bot_preview.csv", encoding="utf-8-sig", dtype={"account_id": str})
    preview["confirmed"] = preview["account_id"].isin(bot_ids)
    save_df(preview, E2 / "E2_名字候选机器人_不自动排除.csv")

    counts_nb = counts[~counts["account_id"].isin(bot_ids)].copy()
    results = {}
    rows = []
    for m in [1, 3, 5, 10, 20, 50]:
        for r in [1, 2, 3]:
            res = threshold_result(counts_nb, m, r)
            if res is None:
                continue
            results[(m, r)] = res
            rows.append({k: res[k] for k in [
                "m", "r", "eligible_accounts_with_edge", "total_unique_messages_eligible",
                "coverage_of_valid_messages", "bridges_k_ge2", "communities_covered",
                "min_community_n", "median_community_n", "max_community_n", "pairs_supported",
            ]})
    base = results[(MAIN_M, MAIN_R)]
    base_top20 = set(base["top_bridge"]["account_id"])
    base_deg = base["deg"]
    base_top_pairs = set(base["top_pairs"])
    for row in rows:
        res = results[(row["m"], row["r"])]
        t20 = set(res["top_bridge"]["account_id"])
        inter = len(base_top20 & t20)
        row["top20_bridge_overlap_with_main"] = inter
        row["top20_bridge_jaccard_with_main"] = inter / (len(base_top20 | t20) or 1)
        row["top10_pair_overlap_with_main"] = len(base_top_pairs & set(res["top_pairs"]))
        row["bridge_overlap_with_main"] = len(set(base_deg.index[base_deg >= 2]) & set(res["deg"].index[res["deg"] >= 2]))
    grid = pd.DataFrame(rows)
    save_df(grid, E2 / "E2_门槛网格.csv")

    # 主口径的实际冻结结果
    selected = base
    assert selected["m"] == MAIN_M and selected["r"] == MAIN_R
    acct = selected["acct"].copy()
    acct["bot_confirmed_excluded"] = False
    acct["bot_name_candidate_unconfirmed"] = acct["account_id"].isin(preview["account_id"]) & ~acct["account_id"].isin(bot_ids)
    acct["bridge_k_ge2"] = acct["k_u"] >= 2
    # primary community = 该账号 weight 最大的社区（w 相同时取字典序首项，仅描述）
    wide = selected["wide"]
    primary = wide.idxmax(axis=1)
    maxshare = wide.max(axis=1) / wide.sum(axis=1)
    acct = acct.merge(pd.DataFrame({"account_id": primary.index, "primary_community": primary.values,
                                    "max_share": maxshare.values}), on="account_id", how="left")
    acct["W_e0_total"] = acct["W_u"]
    save_df(acct, E2 / "E2_主口径_账号表.csv")
    wide.to_parquet(CACHE / "main_counts_matrix.parquet")
    acct.to_csv(CACHE / "main_accounts.csv", index=False, encoding="utf-8-sig")

    # 账号簇 bootstrap
    pair_idx, c_boot, jac_boot, lift_boot, n_boot = bootstrap_main(wide, selected["cols"])
    p = len(pair_idx)
    c_lo, c_hi = np.percentile(c_boot, [2.5, 97.5], axis=0)
    j_lo, j_hi = np.nanpercentile(jac_boot, [2.5, 97.5], axis=0)
    l_lo, l_hi = np.nanpercentile(lift_boot, [2.5, 97.5], axis=0)
    pairs = selected["pairs"].copy()
    pairs["jaccard_ci_low"] = j_lo
    pairs["jaccard_ci_high"] = j_hi
    pairs["lift_ci_low"] = l_lo
    pairs["lift_ci_high"] = l_hi
    pairs["c_ci_low"] = c_lo
    pairs["c_ci_high"] = c_hi
    pairs["expected_c"] = pairs["n_a"] * pairs["n_b"] / len(wide)
    # 解析超几何双侧 p（独立性基线）；作为零模型的一个参照，最终还做配置随机化
    ps = []
    for row in pairs.itertuples(index=False):
        c = int(row.c_ab)
        hi = hypergeom.sf(c - 1, len(wide), int(row.n_a), int(row.n_b))
        lo = hypergeom.cdf(c, len(wide), int(row.n_a), int(row.n_b))
        ps.append(min(1.0, 2.0 * min(float(hi), float(lo))))
    pairs["p_hypergeom_two_sided"] = ps
    pairs["support_ok"] = (pairs["c_ab"] >= 10) & (pairs["n_a"] >= 30) & (pairs["n_b"] >= 30)
    pairs["q_BH_hypergeom"] = np.nan
    ok = pairs["support_ok"].to_numpy()
    pairs.loc[ok, "q_BH_hypergeom"] = bh_fdr(pairs.loc[ok, "p_hypergeom_two_sided"].to_numpy())
    pairs["support_status"] = np.where(pairs["support_ok"], "supported", "low_support")
    pairs["pair"] = pairs["a"] + "--" + pairs["b"]
    pairs = pairs.sort_values(["support_ok", "jaccard", "c_ab"], ascending=[False, False, False]).reset_index(drop=True)
    save_df(pairs, E2 / "E2_社区对_bootstrap初表.csv")
    pairs.to_csv(CACHE / "pairs_main_bootstrap.csv", index=False, encoding="utf-8-sig")
    np.savez_compressed(CACHE / "bootstrap_pairs.npz", pair_idx=np.array(pair_idx, dtype=np.int16),
                        c_boot=c_boot, jac_boot=jac_boot.astype(np.float32), lift_boot=lift_boot.astype(np.float32),
                        n_boot=n_boot, seed=SEED, B=B)

    # 门槛决定的证据
    g = grid[(grid["m"] == MAIN_M) & (grid["r"] == MAIN_R)].iloc[0].to_dict()
    decision = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "seed": SEED, "B": B,
        "confirmed_bot_authors": sorted(CONFIRMED_BOT_AUTHORS.keys()),
        "confirmed_bot_account_ids": sorted(bot_ids),
        "bot_rule": "仅移除消息模板/自述可确认的自动化账号；不以名字含 bot/robot 自动删普通账号；名字候选 104 个另存敏感性。",
        "main_m": MAIN_M, "main_r": MAIN_R,
        "main_m_rationale": "m=5 是候选起点；兼顾保留 19,8xx 个活跃账号、4,4xx 个跨社区账号及足够社区对支持，避免把中位 2 条消息的一次性账号当稳定活跃。最终由门槛网格、覆盖、Jaccard 稳定性与敏感性说明。",
        "selected_grid": {k: (float(v) if isinstance(v, (np.floating,)) else int(v) if isinstance(v, (np.integer,)) else v) for k, v in g.items()},
        "N_active": int(len(wide)), "bridges": int((acct["k_u"] >= 2).sum()),
        "communities": len(selected["cols"]),
        "community_sizes": dict(zip(selected["cols"], selected["n"].astype(int).tolist())),
        "n_pairs_total": int(len(pairs)), "n_pairs_supported": int(pairs["support_ok"].sum()),
        "support_rule": "c_ab>=10 且 n_a>=30 且 n_b>=30；低支持不进入默认排名/主结论",
        "bootstrap_unit": "account cluster (all communities/weights of an account resampled together)",
        "null_base": "hypergeometric independence plus configured bipartite randomization in E3",
        "not_selected": "m=1/3 含大量低活跃账号；m>=10/20/50 减少覆盖；r>=2 只作敏感性；不以叙事吸引力选门槛。",
    }
    write_json(E2 / "E2_主门槛决定.json", decision)

    md = [
        "# E2 活跃门槛、自动化账号与支持量", "",
        f"- 输入：E0 去重有效账号—社区计数；确认自动化账号移除 {len(bot_ids)} 个（AutoModerator、RemindMeBot、SokkaHaikuBot、AmputatorBot）。",
        f"- 主门槛冻结：**m={MAIN_M}**（总去重消息数下限）、**r={MAIN_R}**（每个社区至少 1 条去重消息）；主口径下活跃账号 **{len(wide):,}**、跨≥2 社区账号 **{int((acct['k_u']>=2).sum()):,}**、社区 23 个。",
        f"- 支持量：c_ab≥10 且两社区 n≥30 的社区对 **{int(pairs['support_ok'].sum())}/{len(pairs)}**；低支持对不进入默认排序。",
        f"- Bootstrap：账号整簇有放回抽 N={len(wide):,}，B={B}，seed={SEED}；区间为点估计的 2.5/97.5 百分位。",
        "- 机器规则：只有消息模板/自述可确认的自动账号从主口径移除；名字像 bot/robot 的 104 个候选不自动删，另存供 E5 对照。",
        "", "## 门槛网格（节选 r=1）", "",
        "| m | r | 合格活跃账号 | 其中跨≥2社区 | 保留消息数 | 最低社区n | 支持社区对 | 前20桥梁与主门槛重叠 |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, rr in grid[grid["r"] == 1].iterrows():
        md.append(f"| {int(rr['m'])} | {int(rr['r'])} | {int(rr['eligible_accounts_with_edge']):,} | {int(rr['bridges_k_ge2']):,} | {int(rr['total_unique_messages_eligible']):,} | {int(rr['min_community_n'])} | {int(rr['pairs_supported'])} | {int(rr['top20_bridge_overlap_with_main'])}/20 |")
    md += ["", "注：当前 m=5 由预探/覆盖与支持量决定并冻结；网格中其他门槛仅作 E5 稳健性。完整网格见 `E2_门槛网格.csv`。"]
    (E2 / "E2_说明.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(grid[grid["r"] == 1][["m", "r", "eligible_accounts_with_edge", "bridges_k_ge2", "coverage_of_valid_messages", "min_community_n", "pairs_supported", "top20_bridge_overlap_with_main"]].to_string(index=False))
    print("MAIN", len(wide), int((acct["k_u"] >= 2).sum()), "pairs supported", int(pairs["support_ok"].sum()))
    print("bot ids", bot_ids)
    print("top pairs by Jaccard:\n", pairs[pairs["support_ok"]].head(10)[["pair", "n_a", "n_b", "c_ab", "jaccard", "lift", "q_BH_hypergeom"]].to_string(index=False))


if __name__ == "__main__":
    main()
