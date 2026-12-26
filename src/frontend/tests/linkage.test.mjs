import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  evidenceInRange,
  withTimelineRange,
} from "../src/services/evidenceRange.ts";
import { matches } from "../src/services/a6.ts";

const evidence = JSON.parse(
  readFileSync(
    new URL("../public/data/a6_evidence.json", import.meta.url),
    "utf8",
  ),
);

const START = "2016-10-01";
const END = "2017-01-01";

test("时间线联动：词项/主题摘录没有自带日期时继承 V1 所选时段", () => {
  const term = withTimelineRange(
    { kind: "term_occurrence_example", term: "donation" },
    START,
    END,
  );
  assert.deepEqual(term, {
    kind: "term_occurrence_example",
    term: "donation",
    start: START,
    end: END,
  });

  const topic = withTimelineRange(
    { kind: "topic_highweight_example", topic: "T12" },
    START,
    END,
  );
  assert.equal(topic.start, START);
  assert.equal(topic.end, END);
  assert.equal(topic.topic, "T12");
});

test("时间线联动：事件窗口与已带日期的查询保持原范围，不被滑块覆盖", () => {
  const eventWindow = {
    kind: "event_window_example",
    event: "2016-11-08",
    start: "2016-10-10",
    end: "2016-12-08",
  };
  assert.equal(
    withTimelineRange(eventWindow, START, END),
    eventWindow,
    "显式事件窗口应原样返回",
  );

  const monthButton = {
    index: true,
    start: "2016-11-01",
    end: "2016-12-01",
  };
  assert.equal(withTimelineRange(monthButton, START, END), monthButton);

  const eventOnly = { kind: "event_window_example", event: "2016-11-08" };
  assert.equal(
    withTimelineRange(eventOnly, START, END),
    eventOnly,
    "带 event 的查询由事件模块自己管理窗口",
  );
});

test("时间线联动：摘录按 UTC 半开区间 [start, end) 过滤，并排除测试/隐藏记录", () => {
  const rows = [
    { date_utc: "2016-09-30" },
    { date_utc: START },
    { date_utc: "2016-12-31" },
    { date_utc: END },
    { date_utc: START, is_test: true },
    { date_utc: START, default_visible: false },
    { date_utc: undefined },
  ];
  const got = evidenceInRange(rows, START, END).map((r) => r.date_utc);
  assert.deepEqual(got, [START, "2016-12-31", undefined]);
});

test("时间线联动：真实 A6 摘录在所选时段内计数正确且不泄漏区间外记录", () => {
  const all = evidenceInRange(evidence.records, "2008-02-01", "2021-09-01");
  assert.equal(all.length, 1222);

  const years = ["2016", "2017", "2018"];
  for (const year of years) {
    const start = year + "-01-01";
    const end = Number(year) + 1 + "-01-01";
    const rows = evidenceInRange(evidence.records, start, end);
    assert.ok(rows.length > 0, year + " 应有预选摘录");
    assert.ok(
      rows.every((r) => r.date_utc >= start && r.date_utc < end),
      year + " 不应包含区间外记录",
    );
    assert.equal(
      rows.length,
      evidence.records.filter((r) => r.date_utc >= start && r.date_utc < end)
        .length,
    );
  }
});

test("时间线联动：词项摘录 = 当前时段 + 词项 + 证据类型 的交集", () => {
  // donation 在 A6 预选中有出现；限制到 2016 年后仍应有命中。
  const q = withTimelineRange(
    { kind: "term_occurrence_example", term: "donation" },
    "2016-01-01",
    "2017-01-01",
  );
  const rows = evidenceInRange(evidence.records, q.start, q.end).filter((r) =>
    matches(r, q),
  );
  assert.ok(rows.length > 0, "2016 年应有 donation 的预选摘录");
  assert.ok(rows.every((r) => r.term === "donation"));
  assert.ok(rows.every((r) => r.evidence_type === "term_occurrence_example"));
  assert.ok(rows.every((r) => r.date_utc >= q.start && r.date_utc < q.end));
});
