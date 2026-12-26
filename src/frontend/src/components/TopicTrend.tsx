import { EvidenceButton } from "./EvidencePanel";
import { useState, useEffect } from "react";

import Chart from "echarts-for-react";

import {
  Card,
  Empty,
  Segmented,
  Select,
  Tag,
} from "antd";

import { detail, loadTopics, low, quarters, type Row, type Topics } from "../services/a4Topics";


// ========================================
// 基础类型
// ========================================



type Props = {
  months: string[];
  /** V1 当前所选月份；用于把主题摘录限定在同一时段 */
  rangeLabel?: string;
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


// 一级主题映射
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

export default function TopicTrend({ months, rangeLabel }: Props) {
  const [data, setData] = useState<Topics>();
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    loadTopics(controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result);
    }).catch(e => {
      if (!controller.signal.aborted) setError(String(e));
    });
    return () => controller.abort();
  }, [attempt]);
  if (!data) return (
    <Card title="季度主题演化" style={{ marginTop: 20 }} loading={!error}>
      <span role="alert">{error} </span>
      <button onClick={() => { setError(""); retry(n => n + 1); }}>重新加载</button>
    </Card>
  );
  return <TopicViews data={data} months={months} rangeLabel={rangeLabel} />;
}

export function TopicViews({ data, months, rangeLabel }: Props & { data: Topics }) {
  const [tab, setTab] =
    useState(tabs[0]);

  const [index, setIndex] =
    useState(0);


  // ========================================
  // 时间范围与季度筛选
  // ========================================

  const rows = quarters(data, months);
  const limited = rows.filter(r => Math.min(r.nL, r.nC) < 200);
  const weak = (r: Row, j: number) => groups.some(g => low(r.cells[g][j]));
  const weakCount = rows.filter(r => weak(r, index)).length;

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
            "请在 2011Q2 至 2021Q2 内选择至少一个完整季度"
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

            {rows.length} 个完整季度 · A4 非测试集
            {limited.map(r => (
              <Tag color="gold" key={r.q} style={{ marginLeft: 8 }}>
                {r.q} 自由派 {r.nL} 条，保守派 {r.nC} 条，至少一组未达 200 条
              </Tag>
            ))}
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


              <EvidenceButton label="查看所选时段该主题高分摘录" query={{kind:"topic_highweight_example",topic:data.names[index].slice(0,3)}}/>
              {rangeLabel && (
                <span style={{ color: "#64748b", fontSize: 12, marginLeft: 8 }}>
                  摘录检索继承 V1 所选时段：{rangeLabel}
                </span>
              )}
              <p>
                  {last.q} 保守派减自由派 {gap(last,index) > 0 ? "+" : ""}
                  {gap(last,index).toFixed(2)} 个百分点
                  {weak(last,index) && "（低支持，仅供参考）"}
                </p>
                {weakCount > 0 && <Tag color="gold">{weakCount} 个季度至少一组主题命中不足 30 条，{one ? "低支持柱以浅色显示" : "低支持点以菱形标记"}</Tag>}

                <Chart
                notMerge

                style={{
                  height: 350,
                }}

                option={{
                  grid,

                  xAxis,

                  yAxis,

                  tooltip: {
                      trigger: "axis", confine: true, renderMode: "richText",
                      formatter: (items: {dataIndex: number}[]) => {
                        if (!items.length) return "";
                        const r = rows[items[0].dataIndex];
                        return [r.q + " · " + data.names[index],
                          ...groups.map((g,i) => labels[i] + " " + detail(r.cells[g][index]))
                        ].join("\n");
                      },
                    },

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

                      showSymbol: true,
                        lineStyle: { width: 2.2 },
                        data: rows.map(row => {
                          const c = row.cells[group][index];
                          return {
                            value: low(c) && c.share === 0 ? null : row[group][index] * 100,
                            symbol: low(c) ? "diamond" : "circle",
                            symbolSize: low(c) ? 9 : rows.length <= 16 ? 5 : 3,
                            itemStyle: { opacity: one && low(c) ? 0.55 : 1 },
                          };
                        }),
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
                带点色块表示至少一组主题命中不足 30 条。点击色块查看单主题。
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

                        "自由派 " + detail(rows[x].cells.L[y]),
                          "保守派 " + detail(rows[x].cells.C[y]),
                          "差值 " + v.toFixed(2) + " 个百分点" +
                            (weak(rows[x], y) ? "（低支持）" : ""),
                        ].join("\n"),
                  },

                  series: [
                    {
                      type: "heatmap",

                      data: cells.map(value => ({
                          value,
                          label: weak(rows[value[0]],value[1])
                            ? { show: true, formatter: "·", color: "#243853", fontSize: 18 }
                            : { show: false },
                        })),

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
          A4 非测试集 · 按 Reddit 分享时间（UTC）分季。
          主题份额按同组保留主题的总权重计算。
        </div>

        <div>
          主分析期为 2011Q2 至 2021Q2，仅展示所选月份完整覆盖的季度。
          低支持主题保留原始权重用于结构和 JSD 计算，单项差异仅供参考。
          悬停单主题或热力图查看各组原始置信区间。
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
