import {lazy,Suspense} from "react";
import { useState } from "react";
import { createRoot } from "react-dom/client";

import {
  Select,
  Segmented,
  Button,
  Card,
  DatePicker,
  Space,
  ConfigProvider,
  Tag,
  Statistic,
  Row,
  Col,
  Typography,
} from "antd";

import dayjs from "dayjs";

import {
  events,
  extendedEventIds,
  demoEventIds,
  topicLabels,
  groupLabels,
  sentimentLabels,
} from "./events";

import { topics } from "./demo";

import { loadSamples } from "./services/data";

import { useDataStore } from "./store/useDataStore";
import { useFilterStore } from "./store/useFilterStore";
import { useFilteredData } from "./hooks/useFilteredData";

import Temporal from "./components/Temporal";
import EventComparison from "./components/EventComparison";
import Evidence from "./components/Evidence";

import TermComparison from "./components/TermComparison";
import SentimentChart from "./components/SentimentChart";
import CommunityMatrix from "./components/CommunityMatrix";

import Course from "./components/Course";

import type { FilterState } from "./types/data";

const { Text } = Typography;

type Mode = "basic" | "extended" | "demo";


// ========================================
// 全局主题配置
// ========================================

const theme = {
  token: {
    colorPrimary: "#086959",
    borderRadius: 10,
    colorText: "#19354a",
    colorBorderSecondary: "#e5eaf0",
    fontFamily: '"Microsoft YaHei", system-ui, sans-serif',
  },
};


// ========================================
// 模拟数据可视分析页面
// ========================================

function App({
  samples,
}: {
  samples: Awaited<ReturnType<typeof loadSamples>>;
}) {
  const [mode, setMode] = useState<Mode>("demo");

  const {
    filters,
    setFilters,
    clearFilter,
    resetFilters,
  } = useFilterStore();

  const filteredData = useFilteredData();

  const {
    documents,
    communities,
  } = filteredData;

  const range = filters.dateRange;


  // ========================================
  // 统计概览
  // ========================================

  const groupOf = new Map(
    communities.map((c) => [
      c.communityId,
      c.group,
    ]),
  );

  const liberalCount = documents.filter(
    (d) =>
      groupOf.get(d.communityId) === "liberal",
  ).length;

  const conservativeCount = documents.filter(
    (d) =>
      groupOf.get(d.communityId) === "conservative",
  ).length;

  const communityCount = new Set(
    documents.map((d) => d.communityId),
  ).size;

  const eventIds =
    mode === "demo"
      ? demoEventIds
      : mode === "extended"
        ? extendedEventIds
        : [];

  const availableTopics =
    mode === "demo"
      ? topics
      : mode === "extended"
        ? ["T01", "T02"]
        : ["T01"];

  const statistics = [
    {
      title: "当前评论量",
      value: documents.length,
      color: "#086959",
      unit: "条",
    },
    {
      title: "自由派社区评论",
      value: liberalCount,
      color: "#1677ff",
      unit: "条",
    },
    {
      title: "保守派社区评论",
      value: conservativeCount,
      color: "#cf3339",
      unit: "条",
    },
    {
      title: "活跃社区",
      value: communityCount,
      color: "#7253b5",
      unit: "个",
    },
  ];


  // ========================================
  // 当前筛选条件
  // ========================================

  const activeFilters: {
    key: keyof FilterState;
    label: string;
  }[] = [];

  if (filters.sourceType) {
    activeFilters.push({
      key: "sourceType",
      label: "记录类型：" + filters.sourceType,
    });
  }

  if (filters.eventId) {
    activeFilters.push({
      key: "eventId",

      label:
        events[filters.eventId]?.label ??
        filters.eventId,
    });
  }

  if (filters.dateRange && !filters.eventId) {
    activeFilters.push({
      key: "dateRange",

      label:
        filters.dateRange[0] +
        " 至 " +
        filters.dateRange[1],
    });
  }

  if (filters.topicId) {
    activeFilters.push({
      key: "topicId",

      label:
        "主题：" +
        (topicLabels[filters.topicId] ??
          filters.topicId),
    });
  }

  if (filters.group) {
    activeFilters.push({
      key: "group",

      label:
        "群体：" +
        (groupLabels[filters.group] ??
          filters.group),
    });
  }

  if (filters.keyword) {
    activeFilters.push({
      key: "keyword",

      label: "关键词：" + filters.keyword,
    });
  }

  if (filters.sentiment) {
    activeFilters.push({
      key: "sentiment",

      label:
        "情感：" +
        sentimentLabels[filters.sentiment],
    });
  }

  if (filters.communityPair) {
    activeFilters.push({
      key: "communityPair",

      label:
        filters.communityPair[0] +
        " → " +
        filters.communityPair[1],
    });
  }


  return (
    <main
      style={{
        maxWidth: 1440,
        margin: "0 auto",
        padding: "28px clamp(12px, 2vw, 32px)",
      }}
    >
      {/* 页面标题 */}

      <div
        style={{
          marginBottom: 24,
        }}
      >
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

            <Tag color="gold">
              模拟数据
            </Tag>

            <Text type="secondary">
              UTC 时间
            </Text>
          </Space>

          <Button
            type="primary"
            size="large"
            href="?view=course"

            style={{
              fontWeight: 600,
            }}
          >
            查看真实课程语料分析 →
          </Button>
        </div>

        <h1
          style={{
            fontSize: 30,
            fontWeight: 700,
            margin: "12px 0 8px",
            color: "#19354a",
          }}
        >
        
          Reddit 政治社区讨论分析
        </h1>

        <div style={{ marginBottom: 8 }}>
          <a
            href="./news-tone.html"
            target="_blank"
            rel="noopener noreferrer"
          >
            新闻用词倾向（真实数据 · 独立筛选）
          </a>
        </div>

        <Text type="secondary">
          比较不同政治倾向社区的讨论热度、
          主题演化、情感分布与跨社区互动。
        </Text>
      </div>


      {/* 全局控制面板 */}

      <Card>
        <Space wrap size={12}>

          <Segmented
            value={mode}

            options={[
              {
                label: "基础 4 条",
                value: "basic",
              },
              {
                label: "扩展 8 条",
                value: "extended",
              },
              {
                label: "模拟 60 天",
                value: "demo",
              },
            ]}

            onChange={(value: Mode) => {
              resetFilters();

              useDataStore.setState(
                samples[value],
              );

              setMode(value);
            }}
          />

          {eventIds.length > 0 && (
            <Select
              style={{
                width: 210,
              }}

              allowClear

              placeholder="选择事件窗口"

              value={filters.eventId ?? undefined}

              options={eventIds.map((id) => ({
                value: id,
                label: events[id].label,
              }))}

              onChange={(value) =>
                setFilters({
                  eventId: value ?? null,
                })
              }
            />
          )}

          <Select
            style={{
              width: 135,
            }}

            allowClear

            placeholder="全部主题"

            value={filters.topicId ?? undefined}

            options={availableTopics.map(
              (value) => ({
                value,

                label:
                  topicLabels[value] ?? value,
              }),
            )}

            onChange={(value) =>
              setFilters({
                topicId: value ?? null,
              })
            }
          />

          <Select
            style={{
              width: 135,
            }}

            allowClear

            placeholder="全部群体"

            value={filters.group ?? undefined}

            options={[
              {
                label: "自由派",
                value: "liberal",
              },
              {
                label: "保守派",
                value: "conservative",
              },
            ]}

            onChange={(value) =>
              setFilters({
                group: value ?? null,
              })
            }
          />

          <DatePicker.RangePicker
            style={{
              maxWidth: "100%",
            }}

            defaultPickerValue={[
              dayjs("2016-10-01"),
              dayjs("2016-11-01"),
            ]}

            placeholder={[
              "开始日期",
              "结束日期",
            ]}

            value={
              range
                ? [
                    dayjs(range[0]),
                    dayjs(range[1]),
                  ]
                : null
            }

            disabledDate={(date) => {
              if (mode !== "demo") {
                return false;
              }

              const value =
                date.format("YYYY-MM-DD");

              return (
                value < "2016-10-01" ||
                value > "2016-11-29"
              );
            }}

            onChange={(_, dates) =>
              setFilters({
                dateRange:
                  dates[0] && dates[1]
                    ? dates
                    : null,
              })
            }
          />

          <Button
            type="primary"
            onClick={resetFilters}
          >
            重置筛选
          </Button>

        </Space>


        {/* 已生效的筛选条件 */}

        <div
          style={{
            marginTop: 16,
            borderTop: "1px solid #edf0f4",
            paddingTop: 14,
          }}
        >
          <Space wrap size={8}>

            <Text type="secondary">
              当前筛选
            </Text>

            {activeFilters.length === 0 ? (
              <Text type="secondary">
                全部数据
              </Text>
            ) : (
              activeFilters.map((item) => (
                <Tag
                  key={item.key}

                  color="cyan"

                  closable

                  onClose={(e) => {
                    e.preventDefault();

                    clearFilter(item.key);
                  }}
                >
                  {item.label}
                </Tag>
              ))
            )}

          </Space>
        </div>
      </Card>


      {/* 统计概览 */}

      <Row
        gutter={[16, 16]}

        style={{
          marginTop: 20,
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
                  fontWeight: 650,
                  fontSize: 28,
                }}
              />
            </Card>
          </Col>
        ))}
      </Row>


      {/* V1 + V2 */}

      {mode === "demo" && (
        <>
          <Card
            title="讨论热度与主题演化"

            extra={
              <Tag color="cyan">
                V1 / V2
              </Tag>
            }

            style={{
              marginTop: 20,
            }}
          >
            <Temporal />
          </Card>

          <EventComparison />
        </>
      )}


      {/* V3 / V4 / V5 / V6 */}

      <Row
        gutter={[20, 20]}

        style={{
          marginTop: 20,
        }}
      >

        {/* V3 差异词 */}

        <Col xs={24} lg={12}>
          <Card
            title="差异词分析"

            extra={<Tag>V3</Tag>}

            style={{
              height: "100%",
            }}
          >
            <TermComparison />
          </Card>
        </Col>


        {/* V4 情感分析 */}

        <Col xs={24} lg={12}>
          <Card
            title="情感分布"

            extra={<Tag>V4</Tag>}

            style={{
              height: "100%",
            }}
          >
            <SentimentChart />
          </Card>
        </Col>


        {/* V5 社区互动 */}

        <Col xs={24} lg={12}>
          <Card
            title="跨社区互动"

            extra={<Tag>V5</Tag>}

            style={{
              height: "100%",
            }}
          >
            <CommunityMatrix />
          </Card>
        </Col>


        {/* V6 原文证据 */}

        <Col xs={24} lg={12}>
          <Card
            title={
              "原文证据 · " +
              documents.length.toLocaleString() +
              " 条"
            }

            extra={<Tag>V6</Tag>}

            style={{
              height: "100%",
            }}
          >
            <Evidence
              key={
                mode + JSON.stringify(filters)
              }

              data={filteredData}
            />
          </Card>
        </Col>

      </Row>


      {/* 页面说明 */}

      <div
        style={{
          marginTop: 28,
          paddingBottom: 16,
          textAlign: "center",
          fontSize: 13,
          color: "#7b8794",
          lineHeight: 1.8,
        }}
      >
        <div>
          Reddit Politics Visualization · UTC
        </div>

        <div>
          当前使用模拟数据进行交互验证，
          不代表真实政治社区的行为或研究结论。
        </div>
      </div>

    </main>
  );
}


// ========================================
// 页面入口
// ========================================

document.body.style.margin = "0";

document.body.style.fontFamily =
  '"Microsoft YaHei", system-ui, sans-serif';

document.body.style.background = "#f3f6f9";

const root = createRoot(
  document.getElementById("root")!,
);

root.render("加载中…");

const currentView =
  new URLSearchParams(
    window.location.search,
  ).get("view");


// 真实课程数据页面

if (!currentView || currentView === "atlas" || (currentView === "explorer" && new URLSearchParams(location.search).get("space") !== "a7")) {
  // Honor explicit links on first visit. Reload always starts on the cover.
  const navigation = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined;
  if (navigation?.type === "reload") {
    history.scrollRestoration = "manual";
    const url = new URL(location.href);
    if (currentView === "explorer") url.searchParams.delete("view");
    if (url.hash === "#desk") url.hash = "";
    if (url.href !== location.href) history.replaceState(history.state, "", url);
    window.scrollTo({ top: 0, left: 0, behavior: "instant" });
  }
  const Atlas = lazy(() => import("./Atlas"));
  root.render(<Suspense fallback="加载主题空间…"><Atlas /></Suspense>);
} else if (currentView === "explorer") {
  const Explorer = lazy(() => import("./components/explorer/Explorer"));
  root.render(<Suspense fallback="Loading..."><Explorer /></Suspense>);
} else if (currentView !== "mock") {

  root.render(
    <ConfigProvider theme={theme}>
      <Course />
    </ConfigProvider>,
  );

} else {

  // 模拟数据联调页面

  loadSamples()
    .then((data) => {

      useDataStore.setState(data.demo);

      root.render(
        <ConfigProvider theme={theme}>
          <App samples={data} />
        </ConfigProvider>,
      );

    })
    .catch((error) =>
      root.render(
        <button
          onClick={() =>
            location.reload()
          }
        >
          加载失败，点此重试
          {" "}
          {String(error)}
        </button>,
      ),
    );

}