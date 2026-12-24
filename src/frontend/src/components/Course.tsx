import { useState } from "react";

import TermComparison from "./TermComparison";
import SentimentChart from "./SentimentChart";
import CommunityMatrix from "./CommunityMatrix";

import Chart from "echarts-for-react";
import EventOverview from "./EventOverview";
import TopicTrend from "./TopicTrend";

import {
  Card,
  Slider,
  Select,
  Segmented,
  Table,
  Row,
  Col,
  Statistic,
  Button,
  Space,
  Tag,
  Typography,
} from "antd";

import data from "../course.json";

const { Text } = Typography;


// ========================================
// 配置
// ========================================

const eventNames: Record<string, string> = {
  election_2016: "2016 美国总统大选",

  election_2020: "2020 美国总统大选",

  capitol_2021: "2021 美国国会山事件",
};

const groups = [
  "liberal",
  "conservative",
] as const;

const labels = [
  "自由派社区",
  "保守派社区",
];

const colors = [
  "#1677ff",
  "#cf3339",
];

type TrendMode =
  | "count"
  | "normalized"
  | "share";


// ========================================
// 真实数据分析页面
// ========================================


type Cell = string | number | null;

function exportCSV(
  name: string,
  rows: Cell[][],
) {
  const escape = (value: Cell) => {
    let text = String(value ?? "");

    if (
      typeof value === "string" &&
      /^\s*[=+@-]/.test(text)
    ) {
      text = "'" + text;
    }

    return '"' +
      text.replaceAll('"', '""') +
      '"';
  };

  const content = rows
    .map(row => row.map(escape).join(","))
    .join("\r\n");

  const blob = new Blob(
    ["\uFEFF", content],
    { type: "text/csv;charset=utf-8" },
  );

  const url = URL.createObjectURL(blob);

  const link = document.createElement("a");

  link.href = url;
  link.download = name + ".csv";

  document.body.appendChild(link);

  link.click();
  link.remove();

  setTimeout(
    () => URL.revokeObjectURL(url),
    2000,
  );
}

const last = data.months.length - 1;

const round = (value: number) =>
  Number(value.toFixed(2));

const markers = Object.entries(eventNames)
  .map(([id, name]) => ({
    id,
    name,
    month:
      data.events.find(
        row => row.id === id,
      )?.date.slice(0, 7) ?? "",
  }));

function aggregate(
  start: number,
  end: number,
  annual: boolean,
) {
  const result: {
    key: string;
    from: string;
    to: string;
    n: number;
    liberal: number;
    conservative: number;
  }[] = [];

  for (let i = start; i <= end; i++) {
    const month = data.months[i];

    const key = annual
      ? month.slice(0, 4)
      : month;

    if (result.at(-1)?.key !== key) {
      result.push({
        key,
        from: month,
        to: month,
        n: 0,
        liberal: 0,
        conservative: 0,
      });
    }

    const row = result[result.length - 1];

    row.to = month;
    row.n++;

    for (const group of groups) {
      row[group] += data[group][i];
    }
  }

  return result;
}

export default function Course() {
  const [[start, end], setRange] =
    useState<[number, number]>([0, last]);

  const [annual, setAnnual] =
    useState(false);

  const [metric, setMetric] =
    useState("count");

  const periods = aggregate(
    start,
    end,
    annual,
  );

  const months = data.months.slice(
    start,
    end + 1,
  );

  const rangeLabel =
    months[0] + " 至 " + months.at(-1);

  const [eventId, setEventId] =
    useState("election_2016");

  const [days, setDays] =
    useState(7);

  const [trendMode, setTrendMode] =
    useState<TrendMode>("count");

  const [topN, setTopN] =
    useState(10);


  // ========================================
  // 数据统计
  // ========================================


  const liberalTotal = periods.reduce(
    (total, row) => total + row.liberal,
    0,
  );

  const conservativeTotal = periods.reduce(
    (total, row) => total + row.conservative,
    0,
  );

  const total =
    liberalTotal + conservativeTotal;

  const rows = data.events.filter(
    (item) =>
      item.id === eventId &&
      item.days === days,
  );

  const eventDate = rows[0]?.date ?? "";

  const terms = data.terms.slice(0, topN);


  // ========================================
  // 数据概览
  // ========================================

  const statistics = [
    {
      title: "所选区间记录总量",
      value: total,
      unit: "条",
      color: "#086959",
    },
    {
      title: "自由派社区记录",
      value: liberalTotal,
      unit: "条",
      color: "#1677ff",
    },
    {
      title: "保守派社区记录",
      value: conservativeTotal,
      unit: "条",
      color: "#cf3339",
    },
    {
      title: "时间跨度",
      value: months.length,
      unit: "个月",
      color: "#7253b5",
    },
  ];


  // ========================================
  // 趋势计算
  // ========================================


  function trendValues(
    group: typeof groups[number],
  ) {
    const maximum = Math.max(
      ...periods.map(row => row[group]),
    );

    return periods.map(row => {
      if (trendMode === "count") {
        return row[group];
      }

      const divisor =
        trendMode === "normalized"
          ? maximum
          : row.liberal + row.conservative;

      return divisor > 0
        ? round(row[group] * 100 / divisor)
        : null;
    });
  }

  const values = groups.map(trendValues);

  const rate = metric === "rate";
  const daily = metric === "daily";

  function selectEvent(id: string) {
    setEventId(id);

    const marker = markers.find(
      item => item.id === id,
    );

    const index = data.months.indexOf(
      marker?.month ?? "",
    );

    if (
      index >= 0 &&
      (index < start || index > end)
    ) {
      setRange([
        Math.max(0, index - 6),
        Math.min(last, index + 6),
      ]);
    }
  }

  // ========================================
  // 事件统计
  // ========================================

  const eventRows = rows.map((row) => ({

    ...row,

    difference:
      row.after - row.before,

    change:
      row.before > 0
        ? (
            (row.after - row.before)
            / row.before
          ) * 100
        : null,
  }));


  return (
    <main
      style={{
        maxWidth: 1440,
        margin: "0 auto",
        padding: "28px clamp(12px, 2vw, 32px)",
        color: "#19354a",
      }}
    >

      {/* ================================== */}
      {/* 页面标题 */}
      {/* ================================== */}

      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: 16,
        }}
      >
        <Space wrap>
          <Tag color="cyan">
            REDDIT
          </Tag>

          <Tag color="green">
            真实课程语料
          </Tag>

          <Tag color="blue">
            v1.2
          </Tag>

          <Text type="secondary">
            UTC 时间
          </Text>
        </Space>

        <Button
          href="?view=mock"
          size="large"
        >
          模拟联调页面
        </Button>
      </div>

      <h1
        style={{
          margin: "16px 0 8px",
          fontSize: 30,
          fontWeight: 700,
        }}
      >
        Reddit 政治社区历史讨论分析
      </h1>

      <Text type="secondary">
        基于 Reddit Ideology Database v1，
        分析不同政治倾向社区的历史记录规模、
        重大政治事件前后变化及词汇差异。
      </Text>


      {/* ================================== */}
      {/* 数据统计卡片 */}
      {/* ================================== */}

      <Row
        gutter={[16, 16]}

        style={{
          marginTop: 24,
        }}
      >
        {statistics.map((item) => (

          <Col
            key={item.title}
            xs={12}
            lg={6}
          >
            <Card
              style={{
                height: "100%",

                borderTop:
                  "3px solid " + item.color,
              }}
            >
              <Statistic
                title={item.title}

                value={item.value}

                groupSeparator=","

                suffix={
                  <span
                    style={{
                      fontSize: 14,
                      fontWeight: 400,
                    }}
                  >
                    {item.unit}
                  </span>
                }

                valueStyle={{
                  color: item.color,
                  fontSize: 28,
                  fontWeight: 650,
                }}
              />
            </Card>
          </Col>

        ))}
      </Row>


      {/* ================================== */}
      {/* V1 真实月度趋势 */}
      {/* ================================== */}

      <Card
        title="历史记录趋势"

        extra={
          <Tag color="cyan">
            V1
          </Tag>
        }

        style={{
          marginTop: 20,
        }}
      >

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
            marginBottom: 20,
          }}
        >
          <Space wrap>
            <Tag color="blue">
              {months[0]}
              {" 至 "}
              {months[months.length - 1]}
            </Tag>

            <Text type="secondary">
              共 {months.length} 个月
            </Text>
          </Space>

          <Segmented
            value={trendMode}

            options={[
              {
                label: "绝对数量",
                value: "count",
              },
              {
                label: "归一化趋势",
                value: "normalized",
              },
              {
                label: annual ? "年度占比" : "月度占比",
                value: "share",
              },
            ]}

            onChange={(value) =>
              setTrendMode(value as TrendMode)
            }
          />
        </div>



        <Space
          wrap
          style={{ marginBottom: 16 }}
        >
          <Segmented
            value={annual ? "年度" : "月度"}
            options={["月度", "年度"]}
            onChange={value =>
              setAnnual(value === "年度")
            }
          />

          {[12, 36, 60].map(n => (
            <Button
              key={n}

              onClick={() =>
                setRange([
                  Math.max(0, last - n + 1),
                  last,
                ])
              }
            >
              末 {n} 个月
            </Button>
          ))}

          <Button
            onClick={() =>
              setRange([0, last])
            }
          >
            全部时间
          </Button>

          <Button
            type="primary"

            onClick={() =>
              exportCSV(
                "趋势_" + rangeLabel,
                [
                  [
                    "来源",
                    "起始月份",
                    "结束月份",
                    "自由派记录",
                    "保守派记录",
                    "展示模式",
                    "自由派显示值",
                    "保守派显示值",
                  ],

                  ...periods.map((row, i) => [
                    data.source,
                    row.from,
                    row.to,
                    row.liberal,
                    row.conservative,
                    trendMode,
                    values[0][i],
                    values[1][i],
                  ]),
                ],
              )
            }
          >
            导出趋势 CSV
          </Button>
        </Space>

        <div style={{ marginBottom: 12 }}>
          <Space wrap>
            {markers.map(marker => (
              <Button
                key={marker.id}

                size="small"

                type={
                  eventId === marker.id
                    ? "primary"
                    : "default"
                }

                onClick={() =>
                  selectEvent(marker.id)
                }
              >
                {marker.name}
              </Button>
            ))}
          </Space>
        </div>

        <Chart
          notMerge

          onEvents={{
            click: (p: {
              componentType: string;
              name: string;
            }) => {
              const marker = markers.find(
                item => item.name === p.name,
              );

              if (
                p.componentType === "markLine" &&
                marker
              ) {
                selectEvent(marker.id);
              }
            },
          }}

          style={{
            height: 420,
            width: "100%",
          }}

          option={{
            animation: false,

            color: colors,

            legend: {
              top: 0,
              itemGap: 16, selectedMode: false,
            },

            grid: {
              left: 70,
              right: 36,
              top: 76,
              bottom: 36,
            },

            tooltip: {
              trigger: "axis",

              confine: true,

              valueFormatter: (
                value: number,
              ) =>
                value == null
                  ? "暂无数据"
                  : trendMode === "count"
                    ? value.toLocaleString() + " 条"
                    : value + "%",
            },

            toolbox: {
              right: 10,

              feature: {


                saveAsImage: {
                  name: "Reddit历史记录趋势",
                  pixelRatio: 2,
                },
              },
            },

            xAxis: {
              type: "category",


              data: periods.map(row =>
                annual && row.n < 12
                  ? row.key + "*"
                  : row.key,
              ),


              boundaryGap: periods.length === 1,

              axisTick: {
                show: false,
              },

              axisLabel: {
                color: "#64748b",
                hideOverlap: true,
              },

              axisLine: {
                lineStyle: {
                  color: "#cbd5e1",
                },
              },
            },

            yAxis: {
              type: "value",

              min: 0,

              max:
                trendMode === "count"
                  ? undefined
                  : 100,

              name:
                trendMode === "count"
                  ? "记录数量"
                  : trendMode === "normalized"
                    ? "相对峰值"
                    : annual ? "年度占比" : "月度占比",

              axisLabel: {
                color: "#64748b",

                formatter:
                  trendMode === "count"
                    ? "{value}"
                    : "{value}%",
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

                name: labels[i],

                type: "line",

                showSymbol: periods.length <= 15,

                smooth: false,

                data: trendValues(group),

                lineStyle: {
                  width: 2.3,
                },

                emphasis: {
                  focus: "series",
                },

                markLine: i
                  ? undefined
                  : {
                      symbol: "none",


                      silent: false,

                      data: markers
                        .filter(marker =>
                          months.includes(marker.month),
                        )
                        .map(marker => ({
                          name: marker.name,

                          xAxis: periods.findIndex(
                            row =>
                              row.from <= marker.month &&
                              marker.month <= row.to,
                          ),

                          lineStyle: {
                            color:
                              eventId === marker.id
                                ? "#086959"
                                : "#94a3b8",

                            width:
                              eventId === marker.id
                                ? 3
                                : 2,

                            type: "dashed",
                          },

                          label: {
                            show: eventId === marker.id,
                            position: "insideEndBottom",
                            formatter: "{b}",
                            color: "#086959",
                            backgroundColor: "#ffffffdf",
                            padding: 3,
                          },
                        })),
                    },
              }),
            ),
          }}
        />



        <Slider
          range

          min={0}
          max={last}
          step={1}

          value={[start, end]}

          tooltip={{
            formatter: index =>
              data.months[index ?? 0],
          }}

          onChange={value =>
            setRange([value[0], value[1]])
          }
        />

        <div
          style={{
            textAlign: "center",
            marginBottom: 16,
          }}
        >
          <Tag color="cyan">
            {rangeLabel}
          </Tag>

          <Text type="secondary">
            共 {months.length} 个月
          </Text>
        </div>

        <div
          style={{
            padding: "12px 16px",
            background: "#f5f8fb",
            borderRadius: 8,
            color: "#64748b",
            fontSize: 13,
            lineHeight: 1.9,
          }}
        >

          {trendMode === "count" && (
            <div>
              按所选月份汇总推荐质量档记录量。
            </div>
          )}

          {trendMode === "normalized" && (
            <div>
              各组以所选区间自身最高单期记录量为100%，
              调整范围后重新计算。
            </div>
          )}

          {trendMode === "share" && (
            <div>
              以当期两组记录总量为分母，
              总量为零时留空。
            </div>
          )}

          {annual && (
            <div>
              * 表示只包含部分月份，
              全年与部分年份的总量不宜直接对比。
            </div>
          )}

          <div>
            滑块同步更新趋势与顶部统计。
            点击虚线或事件按钮切换下方事件对比。
          </div>

          <div>
            事件统计与词汇统计使用各自独立的数据范围。
          </div>

          <div>
            数据规模受到来源覆盖及采样方式影响，
            不能直接推断现实政治群体规模。
          </div>
        </div>

      </Card>


      {/* ================================== */}
      {/* 真实政治事件分析 */}
      {/* ================================== */}

      {/* V2 真实主题演化 */}

      <TopicTrend months={months} />

      <EventOverview
        eventId={eventId}

        days={days}

        onSelect={(id, windowDays) => {
            selectEvent(id);
            setDays(windowDays);
        }}
        />

      <Card
        title="重大政治事件前后对比"

        extra={
          <Tag color="cyan">
            EVENT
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

          <Select
            value={eventId}

            onChange={selectEvent}

            style={{
              width: 240,
            }}

            options={
              Object.entries(eventNames).map(
                ([value, label]) => ({
                  value,
                  label,
                }),
              )
            }
          />

          <Segmented
            value={days}

            options={[
              {
                label: "前后7天",
                value: 7,
              },
              {
                label: "前后14天",
                value: 14,
              },
              {
                label: "前后30天",
                value: 30,
              },
            ]}

            onChange={(value) =>
              setDays(Number(value))
            }
          />

          <Tag color="blue">
            事件日期 {eventDate}
          </Tag>

        </Space>



        <div style={{ marginBottom: 16 }}>
          <Space wrap>
            <Segmented
              value={metric}

              options={[
                {
                  label: "记录总量",
                  value: "count",
                },
                {
                  label: "日均记录量",
                  value: "daily",
                },
                {
                  label: "相对变化率",
                  value: "rate",
                },
              ]}

              onChange={value =>
                setMetric(String(value))
              }
            />

            <Button
              type="primary"

              onClick={() =>
                exportCSV(
                  eventId + "_" + days + "天",
                  [
                    [
                      "来源",
                      "事件",
                      "日期",
                      "窗口天数",
                      "群体",
                      "事件前",
                      "当天",
                      "事件后",
                      "前日均",
                      "后日均",
                      "变化量",
                      "变化率(%)",
                    ],

                    ...eventRows.map(row => [
                      data.source,
                      row.id,
                      row.date,
                      row.days,
                      row.group,
                      row.before,
                      row.day,
                      row.after,
                      round(row.before / days),
                      round(row.after / days),
                      row.difference,
                      row.change == null
                        ? null
                        : round(row.change),
                    ]),
                  ],
                )
              }
            >
              导出事件 CSV
            </Button>
          </Space>
        </div>

        <Chart
          notMerge

          style={{ height: 340 }}

          option={{
            color: colors,

            legend: {
              top: 8,
            },

            tooltip: {
              trigger: "axis",
              confine: true,

              axisPointer: {
                type: "shadow",
              },

              valueFormatter: (
                value: number | null,
              ) =>
                value == null
                  ? "无基准"
                  : value + (
                      rate
                        ? "%"
                        : daily
                          ? " 条/天"
                          : " 条"
                    ),
            },

            grid: {
              left: 24,
              right: 30,
              top: 75,
              bottom: 35,
              containLabel: true,
            },

            xAxis: {
              type: "category",

              axisLine: {
                onZero: false,
              },

              axisLabel: {
                margin: 18,
              },

              data: rate
                ? ["相对事件前变化"]
                : [
                    "事件前" + days + "天",
                    "事件后" + days + "天",
                  ],
            },

            yAxis: {
              type: "value",

              name: rate
                ? "变化率"
                : daily
                  ? "条/天"
                  : "记录量",

              axisLabel: {
                formatter: rate
                  ? "{value}%"
                  : "{value}",
              },

              splitLine: {
                lineStyle: {
                  type: "dashed",
                  color: "#e5eaf0",
                },
              },
            },

            series: groups.map((group, i) => {
              const row = eventRows.find(
                item => item.group === group,
              );

              const points = !row
                ? []
                : rate
                  ? [
                      row.change == null
                        ? null
                        : round(row.change),
                    ]
                  : [
                      row.before,
                      row.after,
                    ].map(value =>
                      daily
                        ? round(value / days)
                        : value,
                    );

              return {
                name: labels[i],
                type: "bar",

                barMaxWidth: 80,

                data: points,

                label: {
                  show: true,

                  position:
                    rate && (row?.change ?? 0) < 0
                      ? "bottom"
                      : "top",

                  formatter: rate
                    ? "{c}%"
                    : "{c}",
                },
              };
            }),
          }}
        />

        {/* 事件详细统计表 */}

        <Table
          rowKey="group"

          dataSource={eventRows}

          pagination={false}

          size="middle"

          scroll={{
            x: 650,
          }}

          columns={[
            {
              title: "社区群体",

              dataIndex: "group",

              render: (group: string) => (
                <Tag
                  color={
                    group === "liberal"
                      ? "blue"
                      : "red"
                  }
                >
                  {group === "liberal"
                    ? "自由派社区"
                    : "保守派社区"}
                </Tag>
              ),
            },

            {
              title: `事件前${days}天`,
              dataIndex: "before",
            },

            {
              title: "事件当天",
              dataIndex: "day",
            },

            {
              title: `事件后${days}天`,
              dataIndex: "after",
            },

            {
              title: "变化量",

              dataIndex: "difference",

              render: (value: number) => (
                <span
                  style={{
                    fontWeight: 600,

                    color:
                      value > 0
                        ? "#087f5b"
                        : value < 0
                          ? "#c2413b"
                          : "#64748b",
                  }}
                >
                  {value > 0 ? "+" : ""}
                  {value}
                </span>
              ),
            },

            {
              title: "变化率",

              dataIndex: "change",

              render: (value: number | null) => {

                if (value === null) {
                  return "—";
                }

                return (
                  <Tag
                    color={
                      value > 0
                        ? "green"
                        : value < 0
                          ? "red"
                          : "default"
                    }
                  >
                    {value > 0 ? "+" : ""}
                    {value.toFixed(2)}%
                  </Tag>
                );
              },
            },
          ]}
        />


        <div
          style={{
            padding: "12px 16px",
            marginTop: 16,
            background: "#f5f8fb",
            borderRadius: 8,
            color: "#64748b",
            fontSize: 13,
            lineHeight: 1.9,
          }}
        >
          <div>
            变化率 =（事件后记录量 − 事件前记录量）
            ÷ 事件前记录量 × 100%。
          </div>

          <div>
            事件当天单独统计，
            统计范围包含窗口内全部推荐记录，
            未限定事件相关关键词。
          </div>

          <div>
            结果用于描述事件前后的记录规模变化，
            不直接支持因果关系推断。
          </div>
        </div>

      </Card>

            {/* ================================== */}
      {/* V3 正式差异词分析 */}
      {/* ================================== */}

      <Card
        title="政治社区差异词分析"
        extra={
          <Tag color="cyan">
            V3
          </Tag>
        }
        style={{
          marginTop: 20,
        }}
      >
        <div
          style={{
            marginBottom: 18,
          }}
        >
          <Space wrap>
            <Tag color="green">
              A3 正式数据
            </Tag>

            <Text type="secondary">
              比较两类政治社区分享的新闻正文用词差异
            </Text>
          </Space>
        </div>

        <TermComparison realOnly />

        <div
          style={{
            background: "#f5f8fa",
            padding: 16,
            borderRadius: 8,
            marginTop: 16,
            color: "#64748b",
            lineHeight: 1.9,
            fontSize: 14,
          }}
        >
          <div>
            自然构成与来源平衡采用不同的统计口径，
            可切换查看词项偏好的稳定性。
          </div>

          <div>
            词项偏好反映语料中的相对使用差异，
            不直接代表社区成员的个人政治立场。
          </div>

          <div>
            显著性判断应结合多重检验校正结果，
            统计量大小用于辅助比较。
          </div>

          <div>
            当前差异词分析采用独立统计范围，
            不随上方历史时间滑块变化。
          </div>
        </div>
      </Card>


      {/* ================================== */}
      {/* V4 情感分析 */}
      {/* ================================== */}

      <Card
        title="新闻文本情感分布"
        extra={
          <Tag color="cyan">
            V4
          </Tag>
        }
        style={{
          marginTop: 20,
        }}
      >
        <div
          style={{
            marginBottom: 18,
          }}
        >
          <Space wrap>
            <Tag color="green">
              A2 正式数据
            </Tag>

            <Text type="secondary">
              比较不同政治社区分享的新闻文本用词倾向
            </Text>
          </Space>
        </div>

        <SentimentChart realOnly />

        <div
          style={{
            background: "#f5f8fa",
            padding: 16,
            borderRadius: 8,
            marginTop: 16,
            color: "#64748b",
            lineHeight: 1.9,
            fontSize: 14,
          }}
        >
          <div>
            情感统计反映新闻正文中的用词倾向，
            不能直接解释为分享者或社区成员的情绪。
          </div>

          <div>
            情感比例以具备有效情感标签的样本为统计基础，
            缺失标签不计入中性类别。
          </div>

          <div>
            当前视图采用独立统计范围，
            不随上方历史时间滑块变化。
          </div>

          <div style={{ marginTop: 8 }}>
            <a
              href="./news-tone.html"
              target="_blank"
              rel="noopener noreferrer"
            >
              查看新闻用词倾向独立分析 →
            </a>
          </div>
        </div>
      </Card>


      {/* ================================== */}
      {/* V5 社区共同活跃网络 */}
      {/* ================================== */}

      <Card
        title="跨社区共同活跃关系"
        extra={
          <Tag color="cyan">
            V5
          </Tag>
        }
        style={{
          marginTop: 20,
        }}
      >
        <div
          style={{
            marginBottom: 18,
          }}
        >
          <Space wrap>
            <Tag color="purple">
              A5 独立补充数据
            </Tag>

            <Text type="secondary">
              使用矩阵与网络图观察社区之间的共同活跃关系
            </Text>
          </Space>
        </div>

        <CommunityMatrix realOnly />

        <div
          style={{
            background: "#f5f8fa",
            padding: 16,
            borderRadius: 8,
            marginTop: 16,
            color: "#64748b",
            lineHeight: 1.9,
            fontSize: 14,
          }}
        >
          <div>
            网络节点表示社区，
            无向连边表示社区之间存在共同活跃关系。
          </div>

          <div>
            连边不表示回复、引用或信息传播方向，
            也不能据此推断社区之间的因果关系。
          </div>

          <div>
            本模块使用独立补充数据，
            不与课程新闻语料合并统计。
          </div>

          <div>
            网络与矩阵共享本模块的数据口径，
            不受上方时间和事件筛选影响。
          </div>
        </div>
      </Card>


      {/* ================================== */}
      {/* 真实差异词分析 */}
      {/* ================================== */}

      <Card
        title="补充分析：时间匹配样本词汇差异"

        extra={
          <Tag color="purple">
            SUPPLEMENT
          </Tag>
        }

        style={{
          marginTop: 20,
        }}
      >

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
            marginBottom: 20,
          }}
        >
          <Text type="secondary">
            按两组词项出现率差异的绝对值降序排列
          </Text>


          <Button
            type="primary"

            onClick={() =>
              exportCSV(
                "time_matched_top" + topN,
                [
                  [
                    "来源",
                    "样本",
                    "词项",
                    "自由派每千样本",
                    "保守派每千样本",
                    "差值(自由派减保守派)",
                  ],

                  ...terms.map(term => [
                    data.source,
                    "time_matched",
                    term.word,
                    term.liberal,
                    term.conservative,
                    round(
                      term.liberal -
                      term.conservative,
                    ),
                  ]),
                ],
              )
            }
          >
            导出词汇 CSV
          </Button>

          <Segmented
            value={topN}

            options={[
              {
                label: "Top 10",
                value: 10,
              },
              {
                label: "Top 20",
                value: 20,
              },
              {
                label: "Top 30",
                value: 30,
              },
            ]}

            onChange={(value) =>
              setTopN(Number(value))
            }
          />
        </div>


        <Chart
          notMerge

          style={{
            height: Math.max(
              460,
              topN * 38 + 100,
            ),
          }}

          option={{
            color: colors,

            legend: {
              top: 0,
            },

            tooltip: {
              trigger: "axis",

              confine: true,

              axisPointer: {
                type: "shadow",
              },
            },

            toolbox: {
              feature: {
                saveAsImage: {
                  name: "真实语料差异词分析",
                  pixelRatio: 2,
                },
              },
            },

            grid: {
              left: 125,
              right: 60,
              top: 55,
              bottom: 48,
            },

            xAxis: {
              type: "value",

              name: "每千样本出现率",

              nameLocation: "middle",

              nameGap: 30,

              splitLine: {
                lineStyle: {
                  type: "dashed",
                  color: "#e5eaf0",
                },
              },
            },

            yAxis: {
              type: "category",

              inverse: true,

              data: terms.map(
                (term) => term.word,
              ),

              axisLabel: {
                interval: 0,
                color: "#475569",
              },
            },

            series: groups.map(
              (group, i) => ({

                name: labels[i],

                type: "bar",

                barMaxWidth: 13,

                itemStyle: {
                  borderRadius: [0, 4, 4, 0],
                },

                data: terms.map(
                  (term) =>
                    Number(
                      term[group].toFixed(2),
                    ),
                ),
              }),
            ),
          }}
        />


        <div
          style={{
            padding: "12px 16px",
            marginTop: 16,
            background: "#f5f8fb",
            borderRadius: 8,
            color: "#64748b",
            fontSize: 13,
            lineHeight: 1.9,
          }}
        >
          <div>
            统计单位为每千个社区—月份—正文样本中
            包含指定词项的样本数量。
          </div>

          <div>
            同一正文中的重复词项仅计一次，
            使用数据组提供的 time_matched 时间匹配样本。
          </div>

          <div>
            当前词汇统计独立于上方事件窗口，
            不代表特定事件期间的词汇差异。
          </div>
        </div>

      </Card>


      {/* ================================== */}
      {/* 数据来源说明 */}
      {/* ================================== */}

      <Card
        title="数据来源与分析说明"

        style={{
          marginTop: 20,
        }}
      >
        <div
          style={{
            lineHeight: 2,
            color: "#64748b",
          }}
        >
          <div>
            数据来源：{data.source}
          </div>

          <div>
            数据版本：preprocess-2026-12-20-v1.2
          </div>

          <div>
            质量策略：推荐质量档（recommended）
          </div>

          <div>
            统计时间：UTC
          </div>

          <div>
            群体标签描述社区所属类别，
            不代表对每个用户政治倾向的判断。
          </div>

          <div>
            当前页面展示预处理及探索性分析结果，
            正式主题模型、情感分析及互动关系结果待接入。
          </div>
        </div>
      </Card>


      {/* 页脚 */}

      <div
        style={{
          textAlign: "center",
          marginTop: 28,
          paddingBottom: 20,
          fontSize: 13,
          color: "#7b8794",
        }}
      >
        Reddit Politics Visualization
        {" · "}
        Course Dataset
        {" · "}
        UTC
      </div>

    </main>
  );
}
