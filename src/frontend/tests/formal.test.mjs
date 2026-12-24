import { test } from "node:test";

import assert from "node:assert/strict";

import { readFile } from "node:fs/promises";


// ========================================
// 正式分析数据加载
// ========================================

async function load(name) {
  const file = new URL(
    "../public/data/" + name,
    import.meta.url,
  );

  return JSON.parse(
    await readFile(file, "utf8"),
  );
}

const activity = await load(
  "a4_activity.json",
);

const topics = await load(
  "a4_topic_series.json",
);

const events = await load(
  "a4_event_stats.json",
);

const evidence = await load(
  "a6_evidence.json",
);

const manifest = await load(
  "a6_share_index_manifest.json",
);

const monthly = activity.records.filter(
  (r) => r.grain === "month",
);

const quarterly = activity.records.filter(
  (r) => r.grain === "quarter",
);


// ========================================
// A4 活动量
// ========================================

test("A4：活动量数据结构完整", () => {
  assert.equal(
    activity.records.length,
    10418,
  );

  assert.equal(
    activity.meta.contract_version,
    "A6-export-1.0",
  );
});


test("A4：非测试集分享总量正确", () => {
  const total = monthly.reduce(
    (sum, r) => sum + r.n_shares,
    0,
  );

  assert.equal(total, 220162);
});


test("A4：两组分享数量正确", () => {
  const expected = {
    L: 21472,
    C: 198690,
  };

  for (const group of ["L", "C"]) {
    const total = monthly
      .filter((r) => r.g === group)
      .reduce(
        (sum, r) => sum + r.n_shares,
        0,
      );

    assert.equal(
      total,
      expected[group],
    );
  }
});


test("A4：月度记录数量及唯一性", () => {
  for (const group of ["L", "C"]) {
    const rows = monthly.filter(
      (r) => r.g === group,
    );

    assert.equal(rows.length, 157);

    const periods = new Set(
      rows.map((r) => r.period),
    );

    assert.equal(
      periods.size,
      rows.length,
    );
  }
});


test("A4：分享数量均为非负整数", () => {
  for (const row of activity.records) {
    assert.ok(
      Number.isInteger(row.n_shares),
    );

    assert.ok(row.n_shares >= 0);
  }
});


test("A4：月度与季度分享总量一致", () => {
  for (const group of ["L", "C"]) {
    const sum = (rows) =>
      rows
        .filter((r) => r.g === group)
        .reduce(
          (total, r) =>
            total + r.n_shares,
          0,
        );

    assert.equal(
      sum(monthly),
      sum(quarterly),
    );
  }
});


// ========================================
// A4 主题演化
// ========================================

test("A4：主题时序数据完整", () => {
  assert.equal(
    topics.records.length,
    5486,
  );
});


test("A4：包含13个正式主题", () => {
  const ids = new Set(
    topics.records.map(
      (r) => r.topic_id,
    ),
  );

  assert.equal(ids.size, 13);
});


test("A4：非空主题份额范围正确", () => {
  for (const row of topics.records) {
    if (row.share === null) continue;

    assert.ok(
      Number.isFinite(row.share),
    );

    assert.ok(
      row.share >= 0 &&
      row.share <= 1,
    );
  }
});


// ========================================
// A4 事件分析
// ========================================

test("A4：正式事件清单完整", () => {
  assert.equal(
    events.events.length,
    13,
  );

  const ids = new Set(
    events.events.map(
      (r) => r.event_id,
    ),
  );

  assert.equal(ids.size, 13);
});


test("A4：正式事件窗口完整", () => {
  assert.equal(
    events.windows.length,
    56,
  );

  const widths = [
    ...new Set(
      events.windows.map(
        (r) => r.width_days,
      ),
    ),
  ].sort((a, b) => a - b);

  assert.deepEqual(
    widths,
    [7, 14, 28, 56],
  );
});


test("A4：事件窗口计数非负", () => {
  for (const row of events.windows) {
    assert.ok(
      Number.isInteger(row.nL) &&
      row.nL >= 0,
    );

    assert.ok(
      Number.isInteger(row.nC) &&
      row.nC >= 0,
    );
  }
});


test("A4：事件主题变化记录完整", () => {
  assert.equal(
    events.topic_changes.length,
    182,
  );
});


// ========================================
// A6 证据数据
// ========================================

test("A6：代表性证据数量正确", () => {
  assert.equal(
    evidence.records.length,
    1222,
  );
});


test("A6：证据编号唯一", () => {
  const ids = new Set(
    evidence.records.map(
      (r) => r.evidence_id,
    ),
  );

  assert.equal(
    ids.size,
    evidence.records.length,
  );
});


test("A6：证据覆盖991条分享", () => {
  const ids = new Set(
    evidence.records.map(
      (r) => r.share_id,
    ),
  );

  assert.equal(ids.size, 991);
});


test("A6：索引分片数量正确", () => {
  assert.equal(
    manifest.shards.length,
    104,
  );
});


test("A6：非测试集索引总量正确", () => {
  const total = manifest.shards.reduce(
    (sum, shard) =>
      sum + shard.row_count,
    0,
  );

  assert.equal(total, 220162);
});


test("A4/A6：季度分享量与分片索引一致", () => {
  const counts = new Map();

  for (const shard of manifest.shards) {
    const key =
      shard.quarter + "_" + shard.g;

    assert.ok(
      !counts.has(key),
      `重复分片 ${key}`,
    );

    counts.set(
      key,
      shard.row_count,
    );
  }

  for (const row of quarterly) {
    const key =
      row.period + "_" + row.g;

    const expected =
      counts.get(key) ?? 0;

    assert.equal(
      row.n_shares,
      expected,
      `季度不一致 ${key}`,
    );

    counts.delete(key);
  }

  assert.equal(
    counts.size,
    0,
    "存在未匹配的索引分片",
  );
});