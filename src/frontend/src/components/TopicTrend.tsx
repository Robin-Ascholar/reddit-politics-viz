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
// 基础类型
// ========================================

type Row = typeof data.rows[number];

type Props = {
  months: string[];
};


// ========================================
// 基础配置
// ========================================

const groups = [
  "L",
  "C",
] as const;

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
// 导出供自动化测试使用

export const ids = [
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


const pct = (value: number) =>
  value.toFixed(2) + "%";


// ========================================
// 完整季度筛选
// ========================================

export function quarters(
  months: string[],
) {
  if (months.length === 0) {
    return [];
  }

  const start = months[0];

  const end =
    months[months.length - 1];

  return data.rows.filter(
    row =>
      row.nL >= 30 &&
      row.nC >= 30 &&
      row.start >= start &&
      row.end <= end,
  );
}


// ========================================
// Jensen-Shannon Divergence
// ========================================

export function jsd(
  row: Pick<Row, "L" | "C">,
) {
  return row.L.reduce(
    (sum, a, i) => {
      const b = row.C[i];

      const m = (a + b) / 2;

      const part = (x: number) =>
        x > 0
          ? x * Math.log2(x / m)
          : 0;

      return (
        sum +
        (part(a) + part(b)) / 2
      );
    },
    0,
  );
}


// ========================================
// V2 主组件
// ========================================

export default function TopicTrend({
  months,
}: Props) {
  const [tab, setTab] =
    useState(tabs[0]);

  const [index, setIndex] =
    useState(0);


  // ========================================
  // 时间范围与季度筛选
  // ========================================

  const rows = quarters(months);

  const last = rows.at(-1);

  const one = rows.length === 1;

  const type = one
    ? "bar"
    : "line";


  // ========================================
  // 公共坐标轴配置
  // ========================================

  const xAxis = {
    type: "category",

    data: rows.map(
      row => row.q,
    ),

    axisLabel: {
      hideOverlap: true,
      color: "#64748b",
    },

    axisTick: {
      show: false,
    },

    axisLine: {
      lineStyle: {
        color: "#cbd5e1",
      },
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
      color: "#64748b",
    },

    splitLine: {
      lineStyle: {
        type: "dashed",
        color: "#e5eaf0",
      },
    },
  };


  // ========================================
  // 主题份额差异
  // 保守派减自由派，单位为百分点
  // ========================================

  const gap = (
    row: Row,
    topicIndex: number,
  ) =>
    (
      row.C[topicIndex] -
      row.L[topicIndex]
    ) * 100;


  // ========================================
  // 生成热力图数据
  // ========================================

  const cells = rows.flatMap(
    (row, x) =>
      data.names.map(
        (_, y) => [
          x,
          y,
          gap(row, y),
        ],
      ),
  );


  const max = Math.max(
    1,

    ...cells.map(cell =>
      Math.ceil(
        Math.abs(cell[2]),
      ),
    ),
  );


  // ========================================
  // JSD 季度差异
  // ========================================

  const scores = rows.map(jsd);

  const peak =
    scores.length > 0
      ? scores.indexOf(
          Math.max(...scores),
        )
      : -1;


  // ========================================
  // 页面渲染
  // ========================================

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

        onChange={value =>
          setTab(String(value))
        }
      />


      {!last ? (
        <Empty
          description={
            "请扩大时间范围，当前没有合格的完整季度"
          }

          style={{
            padding: "40px 0",
          }}
        />
      ) : (
        <>
          <p
            style={{
              color: "#475569",
              marginTop: 16,
              marginBottom: 16,
            }}
          >
            {one
              ? last.q
              : rows[0].q +
                " 至 " +
                last.q}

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

                {gap(last, index) > 0
                  ? "+"
                  : ""}

                {gap(last, index).toFixed(2)}

                {" 个百分点"}
              </p>


              <Chart
                notMerge

                style={{
                  height: 350,
                }}

                option={{
                  grid,

                  xAxis,

                  yAxis,

                  tooltip,

                  legend: {
                    top: 0,
                  },

                  color: [
                    "#1677ff",
                    "#cf3339",
                  ],

                  toolbox: {
                    right: 10,

                    feature: {
                      saveAsImage: {
                        name: "单主题季度演化",
                        pixelRatio: 2,
                      },
                    },
                  },

                  series: groups.map(
                    (group, i) => ({
                      type,

                      name: labels[i],

                      barMaxWidth: 65,

                      showSymbol:
                        rows.length <= 16,

                      lineStyle: {
                        width: 2.2,
                      },

                      data: rows.map(
                        row =>
                          row[group][index] *
                          100,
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
            groups.map((group, i) => (
              <div key={group}>
                <h4
                  style={{
                    color:
                      i === 0
                        ? "#1677ff"
                        : "#cf3339",

                    marginTop: 20,
                  }}
                >
                  {labels[i]}
                </h4>


                <Chart
                  notMerge

                  style={{
                    height: 320,
                  }}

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
                      top: 0,
                    },

                    color: [
                      "#4569ad",
                      "#279779",
                      "#dca13d",
                      "#cc6563",
                      "#8767b8",
                    ],

                    toolbox: {
                      right: 10,

                      feature: {
                        saveAsImage: {
                          name:
                            labels[i] +
                            "主题结构演化",

                          pixelRatio: 2,
                        },
                      },
                    },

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

                        data: rows.map(
                          row =>
                            ids[k].reduce(
                              (sum, topicId) =>
                                sum +
                                row[group][
                                  topicId - 1
                                ],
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
                  click: (params: {
                    componentType: string;
                    value: number[];
                  }) => {
                    if (
                      params.componentType ===
                        "series" &&
                      Array.isArray(params.value)
                    ) {
                      const topicIndex =
                        params.value[1];

                      if (
                        topicIndex >= 0 &&
                        topicIndex <
                          data.names.length
                      ) {
                        setIndex(topicIndex);

                        setTab(tabs[0]);
                      }
                    }
                  },
                }}

                option={{
                  grid: {
                    left: 58,
                    right: 28,
                    top: 35,
                    bottom: 85,
                  },

                  xAxis,

                  yAxis: {
                    type: "category",

                    inverse: true,

                    data: data.names.map(
                      name =>
                        name.slice(0, 3),
                    ),

                    axisLabel: {
                      interval: 0,
                      color: "#475569",
                    },

                    axisTick: {
                      show: false,
                    },
                  },

                  toolbox: {
                    right: 10,

                    feature: {
                      saveAsImage: {
                        name: "季度主题差异热力图",
                        pixelRatio: 2,
                      },
                    },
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
                          pct(
                            rows[x].L[y] * 100,
                          ) +
                          " / 保守派 " +
                          pct(
                            rows[x].C[y] * 100,
                          ),

                        "差值 " +
                          v.toFixed(2) +
                          " 个百分点",

                        "自由派样本量 " +
                          rows[x].nL +
                          " 条",

                        "保守派样本量 " +
                          rows[x].nC +
                          " 条",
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

                      emphasis: {
                        itemStyle: {
                          borderWidth: 2,
                          borderColor: "#19354a",
                        },
                      },
                    },
                  ],
                }}
              />
            </>
          )}


          {/* ================================== */}
          {/* 视图四：JSD 主题差异趋势 */}
          {/* ================================== */}

          {tab === tabs[3] && peak >= 0 && (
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

                style={{
                  height: 350,
                }}

                option={{
                  grid,

                  xAxis,

                  yAxis: {
                    type: "value",

                    min: 0,

                    name: "JSD",

                    splitLine: {
                      lineStyle: {
                        type: "dashed",
                        color: "#e5eaf0",
                      },
                    },
                  },

                  tooltip: {
                    ...tooltip,

                    valueFormatter: (
                      value: number,
                    ) =>
                      value.toFixed(4),
                  },

                  toolbox: {
                    right: 10,

                    feature: {
                      saveAsImage: {
                        name: "JSD主题分布差异",
                        pixelRatio: 2,
                      },
                    },
                  },

                  series: [
                    {
                      type,

                      name: "JSD",

                      data: scores,

                      barMaxWidth: 65,

                      color: "#086959",

                      lineStyle: {
                        width: 2.2,
                      },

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


      {/* ================================== */}
      {/* 数据来源及统计说明 */}
      {/* ================================== */}

      <div
        style={{
          padding: "12px 16px",
          marginTop: 16,
          background: "#f5f8fb",
          borderRadius: 8,
          color: "#475569",
          fontSize: 13,
          lineHeight: 1.9,
        }}
      >
        <div>
          E6 冻结版 ·
          主题份额按同组保留主题的总权重计算。
        </div>

        <div>
          仅展示所选时间范围完整覆盖、
          且两组各至少30条分享的季度。
          样本口径与 V1 不同。
        </div>

        {tab === tabs[3] && (
          <div>
            JSD 使用以2为底的对数，
            衡量两组主题分布的差异，
            不能直接等同于政治观点极化程度。
          </div>
        )}
      </div>
    </Card>
  );
}