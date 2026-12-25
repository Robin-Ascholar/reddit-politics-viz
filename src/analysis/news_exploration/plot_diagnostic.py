"""投影诊断图。

读取已落盘的 a7_news_points.json，绘制两张散点图：
左图按 KMeans 聚类着色，右图按主导群体（自由/保守/混合）着色。
用于直观检查二维投影的分群效果，PNG 同时可用于项目报告。
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .a7lib import OUTPUT
from .export_json import POINT_FILE

GROUP_COLORS = {
    "liberal": "#1677ff",
    "conservative": "#cf3339",
    "mixed": "#8c8c8c",
}


def main() -> None:
    data = json.loads((OUTPUT / POINT_FILE).read_text(encoding="utf-8"))
    points = data["points"]

    x = [p["x"] for p in points]
    y = [p["y"] for p in points]
    clusters = [p["clusterId"] for p in points]

    groups = []
    for p in points:
        lib = p["shareByGroup"]["liberal"]
        con = p["shareByGroup"]["conservative"]
        if lib > con:
            groups.append("liberal")
        elif con > lib:
            groups.append("conservative")
        else:
            groups.append("mixed")

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    cmap = plt.get_cmap("tab20")

    axes[0].scatter(
        x, y, c=[cmap(c % 20) for c in clusters], s=10, alpha=0.7
    )
    axes[0].set_title(
        f"By KMeans cluster (n={len(set(clusters))}, projection={data['projection']})"
    )
    axes[0].set_xlabel("component 1")
    axes[0].set_ylabel("component 2")

    for name in ("liberal", "conservative", "mixed"):
        gx = [x[i] for i in range(len(x)) if groups[i] == name]
        gy = [y[i] for i in range(len(y)) if groups[i] == name]
        axes[1].scatter(
            gx, gy, c=GROUP_COLORS[name], s=10, alpha=0.7, label=name
        )
    axes[1].legend()
    axes[1].set_title("By dominant group")
    axes[1].set_xlabel("component 1")
    axes[1].set_ylabel("component 2")

    fig.tight_layout()
    out_path = OUTPUT / f"diagnostic_{data['projection']}.png"
    fig.savefig(out_path, dpi=130)
    print(f"saved {out_path}")


if __name__ == "__main__":
    main()
