import Chart from "echarts-for-react";

import {
  Card,
  Segmented,
  Space,
  Tag,
  Typography,
} from "antd";

import data from "../course.json";

const { Text } = Typography;

const events = [
  {
    id: "election_2016",
    name: "2016 美国总统大选",
    short: "2016 大选",
  },
  {
    id: "election_2020",
    name: "2020 美国总统大选",
    short: "2020 大选",
  },
  {
    id: "capitol_2021",
    name: "2021 美国国会山事件",
    short: "2021 国会山事件",
  },
];

const groups = [
  {
    id: "liberal",
    name: "自由派社区",
    color: "#1677ff",
  },
  {
    id: "conservative",
    name: "保守派社区",
    color: "#cf3339",
  },
];

const windows = [7, 14, 30];

type Props = {
  eventId: string;
  days: number;
  onSelect: (
    eventId: string,
    days: number,
  ) => void;
};

function findRow(
  eventId: string,
  group: string,
  days: number,
) {
  return data.events.find(
    row =>
      row.id === eventId &&
      row.group === group &&
      row.days === days,
  );
}

function changeRate(
  eventId: string,
  group: string,
  days: number,
) {
  const row = findRow(
    eventId,
    group,
    days,
  );

  if (!row || row.before === 0) {
    return null;
  }

  return Number(
    (
      (row.after - row.before) /
      row.before *
      100
    ).toFixed(2),
  );
}

function formatRate(
  value: number | null,
) {
  if (value === null) {
    return "—";
  }

  return (
    (value > 0 ? "+" : "") +
    value.toFixed(2) +
    "%"
  );
}

const descriptionStyle = {
  padding: "12px 16px",
  marginTop: 16,
  background: "#f5f8fb",
  borderRadius: 8,
  color: "#64748b",
  fontSize: 13,
  lineHeight: 1.9,
};

export default function EventOverview({
  eventId,
  days,
  onSelect,
}: Props) {
  const heatRows = events.flatMap(
    event =>
      groups.map(group => ({
        event,
        group,
        label:
          event.short +
          " · " +
          group.name,
      })),
  );

  const heatData = heatRows.flatMap(
    (item, y) =>
      windows.map((window, x) => {
        const value = changeRate(
          item.event.id,
          item.group.id,
          window,
        );

        const selected =
          item.event.id === eventId &&
          window === days;

        return {
          value: [x, y, value],

          itemStyle: {
            borderColor: selected
              ? "#19354a"
              : "#ffffff",

            borderWidth: selected
              ? 3
              : 2,
          },

          label: {
            color:
              value !== null &&
              Math.abs(value) >= 100
                ? "#ffffff"
                : "#19354a",
          },
        };
      }),
  );

  const maximum = Math.max(
    1,
    ...heatData.map(item =>
      Math.abs(item.value[2] ?? 0),
    ),
  );

  const limit =
    Math.ceil(maximum / 10) * 10;

  return (
    <>
      {/* 多事件综合对比 */}

      <Card
        title="重大政治事件综合对比"

        extra={
          <Tag color="cyan">
            EVENT COMPARE
          </Tag>
        }

        style={{
          marginTop: 20,
        }}
      >
        <Space
          wrap
          size={16}

          style={{
            marginBottom: 20,
          }}
        >
          <Segmented
            value={days}

            options={windows.map(value => ({
              value,
              label: `前后${value}天`,
            }))}

            onChange={value =>
              onSelect(
                eventId,
                Number(value),
              )
            }
          />

          <Text type="secondary">
            比较不同政治事件前后的记录量变化率
          </Text>
        </Space>

        <Chart
          notMerge

          style={{
            width: "100%",
            height: 400,
          }}

          onEvents={{
            click: (p: {
              dataIndex: number;
            }) => {
              const event =
                events[p.dataIndex];

              if (event) {
                onSelect(event.id, days);
              }
            },
          }}

          option={{
            color: groups.map(
              group => group.color,
            ),

            animationDuration: 350,

            legend: {
              top: 0,
              itemGap: 28,
            },

            toolbox: {
              right: 10,

              feature: {
                saveAsImage: {
                  name:
                    "重大政治事件综合对比",

                  pixelRatio: 2,
                },
              },
            },

            grid: {
              left: 30,
              right: 35,
              top: 70,
              bottom: 45,
              containLabel: true,
            },

            tooltip: {
              trigger: "axis",

              confine: true,

              axisPointer: {
                type: "shadow",
              },

              valueFormatter: (
                value: number | null,
              ) => formatRate(value),
            },

            xAxis: {
              type: "category",

              data: events.map(
                event => event.short,
              ),

              axisLine: {
                onZero: false,
              },

              axisLabel: {
                interval: 0,
                margin: 18,
                color: "#475569",

                formatter: (
                  name: string,
                ) => {
                  const selected =
                    events.find(
                      event =>
                        event.id === eventId,
                    );

                  return selected?.short === name
                    ? `{selected|${name}}`
                    : name;
                },

                rich: {
                  selected: {
                    color: "#086959",
                    fontWeight: 700,
                  },
                },
              },
            },

            yAxis: {
              type: "value",

              name: "变化率",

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
            },

            series: groups.map(
              (group, i) => ({
                name: group.name,

                type: "bar",

                barMaxWidth: 70,

                barGap: "20%",

                data: events.map(event => {
                  const value = changeRate(
                    event.id,
                    group.id,
                    days,
                  );

                  return {
                    value,

                    itemStyle: {
                      color: group.color,

                      opacity:
                        event.id === eventId
                          ? 1
                          : 0.75,
                    },

                    label: {
                      show: true,

                      position:
                        (value ?? 0) < 0
                          ? "bottom"
                          : "top",

                      formatter:
                        formatRate(value),

                      fontWeight: 600,

                      color: group.color,
                    },
                  };
                }),

                markLine:
                  i === 0
                    ? {
                        silent: true,

                        symbol: "none",

                        label: {
                          show: false,
                        },

                        lineStyle: {
                          color: "#94a3b8",
                          type: "solid",
                          width: 1.5,
                        },

                        data: [
                          { yAxis: 0 },
                        ],
                      }
                    : undefined,

                emphasis: {
                  focus: "series",
                },
              }),
            ),
          }}
        />

        <div style={descriptionStyle}>
          <div>
            正值表示事件后记录量增加，
            负值表示事件后记录量减少。
          </div>

          <div>
            点击任意柱体可切换下方事件详情，
            并同步历史趋势图中的事件标记。
          </div>

          <div>
            变化率受到事件前基数影响，
            应结合绝对记录量共同解读。
          </div>
        </div>
      </Card>


      {/* 时间窗口敏感性分析 */}

      <Card
        title="事件时间窗口敏感性分析"

        extra={
          <Tag color="purple">
            SENSITIVITY
          </Tag>
        }

        style={{
          marginTop: 20,
        }}
      >
        <Space
          wrap
          size={14}

          style={{
            marginBottom: 12,
          }}
        >
          <Tag color="orange">
            记录量下降
          </Tag>

          <Tag>
            接近不变
          </Tag>

          <Tag color="cyan">
            记录量上升
          </Tag>

          <Text type="secondary">
            单位为事件前后记录量变化率
          </Text>
        </Space>

        <div
          style={{
            overflowX: "auto",
          }}
        >
          <Chart
            notMerge

            style={{
              width: "100%",
              minWidth: 580,
              height: 460,
            }}

            onEvents={{
              click: (p: {
                value: [
                  number,
                  number,
                  number | null,
                ];
              }) => {
                if (!Array.isArray(p.value)) {
                  return;
                }

                const [x, y] = p.value;

                const item = heatRows[y];

                if (
                  item &&
                  windows[x] !== undefined
                ) {
                  onSelect(
                    item.event.id,
                    windows[x],
                  );
                }
              },
            }}

            option={{
              animationDuration: 300,

              tooltip: {
                trigger: "item",

                confine: true,

                formatter: (p: {
                  value: [
                    number,
                    number,
                    number | null,
                  ];
                }) => {
                  const [x, y, value] =
                    p.value;

                  const item = heatRows[y];

                  const window = windows[x];

                  const row = findRow(
                    item.event.id,
                    item.group.id,
                    window,
                  );

                  if (!row) {
                    return "暂无数据";
                  }

                  return [
                    `<b>${item.event.name}</b>`,
                    item.group.name,
                    `事件日期：${row.date}`,
                    `时间窗口：前后${window}天`,
                    `事件前：${row.before} 条`,
                    `事件当天：${row.day} 条`,
                    `事件后：${row.after} 条`,
                    `变化量：${row.after - row.before} 条`,
                    `<b>变化率：${formatRate(value)}</b>`,
                  ].join("<br/>");
                },
              },

              toolbox: {
                right: 10,
                top: 0,

                feature: {
                  saveAsImage: {
                    name:
                      "事件时间窗口敏感性分析",

                    pixelRatio: 2,
                  },
                },
              },

              grid: {
                left: 215,
                right: 35,
                top: 65,
                bottom: 85,
              },

              xAxis: {
                type: "category",

                position: "top",

                data: windows.map(
                  window =>
                    `前后 ${window} 天`,
                ),

                axisTick: {
                  show: false,
                },

                axisLine: {
                  show: false,
                },

                axisLabel: {
                  interval: 0,
                  fontSize: 13,
                  color: "#475569",
                  fontWeight: 600,
                },
              },

              yAxis: {
                type: "category",

                inverse: true,

                data: heatRows.map(
                  item => item.label,
                ),

                axisTick: {
                  show: false,
                },

                axisLine: {
                  show: false,
                },

                axisLabel: {
                  interval: 0,

                  fontSize: 12,

                  color: "#475569",

                  margin: 14,
                },
              },

              visualMap: {
                min: -limit,

                max: limit,

                dimension: 2,

                orient: "horizontal",

                left: "center",

                bottom: 10,

                itemWidth: 15,

                itemHeight: 260,

                calculable: false,

                precision: 0,

                formatter: (
                  value: number,
                ) => `${value}%`,

                inRange: {
                  color: [
                    "#b45309",
                    "#fdba74",
                    "#f8fafc",
                    "#5eead4",
                    "#087f70",
                  ],
                },
              },

              series: [
                {
                  name: "记录量变化率",

                  type: "heatmap",

                  data: heatData,

                  label: {
                    show: true,

                    fontSize: 13,

                    fontWeight: 600,

                    formatter: (p: {
                      value: [
                        number,
                        number,
                        number | null,
                      ];
                    }) =>
                      formatRate(p.value[2]),
                  },

                  emphasis: {
                    itemStyle: {
                      borderColor: "#19354a",

                      borderWidth: 3,

                      shadowBlur: 8,

                      shadowColor:
                        "rgba(0,0,0,0.16)",
                    },
                  },
                },
              ],
            }}
          />
        </div>

        <div style={descriptionStyle}>
          <div>
            每个单元格表示指定事件、社区群体和时间窗口下的记录量变化率。
          </div>

          <div>
            同一行不同窗口的颜色与数值变化，
            可以帮助判断分析结果对时间窗口选择的敏感程度。
          </div>

          <div>
            深色边框表示当前选中的事件与时间窗口，
            点击任意单元格可切换事件详情。
          </div>

          <div>
            三种窗口存在时间重叠，
            不能将其视为相互独立的统计实验。
          </div>
        </div>
      </Card>
    </>
  );
}