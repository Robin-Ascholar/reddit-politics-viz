import CourseNav from "./CourseNav";
import { EvidenceContext, EvidenceButton, EvidencePanel, EvidenceCard } from "./EvidencePanel";
import type { Query } from "../services/a6";
import { withTimelineRange } from "../services/evidenceRange";
import { useEffect, useState } from "react";

import {
  loadActivity,
  buildMonths,
  aggregateActivity,
  activitySummary,
  activityValues,
  activityStatus,
  type ActivityMonth,
} from "../services/a4Activity";

import TermComparison from "./TermComparison";
import RangeEvidencePreview from "./RangeEvidencePreview";
import SentimentChart from "./SentimentChart";
import CommunityMatrix from "./CommunityMatrix";

import Chart from "echarts-for-react";
import { loadEvents, type EventData } from "../services/a4Events";
import EventOverview from "./EventOverview";
import TopicTrend from "./TopicTrend";

import {
  Card,
  Slider,

  Segmented,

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



const round = (value: number) =>
  Number(value.toFixed(2));

// ========================================
// A4 正式数据加载
// ========================================

export default function Course() {
  const [activity, setActivity] =
    useState<ActivityMonth[] | null>(null);

  const [error, setError] =
    useState<string | null>(null);

  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;

    setError(null);

    loadActivity()
      .then(file => {
        if (!active) return;

        const rows = buildMonths(file.records);

        if (!rows.length) {
          throw new Error("A4 月度数据为空");
        }

        setActivity(rows);
      })
      .catch(reason => {
        if (!active) return;

        setError(
          reason instanceof Error
            ? reason.message
            : String(reason),
        );
      });

    return () => {
      active = false;
    };
  }, [retry]);

  if (error) {
    return (
      <Card
        title="正式数据加载失败"
        style={{ margin: 24 }}
      >
        <div style={{ marginBottom: 16 }}>
          {error}
        </div>

        <Button
          type="primary"
          onClick={() => {
            setError(null);
            setRetry(value => value + 1);
          }}
        >
          重新加载
        </Button>
      </Card>
    );
  }

  if (!activity) {
    return (
      <Card
        loading
        style={{ margin: 24 }}
      >
        正在加载正式分析数据
      </Card>
    );
  }

  return (
    <CourseDashboard activity={activity} />
  );
}


// ========================================
// 真实数据仪表盘
// ========================================

function CourseDashboard({
  activity,
}: {
  activity: ActivityMonth[];
}) {

  const timeline =
    activity.map(row => row.month);

  const last = timeline.length - 1;

  const [[start, end], setRange] =
    useState<[number, number]>([0, last]);

  const [annual, setAnnual] =
    useState(false);

  const periods = aggregateActivity(
    activity,
    start,
    end,
    annual,
  );

  const months = timeline.slice(
    start,
    end + 1,
  );

  const rangeLabel =
    months[0] + " 至 " + months.at(-1);

  const [evidence, setEvidence] = useState<Query | null>(null);

  // V1 当前所选月份对应的 UTC 半开日期区间 [start, end)。
  // 与 V6 分享索引一致：起始日含、结束日不含。
  const selectionStart = months[0] + "-01";
  const selectionEnd = timeline[end + 1]
    ? timeline[end + 1] + "-01"
    : "2021-09-01";

  // 统一证据入口：没有自带时间范围的词项/主题摘录继承 V1 当前所选时段；
  // 事件窗口、V1「查询所选月份」等已显式给出日期的查询保持原样。
  const openEvidence = (query: Query) => {
    setEvidence(withTimelineRange(query, selectionStart, selectionEnd));
  };
  const [eventId, setEventId] = useState("2016-11-08");
  const [events, setEvents] = useState<EventData>();
  const [eventError, setEventError] = useState("");
  const [attempt, retryEvents] = useState(0);
  const markers = events?.events ?? [];
  useEffect(() => {
    const ctrl = new AbortController();
    loadEvents(ctrl.signal).then(result => {
      if (!ctrl.signal.aborted) setEvents(result);
    }).catch(e => {
      if (!ctrl.signal.aborted) setEventError(String(e));
    });
    return () => ctrl.abort();
  }, [attempt]);

  const [trendMode, setTrendMode] =
    useState<TrendMode>("count");

  const [topN, setTopN] =
    useState(10);


  // ========================================
  // 数据统计
  // ========================================


  const summary = activitySummary(periods);

  const liberalTotal =
    summary.liberal ?? "—";

  const conservativeTotal =
    summary.conservative ?? "—";

  const total =
    summary.total ?? "—";

  const terms = data.terms.slice(0, topN);


  // ========================================
  // 数据概览
  // ========================================

  const statistics = [
    {
      title: "所选区间分享总量",
      value: total,
      unit: "条",
      color: "#086959",
    },
    {
      title: "自由派社区分享",
      value: liberalTotal,
      unit: "条",
      color: "#1677ff",
    },
    {
      title: "保守派社区分享",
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
    return activityValues(
      periods,
      group,
      trendMode,
    );
  }

  const values = groups.map(trendValues);

  function selectEvent(id: string) {
    setEventId(id);

    const marker = markers.find(
      item => item.id === id,
    );

    const index = timeline.indexOf(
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
  return (
    <EvidenceContext.Provider value={openEvidence}>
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
            V1–V6 · 正式分析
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

      <a href="?view=explorer" style={{float:"right",marginTop:20,color:"#096c5c"}}>探索新闻摘录 ↗</a>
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
        比较两类社区分享新闻的数量、主题和用词，
        追踪事件前后的变化。V5 单独展示补充语料中的共同活跃关系。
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

      <CourseNav />
      <section className="course-section" id="course-trend">
      <Card
        title="历史分享量趋势"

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
                    "自由派分享",
                    "保守派分享",
                    "自由派数据状态",
                    "保守派数据状态",
                    "双组有记录月份",
                    "区间月份数",
                    "展示模式",
                    "自由派显示值",
                    "保守派显示值",
                  ],

                  ...periods.map((row, i) => [
                    "A4_activity_non_test",
                    row.from,
                    row.to,
                    row.liberal,
                    row.conservative,
                    row.liberalStatus.map(activityStatus).join(" / "),
                    row.conservativeStatus.map(activityStatus).join(" / "),
                    row.available,
                    row.n,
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
          <EvidenceButton label="查询所选月份分享" query={{index:true,start:months[0]+"-01",
            end:timeline[end+1] ? timeline[end+1]+"-01" : "2021-09-01"}}/>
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
                {marker.role === "background" ? "背景 · " : ""}{marker.name}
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
                annual && (row.n < 12 || row.available < 12)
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

                connectNulls: false,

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
              timeline[index ?? 0],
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

        <RangeEvidencePreview
          start={selectionStart}
          end={selectionEnd}
          rangeLabel={rangeLabel}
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

          <div style={{ marginBottom: 8 }}>
            <Space wrap>
              <Tag color="green">
                A4 正式数据
              </Tag>

              <Tag color="blue">
                非测试集
              </Tag>

              <Tag color="cyan">
                双组有记录 {summary.available} 个月
              </Tag>

              {summary.missing > 0 && (
                <Tag color="orange">
                  数据不完整 {summary.missing} 个月
                </Tag>
              )}

              {periods.some(row =>
                row.liberalStatus.includes("insufficient") ||
                row.conservativeStatus.includes("insufficient")
              ) && (
                <Tag color="gold">
                  包含低支持月份
                </Tag>
              )}
            </Space>
          </div>

          <div>
            无记录月份以折线断点表示；
            已报告的零分享保留为零。
            低支持月份保留原始计数，解读时需注意样本规模。
          </div>

          {trendMode === "count" && (
            <div>
              展示 A4 非测试集新闻分享量，按分享发生时间进行统计。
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
              * 表示所选年份未覆盖完整12个月或存在数据缺失，
              全年与部分年份的总量不宜直接对比。
            </div>
          )}

          <div>
            滑块同步更新趋势、顶部统计、V2 季度主题演化与上方「所选时段文本摘录」。
            点击虚线或事件按钮切换下方事件对比，并同步改变摘录所取时段。
          </div>

          <div>
            事件统计使用独立固定窗口；词项差异统计为全期静态口径，
            点击词项回查的摘录则跟随当前所选时段。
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

      </section>
      <section className="course-section" id="course-topic">
      <TopicTrend months={months} rangeLabel={rangeLabel} />

      </section>
      <section className="course-section" id="course-events">
      {events ? (
        <EventOverview data={events} eventId={eventId} onSelect={selectEvent} exportCSV={exportCSV} />
      ) : (
        <Card title="重大政治事件分析" loading={!eventError} style={{marginTop:20}}>
          <span role="alert">{eventError} </span>
          <Button onClick={() => { setEventError(""); retryEvents(n=>n+1); }}>重新加载</Button>
        </Card>
      )}

      {/* V3 正式差异词分析 */}
      {/* ================================== */}

      </section>
      <section className="course-section" id="course-terms">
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

        <TermComparison realOnly rangeLabel={rangeLabel} />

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
            词项的差异统计采用 A3 全期静态口径，不随上方历史时间滑块重算；
            点击词项后回查的原文摘录会按当前 V1 所选时段筛选。
          </div>

          <div>
            差异词云的字号只编码 |z-score| 的相对大小，颜色与左右位置编码偏好方向；
            统计判断请以双向条形图、置信区间和 q_BH 为准。
          </div>
        </div>
      </Card>


      {/* ================================== */}
      {/* V4 情感分析 */}
      {/* ================================== */}

      </section>
      <section className="course-section" id="course-tone">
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

      </section>
      <section className="course-section" id="course-network">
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
      </section>
      <section className="course-section" id="course-evidence">
      <EvidenceCard />
      {/* 真实差异词分析 */}
      {/* ================================== */}

      </section>
      <section className="course-section" id="course-extra">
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

      </section>
      <section className="course-section" id="course-notes">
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
          <div><strong>课程新闻</strong>　{data.source}。社区类别描述分享来源，不能据此判断个人立场。</div>
          <div><strong>V1、V2 与事件</strong>　A4 排除测试集，使用 UTC 分享时间。月份筛选联动趋势与完整季度，事件采用独立固定窗口。</div>
          <div><strong>V3 与 V4</strong>　A3 对比正文用词，A2 统计新闻文本情感。两者均使用各自的总体样本。</div>
          <div><strong>V5</strong>　A5 补充数据只展示无向共同活跃关系，单独统计。</div>
          <div><strong>V6</strong>　A6 支持回查非测试集分享及预选摘录。正文可能被多次分享，摘录数量不能用于估计总体比例。</div>
          <div><strong>补充分析</strong>　时间匹配样本沿用原预处理数据，独立于 A3 词项榜。</div>
        </div>
      </Card>


      </section>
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
    {evidence && <EvidencePanel initial={evidence} close={()=>setEvidence(null)} exportCSV={exportCSV}/>}
    </EvidenceContext.Provider>
  );
}
