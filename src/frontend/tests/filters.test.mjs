import {
  test,
  after,
  beforeEach,
} from "node:test";

import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createServer } from "vite";

const server = await createServer({
  server: {
    middlewareMode: true,
    hmr: false,
  },
  appType: "custom",
});

after(() => server.close());

const { loadSamples } =
  await server.ssrLoadModule(
    "/src/services/data.ts",
  );

const { selectData } =
  await server.ssrLoadModule(
    "/src/hooks/useFilteredData.ts",
  );

const { useFilterStore: store } =
  await server.ssrLoadModule(
    "/src/store/useFilterStore.ts",
  );

// 在 Node 环境中读取本地模拟数据
const original = globalThis.fetch;

globalThis.fetch = async (url) =>
  new Response(
    await readFile("public/" + url),
  );

const { basic, extended } = await loadSamples();

globalThis.fetch = original;

const {
  resetFilters,
  setFilters,
  clearFilter,
} = store.getState();

beforeEach(resetFilters);

const view = (data = basic, ignore = []) =>
  selectData(
    data,
    store.getState().filters,
    ignore,
  );

const ids = (data) =>
  view(data).documents.map((d) => d.docId);

// 测试 1
test("基础联动与清除", () => {
  assert.equal(ids().length, 4);

  setFilters({
    keyword: "economy",
  });

  assert.deepEqual(ids(), [
    "D001",
    "D002",
    "D003",
  ]);

  assert.equal(
    view(basic, ["keyword"]).documents.length,
    4,
  );

  setFilters({
    group: "liberal",
    sentiment: "negative",
  });

  assert.deepEqual(ids(), ["D001"]);

  clearFilter("sentiment");

  assert.equal(ids().length, 2);

  resetFilters();

  assert.equal(ids().length, 4);
});

// 测试 2
test("两组分母包含未命中的文档", () => {
  for (const [community, total, hits] of [
    ["community_A", 8, 2],
    ["community_B", 7, 1],
  ]) {
    const docs = basic.documents.filter(
      (d) => d.communityId === community,
    );

    assert.equal(
      docs.reduce(
        (n, d) => n + d.tokenCount,
        0,
      ),
      total,
    );

    assert.equal(
      basic.terms
        .filter(
          (t) =>
            t.term === "economy" &&
            docs.some(
              (d) => d.docId === t.docId,
            ),
        )
        .reduce(
          (n, t) => n + t.count,
          0,
        ),
      hits,
    );
  }
});

// 测试 3
test("事件与手选日期同步，区间包含首尾", () => {
  setFilters({
    eventId: "before",
    topicId: "T02",
  });

  assert.deepEqual(
    ids(extended),
    ["D005"],
  );

  setFilters({
    dateRange: [
      "2016-11-08",
      "2016-11-09",
    ],
  });

  assert.equal(
    store.getState().filters.eventId,
    null,
  );

  assert.deepEqual(
    ids(extended),
    ["D008"],
  );

  setFilters({
    keyword: "economy",
  });

  assert.deepEqual(ids(extended), []);
});

// 测试 4
test("记录类型隔离", () => {
  setFilters({
    sourceType: "article",
  });

  assert.deepEqual(ids(extended), []);
});

// 测试 5
test("方向与证据关联", () => {
  const data = {
    ...basic,
    interactions: [
      {
        sourceCommunityId: "A",
        targetCommunityId: "B",
        evidenceDocId: "D001",
      },
      {
        sourceCommunityId: "B",
        targetCommunityId: "A",
        evidenceDocId: "D003",
      },
    ],
  };

  setFilters({
    communityPair: ["A", "B"],
  });

  assert.deepEqual(ids(data), ["D001"]);

  assert.equal(
    view(data, ["communityPair"])
      .interactions.length,
    2,
  );
});