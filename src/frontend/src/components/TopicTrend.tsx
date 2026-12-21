import { useState } from "react";

import Chart from "echarts-for-react";

import {
  Card,
  Empty,
  Segmented,
  Select,
  Tag,
} from "antd";

import data from "../topics-e6.json";


// ========================================
// 基础配置
// ========================================

type Row = typeof data.rows[number];

const groups = ["L", "C"] as const;

const labels = [
  "自由派社区",
  "保守派社区",
];

const cats = [
  "政治与制度",
  "经济与民生",
  "社会与文化",
  "国际事务",
  "政治人物",
];

// E6 冻结版一级主题映射

const ids = [
  [3, 6, 11],
  [1, 8],
  [2, 5, 9],
  [4, 10],
  [7, 12, 13],
];

const tabs = [
  "单主题",
  "主题结构",
  "组间差异",
  "JSD",
];

const pct = (v: number) =>
  v.toFixed(2) + "%";


// ========================================
// Jensen-Shannon Divergence
// ========================================

function jsd(r: Row) {
  return r.L.reduce((sum, a, i) => {
    const b = r.C[i];

    const m = (a + b) / 2;

    const part = (x: number) =>
      x > 0
        ? x * Math.log2(x / m)
        : 0;

    return sum + (part(a) + part(b)) / 2;
  }, 0);
}


// ========================================
// V2 主组件
// ========================================

export default function TopicTrend({
  months,
}: {
  months: string[];
}) {
  const [tab, setTab] =
    useState(tabs[0]);

  const [index, setIndex] =
    useState(0);


  // 完整季度与最低样本量筛选

  const rows = data.rows.filter(
    r =>
      r.nL >= 30 &&
      r.nC >= 30 &&
      r.start >= months[0] &&
      r.end <= months[months.length - 1],
  );

  const last = rows.at(-1);

  const one = rows.length === 1;

  const type = one
    ? "bar"
    : "line";


  // 公共坐标轴配置

  const xAxis = {
    type: "category",

    data: rows.map(r => r.q),

    axisLabel: {
      hideOverlap: true,
    },
  };

  const grid = {
    left: 65,
    right: 35,
    top: 62,
    bottom: 40,
  };

  const tooltip = {
    trigger: "axis",
    confine: true,
    valueFormatter: pct,
  };

  const yAxis = {
    type: "value",

    min: 0,

    axisLabel: {
      formatter: "{value}%",
    },
  };


  // 保守派减自由派，单位为百分点

  const gap = (
    r: Row,
    i: number,
  ) =>
    (r.C[i] - r.L[i]) * 100;


  // 生成季度主题差异热力图数据

  const cells = rows.flatMap(
    (r, x) =>
      data.names.map(
        (_, y) => [
          x,
          y,
          gap(r, y),
        ],
      ),
  );

  const max = Math.max(
    1,
    ...cells.map(c =>
      Math.ceil(Math.abs(c[2])),
    ),
  );


  // 计算季度议题分布差异

  const scores = rows.map(jsd);

  const peak = scores.indexOf(
    Math.max(...scores),
  );


  return (
    <Card
      title="季度主题演化"

      extra={
        <Tag color="cyan">
          V2
        </Tag>
      }

      style={{
        marginTop: 20,
      }}
    >
      <Segmented
        options={tabs}

        value={tab}

        onChange={v =>
          setTab(String(v))
        }
      />

      {!last ? (
        <Empty
          description={
            "请扩大时间范围，当前没有合格的完整季度"
          }
        />
      ) : (
        <>
          <p>
            {one
              ? last.q
              : rows[0].q + " 至 " + last.q}

            {" · "}

            {rows.length} 个合格季度
          </p>


          {/* ================================== */}
          {/* 视图一：单主题演化 */}
          {/* ================================== */}

          {tab === tabs[0] && (
            <>
              <Select
                style={{
                  width: "100%",
                  maxWidth: 520,
                }}

                value={index}

                onChange={setIndex}

                options={data.names.map(
                  (label, value) => ({
                    label,
                    value,
                  }),
                )}
              />

              <p>
                {last.q}

                {" 保守派减自由派 "}

                {gap(last, index).toFixed(2)}

                {" 个百分点"}
              </p>

              <Chart
                notMerge

                option={{
                  grid,
                  xAxis,
                  yAxis,
                  tooltip,

                  legend: {},

                  color: [
                    "#1677ff",
                    "#cf3339",
                  ],

                  series: groups.map(
                    (g, i) => ({
                      type,

                      name: labels[i],

                      barMaxWidth: 65,

                      showSymbol:
                        rows.length <= 16,

                      data: rows.map(
                        r => r[g][index] * 100,
                      ),
                    }),
                  ),
                }}
              />
            </>
          )}


          {/* ================================== */}
          {/* 视图二：主题结构演化 */}
          {/* ================================== */}

          {tab === tabs[1] &&
            groups.map((g, i) => (
              <div key={g}>
                <h4>
                  {labels[i]}
                </h4>

                <Chart
                  notMerge

                  option={{
                    grid,
                    xAxis,
                    tooltip,

                    yAxis: {
                      ...yAxis,
                      max: 100,
                    },

                    legend: {
                      selectedMode: false,
                      type: "scroll",
                    },

                    color: [
                      "#4569ad",
                      "#279779",
                      "#dca13d",
                      "#cc6563",
                      "#8767b8",
                    ],

                    series: cats.map(
                      (name, k) => ({
                        name,

                        type,

                        stack: "all",

                        areaStyle: {
                          opacity: 0.85,
                        },

                        showSymbol: false,

                        barMaxWidth: 90,

                        data: rows.map(r =>
                          ids[k].reduce(
                            (s, t) =>
                              s + r[g][t - 1],
                            0,
                          ) * 100,
                        ),
                      }),
                    ),
                  }}
                />
              </div>
            ))}


          {/* ================================== */}
          {/* 视图三：主题差异热力图 */}
          {/* ================================== */}

          {tab === tabs[2] && (
            <>
              <p>
                保守派减自由派，单位为百分点。
                红色表示保守派较高，
                蓝色表示自由派较高。
                点击色块查看单主题。
              </p>

              <Chart
                notMerge

                style={{
                  height: 520,
                }}

                onEvents={{
                  click: (p: {
                    componentType: string;
                    value: number[];
                  }) => {
                    if (
                      p.componentType === "series"
                    ) {
                      setIndex(p.value[1]);

                      setTab(tabs[0]);
                    }
                  },
                }}

                option={{
                  grid: {
                    left: 58,
                    right: 28,
                    top: 15,
                    bottom: 85,
                  },

                  xAxis,

                  yAxis: {
                    type: "category",

                    inverse: true,

                    data: data.names.map(
                      n => n.slice(0, 3),
                    ),
                  },

                  visualMap: {
                    min: -max,

                    max,

                    dimension: 2,

                    orient: "horizontal",

                    left: "center",

                    bottom: 0,

                    text: [
                      "+" + max,
                      "−" + max,
                    ],

                    inRange: {
                      color: [
                        "#2166ac",
                        "#f6f7fa",
                        "#b62132",
                      ],
                    },
                  },

                  tooltip: {
                    confine: true,

                    renderMode: "richText",

                    formatter: ({
                      value: [x, y, v],
                    }: {
                      value: number[];
                    }) =>
                      [
                        rows[x].q +
                          " · " +
                          data.names[y],

                        "自由派 " +
                          pct(rows[x].L[y] * 100) +
                          " / 保守派 " +
                          pct(rows[x].C[y] * 100),

                        "差值 " +
                          v.toFixed(2) +
                          " 个百分点",
                      ].join("\n"),
                  },

                  series: [
                    {
                      type: "heatmap",

                      data: cells,

                      itemStyle: {
                        borderWidth: 1,
                        borderColor: "#fff",
                      },
                    },
                  ],
                }}
              />
            </>
          )}


          {/* ================================== */}
          {/* 视图四：JSD主题差异趋势 */}
          {/* ================================== */}

          {tab === tabs[3] && (
            <>
              <p>
                两组13个主题的分布差异，
                越接近0越相似。

                {" 区间最高值为 "}

                {rows[peak].q}

                {" 的 "}

                {scores[peak].toFixed(4)}。
              </p>

              <Chart
                notMerge

                option={{
                  grid,

                  xAxis,

                  yAxis: {
                    type: "value",
                    min: 0,
                    name: "JSD",
                  },

                  tooltip: {
                    ...tooltip,

                    valueFormatter: (
                      v: number,
                    ) => v.toFixed(4),
                  },

                  series: [
                    {
                      type,

                      name: "JSD",

                      data: scores,

                      barMaxWidth: 65,

                      color: "#086959",

                      areaStyle: {
                        opacity: 0.12,
                      },

                      showSymbol:
                        rows.length <= 16,
                    },
                  ],
                }}
              />
            </>
          )}
        </>
      )}


      {/* 数据说明 */}

      <div
        style={{
          padding: 12,
          background: "#f5f8fb",
          color: "#475569",
        }}
      >
        E6 冻结版 ·
        份额按同组保留主题总权重计算。
        仅展示完整覆盖且两组各至少30条分享的季度。
        样本口径与 V1 不同。
        JSD 使用以2为底的对数。
      </div>

    </Card>
  );
}