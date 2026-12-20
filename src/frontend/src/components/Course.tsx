import { useState } from "react";

import Chart from "echarts-for-react";

import {
  Card,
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

export default function Course() {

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

  const liberalTotal = data.liberal.reduce(
    (a, b) => a + b,
    0,
  );

  const conservativeTotal =
    data.conservative.reduce(
      (a, b) => a + b,
      0,
    );

  const total =
    liberalTotal + conservativeTotal;

  const months = data.months;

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
      title: "推荐质量档记录总量",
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
    group: "liberal" | "conservative",
  ) {
    const values = data[group];

    if (trendMode === "count") {
      return values;
    }

    if (trendMode === "normalized") {

      const maximum = Math.max(...values);

      return values.map((value) =>
        maximum > 0
          ? Number(
              (
                value / maximum * 100
              ).toFixed(2),
            )
          : null,
      );
    }

    return values.map((value, index) => {

      const monthTotal =
        data.liberal[index] +
        data.conservative[index];

      return monthTotal > 0
        ? Number(
            (
              value / monthTotal * 100
            ).toFixed(2),
          )
        : null;
    });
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
          href="./"
          size="large"
        >
          返回模拟联调页面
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
        title="历史月度记录趋势"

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
                label: "月度占比",
                value: "share",
              },
            ]}

            onChange={(value) =>
              setTrendMode(value as TrendMode)
            }
          />
        </div>


        <Chart
          notMerge

          style={{
            height: 420,
            width: "100%",
          }}

          option={{
            animationDuration: 400,

            color: colors,

            legend: {
              top: 0,
              itemGap: 28,
            },

            grid: {
              left: 70,
              right: 36,
              top: 76,
              bottom: 82,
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
                restore: {},

                saveAsImage: {
                  name: "Reddit历史月度趋势",
                  pixelRatio: 2,
                },
              },
            },

            dataZoom: [
              {
                type: "inside",
              },
              {
                type: "slider",

                bottom: 15,

                height: 24,

                start: 0,

                end: 100,

                borderColor: "#dce5ed",

                fillerColor:
                  "rgba(8,105,89,0.12)",
              },
            ],

            xAxis: {
              type: "category",

              data: months,

              boundaryGap: false,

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
                    : "月度占比",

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

                showSymbol: false,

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

                      silent: true,

                      lineStyle: {
                        color: "#64748b",
                        type: "dashed",
                        width: 1.5,
                      },

                      label: {
                        formatter: "{b}",
                        fontSize: 12,
                      },

                      data: [
                        {
                          name:
                            eventNames[eventId],

                          xAxis:
                            eventDate.slice(0, 7),
                        },
                      ],
                    },
              }),
            ),
          }}
        />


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
              绝对数量展示各社区群体每月的推荐质量档记录数。
            </div>
          )}

          {trendMode === "normalized" && (
            <div>
              归一化趋势将各群体自身的历史最高月度记录量设为100%，
              用于比较相对变化。
            </div>
          )}

          {trendMode === "share" && (
            <div>
              月度占比为当前群体记录量占当月两个群体总记录量的比例。
            </div>
          )}

          <div>
            拖动底部滑块可缩放时间范围，
            虚线表示下方所选事件的发生月份。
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

            onChange={setEventId}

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


        {/* 事件前后分组柱状图 */}

        <Chart
          notMerge

          style={{
            height: 320,
          }}

          option={{
            color: colors,

            legend: {
              top: 0,
            },

            tooltip: {
              trigger: "axis",

              axisPointer: {
                type: "shadow",
              },
            },

            grid: {
              left: 70,
              right: 30,
              top: 55,
              bottom: 40,
            },

            xAxis: {
              type: "category",

              data: [
                `事件前${days}天`,
                `事件后${days}天`,
              ],
            },

            yAxis: {
              type: "value",

              name: "记录量",

              splitLine: {
                lineStyle: {
                  type: "dashed",
                  color: "#e5eaf0",
                },
              },
            },

            series: groups.map(
              (group, i) => {

                const row = rows.find(
                  (item) =>
                    item.group === group,
                );

                return {
                  name: labels[i],

                  type: "bar",

                  barMaxWidth: 80,

                  data: [
                    row?.before ?? null,
                    row?.after ?? null,
                  ],

                  label: {
                    show: true,
                    position: "top",
                  },

                  itemStyle: {
                    borderRadius: [5, 5, 0, 0],
                  },
                };
              },
            ),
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
      {/* 真实差异词分析 */}
      {/* ================================== */}

      <Card
        title="时间匹配样本词汇差异"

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