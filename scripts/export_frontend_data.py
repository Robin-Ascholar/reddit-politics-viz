import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

INPUT_DIR = ROOT / ".data-release" / "analysis"

OUTPUT_FILE = (
    ROOT
    / "src"
    / "frontend"
    / "src"
    / "course.json"
)


def read_csv(filename):
    path = INPUT_DIR / filename

    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as f:
        return list(csv.DictReader(f))


# ============================
# 1. 月度统计
# ============================

monthly = read_csv("monthly_counts.csv")

groups = [
    "liberal",
    "conservative",
]

months = sorted({
    row["month"]
    for row in monthly
})

counts = {
    (
        row["month"],
        row["community"],
    ): int(row["recommended"])

    for row in monthly
}


# ============================
# 2. 政治事件配置
# ============================

event_config = json.loads(
    (INPUT_DIR / "events.json").read_text(
        encoding="utf-8-sig"
    )
)

dates = {
    event["id"]: event["date"]
    for event in event_config
}


# ============================
# 3. 事件窗口统计
# ============================

events = []

for row in read_csv("events.csv"):

    event_id = row["event_id"]

    if dates[event_id] != row["date"]:
        raise ValueError(
            f"事件日期不一致：{event_id}"
        )

    events.append({
        "id": event_id,
        "date": dates[event_id],

        "group": row["community"],

        "days": int(
            row["window_days"]
        ),

        "before": int(
            row["before_recommended"]
        ),

        "day": int(
            row["day_recommended"]
        ),

        "after": int(
            row["after_recommended"]
        ),
    })


# ============================
# 4. 时间匹配词项统计
# ============================

terms = []

for row in read_csv("top_terms.csv"):

    if row["cohort"] != "time_matched":
        continue

    item = {
        "word": row["term"],
    }

    for group in groups:

        document_frequency = int(
            row[group + "_df"]
        )

        sample_count = int(
            row[group + "_n"]
        )

        if sample_count <= 0:
            raise ValueError(
                f"样本数量异常：{group}"
            )

        item[group] = (
            1000
            * document_frequency
            / sample_count
        )

    terms.append(item)


# 按两组出现率差异的绝对值排序

terms.sort(
    key=lambda item: abs(
        item["liberal"]
        - item["conservative"]
    ),
    reverse=True,
)


# ============================
# 5. 数据一致性检查
# ============================

expected = {
    (event_id, group, window)

    for event_id in dates
    for group in groups
    for window in [7, 14, 30]
}

actual = {
    (
        item["id"],
        item["group"],
        item["days"],
    )
    for item in events
}

if len(months) != 163:
    raise ValueError("月度数量与 v1.2 基准不一致")

if len(monthly) != len(counts):
    raise ValueError("存在重复月度统计记录")

if len(counts) != 326:
    raise ValueError("月度分组数量异常")

if sum(counts.values()) != 225145:
    raise ValueError("推荐质量档记录总数异常")

if len(terms) != 50:
    raise ValueError("差异词数量异常")

if actual != expected or len(events) != 18:
    raise ValueError("事件统计窗口不完整")


# ============================
# 6. 构造前端 JSON
# ============================

data = {
    "source": "course_reddit_ideology_v1",

    "months": months,

    "events": events,

    "terms": terms,

    "liberal": [
        counts[month, "liberal"]
        for month in months
    ],

    "conservative": [
        counts[month, "conservative"]
        for month in months
    ],
}


# ============================
# 7. 写入文件
# ============================

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_FILE.write_text(
    json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
    ) + "\n",
    encoding="utf-8",
)


print("========== EXPORT SUCCESS ==========")
print("Output:", OUTPUT_FILE)
print("Months:", len(months))
print("Records:", sum(counts.values()))
print("Liberal:", sum(data["liberal"]))
print("Conservative:", sum(data["conservative"]))
print("Event rows:", len(events))
print("Terms:", len(terms))
print("====================================")