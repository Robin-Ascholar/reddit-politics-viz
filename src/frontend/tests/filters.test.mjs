import {
  test,
  after,
  beforeEach,
} from "node:test";

import assert from "node:assert/strict";

import { readFile } from "node:fs/promises";

import { createServer } from "vite";


// ========================================
// 初始化 Vite 测试环境
// ========================================

const server = await createServer({
  server: {
    middlewareMode: true,
    hmr: false,
  },

  appType: "custom",
});

after(() => server.close());


// ========================================
// 加载前端模块
// ========================================

const v2 = await server.ssrLoadModule(
  "/src/components/TopicTrend.tsx",
);

const v1 = await server.ssrLoadModule(
  "/src/services/a4Activity.ts",
);

const a4File = JSON.parse(
  await readFile(
    "public/data/a4_activity.json",
    "utf8",
  ),
);

const a4Months = v1.buildMonths(
  a4File.records,
);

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

const { demo } =
  await server.ssrLoadModule(
    "/src/demo.ts",
  );

const {
  searchRows,
  evidenceCsv,
} = await server.ssrLoadModule(
  "/src/evidence.ts",
);


// ========================================
// 在 Node 环境中读取本地模拟数据
// ========================================

const original = globalThis.fetch;

globalThis.fetch = async (url) =>
  new Response(
    await readFile("public/" + url),
  );

const {
  basic,
  extended,
} = await loadSamples();

globalThis.fetch = original;


// ========================================
// 初始化筛选状态
// ========================================

const {
  resetFilters,
  setFilters,
  clearFilter,
} = store.getState();

beforeEach(resetFilters);

const view = (
  data = basic,
  ignore = [],
) =>
  selectData(
    data,
    store.getState().filters,
    ignore,
  );

const ids = (data) =>
  view(data).documents.map(
    (d) => d.docId,
  );


// ========================================
// 测试 1：基础联动
// ========================================

test("基础联动与清除", () => {
  assert.equal(
    ids().length,
    4,
  );

  setFilters({
    keyword: "economy",
  });

  assert.deepEqual(ids(), [
    "D001",
    "D002",
    "D003",
  ]);

  assert.equal(
    view(
      basic,
      ["keyword"],
    ).documents.length,
    4,
  );

  setFilters({
    group: "liberal",
    sentiment: "negative",
  });

  assert.deepEqual(
    ids(),
    ["D001"],
  );

  clearFilter("sentiment");

  assert.equal(
    ids().length,
    2,
  );

  resetFilters();

  assert.equal(
    ids().length,
    4,
  );
});


// ========================================
// 测试 2：词频统计分母
// ========================================

test("两组分母包含未命中的文档", () => {
  for (const [community, total, hits] of [
    ["community_A", 8, 2],
    ["community_B", 7, 1],
  ]) {
    const docs = basic.documents.filter(
      (d) =>
        d.communityId === community,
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
              (d) =>
                d.docId === t.docId,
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


// ========================================
// 测试 3：事件与时间筛选联动
// ========================================

test(
  "事件与手选日期同步，区间包含首尾",
  () => {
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

    assert.deepEqual(
      ids(extended),
      [],
    );
  },
);


// ========================================
// 测试 4：记录类型隔离
// ========================================

test("记录类型隔离", () => {
  setFilters({
    sourceType: "article",
  });

  assert.deepEqual(
    ids(extended),
    [],
  );
});


// ========================================
// 测试 5：跨社区互动方向
// ========================================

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

  assert.deepEqual(
    ids(data),
    ["D001"],
  );

  assert.equal(
    view(
      data,
      ["communityPair"],
    ).interactions.length,
    2,
  );
});


// ========================================
// 测试 6：模拟事件统计
// ========================================

test(
  "两个模拟事件的评论量和手选日期",
  () => {
    const data = demo();

    for (const [eventId, total] of [
      ["demoEconomy", 1080],
      ["demoEducation", 999],
    ]) {
      setFilters({
        eventId,
      });

      assert.equal(
        view(data).documents.length,
        total,
      );
    }

    setFilters({
      dateRange: [
        "2016-11-08",
        "2016-11-23",
      ],
    });

    assert.equal(
      store.getState().filters.eventId,
      null,
    );

    assert.equal(
      view(data).documents.length,
      1036,
    );
  },
);


// ========================================
// 测试 7：原文搜索与排序
// ========================================

test(
  "局部搜索与排序不修改全局数据",
  () => {
    const rows = basic.documents;

    assert.equal(
      searchRows(
        rows,
        " ECONOMY ",
        true,
      ).length,
      3,
    );

    assert.equal(
      searchRows(
        rows,
        "d004",
        true,
      )[0].docId,
      "D004",
    );

    assert.equal(
      rows.length,
      4,
    );

    assert.equal(
      searchRows(
        extended.documents,
        "",
        false,
      )[0].date,
      "2016-11-07",
    );
  },
);


// ========================================
// 测试 8：互动证据与 CSV 导出
// ========================================

test("互动证据方向与导出", () => {
  const data = demo();

  const e = data.interactions[0];

  setFilters({
    communityPair: [
      e.sourceCommunityId,
      e.targetCommunityId,
    ],
  });

  const result = view(data);

  const rows = result.documents.filter(
    (d) =>
      d.docId === e.evidenceDocId,
  );

  assert.equal(
    rows.length,
    1,
  );

  assert.ok(
    evidenceCsv(
      rows,
      result,
    ).includes(
      '"' + e.interactionId + '"',
    ),
  );

  assert.ok(
    evidenceCsv(
      [
        {
          ...rows[0],
          text: '=1,"x"',
        },
      ],
      result,
    ).endsWith('"\'=1,""x"""'),
  );
});


// ========================================
// V2 真实季度主题数据
// ========================================

const full = v2.quarters([
  "2008-02",
  "2021-08",
]);


// ========================================
// 测试 9：季度范围与样本量
// ========================================

test(
  "V2 季度范围与样本量",
  () => {
    assert.equal(
      full.length,
      42,
    );

    assert.equal(
      full[0].q,
      "2011Q1",
    );

    assert.equal(
      full.at(-1).q,
      "2021Q2",
    );

    assert.ok(
      full.every(
        (r) =>
          r.nL >= 30 &&
          r.nC >= 30,
      ),
    );
  },
);


// ========================================
// 测试 10：完整季度筛选边界
// ========================================

test(
  "V2 完整季度边界",
  () => {
    // 4 月至 8 月完整包含第二季度

    assert.deepEqual(
      v2.quarters([
        "2021-04",
        "2021-08",
      ]).map(
        (r) => r.q,
      ),
      ["2021Q2"],
    );

    // 5 月至 8 月不包含完整季度

    assert.deepEqual(
      v2.quarters([
        "2021-05",
        "2021-08",
      ]),
      [],
    );

    // 空时间范围

    assert.deepEqual(
      v2.quarters([]),
      [],
    );
  },
);


// ========================================
// 测试 11：一级主题映射完整性
// ========================================

test(
  "V2 主题映射",
  () => {
    // 共五个一级类别

    assert.equal(
      v2.ids.length,
      5,
    );

    // 13 个主题全部覆盖且无重复

    assert.deepEqual(
      v2.ids
        .flat()
        .sort(
          (a, b) => a - b,
        ),

      Array.from(
        { length: 13 },
        (_, i) => i + 1,
      ),
    );
  },
);


// ========================================
// 测试 12：一级主题份额计算
// ========================================

test(
  "V2 一级主题份额",
  () => {
    const row = full.at(-1);

    // E6 冻结版 2021Q2 保守派社区
    // 一级主题份额基准值

    const expected = [
      0.209930833,
      0.219017249,
      0.323399864,
      0.140969178,
      0.106682875,
    ];

    v2.ids.forEach(
      (group, i) => {
        const value = group.reduce(
          (sum, id) =>
            sum + row.C[id - 1],
          0,
        );

        assert.ok(
          Math.abs(
            value - expected[i],
          ) < 1e-7,
        );
      },
    );
  },
);


// ========================================
// 测试 13：JSD 理论边界
// ========================================

test(
  "V2 JSD 边界",
  () => {
    // 完全相同的概率分布

    assert.equal(
      v2.jsd({
        L: [1, 0],
        C: [1, 0],
      }),
      0,
    );

    // 完全不重叠的概率分布
    // 使用以 2 为底的对数

    assert.equal(
      v2.jsd({
        L: [1, 0],
        C: [0, 1],
      }),
      1,
    );
  },
);


// ========================================
// 测试 14：真实季度 JSD 峰值
// ========================================

test(
  "V2 JSD 峰值",
  () => {
    const values = full.map(
      (r) => v2.jsd(r),
    );

    // 所有季度均处于理论范围内

    assert.ok(
      values.every(
        (x) =>
          x >= 0 &&
          x <= 1,
      ),
    );

    const peak = Math.max(
      ...values,
    );

    const index = values.indexOf(
      peak,
    );

    // 峰值季度

    assert.equal(
      full[index].q,
      "2021Q2",
    );

    // E6 冻结版基准值

    assert.ok(
      Math.abs(
        peak - 0.0460424181,
      ) < 1e-8,
    );
  },
);

// ========================================
// V1 正式活动量计算回归测试
// ========================================

test("V1：连续自然月份时间轴", () => {
  assert.equal(a4Months.length, 163);

  assert.equal(
    a4Months[0].month,
    "2008-02",
  );

  assert.equal(
    a4Months.at(-1).month,
    "2021-08",
  );
});


test("V1：正确区分缺失月份与零分享", () => {
  const february = a4Months.find(
    r => r.month === "2008-02",
  );

  const march = a4Months.find(
    r => r.month === "2008-03",
  );

  assert.equal(february.liberal, 0);

  assert.equal(february.conservative, 1);

  assert.equal(march.liberal, null);

  assert.equal(march.conservative, null);
});


test("V1：正式数据顶部统计正确", () => {
  const rows = v1.aggregateActivity(
    a4Months,
    0,
    162,
    false,
  );

  const result = v1.activitySummary(rows);

  assert.equal(result.total, 220162);

  assert.equal(result.liberal, 21472);

  assert.equal(result.conservative, 198690);

  assert.equal(result.available, 157);

  assert.equal(result.missing, 6);
});


test("V1：年度聚合不改变分享总量", () => {
  const annual = v1.aggregateActivity(
    a4Months,
    0,
    162,
    true,
  );

  const result = v1.activitySummary(annual);

  assert.equal(annual.length, 14);

  assert.equal(result.total, 220162);

  assert.equal(result.liberal, 21472);

  assert.equal(result.conservative, 198690);

  assert.equal(result.totalMonths, 163);
});


test("V1：归一化峰值及缺失值正确", () => {
  const rows = v1.aggregateActivity(
    a4Months,
    0,
    162,
    false,
  );

  for (const group of [
    "liberal",
    "conservative",
  ]) {
    const values = v1.activityValues(
      rows,
      group,
      "normalized",
    );

    const valid = values.filter(
      v => v !== null,
    );

    assert.equal(
      Math.max(...valid),
      100,
    );

    assert.ok(
      valid.every(
        v => v >= 0 && v <= 100,
      ),
    );

    assert.equal(values[1], null);
  }
});


test("V1：月度占比与零分母处理正确", () => {
  const rows = v1.aggregateActivity(
    a4Months,
    0,
    162,
    false,
  );

  const liberal = v1.activityValues(
    rows,
    "liberal",
    "share",
  );

  const conservative = v1.activityValues(
    rows,
    "conservative",
    "share",
  );

  rows.forEach((row, i) => {
    if (
      row.liberal === null ||
      row.conservative === null ||
      row.liberal + row.conservative === 0
    ) {
      assert.equal(liberal[i], null);

      assert.equal(conservative[i], null);

      return;
    }

    assert.ok(
      Math.abs(
        liberal[i] +
        conservative[i] -
        100,
      ) < 0.011,
    );
  });

  const empty = [
    {
      liberal: 0,
      conservative: 0,
    },
  ];

  assert.deepEqual(
    v1.activityValues(
      empty,
      "liberal",
      "share",
    ),
    [null],
  );
});