"""数据加载与校验。

统一入口 :func:`load_shares` 按配置返回「分享粒度」DataFrame：
- mock：调用模拟数据生成器；
- index：读取数据组本地全量 A6 分享实体索引（pkl 或 csv.gz）。
"""
from __future__ import annotations

import pandas as pd

from .a7lib import A7Config, INDEX_REQUIRED_COLUMNS, find_index_file
from .mock_data import build_mock_index


def load_shares(config: A7Config) -> pd.DataFrame:
    """加载并校验分享 DataFrame。"""
    if config.source == "mock":
        df = build_mock_index(
            n_shares=config.mock_shares,
            n_clusters=config.n_clusters,
            random_state=config.random_state,
        )
    elif config.source == "index":
        path = find_index_file(config.index_path)
        if path is None:
            raise FileNotFoundError(
                "未找到数据组全量 A6 分享实体索引，请把文件放到 "
                "src/analysis/news_exploration/input/ 或用 --index 指定路径。"
            )
        if path.name.endswith(".pkl"):
            df = pd.read_pickle(path)
        else:
            df = pd.read_csv(path, encoding="utf-8", compression="infer")
    else:
        raise ValueError(f"未知数据来源 source={config.source!r}，应为 mock 或 index。")

    return _validate(df)


def _validate(df: pd.DataFrame) -> pd.DataFrame:
    """检查必需列并规范化关键类型。"""
    missing = [c for c in INDEX_REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"A6 索引缺少必需列: {missing}")

    df["is_test"] = df["is_test"].astype(bool)
    df["body_id"] = df["body_id"].astype(int)
    df["created_utc"] = df["created_utc"].astype(int)
    return df
