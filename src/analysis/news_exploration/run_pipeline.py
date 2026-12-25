"""A7 新闻探索空间数据处理管线｜命令行入口。

用法示例：
    # 默认：模拟数据 + PCA
    python -X utf8 -m src.analysis.news_exploration.run_pipeline

    # UMAP 投影
    python -X utf8 -m src.analysis.news_exploration.run_pipeline --projection umap

    # 正式数据：读取数据组全量索引
    python -X utf8 -m src.analysis.news_exploration.run_pipeline \
        --source index --index path/to/A6_分享实体索引.csv.gz
"""
from __future__ import annotations

import argparse

from .a7lib import A7Config
from .data_io import load_shares
from .export_json import export_all
from .pipeline import build_a7


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="A7 新闻探索空间：去重/降维/聚类/JSON 输出"
    )
    parser.add_argument("--source", choices=["mock", "index"], default="mock")
    parser.add_argument("--index", default=None, help="数据组全量索引路径")
    parser.add_argument("--projection", choices=["pca", "umap"], default="pca")
    parser.add_argument("--n-clusters", type=int, default=13)
    parser.add_argument("--max-points", type=int, default=20000)
    parser.add_argument("--mock-shares", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261225)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = A7Config(
        source=args.source,
        index_path=args.index,
        projection=args.projection,
        n_clusters=args.n_clusters,
        max_points=args.max_points,
        mock_shares=args.mock_shares,
        random_state=args.seed,
    )

    shares = load_shares(config)
    print(f"[A7] 加载分享 {len(shares)} 条（source={config.source}）")

    result = build_a7(shares, config)
    files = export_all(result, config)

    print(f"[A7] 去重正文 {result.n_total_bodies} 篇，"
          f"输出星图点 {len(result.bodies)} 个，聚类 {len(result.cluster_summary)} 个")
    if result.explained_variance:
        print(f"[A7] PCA 前两主成分解释方差比："
              f"{result.explained_variance[0]:.4f}, {result.explained_variance[1]:.4f}")
    print(f"[A7] 已写出 {len(files)} 个 JSON：{', '.join(files)}")

    # 从 manifest 重新读取质检结论，确保与落盘一致。
    from .a7lib import OUTPUT
    from .export_json import MANIFEST_FILE
    import json
    manifest = json.loads((OUTPUT / MANIFEST_FILE).read_text(encoding="utf-8"))
    qc = manifest["qualityChecks"]
    print(f"[A7] 质量检查 allPass={qc['allPass']}")
    if not qc["allPass"]:
        failed = [k for k, v in qc["checks"].items() if not v]
        raise SystemExit(f"[A7] 质检未通过：{failed}")


if __name__ == "__main__":
    main()
