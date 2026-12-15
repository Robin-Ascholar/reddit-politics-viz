import { useEffect, useState } from "react";

import Chart from "echarts-for-react";
import * as echarts from "echarts";

import {
  Slider,
  Button,
  Space,
  Segmented,
  Divider,
  Typography,
  Tag,
} from "antd";

import { useFilteredData } from "../hooks/useFilteredData";
import { useFilterStore } from "../store/useFilterStore";

import {
  day,
  peaks,
  topics,
} from "../demo";

import {
  topicLabels,
} from "../events";

const { Text } = Typography;

// ================================
// 基础配置
// ================================

const dates = Array.from(
  { length: 60 },
  (_, i) => day(i),
);

const groups = [
  "liberal",
  "conservative",
];

const labels = [
  "自由派",
  "保守派",
];

const groupColors = [
  "#1677ff",
  "#cf3339",
];

const topicColors: Record<string, string> = {
  economy: "#5470C6",
  education: "#59A86B",
  health: "#E9B949",
  climate: "#E66C65",
  housing: "#53B5CF",
  jobs: "#9471C5",
};

const eventNames = [
  "模拟事件 A",
  "模拟事件 B",
];

const chartGroup = "reddit-topic-comparison";

type ChartMode = "area" | "bar";

interface TooltipItem {
  seriesName: string;
  axisValue: string;
  value: number | null;
  dataIndex: number;
  marker: string;
}

interface BrushEvent {
  areas?: {
    coordRange?: number[];
  }[];
}

export default function Temporal() {
  const {
    filters,
    setFilters,
  } = useFilterStore();

  const [chartMode, setChartMode] =
    useState<ChartMode>("area");

  // V1 保留完整时间范围和两个群体
  const trend = useFilteredData([
    "dateRange",
    "eventId",
    "group",
  ]);

  // V2 保留全部主题和两个群体
  const breakdown = useFilteredData([
    "topicId",
    "group",
  ]);

  const groupOf = new Map(
    trend.communities.map((c) => [
      c.communityId,
      c.group,
    ]),
  );

  const [start, end] =
    filters.dateRange ??
    [dates[0], dates[59]];

  const visible = dates.filter(
    (d) => d >= start && d <= end,
  );

  // 卸载时解除两张主题图的联动
  useEffect(() => {
    return () => {
      echarts.disconnect(chartGroup);
    };
  }, []);

  // ================================
  // V1 每日评论数量统计
  // ================================

  const counts = groups.map((group) => {
    const daily = new Map<string, number>();

    for (const d of trend.documents) {
      if (
        d.date &&
        groupOf.get(d.communityId) === group
      ) {
        daily.set(
          d.date,
          (daily.get(d.date) ?? 0) + 1,
        );
      }
    }

    return dates.map(
      (date) => daily.get(date) ?? 0,
    );
  });

  // ================================
  // 公共交互
  // ================================

  function selectTopic(topic: string) {
    setFilters({
      topicId:
        filters.topicId === topic
          ? null
          : topic,
    });
  }

  function selectDates(left: number, right: number) {
    const first = Math.max(
      0,
      Math.min(59, Math.round(Math.min(left, right))),
    );

    const last = Math.max(
      0,
      Math.min(59, Math.round(Math.max(left, right))),
    );

    setFilters({
      dateRange:
        first === 0 && last === 59
          ? null
          : [dates[first], dates[last]],
    });
  }

  // 图内框选结束后更新全局状态
  function handleBrush(event: BrushEvent) {
    const range = event.areas?.[0]?.coordRange;

    if (
      !range ||
      range.length < 2 ||
      !Number.isFinite(range[0]) ||
      !Number.isFinite(range[1])
    ) {
      return;
    }

    selectDates(range[0], range[1]);
  }

  // ================================
  // 图表公共配置
  // ================================

  const xAxis = {
    type: "category",

    data: dates,

    boundaryGap: false,

    axisLine: {
      lineStyle: {
        color: "#cbd5e1",
      },
    },

    axisTick: {
      show: false,
    },

    axisLabel: {
      color: "#64748b",

      hideOverlap: true,

      formatter: (s: string) =>
        s.slice(5),
    },
  };

  const splitLine = {
    lineStyle: {
      color: "#e8edf3",
      type: "dashed",
    },
  };

  const grid = {
    left: 52,
    right: 30,
    top: 70,
    bottom: 36,
  };

  return (
    <>
      {/* ==========================
          V1 时间趋势
      =========================== */}

      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: 12,
        }}
      >
        <Space wrap>
          <Tag color="cyan">V1</Tag>

          <Text
            strong
            style={{
              fontSize: 17,
            }}
          >
            讨论热度时间趋势
          </Text>

          <Text type="secondary">
            每日评论量 · UTC
          </Text>
        </Space>

        <Button
          size="small"

          disabled={!filters.dateRange}

          onClick={() =>
            setFilters({
              dateRange: null,
            })
          }
        >
          恢复全部时间
        </Button>
      </div>

      <Chart
        notMerge

        style={{
          height: 340,
          width: "100%",
        }}

        onEvents={{
          brushEnd: handleBrush,
        }}

        option={{
          animationDuration: 300,

          color: groupColors,

          grid,

          legend: {
            top: 10,
            left: "center",

            data: labels,

            itemGap: 28,

            textStyle: {
              color: "#475569",
            },
          },

          // 图内框选工具
          toolbox: {
            right: 12,
            top: 4,

            feature: {
              brush: {
                type: ["lineX", "clear"],

                title: {
                  lineX: "横向框选时间",
                  clear: "清除框选标记",
                },
              },

              saveAsImage: {
                title: "保存图片",

                name: "讨论热度时间趋势",

                pixelRatio: 2,
              },
            },
          },

          brush: {
            xAxisIndex: 0,

            brushMode: "single",

            throttleType: "debounce",

            throttleDelay: 150,

            brushStyle: {
              color: "rgba(8,105,89,0.12)",
              borderColor: "#086959",
              borderWidth: 1,
            },

            outOfBrush: {
              colorAlpha: 0.55,
            },
          },

          tooltip: {
            trigger: "axis",

            confine: true,

            backgroundColor: "#ffffff",

            borderColor: "#e2e8f0",

            borderWidth: 1,

            axisPointer: {
              type: "line",

              lineStyle: {
                color: "#94a3b8",
                type: "dashed",
              },
            },

            formatter: (params: TooltipItem[]) => {
              if (!params.length) {
                return "";
              }

              let html =
                `<strong>${params[0].axisValue}</strong>`;

              let total = 0;

              for (const p of params) {
                const value = Number(p.value ?? 0);

                total += value;

                html +=
                  `<br/>${p.marker} ` +
                  `${p.seriesName}：` +
                  `<b>${value}</b> 条`;
              }

              html +=
                `<br/>显示系列合计：<b>${total}</b> 条`;

              return html;
            },
          },

          xAxis,

          yAxis: {
            type: "value",

            name: "评论量（条）",

            minInterval: 1,

            axisLabel: {
              color: "#64748b",
            },

            nameTextStyle: {
              color: "#64748b",
            },

            splitLine,
          },

          series: counts.map((data, i) => ({
            name: labels[i],

            type: "line",

            data,

            showSymbol: false,

            symbol: "circle",

            symbolSize: 7,

            smooth: false,

            lineStyle: {
              width: 2.4,
            },

            emphasis: {
              focus: "series",
            },

            // 模拟事件标记
            markLine: i
              ? undefined
              : {
                  silent: true,

                  symbol: "none",

                  lineStyle: {
                    color: "#64748b",
                    type: "dashed",
                    width: 1.4,
                  },

                  label: {
                    show: true,

                    position: "end",

                    color: "#475569",

                    fontSize: 12,

                    lineHeight: 17,

                    formatter: "{b}",
                  },

                  data: peaks.map((p, index) => ({
                    name:
                      eventNames[index] +
                      "\n" +
                      day(p).slice(5),

                    xAxis: day(p),
                  })),
                },

            // 仅高亮当前选中的时间范围
            markArea:
              i ||
              !filters.dateRange ||
              !visible.length
                ? undefined
                : {
                    silent: true,

                    itemStyle: {
                      color: "rgba(8,105,89,0.09)",
                    },

                    data: [
                      [
                        {
                          xAxis: visible[0],
                        },
                        {
                          xAxis:
                            visible[visible.length - 1],
                        },
                      ],
                    ],
                  },
          })),
        }}
      />

      {/* 底部时间刷选滑块 */}

      <div
        style={{
          marginLeft: 52,
          marginRight: 30,
        }}
      >
        <Slider
          range

          min={0}

          max={59}

          style={{
            marginLeft: 0,
            marginRight: 0,
          }}

          value={
            visible.length
              ? [
                  dates.indexOf(visible[0]),
                  dates.indexOf(
                    visible[visible.length - 1],
                  ),
                ]
              : [0, 59]
          }

          tooltip={{
            formatter: (i) =>
              dates[i ?? 0],
          }}

          onChange={(value) =>
            selectDates(value[0], value[1])
          }
        />
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 8,
          marginTop: 12,
        }}
      >
        <Space wrap>
          <Tag color="cyan">
            {start} 至 {end}
          </Tag>

          <Text type="secondary">
            共 {visible.length} 天
          </Text>
        </Space>

        <Text
          type="secondary"

          style={{
            fontSize: 12,
          }}
        >
          点击右上角横向框选工具后拖动图表，
          或使用下方滑块选择时间范围
        </Text>
      </div>

      <Divider
        style={{
          margin: "28px 0",
        }}
      />

      {/* ==========================
          V2 主题演化
      =========================== */}

      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: 12,
          marginBottom: 16,
        }}
      >
        <Space wrap>
          <Tag color="cyan">V2</Tag>

          <Text
            strong

            style={{
              fontSize: 17,
            }}
          >
            主题演化对比
          </Text>

          <Text type="secondary">
            每日主题评论占比
          </Text>
        </Space>

        <Segmented
          value={chartMode}

          options={[
            {
              label: "堆叠面积图",
              value: "area",
            },
            {
              label: "堆叠柱状图",
              value: "bar",
            },
          ]}

          onChange={(value: ChartMode) =>
            setChartMode(value)
          }
        />
      </div>

      {/* 主题交互图例 */}

      <Space
        wrap

        size={8}

        style={{
          marginBottom: 20,
        }}
      >
        <Button
          type={
            filters.topicId
              ? "default"
              : "primary"
          }

          onClick={() =>
            setFilters({
              topicId: null,
            })
          }
        >
          全部主题
        </Button>

        {topics.map((topic) => {
          const selected =
            filters.topicId === topic;

          return (
            <Button
              key={topic}

              onClick={() =>
                selectTopic(topic)
              }

              style={{
                borderColor: selected
                  ? topicColors[topic]
                  : "#dce3eb",

                background: selected
                  ? topicColors[topic] + "18"
                  : "#fff",

                fontWeight: selected
                  ? 600
                  : 400,
              }}
            >
              <span
                style={{
                  display: "inline-block",
                  width: 10,
                  height: 10,
                  borderRadius: 3,
                  background: topicColors[topic],
                }}
              />

              {topicLabels[topic] ?? topic}
            </Button>
          );
        })}
      </Space>

      {/* 两组主题演化图 */}

      <div
        style={{
          display: "grid",

          gridTemplateColumns:
            "repeat(auto-fit,minmax(min(100%,420px),1fr))",

          gap: 18,
        }}
      >
        {groups.map((group, i) => {
          const rows =
            breakdown.documents.filter(
              (d) =>
                groupOf.get(d.communityId) === group,
            );

          // 按日期聚合，一次遍历完成统计
          const daily = new Map<
            string,
            {
              total: number;
              counts: Record<string, number>;
            }
          >();

          for (const d of rows) {
            if (!d.date) {
              continue;
            }

            let item = daily.get(d.date);

            if (!item) {
              item = {
                total: 0,
                counts: {},
              };

              daily.set(d.date, item);
            }

            item.total++;

            if (d.topicId) {
              item.counts[d.topicId] =
                (item.counts[d.topicId] ?? 0) + 1;
            }
          }

          // 单日使用柱状图，避免面积图只有一个点
          const useArea =
            chartMode === "area" &&
            visible.length > 1;

          return (
            <div
              key={group}

              style={{
                minWidth: 0,

                border: "1px solid #edf0f4",

                borderRadius: 10,

                padding: "16px 8px 8px",
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "0 12px",
                  marginBottom: 8,
                }}
              >
                <Space>
                  <span
                    style={{
                      width: 4,
                      height: 18,
                      background: groupColors[i],
                      borderRadius: 2,
                      display: "inline-block",
                    }}
                  />

                  <Text strong>
                    {labels[i]}社区
                  </Text>
                </Space>

                <Text type="secondary">
                  {rows.length.toLocaleString()} 条
                </Text>
              </div>

              {!rows.length ? (
                <div
                  style={{
                    height: 300,
                    display: "grid",
                    placeItems: "center",
                    color: "#94a3b8",
                  }}
                >
                  当前条件下暂无数据
                </div>
              ) : (
                <Chart
                  notMerge

                  style={{
                    width: "100%",
                    height: 300,
                  }}

                  onChartReady={(
                    instance: echarts.ECharts,
                  ) => {
                    instance.group = chartGroup;

                    echarts.connect(chartGroup);
                  }}

                  onEvents={{
                    click: (
                      e: {
                        seriesName: string;
                      },
                    ) => {
                      if (
                        topics.includes(e.seriesName)
                      ) {
                        selectTopic(e.seriesName);
                      }
                    },
                  }}

                  option={{
                    animationDuration: 300,

                    color: topics.map(
                      (topic) => topicColors[topic],
                    ),

                    grid: {
                      left: 52,
                      right: 20,
                      top: 20,
                      bottom: 36,
                    },

                    tooltip: {
                      trigger: "axis",

                      confine: true,

                      backgroundColor: "#fff",

                      borderColor: "#e2e8f0",

                      axisPointer: {
                        type: useArea
                          ? "line"
                          : "shadow",
                      },

                      formatter: (
                        params: TooltipItem[],
                      ) => {
                        if (!params.length) {
                          return "";
                        }

                        const date =
                          params[0].axisValue;

                        const record = daily.get(date);

                        let html =
                          `<strong>${date}</strong>` +
                          `<br/>${labels[i]}社区` +
                          ` · ${record?.total ?? 0} 条`;

                        for (const p of params) {
                          const topic = p.seriesName;

                          const count =
                            record?.counts[topic] ?? 0;

                          const percent =
                            record?.total
                              ? (
                                  (count /
                                    record.total) *
                                  100
                                ).toFixed(2) + "%"
                              : "—";

                          html +=
                            `<br/>${p.marker} ` +
                            `${topicLabels[topic] ?? topic}` +
                            `：<b>${percent}</b>` +
                            `（${count} 条）`;
                        }

                        return html;
                      },
                    },

                    xAxis: {
                      ...xAxis,

                      data: visible,

                      boundaryGap: !useArea,
                    },

                    yAxis: {
                      type: "value",

                      min: 0,

                      max: 100,

                      interval: 20,

                      axisLabel: {
                        formatter: "{value}%",
                        color: "#64748b",
                      },

                      splitLine,
                    },

                    series: topics.map((topic) => {
                      const dimmed =
                        filters.topicId !== null &&
                        filters.topicId !== topic;

                      const color =
                        topicColors[topic];

                      return {
                        name: topic,

                        type: useArea
                          ? "line"
                          : "bar",

                        stack: "share",

                        showSymbol: false,

                        smooth: false,

                        connectNulls: false,

                        barMaxWidth: 52,

                        itemStyle: {
                          color,

                          opacity: dimmed
                            ? 0.16
                            : 1,
                        },

                        lineStyle: {
                          color,

                          width: 1,

                          opacity: dimmed
                            ? 0.15
                            : 1,
                        },

                        areaStyle: useArea
                          ? {
                              color,

                              opacity: dimmed
                                ? 0.12
                                : 0.82,
                            }
                          : undefined,

                        emphasis: {
                          focus: "series",
                        },

                        data: visible.map((date) => {
                          const item = daily.get(date);

                          if (!item?.total) {
                            return null;
                          }

                          return (
                            ((item.counts[topic] ?? 0) /
                              item.total) *
                            100
                          );
                        }),
                      };
                    }),
                  }}
                />
              )}
            </div>
          );
        })}
      </div>

      <div
        style={{
          background: "#f7f9fc",
          borderRadius: 8,
          padding: "12px 16px",
          marginTop: 16,
          color: "#64748b",
          fontSize: 13,
          lineHeight: 1.8,
        }}
      >
        <div>
          主题占比 = 当日该主题评论量 ÷
          当日该群体全部匹配评论量 × 100%。
        </div>

        <div>
          点击主题图例可联动其他视图，
          再次点击取消选择。无评论的日期保留空值。
        </div>

        <div>
          V1 保留完整时间范围，V2 保留全部主题，
          两个视图均保留两组进行比较。
        </div>
      </div>
    </>
  );
}