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
} from "antd";

import dayjs from "dayjs";

import { events } from "./events";
import { loadSamples } from "./services/data";

import { useDataStore } from "./store/useDataStore";
import { useFilterStore } from "./store/useFilterStore";
import { useFilteredData } from "./hooks/useFilteredData";

import TermComparison from "./components/TermComparison";
import SentimentChart from "./components/SentimentChart";
import CommunityMatrix from "./components/CommunityMatrix";

function App({
  samples,
}: {
  samples: Awaited<ReturnType<typeof loadSamples>>;
}) {
  const [mode, setMode] = useState<
    "basic" | "extended"
  >("basic");

  const {
    filters,
    setFilters,
    resetFilters,
  } = useFilterStore();

  const { documents } = useFilteredData();

  const range = filters.dateRange;

  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: "#086959",
        },
      }}
    >
      <main
        style={{
          maxWidth: 1050,
          margin: "auto",
          padding: 24,
          fontFamily: "system-ui",
          color: "#19354a",
        }}
      >
        <small>
          REDDIT / 前端联调 · 模拟评论 · UTC
        </small>

        <h1>社区讨论对比</h1>

        <Space wrap>
          {/* 数据模式切换 */}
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
            ]}
            onChange={(
              value: "basic" | "extended",
            ) => {
              resetFilters();

              useDataStore.setState(
                samples[value],
              );

              setMode(value);
            }}
          />

          {/* 事件窗口 */}
          {mode === "extended" && (
            <Select
              style={{ width: 190 }}
              allowClear
              placeholder="事件窗口"
              value={filters.eventId ?? undefined}
              options={Object.entries(events).map(
                ([value, event]) => ({
                  value,
                  label: event.label,
                }),
              )}
              onChange={(value) =>
                setFilters({
                  eventId: value ?? null,
                })
              }
            />
          )}

          {/* 主题筛选 */}
          <Select
            style={{ width: 130 }}
            allowClear
            placeholder="全部主题"
            value={filters.topicId ?? undefined}
            options={(
              mode === "extended"
                ? ["T01", "T02"]
                : ["T01"]
            ).map((value) => ({
              value,
              label: "主题 " + value,
            }))}
            onChange={(value) =>
              setFilters({
                topicId: value ?? null,
              })
            }
          />

          {/* 时间范围 */}
          <DatePicker.RangePicker
            defaultPickerValue={[
              dayjs("2016-11-01"),
              dayjs("2016-12-01"),
            ]}
            placeholder={["开始日期", "结束日期"]}
            value={
              range
                ? [
                    dayjs(range[0]),
                    dayjs(range[1]),
                  ]
                : null
            }
            onChange={(_, dates) =>
              setFilters({
                dateRange: dates[0]
                  ? dates
                  : null,
              })
            }
          />

          <Button onClick={resetFilters}>
            重置
          </Button>
        </Space>

        {/* 多视图布局 */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns:
              "repeat(auto-fit,minmax(min(100%,380px),1fr))",
            gap: 16,
            marginTop: 24,
          }}
        >
          <Card title="词项筛选">
            <TermComparison />
          </Card>

          <Card title="情感筛选">
            <SentimentChart />
          </Card>

          <Card title="社区引用">
            <CommunityMatrix />
          </Card>

          <Card
            title={
              "原文 · " + documents.length + " 条"
            }
          >
            {documents.map((d) => (
              <p key={d.docId}>
                <small>
                  {d.date} · {d.topicId} ·{" "}
                  {d.communityId}
                </small>

                <br />

                <b>{d.docId}</b>　{d.text}
              </p>
            ))}

            {!documents.length && "暂无匹配评论"}
          </Card>
        </div>
      </main>
    </ConfigProvider>
  );
}

const root = createRoot(
  document.getElementById("root")!,
);

root.render("加载中…");

loadSamples()
  .then((data) => {
    useDataStore.setState(data.basic);

    root.render(
      <App samples={data} />,
    );
  })
  .catch((error) =>
    root.render(
      <button onClick={() => location.reload()}>
        加载失败，点此重试 {String(error)}
      </button>,
    ),
  );