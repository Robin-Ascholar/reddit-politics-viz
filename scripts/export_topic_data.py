import csv
import json
import math

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

INPUT = ROOT / ".data-release" / "topics"

OUTPUT = (
    ROOT
    / "src"
    / "frontend"
    / "src"
    / "topics-e6.json"
)


def read(name):
    path = INPUT / name

    text = path.read_text(
        encoding="utf-8-sig"
    ).lstrip("\ufeff")

    return list(
        csv.DictReader(
            text.splitlines()
        )
    )


def main():
    topic_rows = read("关注份额.csv")

    names = [
        row["topic"]
        for row in topic_rows
    ]

    expected = [
        f"T{i:02}"
        for i in range(1, 14)
    ]

    if [name[:3] for name in names] != expected:
        raise ValueError("主题编号或排列顺序异常")

    rows = []

    for row in read("季度.csv"):
        q = row["q"]

        year = q[:4]

        quarter = int(q[-1])

        month = quarter * 3

        item = {
            "q": q,
            "start": f"{year}-{month - 2:02}",
            "end": f"{year}-{month:02}",
            "nC": int(row["nC"]),
            "nL": int(row["nL"]),
        }

        for group in ("C", "L"):
            values = [
                float(row[f"{group}{i}"])
                for i in range(1, 14)
            ]

            if not all(
                math.isfinite(value)
                and 0 <= value <= 1
                for value in values
            ):
                raise ValueError(
                    f"{q} {group} 主题份额异常"
                )

            if abs(sum(values) - 1) > 1e-5:
                raise ValueError(
                    f"{q} {group} 主题份额合计异常"
                )

            item[group] = values

        rows.append(item)

    if len(rows) != 50:
        raise ValueError("季度数量异常")

    quarters = [
        row["q"]
        for row in rows
    ]

    if len(set(quarters)) != len(quarters):
        raise ValueError("存在重复季度")

    if quarters != sorted(quarters):
        raise ValueError("季度顺序异常")

    result = {
        "source": "course_reddit_ideology_v1",
        "analysis": "E6_frozen_v1",
        "revision": "03f8447",
        "names": names,
        "rows": rows,
    }

    OUTPUT.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    valid = [
        row
        for row in rows
        if row["nC"] >= 30
        and row["nL"] >= 30
    ]

    print("========== EXPORT SUCCESS ==========")
    print("Output:", OUTPUT)
    print("Topics:", len(names))
    print("Quarters:", len(rows))
    print("Qualified quarters:", len(valid))
    print("Start:", rows[0]["q"])
    print("End:", rows[-1]["q"])
    print("====================================")


if __name__ == "__main__":
    main()