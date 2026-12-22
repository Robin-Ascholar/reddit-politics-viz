"""A5 报告图 1–6：门槛、归一化、社区网络、桥梁不确定性、证据样例、稳健性。"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.colors import Normalize, LinearSegmentedColormap
from matplotlib.cm import ScalarMappable
import networkx as nx

from a5lib import ROOT, CACHE, ensure_dirs, SEED

E6 = ROOT / "E6_正式分析与交付"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 160
plt.rcParams["savefig.dpi"] = 190
plt.rcParams["axes.spines.top"] = False
plt.rcParams["axes.spines.right"] = False
plt.rcParams["axes.titleweight"] = "bold"
plt.rcParams["axes.titlesize"] = 12.5
plt.rcParams["axes.labelsize"] = 10.5
plt.rcParams["xtick.labelsize"] = 9
plt.rcParams["ytick.labelsize"] = 9
BLUE = "#2f6b9a"; ORANGE = "#d97706"; GREEN = "#318365"; GREY = "#7b8794"; RED = "#b23a48"
PURPLE = "#7b61a8"


def finish(fig, name: str):
    fig.savefig(E6 / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


def fig1():
    g = pd.read_csv(ROOT / "E2_活跃门槛与支持量" / "E2_门槛网格.csv", encoding="utf-8-sig")
    g = g[g["r"] == 1].sort_values("m")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.3, 4.4), gridspec_kw={"width_ratios": [1.2, 1]})
    x = np.arange(len(g))
    w = 0.36
    ax1.bar(x - w / 2, g["eligible_accounts_with_edge"], w, color=BLUE, label="活跃账号（W≥m）")
    ax1.bar(x + w / 2, g["bridges_k_ge2"], w, color=ORANGE, label="其中跨≥2社区")
    for i, r in enumerate(g.itertuples(index=False)):
        ax1.text(i - w / 2, r.eligible_accounts_with_edge * 1.02, f"{int(r.eligible_accounts_with_edge):,}", ha="center", va="bottom", fontsize=8)
        ax1.text(i + w / 2, r.bridges_k_ge2 * 1.02, f"{int(r.bridges_k_ge2):,}", ha="center", va="bottom", fontsize=8)
    ax1.set_xticks(x, [str(int(v)) for v in g["m"]])
    ax1.set_xlabel("总消息门槛 m（去重指纹；r=1）")
    ax1.set_ylabel("账号数")
    ax1.set_ylim(0, g["eligible_accounts_with_edge"].max() * 1.16)
    ax1.set_title("A. 门槛越高，保留的活跃与跨社区账号越少")
    ax1.legend(frameon=False, loc="upper right", fontsize=9)
    # highlight m=5
    idx5 = int(np.where(g["m"].to_numpy() == 5)[0][0])
    for ax in (ax1, ax2):
        ax.axvspan(idx5 - 0.45, idx5 + 0.45, color="#f2c14e", alpha=0.12, zorder=-1)
    ax1.axvline(idx5, color="#b58900", ls=":", lw=1)

    ax2.plot(x, g["coverage_of_valid_messages"] * 100, marker="o", lw=2.2, color=BLUE, label="覆盖有效消息（%）")
    ax2.set_xticks(x, [str(int(v)) for v in g["m"]])
    ax2.set_xlabel("总消息门槛 m")
    ax2.set_ylabel("覆盖有效消息（%）", color=BLUE)
    ax2.tick_params(axis="y", labelcolor=BLUE)
    ax2.set_ylim(0, 108)
    ax2b = ax2.twinx()
    ax2b.spines["right"].set_visible(True)
    ax2b.plot(x, g["pairs_supported"], marker="s", lw=1.8, color=ORANGE, label="支持社区对（个）")
    ax2b.set_ylabel("支持社区对（c≥10 且两侧 n≥30）", color=ORANGE)
    ax2b.tick_params(axis="y", labelcolor=ORANGE)
    ax2b.set_ylim(0, max(g["pairs_supported"].max() * 1.15, 30))
    ax2.set_title("B. 覆盖与支持量在 m=5 之后明显下降")
    lines1, labels1 = ax2.get_legend_handles_labels(); lines2, labels2 = ax2b.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, frameon=False, loc="lower left", fontsize=8.5)
    fig.suptitle("A5 E2｜活跃门槛网格（确认自动账号已移除；黄底为主候选 m=5）", y=1.02, fontsize=14, fontweight="bold")
    fig.tight_layout()
    finish(fig, "图1_门槛网格.png")


def fig2():
    p = pd.read_csv(E6 / "A5_社区对_共参与.csv", encoding="utf-8-sig")
    s = p[p["support_ok"]].copy()
    tiers = ["A_双基线一致", "B_仅配置零模型", "C_描述性未校准"]
    colors = {"A_双基线一致": GREEN, "B_仅配置零模型": ORANGE, "C_描述性未校准": GREY}
    labels = {"A_双基线一致": "A 双基线一致", "B_仅配置零模型": "B 仅配置零模型", "C_描述性未校准": "C 描述性未校准"}
    fig, ax = plt.subplots(figsize=(10.8, 5.8))
    for t in tiers:
        sub = s[s["tier"] == t]
        ax.scatter(sub["c_ab"], sub["jaccard"], s=np.where(sub["tier"] == "A", 42, 27), c=colors[t], alpha=0.82, edgecolors="white", linewidths=0.4, label=labels[t], zorder=3)
    ax.set_xscale("log")
    ax.set_xlabel("原始共同活跃账号数 c_ab（对数轴）")
    ax.set_ylabel("Jaccard = c_ab / (n_a+n_b−c_ab)")
    ax.set_title("A5 E3｜原始计数高的对，不一定相对重合强（96 个支持对）")
    ax.grid(alpha=0.18, which="both", axis="y")
    # Annotate selected points with manual offsets (pair ASCII).
    annots = {
        "seculartalk--themajorityreport": (-8, 12, "right"),
        "conservative--republican": (0, 11, "center"),
        "hasan_piker--themajorityreport": (10, 3, "left"),
        "news--worldnews": (8, 6, "left"),
        "hasan_piker--seculartalk": (-5, -14, "right"),
        "themajorityreport--vaushv": (8, 4, "left"),
        "thedavidpakmanshow--vaushv": (8, 0, "left"),
        "destiny--neoliberal": (10, -20, "left"),
        "democrats--politics": (-12, 12, "right"),
        "neoliberal--politics": (8, -2, "left"),
    }
    for pair, (dx, dy, ha) in annots.items():
        rr = s[s["pair"] == pair]
        if len(rr) == 0:
            continue
        r = rr.iloc[0]
        ax.annotate(pair, (r["c_ab"], r["jaccard"]), xytext=(dx, dy), textcoords="offset points", ha=ha,
                    fontsize=7.3, color="#243746",
                    arrowprops=dict(arrowstyle="-", color="#9aa5b1", lw=0.55, shrinkA=1, shrinkB=1))
    ax.legend(frameon=False, loc="upper left", fontsize=9.5)
    ax.text(0.99, 0.98, "B：destiny–neoliberal、democrats–politics 等\nJaccard 较高，但相对边际独立的 Lift<1 或 CI 含 1\n→ 结论依赖采用哪个零模型基线", transform=ax.transAxes, ha="right", va="top", fontsize=8.7, color="#5b3a00",
            bbox=dict(boxstyle="round,pad=0.45", fc="#fff7e7", ec="#e5c07b", alpha=0.95))
    fig.tight_layout()
    finish(fig, "图2_原始计数_vs_Jaccard.png")


def fig3():
    p = pd.read_csv(E6 / "A5_社区对_共参与.csv", encoding="utf-8-sig")
    net = pd.read_csv(E6 / "A5_社区网络指标.csv", encoding="utf-8-sig").set_index("community")
    a = p[p["tier"] == "A_双基线一致"].copy()
    G = nx.Graph()
    for r in a.itertuples(index=False):
        G.add_edge(r.a, r.b, weight=float(r.jaccard), c=int(r.c_ab))
    comps = sorted(nx.connected_components(G), key=len, reverse=True)
    vals = np.array([net.loc[n, "strength_jaccard"] if n in net.index else np.nan for n in G.nodes()])
    norm = Normalize(vmin=np.nanmin(vals), vmax=np.nanmax(vals))
    cmap = LinearSegmentedColormap.from_list("a5", ["#d7e8f3", "#4b8db8", "#8c4a7e"])
    node_num = {n: i + 1 for i, n in enumerate(sorted(G.nodes()))}
    fig, axes = plt.subplots(1, 2, figsize=(15.0, 8.0), gridspec_kw={"width_ratios": [1.55, 1.0], "wspace": 0.08})
    for ax, comp in zip(axes, comps):
        sub = G.subgraph(comp).copy()
        title = f"连通成分（{sub.number_of_nodes()} 个社区，{sub.number_of_edges()} 条 A 级边）"
        if len(sub) > 10:
            pos = nx.spring_layout(sub, seed=2026, weight="weight", k=1.15, iterations=3000)
        else:
            pos = nx.kamada_kawai_layout(sub, weight="weight")
        # scale each component's layout separately so labels are readable
        xs = np.array([pos[n][0] for n in sub.nodes()]); ys = np.array([pos[n][1] for n in sub.nodes()])
        xr = max(xs.max() - xs.min(), 1e-9); yr = max(ys.max() - ys.min(), 1e-9)
        pos = {n: ((pos[n][0] - xs.mean()) / xr, (pos[n][1] - ys.mean()) / yr) for n in sub.nodes()}
        ns = [240 + 900 * np.sqrt((net.loc[n, "n_active"] if n in net.index else 1) / 10551) for n in sub.nodes()]
        colors = [cmap(norm(net.loc[n, "strength_jaccard"])) for n in sub.nodes()]
        widths = [0.8 + 150 * sub[u][v]["weight"] for u, v in sub.edges()]
        nx.draw_networkx_edges(sub, pos, ax=ax, width=widths, alpha=0.55, edge_color="#667788")
        nx.draw_networkx_nodes(sub, pos, ax=ax, node_size=ns, node_color=colors, edgecolors="white", linewidths=1.4)
        for n in sub.nodes():
            x, y = pos[n]
            fc = "white" if norm(net.loc[n, "strength_jaccard"]) > 0.58 else "#173047"
            ax.text(x, y, str(node_num[n]), ha="center", va="center", fontsize=8.0, fontweight="bold", color=fc)
        ax.set_title(title, fontsize=11.2, pad=6)
        ax.set_xlim(-0.78, 0.78); ax.set_ylim(-0.78, 0.78)
        ax.axis("off")
    fig.suptitle("A5 E3｜33 个双基线一致的相对重叠社区对（无向共同活跃；边宽∝Jaccard）", y=0.985, fontsize=14, fontweight="bold")
    from matplotlib.lines import Line2D
    handles = [Line2D([0], [0], marker="o", color="none", markerfacecolor=cmap(norm(net.loc[n, "strength_jaccard"])),
                      markersize=8, label=f"{node_num[n]}  {n}") for n in sorted(G.nodes())]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.47, 0.07), ncol=5, frameon=False,
               fontsize=8.1, handletextpad=0.35, columnspacing=1.2, labelspacing=0.35)
    fig.text(0.02, 0.018, "节点大小∝√n_active；节点颜色按 Jaccard 加权度；节点内数字为下方社区图例编号。仅画 A 级候选网络的 21 个社区、2 个连通成分，不表示全部 23 社区、完整网络或互动回复。\n所有边由账号—社区二部图投影，数值可回查 A5_社区对_共参与.csv；完整探索性中心性见 A5_社区网络指标.csv。", fontsize=8.4, color="#5b6770")
    sm = ScalarMappable(cmap=cmap, norm=norm); sm.set_array([])
    cb = fig.colorbar(sm, ax=axes, fraction=0.022, pad=0.02, shrink=0.8); cb.set_label("Jaccard 加权度（探索性网络指标）")
    fig.subplots_adjust(left=0.02, right=0.9, top=0.89, bottom=0.29)
    finish(fig, "图3_社区共同活跃网络_A级.png")


def fig4():
    a = pd.read_csv(E6 / "A5_账号_桥梁.csv", encoding="utf-8-sig", dtype={"account_id": str})
    stable = pd.read_csv(E6 / "A5_账号_高稳健桥梁_top20.csv", encoding="utf-8-sig", dtype={"account_id": str}).head(12)
    fig = plt.figure(figsize=(13.6, 5.6))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.05, 1.3], wspace=0.32)
    ax = fig.add_subplot(gs[0, 0])
    ax.scatter(a["W_u"], a["exp_H_u"], s=13, color="#8c98a4", alpha=0.32, linewidths=0, label="4,458 个跨≥2社区账号")
    hi = stable
    ax.scatter(hi["W_u"], hi["exp_H_u"], s=34, color=RED, alpha=0.9, edgecolors="white", linewidths=0.4, label="expH 下界前12", zorder=4)
    ax.set_xscale("log")
    ax.set_xlabel("去重消息数 W_u（对数轴）")
    ax.set_ylabel("有效广度 expH")
    ax.set_title("A. 高 expH 不一定发言多；小 W 的点很不稳定")
    ax.grid(alpha=0.2, axis="y")
    ax.legend(frameon=False, loc="upper left", fontsize=8.8)
    ax = fig.add_subplot(gs[0, 1])
    y = np.arange(len(stable))[::-1]
    ax.errorbar(stable["exp_H_u"], y, xerr=[stable["exp_H_u"] - stable["expH_ci_low"], stable["expH_ci_high"] - stable["exp_H_u"]],
                fmt="o", color=RED, ecolor="#d8a2aa", elinewidth=4.2, capsize=0, ms=5.2)
    for yy, r in zip(y, stable.itertuples(index=False)):
        ax.text(5.28, yy, f"W={int(r.W_u)} · k={int(r.k_u)}", va="center", fontsize=8.2, color="#425466")
    short = [s[-6:] for s in stable["account_id"]]
    ax.set_yticks(y, short)
    ax.set_xlim(1.6, 5.82)
    ax.set_xlabel("expH 点估计与账号内消息重抽样 95% 区间")
    ax.set_title("B. 按 expH 下界排序的前12个桥梁账号")
    ax.grid(alpha=0.2, axis="x")
    fig.suptitle("A5 E4｜桥梁账号的有效广度与不确定性（账号为不可逆 ID，仅展示末6位）", y=1.02, fontsize=13.8, fontweight="bold")
    fig.tight_layout()
    finish(fig, "图4_桥梁账号_有效广度与不确定性.png")


def fig5():
    s = pd.read_csv(E6 / "A5_内容证据_分类汇总.csv", encoding="utf-8-sig")
    order = ["E", "P", "I", "M", "O"]
    s["theme_code"] = pd.Categorical(s["theme_code"], categories=order, ordered=True)
    s = s.sort_values("theme_code")
    colors = {"E": "#376b9c", "P": "#3d8a70", "I": "#8861a6", "M": "#c07a27", "O": "#9aa4ad"}
    fig, ax = plt.subplots(figsize=(9.4, 4.4))
    y = np.arange(len(s))[::-1]
    bars = ax.barh(y, s["n"], color=[colors[c] for c in s["theme_code"]], height=0.6)
    for yy, r in zip(y, s.itertuples(index=False)):
        ax.text(r.n + 0.6, yy, f"{int(r.n)} 条 · {r.share_of_sample*100:.1f}%", va="center", fontsize=9.2)
    ax.set_yticks(y, s["theme_label"])
    ax.set_xlim(0, 37)
    ax.set_xlabel("抽到的 110 条消息中的主类条数")
    ax.set_title("A5 E4｜固定样本的跨社区发言主题编码（探索性证据样例，不可外推总体比例）")
    ax.grid(alpha=0.18, axis="x")
    ax.text(1, -0.26, "12 个抽样账号 × 19 个出现社区；单人 AI 辅助开放编码，无独立双人人工标注。O 为其他/低语境/纯链接。", transform=ax.transAxes, fontsize=8.5, color="#5b6770")
    fig.tight_layout()
    finish(fig, "图5_内容证据样例主题.png")


def fig6():
    s = pd.read_csv(ROOT / "E5_稳健性" / "E5_稳健性汇总.csv", encoding="utf-8-sig")
    s = s[s["scenario"] != "R0_main"].copy()
    s["x"] = s["top10_pair_overlap_with_main"] / 10 * 100
    s["y"] = s["top20_bridge_overlap_with_main"] / 20 * 100
    cmap = {"message_unit": "#c07a27", "threshold": "#7b61a8", "community_composition": "#318365", "bot_rule": "#6b7b8c", "time_half": "#b23a48"}
    lab = {"message_unit": "消息单位", "threshold": "门槛", "community_composition": "去社区", "bot_rule": "自动账号规则", "time_half": "时间去半"}
    fig, ax = plt.subplots(figsize=(9.4, 5.8))
    for cat, g in s.groupby("category"):
        ax.scatter(g["x"], g["y"], s=70, color=cmap.get(cat, GREY), label=lab.get(cat, cat), alpha=0.9, edgecolors="white", linewidths=0.7)
    # Label selected/all points
    offsets = {"R5_second_half": (7, -2, "left"), "R2_m20_r1": (7, -1, "left"), "R3_drop_politics": (7, -2, "left"),
               "R1_occurrences_m5": (6, 4, "left"), "R4_include_confirmed_bots": (6, 3, "left"),
               "R2_m5_r3": (-4, -12, "right"), "R2_m5_r2": (-4, 5, "right"), "R3_drop_politics_destiny": (-6, -13, "right"),
               "R2_m3_r1": (-6, -12, "right"), "R2_m10_r1": (-5, 3, "right"), "R2_m10_r2": (-6, -13, "right"),
               "R5_first_half": (-5, 4, "right"), "R4_exclude_all_botlike_names": (4, 2, "left")}
    for r in s.itertuples(index=False):
        if r.scenario in offsets:
            dx, dy, ha = offsets[r.scenario]
            ax.annotate(r.scenario.replace("R1_occurrences_m5", "R1 出现次数口径").replace("R4_include_confirmed_bots", "R4 含确认自动账号").replace("R4_exclude_all_botlike_names", "R4 全删名字候选").replace("R3_drop_politics_destiny", "R3 去 politics+destiny").replace("R3_drop_politics", "R3 去 politics").replace("R5_second_half", "R5 后半段").replace("R5_first_half", "R5 前半段").replace("R2_", "R2 "),
                        (r.x, r.y), xytext=(dx, dy), textcoords="offset points", fontsize=7.7, ha=ha, color="#30404d")
    ax.plot([0, 100], [0, 100], ls="--", color="#a7b0b8", lw=1)
    ax.set_xlim(20, 101); ax.set_ylim(0, 104)
    ax.set_xlabel("Top10 社区对与主口径的重合（%）")
    ax.set_ylabel("Top20 桥梁账号（按 expH）与主口径的重合（%）")
    ax.set_title("A5 E5｜门槛、时间与构成敏感性：哪些排名能保持？")
    ax.grid(alpha=0.2)
    ax.legend(frameon=False, fontsize=8, loc="lower left", ncol=2)
    ax.text(0.99, 0.02, "R2 门槛行缺少 rank 相关；这里只画与主口径的 Top 交集。\n时间为日历中点前后半段；不是事件因果检验。", transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color="#5b6770")
    fig.tight_layout()
    finish(fig, "图6_稳健性对照.png")


if __name__ == "__main__":
    ensure_dirs()
    fig1(); fig2(); fig3(); fig4(); fig5(); fig6()
