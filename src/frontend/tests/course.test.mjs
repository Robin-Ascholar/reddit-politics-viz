import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const data = JSON.parse(
  readFileSync(
    new URL("../src/course.json", import.meta.url),
    "utf8",
  ).replace(/^\uFEFF/, ""),
);

const sum = (values) =>
  values.reduce((total, value) => total + value, 0);

const groups = ["liberal", "conservative"];

const eventDates = [
  "2016-11-08",
  "2020-11-03",
  "2021-01-06",
];

const windows = [7, 14, 30];

function checkCount(value) {
  assert.ok(
    Number.isSafeInteger(value) && value >= 0,
    `记录数量异常：${value}`,
  );
}

// 1. 数据来源
test("真实数据：课程语料来源标识正确", () => {
  assert.equal(
    data.source,
    "course_reddit_ideology_v1",
  );

  assert.ok(!data.source.includes("mock"));
});

// 2. 数据结构
test("真实数据：核心数据结构完整", () => {
  for (const field of [
    "months",
    "liberal",
    "conservative",
    "events",
    "terms",
  ]) {
    assert.ok(
      Array.isArray(data[field]),
      `${field} 应为数组`,
    );

    assert.ok(
      data[field].length > 0,
      `${field} 不能为空`,
    );
  }
});

// 3. 月份范围
test("真实数据：历史月份范围正确", () => {
  assert.equal(data.months.length, 163);

  assert.equal(data.months[0], "2008-02");

  assert.equal(data.months.at(-1), "2021-08");
});

// 4. 月份连续性
test("真实数据：月份连续且不存在重复", () => {
  assert.equal(
    new Set(data.months).size,
    data.months.length,
  );

  data.months.forEach((month, index) => {
    const expected = new Date(
      Date.UTC(2008, 1 + index, 1),
    )
      .toISOString()
      .slice(0, 7);

    assert.equal(
      month,
      expected,
      `第 ${index + 1} 个月份不连续`,
    );
  });
});

// 5. 月度统计完整性
test("真实数据：两组月度记录与时间轴对齐", () => {
  for (const group of groups) {
    assert.equal(
      data[group].length,
      data.months.length,
    );

    data[group].forEach(checkCount);
  }
});

// 6. 真实记录总量
test("真实数据：推荐质量档记录总量正确", () => {
  const liberal = sum(data.liberal);
  const conservative = sum(data.conservative);

  assert.equal(liberal, 22443);

  assert.equal(conservative, 202702);

  assert.equal(
    liberal + conservative,
    225145,
  );
});

// 7. 归一化趋势
test("真实数据：归一化结果范围正确", () => {
  for (const group of groups) {
    const maximum = Math.max(...data[group]);

    assert.ok(maximum > 0);

    const normalized = data[group].map(
      (value) => (value / maximum) * 100,
    );

    assert.equal(Math.max(...normalized), 100);

    for (const value of normalized) {
      assert.ok(Number.isFinite(value));

      assert.ok(value >= 0 && value <= 100);
    }
  }
});

// 8. 月度占比
test("真实数据：非空月份两组占比之和为100%", () => {
  data.months.forEach((month, index) => {
    const liberal = data.liberal[index];
    const conservative = data.conservative[index];

    const total = liberal + conservative;

    if (total === 0) {
      return;
    }

    const left = (liberal / total) * 100;
    const right = (conservative / total) * 100;

    assert.ok(
      Math.abs(left + right - 100) < 1e-8,
      `${month} 月度占比异常`,
    );
  });
});

// 9. 事件数量
test("真实数据：三个政治事件数据完整", () => {
  assert.equal(data.events.length, 18);

  const dates = [
    ...new Set(data.events.map((row) => row.date)),
  ].sort();

  assert.deepEqual(dates, eventDates);
});

// 10. 事件窗口完整性
test("真实数据：7天、14天、30天事件窗口完整", () => {
  for (const date of eventDates) {
    for (const days of windows) {
      for (const group of groups) {
        const rows = data.events.filter(
          (row) =>
            row.date === date &&
            row.days === days &&
            row.group === group,
        );

        assert.equal(
          rows.length,
          1,
          `${date} ${days}天 ${group} 数据缺失或重复`,
        );

        const row = rows[0];

        checkCount(row.before);
        checkCount(row.day);
        checkCount(row.after);
      }
    }
  }
});

// 11. 事件窗口嵌套关系
test("真实数据：扩大事件窗口后累计记录量不减少", () => {
  for (const date of eventDates) {
    for (const group of groups) {
      const rows = data.events
        .filter(
          (row) =>
            row.date === date &&
            row.group === group,
        )
        .sort((a, b) => a.days - b.days);

      assert.equal(rows.length, 3);

      for (let i = 1; i < rows.length; i++) {
        assert.ok(
          rows[i].before >= rows[i - 1].before,
        );

        assert.ok(
          rows[i].after >= rows[i - 1].after,
        );

        assert.equal(
          rows[i].day,
          rows[i - 1].day,
          "不同窗口的事件当天数量应一致",
        );
      }
    }
  }
});

// 12. 已知事件统计结果
test("真实数据：三个事件的7天窗口基准值正确", () => {
  const expected = [
    ["2016-11-08", "liberal", 54, 8, 101],
    ["2016-11-08", "conservative", 292, 44, 397],

    ["2020-11-03", "liberal", 46, 3, 25],
    ["2020-11-03", "conservative", 1224, 191, 1050],

    ["2021-01-06", "liberal", 39, 10, 106],
    ["2021-01-06", "conservative", 971, 169, 1645],
  ];

  for (const [
    date,
    group,
    before,
    day,
    after,
  ] of expected) {
    const row = data.events.find(
      (item) =>
        item.date === date &&
        item.group === group &&
        item.days === 7,
    );

    assert.ok(row, `${date} ${group} 不存在`);

    assert.equal(row.before, before);

    assert.equal(row.day, day);

    assert.equal(row.after, after);
  }
});

// 13. 词汇数据完整性
test("真实数据：时间匹配样本包含50个唯一词项", () => {
  assert.equal(data.terms.length, 50);

  const words = data.terms.map(
    (item) => item.word,
  );

  assert.equal(
    new Set(words).size,
    words.length,
  );

  for (const word of words) {
    assert.equal(typeof word, "string");

    assert.ok(word.trim().length > 0);
  }
});

// 14. 词项出现率范围
test("真实数据：每千样本词项出现率范围正确", () => {
  for (const item of data.terms) {
    for (const group of groups) {
      const value = item[group];

      assert.ok(
        Number.isFinite(value),
        `${item.word} 出现率无效`,
      );

      assert.ok(
        value >= 0 && value <= 1000,
        `${item.word} 出现率超出范围`,
      );
    }
  }
});

// 15. 差异词排序
test("真实数据：词汇按两组出现率绝对差降序排列", () => {
  const differences = data.terms.map(
    (item) =>
      Math.abs(
        item.liberal - item.conservative,
      ),
  );

  for (let i = 1; i < differences.length; i++) {
    assert.ok(
      differences[i] <= differences[i - 1] + 1e-8,
      `第 ${i + 1} 个词项排序异常`,
    );
  }
});