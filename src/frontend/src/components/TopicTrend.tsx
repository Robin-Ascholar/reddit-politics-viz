import { useState } from "react";

import Chart from "echarts-for-react";

import {
  Card,
  Select,
  Tag,
  Empty,
} from "antd";

import data from "../topics-e6.json";


type Props = {
  months: string[];
};


export default function TopicTrend({
  months,
}: Props) {
  const [index, setIndex] =
    useState(0);

  const rows = data.rows.filter(
    row =>
      row.nC >= 30 &&
      row.nL >= 30 &&
      row.start >= months[0] &&
      row.end <= months[months.length - 1],
  );

  const last = rows.at(-1);

  const gap = last
    ? (
        last.C[index] -
        last.L[index]
      ) * 100
    : 0;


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

      {last ? (
        <>
          <p>
            {rows[0].q}
            {" 至 "}
            {last.q}
            {" · "}
            {rows.length} 个合格季度
            {" · "}
            {last.q} 保守派减自由派
            {" "}
            {gap > 0 ? "+" : ""}
            {gap.toFixed(2)} 个百分点
          </p>

          <Chart
            notMerge

            style={{
              height: 350,
            }}

            option={{
              color: [
                "#1677ff",
                "#cf3339",
              ],

              legend: {
                top: 0,
              },

              grid: {
                left: 55,
                right: 38,
                top: 62,
                bottom: 40,
              },

              tooltip: {
                trigger: "axis",

                confine: true,

                valueFormatter: (
                  value: number,
                ) =>
                  value.toFixed(2) + "%",
              },

              xAxis: {
                type: "category",

                data: rows.map(
                  row => row.q,
                ),

                axisLabel: {
                  hideOverlap: true,
                },
              },

              yAxis: {
                type: "value",

                name: "主题权重份额",

                min: 0,

                axisLabel: {
                  formatter: "{value}%",
                },
              },

              series: (
                ["L", "C"] as const
              ).map(group => ({
                name:
                  group === "L"
                    ? "自由派社区"
                    : "保守派社区",

                type: "line",

                showSymbol:
                  rows.length <= 16,

                data: rows.map(
                  row =>
                    row[group][index] * 100,
                ),
              })),
            }}
          />
        </>
      ) : (
        <Empty
          description={
            "请扩大时间范围，当前没有符合条件的完整季度"
          }
        />
      )}

      <div
        style={{
          background: "#f5f8fb",
          padding: 14,
          color: "#475569",
        }}
      >
        E6 冻结版 · 按同组保留主题的总权重计算份额。
        仅展示所选月份完整覆盖、两组各至少
        30 条分享的季度。
        样本口径与上方记录总量不同。
      </div>
    </Card>
  );
}