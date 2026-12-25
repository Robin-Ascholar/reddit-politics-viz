"""正式数据探查：核对 A6 索引、A3 正文与词频的统计和对齐关系。

用法：
    python -X utf8 -m src.analysis.news_exploration.inspect_real
"""
from __future__ import annotations

import joblib

from .a7lib import A3_BUNDLE, TOPIC_IDS, find_index_file
from .data_io import load_shares
from .a7lib import A7Config


def main() -> None:
    index_path = find_index_file()
    print(f"索引文件: {index_path}")

    config = A7Config(source="index")
    shares = load_shares(config)

    print(f"总行数: {len(shares)}")
    print(f"列数: {shares.shape[1]}")
    print(f"is_test 计数: {shares['is_test'].value_counts().to_dict()}")

    dev = shares[~shares["is_test"]]
    print(f"非测试集分享: {len(dev)}")
    print(f"非测试集去重正文: {dev['body_hash'].nunique()}")
    print(f"全量去重正文: {shares['body_hash'].nunique()}")

    print(f"社区分布(全量): {shares['g'].value_counts().to_dict()}")
    print(f"时间范围: {shares['date_utc'].min()} ~ {shares['date_utc'].max()}")
    print(f"主题列完整: {all(t in shares.columns for t in TOPIC_IDS)}")

    # A3 正文与词频对齐核对。
    hashes = joblib.load(A3_BUNDLE / "hashes.joblib")
    texts = joblib.load(A3_BUNDLE / "texts.joblib")
    print(f"\nhashes 数: {len(hashes)}; texts 数: {len(texts)}")
    print(f"texts 均非空: {all(isinstance(t, str) and t.strip() for t in texts[:1000])}")

    from scipy import sparse
    t1 = sparse.load_npz(A3_BUNDLE / "t1_counts.npz")
    vocab = joblib.load(A3_BUNDLE / "t1_vocab.joblib")
    print(f"t1 形状: {t1.shape}; 词表数: {len(vocab)}; nnz: {t1.nnz}")

    # A6 唯一 hash 排序后是否与 hashes 一致。
    a6_unique = sorted(shares["body_hash"].unique())
    print(f"A6 唯一 hash 与 A3 hashes 一致: {a6_unique == list(hashes)}")


if __name__ == "__main__":
    main()
