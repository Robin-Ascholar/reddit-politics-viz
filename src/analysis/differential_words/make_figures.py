"""Render compact figures used in the A3 report (matplotlib, headless)."""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

from a3lib import E4, E5

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
RED, BLUE, GREY = "#cf3339", "#1677ff", "#8c8c8c"


def fig_raw_audit():
    audit = pd.read_csv(E5 / "E5_人工审查_Top60.csv", keep_default_na=False)
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.2))
    for ax, side in zip(axes, ("C", "L")):
        x = audit[audit.direction == side].sort_values("rank_boot_z").head(12)
        sub = x.interpretive_substantive.astype(str).str.lower().eq("true").to_numpy()
        ax.barh(np.arange(len(x)), abs(x.z_boot), color=[RED if v else "#d9d9d9" for v in sub], edgecolor="white")
        ax.set_yticks(np.arange(len(x)), x.term)
        ax.invert_yaxis()
        ax.set_xlabel("|bootstrap z|  （原始自然构成，去重正文）")
        ax.set_title(("保守派 C" if side == "C" else "自由派 L") + "：原始 WLO 主榜前 12 词")
        for i, v in enumerate(abs(x.z_boot)):
            ax.text(v + 0.7, i, f"{v:.1f}", va="center", fontsize=8)
    axes[0].legend(handles=[Patch(facecolor=RED, label="人工审为议题/政策/政治主体"),
                            Patch(facecolor="#d9d9d9", label="媒体名/署名/模板/通用词")],
                   loc="lower right", fontsize=8)
    fig.suptitle("原始差异词前列包含大量来源与页面模板信号（仅作诊断）", fontsize=14)
    fig.tight_layout(rect=(0, 0, 1, .96))
    fig.savefig(E5 / "图1_原始Top词审计.png", dpi=170)
    plt.close(fig)


def fig_sensitivity():
    s = pd.read_csv(E4 / "E4_口径汇总.csv")
    names = ["R1_main_period", "R1_quarter_balanced", "R2_common_sources", "R3_source_balanced", "R3_source_equal", "R4_drop_own_top_source"]
    labels = ["主时期", "季度平衡", "共同来源", "来源平衡", "来源等权", "去各自头部"]
    x = s.set_index("variant").loc[names]
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    yy = np.arange(len(names))
    ax.barh(yy - .18, x.jaccard_top50_vs_R0_C, height=.36, color=RED, label="Top50 保留 Jaccard（C）")
    ax.barh(yy + .18, x.jaccard_top50_vs_R0_L, height=.36, color=BLUE, label="Top50 保留 Jaccard（L）")
    ax.set_yticks(yy, labels); ax.invert_yaxis(); ax.set_xlim(0, 1.02)
    ax.set_xlabel("与 R0 自然构成 Top50 的重合度（Jaccard，越高越一致）")
    ax.set_title("来源标准化后原始差异词排名大幅改变")
    for i in range(len(names)):
        ax.text(x.jaccard_top50_vs_R0_C.iloc[i] + .012, i - .18, f"{x.jaccard_top50_vs_R0_C.iloc[i]:.2f}", va="center", fontsize=8)
        ax.text(x.jaccard_top50_vs_R0_L.iloc[i] + .012, i + .18, f"{x.jaccard_top50_vs_R0_L.iloc[i]:.2f}", va="center", fontsize=8)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.15), ncol=2, frameon=False)
    fig.tight_layout(rect=(0, .06, 1, 1))
    fig.savefig(E4 / "图2_来源与时间敏感性.png", dpi=170)
    plt.close(fig)


def fig_source_robust():
    s = pd.read_csv(E5 / "E5_源平衡_全部合格词.csv", keep_default_na=False, na_values=[])
    for c in ("wlo_main", "both_direction_concordant"):
        s[c] = s[c].astype(str).str.lower().eq("true")
    c_terms = ["china", "chinese", "dems", "virus", "coronavirus", "masks", "floyd", "australia", "officers", "iran"]
    l_terms = ["sanders", "clinton", "bernie", "medicare", "vermont", "progressives", "inequality", "income", "warren", "wealthy"]
    picks = s[s.term.isin(c_terms + l_terms)].copy()
    picks["order"] = picks.term.map({t: i for i, t in enumerate(l_terms + c_terms[::-1])})
    picks = picks.sort_values("order")
    fig, ax = plt.subplots(figsize=(10.6, 7.9))
    colors = [RED if d == "C" else BLUE for d in picks.direction]
    ax.errorbar(picks.delta, np.arange(len(picks)),
                xerr=[picks.delta - picks.ci_low, picks.ci_high - picks.delta], fmt="none", ecolor="#555555", capsize=3, lw=1.2)
    ax.scatter(picks.delta, np.arange(len(picks)), c=colors, s=36, zorder=3)
    ax.axvline(0, color="#777", lw=1, ls="--")
    ax.set_yticks(np.arange(len(picks)), picks.term)
    ax.set_xlabel("来源平衡 WLO δ（log-odds，C−L；<0 更偏自由派，>0 更偏保守派）")
    ax.set_title("同时通过自然构成与来源平衡主榜、方向一致且双侧出现率≥0.5% 的示例词")
    ax.legend(handles=[Patch(facecolor=RED, label="更偏保守派 C"), Patch(facecolor=BLUE, label="更偏自由派 L")], loc="lower right")
    fig.text(.01, .012, "点为 δ；线段为 500 次正文簇 bootstrap 95% 百分位区间。仅为来源平衡敏感性，不是因果效应；全部结果见 CSV。", fontsize=8, color="#444")
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(E5 / "图3_来源平衡稳健示例词.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    fig_raw_audit()
    fig_sensitivity()
    fig_source_robust()
    print("figures written")
