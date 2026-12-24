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

const a6 = await server.ssrLoadModule("/src/services/a6.ts");
const examples = JSON.parse(await readFile("public/data/a6_evidence.json","utf8")).records;
const manifest6 = JSON.parse(await readFile("public/data/a6_share_index_manifest.json","utf8"));
const eventApi = await server.ssrLoadModule("/src/services/a4Events.ts");
const eventFile = JSON.parse(await readFile("public/data/a4_event_stats.json","utf8"));
const formalEvents = eventApi.parseEvents(eventFile);

const a4Topics = await server.ssrLoadModule("/src/services/a4Topics.ts");
const rawTopics = JSON.parse(await readFile("public/data/a4_topic_series.json", "utf8"));
const formalTopics = a4Topics.parseTopics(rawTopics);
const baseline = JSON.parse(await readFile("src/topics-e6.json", "utf8"));
const baselineQuarters = months => baseline.rows.filter(row =>
  row.nL >= 30 && row.nC >= 30 && row.start >= months[0] && row.end <= months.at(-1));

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
// E6 历史基准（含测试集，仅用于回归）
// ========================================

const full = baselineQuarters([
  "2008-02",
  "2021-08",
]);


// ========================================
// 测试 9：季度范围与样本量
// ========================================

test(
  "E6 冻结基准：季度范围与样本量",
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
  "E6 冻结基准：完整季度边界",
  () => {
    // 4 月至 8 月完整包含第二季度

    assert.deepEqual(
      baselineQuarters([
        "2021-04",
        "2021-08",
      ]).map(
        (r) => r.q,
      ),
      ["2021Q2"],
    );

    // 5 月至 8 月不包含完整季度

    assert.deepEqual(
      baselineQuarters([
        "2021-05",
        "2021-08",
      ]),
      [],
    );

    // 空时间范围

    assert.deepEqual(
      baselineQuarters([]),
      [],
    );
  },
);


// ========================================
// 测试 11：一级主题映射完整性
// ========================================

test(
  "E6 冻结基准：主题映射",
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
  "E6 冻结基准：一级主题份额",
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
  "E6 冻结基准：JSD 边界",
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
  "E6 冻结基准：JSD 峰值",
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
test("V2 A4：主分析期保留 41 个完整季度", () => {
  const rows = formalTopics.rows;
  assert.equal(rows.length, 41);
  assert.equal(rows[0].q, "2011Q2");
  assert.equal(rows.at(-1).q, "2021Q2");
  assert.equal(rows[2].q, "2011Q4");
  assert.equal(rows[2].nL, 198);
  assert.equal(rows[2].cells.L[0].status, "event_ok");
});

test("V2 A4：月份筛选必须覆盖季度内全部三个月", () => {
  const select = months => a4Topics.quarters(formalTopics, months).map(r => r.q);
  assert.deepEqual(select([]), []);
  assert.deepEqual(select(["2021-04","2021-06"]), []);
  assert.deepEqual(select(["2021-04","2021-05","2021-06","2021-07"]), ["2021Q2"]);
  assert.deepEqual(select(["2011-01","2011-02","2011-03"]), []);
  assert.deepEqual(select(Array.from({length:12}, (_,i) =>
    new Date(Date.UTC(2020,8+i,1)).toISOString().slice(0,7))), ["2020Q4","2021Q1","2021Q2"]);
});

test("V2 A4：两组 13 主题份额和一级分类守恒", () => {
  for (const r of formalTopics.rows) for (const g of ["L","C"]) {
    assert.equal(r[g].length, 13);
    const total = v2.ids.flat().reduce((s,id) => s + r[g][id-1], 0);
    assert.ok(Math.abs(total-1) < 1e-6);
  }
  assert.equal(formalTopics.rows[0].C[0], 0.181192849);
});

test("V2 A4：低支持与缺失区间有单独提示", () => {
  const cells = formalTopics.rows.flatMap(r => [...r.cells.L,...r.cells.C]);
  const weak = cells.filter(a4Topics.low);
  assert.equal(weak.length, 238);
  assert.match(a4Topics.detail(weak[0]), /低支持/);
  assert.match(a4Topics.detail({...weak[0], share:null, ci_low:null, ci_high:null}), /暂无数据.*区间不可用/);
  assert.match(a4Topics.detail(formalTopics.rows[0].cells.C[0]), /16.02%.*20.24%/);
});

test("V2 A4：JSD 峰值独立于含测试集的 E6", () => {
  const scores = formalTopics.rows.map(v2.jsd);
  const peak = Math.max(...scores);
  assert.equal(formalTopics.rows[scores.indexOf(peak)].q, "2021Q2");
  assert.ok(Math.abs(peak - 0.045947745782280905) < 1e-9);
});

test("V2 A4：拒绝混入测试集、缺项和重复记录", () => {
  const {meta,records} = rawTopics;
  assert.throws(() => a4Topics.parseTopics({meta:{...meta, test_isolation:{test_rows_included:1}},records}));
  const cell = records.find(c => c.period === "2011Q2");
  assert.throws(() => a4Topics.parseTopics({meta,records:records.filter(c => c !== cell)}));
  assert.throws(() => a4Topics.parseTopics({meta,records:[...records, cell]}));
});

test("EVENT：六个主事件、一个背景事件、六个备选事件分开", () => {
  assert.equal(formalEvents.events.filter(e=>e.role==="primary").length,6);
  assert.equal(formalEvents.events.filter(e=>e.role==="background").length,1);
  assert.equal(formalEvents.alternates.length,6);
});

test("EVENT：每个可用事件四个窗口，事件当天归后窗", () => {
  for (const e of formalEvents.events) {
    assert.deepEqual(e.windows.map(w=>w.days),[7,14,28,56]);
    for (const w of e.windows) {
      assert.equal(w.pre.window_end_utc,e.id);
      assert.equal(w.post.window_start_utc,e.id);
    }
  }
});

test("EVENT：2016 年选举前后 7 天分享量及变化率", () => {
  const w = formalEvents.events.find(e=>e.id==="2016-11-08").windows[0];
  assert.deepEqual(eventApi.counts(w,"L"),{before:51,after:89,delta:38,rate:3800/51});
  assert.equal(eventApi.counts(w,"C").delta,100);
});

test("EVENT：2020 年选举后窗自由派仅 21 条，保留计数并隔离变化", () => {
  const w = formalEvents.events.find(e=>e.id==="2020-11-03").windows[0];
  assert.deepEqual(eventApi.counts(w,"L"),{before:45,after:21,delta:null,rate:null});
  assert.ok(Number.isFinite(eventApi.counts(w,"C").rate));
});

test("EVENT：主题变化固定 28 天，组别和分母与对应窗口相符", () => {
  for (const e of formalEvents.events) {
    const w = e.windows.find(p=>p.days===28);
    assert.equal(e.topics.length,26);
    for (const c of e.topics) {
      assert.equal(c.width_days,28);
      assert.equal(c.n_before,w.pre["n"+c.g]);
      assert.equal(c.n_after,w.post["n"+c.g]);
      assert.ok(Math.abs(c.delta_pp-100*(c.share_after-c.share_before))<1e-5);
    }
  }
});

test("EVENT：21 条受限相对变化均不读取原始诊断值", () => {
  const all = formalEvents.events.flatMap(e=>e.topics);
  assert.equal(all.filter(c=>eventApi.relative(c)===null).length,21);
  for (const c of all) assert.equal(eventApi.relative(c),c.rel_allowed?c.rel_pct:null);
});

test("EVENT：拦截重复窗口、缺失窗口及测试集混入", () => {
  const {windows,meta} = eventFile;
  assert.throws(()=>eventApi.parseEvents({...eventFile,windows:windows.slice(1)}));
  assert.throws(()=>eventApi.parseEvents({...eventFile,windows:[windows[1],...windows.slice(1)]}));
  assert.throws(()=>eventApi.parseEvents({...eventFile,meta:{...meta,test_isolation:{test_rows_included:1}}}));
});

test("V6：主题高分示例仅取指定主题，每组各三条",()=>{
  for (const g of ["L","C"]) {
    assert.equal(examples.filter(r=>a6.matches(r,{g,kind:"topic_highweight_example",topic:"T01"})).length,3);
  }
});
test("V6：词项精确匹配，未预选不补模拟文本",()=>{
  const find=term=>examples.filter(r=>a6.matches(r,{term,kind:"term_occurrence_example"}));
  assert.equal(find("AGREE").length,4);
  assert.equal(find("agre").length,0);
});
test("V6：事件摘录使用半开区间，背景事件不借用主事件摘录",()=>{
  const q={event:"2020-11-03",start:"2020-10-27",end:"2020-11-10"};
  assert.equal(examples.filter(r=>a6.matches(r,q)).length,11);
  assert.equal(examples.filter(r=>a6.matches(r,{event:"2020-03-13"})).length,0);
});
test("V6：按 UTC 日期和社区筛选索引分片",()=>{
  const q={start:"2020-11-03",end:"2020-11-10",g:"L"};
  assert.deepEqual(manifest6.shards.filter(s=>a6.relevant(s,q)).map(s=>s.shard_key),["2020Q4_L"]);
});
test("V6：gzip 和已解压的分片均可读取",async()=>{
  const bytes=await readFile("public/data/a6_index/2008Q1_C.json.gz");
  const f=await a6.decode(bytes);
  assert.equal(f.records[0].share_id,"C:1");
  assert.deepEqual(await a6.decode(new TextEncoder().encode(JSON.stringify(f))),f);
});
test("V6：索引按完整标签命中，拒绝测试集和不可见行",()=>{
  const r={topics:"T02 T10",default_visible:true,is_test:false};
  const q={index:true,topic:"T10"};
  assert.ok(a6.matches(r,q));
  assert.ok(!a6.matches(r,{...q,topic:"T1"}));
  assert.ok(!a6.matches({...r,is_test:true},q));
  assert.ok(!a6.matches({...r,default_visible:false},q));
});
test("V6：2020 选举七天后窗分享数与 A4 一致",async()=>{
  for (const [g,n] of [["L",21],["C",947]]) {
    const f=await a6.decode(await readFile("public/data/a6_index/2020Q4_"+g+".json.gz"));
    const q={index:true,g,start:"2020-11-03",end:"2020-11-10"};
    assert.equal(f.records.filter(r=>a6.matches(r,q)).length,n);
  }
});
test("V6：导出保留证据标识，外链限制为 HTTP 和 HTTPS",()=>{
  assert.equal(a6.csvRow(examples[0]).length,a6.headers.length);
  assert.ok(a6.csvRow(examples[0]).includes(examples[0].evidence_id));
  assert.equal(a6.webUrl("javascript:void(0)"),undefined);
  assert.ok(a6.webUrl("https://example.org"));
});

test("V6：中文主题名与 A6 元数据一致，卡片合并重复标签",async()=>{
  const file=JSON.parse(await readFile("public/data/a6_evidence.json","utf8"));
  assert.deepEqual(a6.topicNames,file.meta.topic_labels);
  assert.deepEqual(a6.topicTags({topic_id:"T01",topics:"T01 T03"}),["T01","T03"]);
  assert.deepEqual(a6.topicTags({pair_a:"T03",pair_b:"T04",topics:"T04 T03"}),["T03","T04"]);
});
test("V6：词项高亮保留大小写和连字符，不高亮词内子串",()=>{
  assert.deepEqual(a6.highlightedParts("two-thirds THIRDS thirdsX","thirds"),["two-","thirds"," ","THIRDS"," thirdsX"]);
  assert.deepEqual(a6.highlightedParts("a.b abb","a.b"),["","a.b"," abb"]);
  assert.deepEqual(a6.highlightedParts("plain"),["plain"]);
});
