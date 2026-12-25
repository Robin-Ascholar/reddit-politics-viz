"""A7 新闻探索空间：共享路径、常量、配置与辅助函数。

本模块为「交互式政治新闻探索空间」提供数据处理与降维聚类层：
正文去重 -> 13 维主题权重 PCA/UMAP 投影 -> 聚类 -> 关键词/代表新闻 -> JSON。
A1-A6 冻结产物一律视为只读，不重新训练主题模型。

所有脚本用 ``python -X utf8`` 从仓库根目录运行，例如：
    python -X utf8 -m src.analysis.news_exploration.run_pipeline
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

# ----------------------------------------------------------------------------
# 路径
# ----------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent                 # .../analysis/news_exploration
ANALYSIS = ROOT.parent                                # .../analysis
SRC = ANALYSIS.parent                                 # .../src
REPO = SRC.parent                                     # 仓库根目录
OUTPUT = ROOT / "output"                              # A7 JSON 产物目录

# A6 已入库的主题元数据（含 13 主题完整名称等）。
A6_TOPIC_META = REPO / "reports" / "A6" / "E3_导出契约" / "A6_主题元数据.csv"

# 数据组本地全量「A6 分享实体索引」的候选位置（按数据契约不进 git）。
# 拿到文件后放到其中任一位置，或用 --index 显式指定。
DEFAULT_INDEX_CANDIDATES = [
    ROOT / "input" / "A7_input_bundle" / "A6_分享实体索引.csv.gz",
    ROOT / "input" / "A6_分享实体索引.csv.gz",
    ROOT / "input" / "A6_分享实体索引.pkl",
    REPO / "data" / "local" / "A6_分享实体索引.csv.gz",
    REPO / "data" / "local" / "A6_分享实体索引.pkl",
]

# A3 cache（正文/词频）所在的 bundle 目录，供关键词与摘录使用。
A3_BUNDLE = ROOT / "input" / "A7_input_bundle"

# ----------------------------------------------------------------------------
# 锁定口径常量
# ----------------------------------------------------------------------------
TOPIC_IDS = [f"T{i:02d}" for i in range(1, 14)]

# 13 个展示主题的中文短名（与 A6 主题元数据一致）。
TOPIC_LABELS: dict[str, str] = {
    "T01": "经济与环境政策",
    "T02": "社会与教育",
    "T03": "国会与政治资金",
    "T04": "外交与移民",
    "T05": "公共安全",
    "T06": "选举与民调",
    "T07": "特朗普与拜登",
    "T08": "医疗与公共卫生",
    "T09": "社会价值观",
    "T10": "俄罗斯干预选举调查",
    "T11": "司法与法律",
    "T12": "克林顿与桑德斯",
    "T13": "罗姆尼",
}

# 社区分组：数据组用单字母 C/L，前端接口统一用英文全称小写。
GROUP_FROM_CODE: dict[str, str] = {"C": "conservative", "L": "liberal"}
GROUP_CODE: dict[str, str] = {"conservative": "C", "liberal": "L"}
GROUP_LABEL = {"C": "Conservative", "L": "Liberal"}

# 锁定颜色口径（与前端 V1-V6 保持一致）。
COLORS = {
    "liberal": "#1677ff",
    "conservative": "#cf3339",
    "unknown": "#8c8c8c",
}

SEED = 20261225
A7_VERSION = "A7-v1.0"

# 正式 A6 索引里需要的字段（数据组契约，见 A6_E1_字段字典）。
INDEX_REQUIRED_COLUMNS = [
    "share_id", "g", "idx", "body_hash", "body_id", "article_id",
    "is_test", "created_utc", "date_utc", "quarter", "source",
    "primary_topic", "share_count_body", "sentiment", "url",
    *TOPIC_IDS,
]


# ----------------------------------------------------------------------------
# 配置
# ----------------------------------------------------------------------------
@dataclass
class A7Config:
    """A7 管线参数，可被命令行覆盖。"""

    # 数据来源：mock=模拟数据；index=数据组全量索引。
    source: str = "mock"
    # 全量索引路径（None 时按 DEFAULT_INDEX_CANDIDATES 自动查找）。
    index_path: str | None = None
    # 投影方法：pca（确定性、默认）或 umap。
    projection: str = "pca"
    # 聚类数，默认对齐 13 个展示主题。
    n_clusters: int = 13
    # 星图最大点数（分层采样上限）；0 表示保留全部。
    max_points: int = 20000
    # 模拟数据的原始分享条数。
    mock_shares: int = 2000
    random_state: int = SEED
    # UMAP 参数。
    umap_n_neighbors: int = 15
    umap_min_dist: float = 0.1
    umap_metric: str = "cosine"
    # 每个聚类提取的关键词数、代表新闻数。
    n_keywords: int = 12
    n_exemplars: int = 3

    def to_dict(self) -> dict:
        return asdict(self)


# ----------------------------------------------------------------------------
# 辅助函数
# ----------------------------------------------------------------------------
def ensure_dirs() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)


def json_dump(obj, path: Path) -> None:
    """统一 JSON 写出：UTF-8、不转义中文、缩进 2 格。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )


def round_float(value, ndigits: int = 6):
    """安全地把 numpy 标量/浮点四舍五入，None 原样返回。"""
    if value is None:
        return None
    return round(float(value), ndigits)


def find_index_file(explicit: str | None = None) -> Path | None:
    """定位数据组全量索引文件，找不到返回 None。"""
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None
    for candidate in DEFAULT_INDEX_CANDIDATES:
        if candidate.exists():
            return candidate
    return None
