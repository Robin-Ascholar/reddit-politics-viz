import { EvidenceButton } from "./EvidencePanel";
import { useState } from "react";
import { Button, Card, Segmented, Select, Space, Table, Tag } from "antd";
import Chart from "echarts-for-react";
import {
  counts,
  groups,
  names,
  relative,
  statusText,
  widths,
  type EventData,
  type Pair,
} from "../services/a4Events";

const colors = ["#1677ff", "#cf3339"];
const fmt = (n: number | null, suffix = "") =>
  n == null ? "不可计算" : n.toFixed(2) + suffix;
const rate = (w: Pair, i: number) => {
  const n = counts(w, groups[i]).rate;
  return n == null ? null : Number(n.toFixed(2));
};
const grid = { left: 64, right: 36, top: 44, bottom: 44 };
const layout = {
  grid,
  color: colors,
  legend: { top: 0 },
  toolbox: { feature: { saveAsImage: { pixelRatio: 2 } } },
  tooltip: { trigger: "axis", confine: true },
};
const note = { color: "#475569", lineHeight: 1.8, marginTop: 12 };
const tier = { A: "A · 通过稳健性检查", B: "B · 稳健性受限", C: "C · 探索性" };
const status = (w: Pair) =>
  statusText[w.pre.status] + " / " + statusText[w.post.status];

export default function EventOverview({
  data,
  eventId,
  onSelect,
  exportCSV,
}: {
  data: EventData;
  eventId: string;
  onSelect: (id: string) => void;
  exportCSV: (filename: string, rows: (string | number | null)[][]) => void;
}) {
  const [days, setDays] = useState(28);
  const [metric, setMetric] = useState("分享量");
  const [group, setGroup] = useState<"L" | "C">("L");
  const current = data.events.find((e) => e.id === eventId) ?? data.events[0];
  const selectWindow = (e: typeof current) =>
    e.windows.find((w) => w.days === days)!;
  const w = selectWindow(current);
  const list = data.events.filter((e) => e.role === "primary");
  const rows = groups.map((g) => ({ g, ...counts(w, g) }));
  const topics = current.topics
    .filter((c) => c.g === group)
    .sort((a, b) => Math.abs(b.delta_pp) - Math.abs(a.delta_pp));
  const byRate = metric === "变化率";
  const divisor = metric === "日均分享量" ? days : 1;
  const axis = { type: "value", axisLabel: { formatter: "{value}%" } };
  return (
    <Card
      title="重大政治事件分析"
      extra={<Tag color="cyan">A4 · 非测试集</Tag>}
      style={{ marginTop: 20 }}
    >
      <Space wrap>
        <Select
          style={{ width: 288 }}
          value={current.id}
          onChange={onSelect}
          options={data.events.map((e) => ({
            value: e.id,
            label: (e.role === "background" ? "背景 · " : "") + e.name,
          }))}
        />
        <Segmented
          value={days}
          onChange={(n) => setDays(Number(n))}
          options={widths.map((n) => ({
            value: n,
            label: "前后各 " + n + " 天",
          }))}
        />
      </Space>
      <p style={note}>
        按 Reddit 分享时间（UTC）统计。事件日计入后窗，区间含起日、不含结束日。
        窗口独立于上方月份筛选，涵盖全部分享，无法据此推断因果关系。
      </p>
      <h3>六个主事件的分享量变化率</h3>
      <div style={{ overflowX: "auto" }}>
        <Chart
          notMerge
          style={{ height: 308, minWidth: 720 }}
          onEvents={{
            click: ({ dataIndex }: { dataIndex: number }) => {
              if (list[dataIndex]) onSelect(list[dataIndex].id);
            },
          }}
          option={{
            ...layout,
            yAxis: axis,
            xAxis: { type: "category", data: list.map((e) => e.id) },
            series: groups.map((g, i) => ({
              type: "bar",
              name: names[g],
              barMaxWidth: 38,
              data: list.map((e) => ({
                value: rate(selectWindow(e), i),
                itemStyle: { opacity: e.id === current.id ? 1 : 0.68 },
              })),
            })),
          }}
        />
      </div>
      <p style={note}>
        点击柱子切换事件。变化率按（后窗分享量 − 前窗分享量）÷ 前窗分享量计算。
        同组任一窗口不足 30 条时仅展示计数，留空的柱子不代表零变化。
      </p>
      <Table
        size="small"
        pagination={false}
        rowKey="id"
        scroll={{ x: 680 }}
        dataSource={list}
        columns={[
          {
            title: "主事件",
            render: (_, e) => (
              <Button type="link" onClick={() => onSelect(e.id)}>
                {e.name}
              </Button>
            ),
          },
          ...groups.map((g) => ({
            title: names[g],
            render: (_: unknown, e: typeof current) =>
              fmt(counts(selectWindow(e), g).rate, "%"),
          })),
          {
            title: "样本状态（前 / 后）",
            render: (_, e) => status(selectWindow(e)),
          },
        ]}
      />
      <details style={note}>
        <summary>
          另有 {data.alternates.length} 个备选事件，未提供窗口统计
        </summary>
        {data.alternates.map((e) => (
          <div key={e.event_id}>
            {e.event_id}　{e.label}
          </div>
        ))}
      </details>

      <h3>主事件窗口敏感性 · 分享量变化率</h3>
      <p style={note}>
        蓝色表示下降，橙色表示上升，颜色深度在 ±100%
        处饱和。点击单元格切换事件和窗口。
        各窗口存在重叠，不能作为独立重复验证。
      </p>
      <div style={{ overflowX: "auto" }}>
        <table
          style={{
            width: "100%",
            minWidth: 680,
            textAlign: "center",
            borderSpacing: 3,
          }}
        >
          <thead>
            <tr>
              <th>主事件</th>
              <th>社区</th>
              {widths.map((n) => (
                <th key={n}>各 {n} 天</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {list.flatMap((e) =>
              groups.map((g) => (
                <tr key={e.id + g}>
                  {g === "L" && (
                    <th
                      rowSpan={2}
                      style={{ textAlign: "left", fontWeight: 500 }}
                    >
                      {e.name}
                    </th>
                  )}
                  <td>{names[g]}</td>
                  {e.windows.map((pair) => {
                    const rCounts = counts(pair, g);
                    const r = rCounts.rate;
                    const chosen = e.id === current.id && pair.days === days;
                    const color =
                      r == null
                        ? "#f1f5f9"
                        : "rgba(" +
                          (r < 0 ? "43,120,210" : "234,126,42") +
                          "," +
                          Math.min(0.65, Math.abs(r) * 0.0065) +
                          ")";
                    return (
                      <td key={pair.days}>
                        <button
                          type="button"
                          aria-pressed={chosen}
                          aria-label={
                            e.name +
                            " " +
                            names[g] +
                            " 各" +
                            pair.days +
                            "天 " +
                            (r == null ? "样本不足" : fmt(r, "%"))
                          }
                          onClick={() => {
                            setDays(pair.days);
                            onSelect(e.id);
                          }}
                          title={
                            "前窗 " +
                            rCounts.before +
                            " 条，后窗 " +
                            rCounts.after +
                            " 条 · " +
                            status(pair)
                          }
                          style={{
                            width: "100%",
                            padding: 7,
                            cursor: "pointer",
                            background: color,
                            color: "#19354a",
                            borderRadius: 4,
                            border: chosen
                              ? "2px solid #086959"
                              : "2px solid transparent",
                          }}
                        >
                          {r == null ? "样本不足" : fmt(r, "%")}
                        </button>
                      </td>
                    );
                  })}
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>

      <h3>
        {current.name}{" "}
        {current.role === "background" && (
          <Tag color="gold">背景事件，单独展示</Tag>
        )}
      </h3>
      <p>
        前窗 [{w.pre.window_start_utc}, {w.pre.window_end_utc})　后窗 [
        {w.post.window_start_utc}, {w.post.window_end_utc})
      </p>
      <Space wrap>
        <Segmented
          value={metric}
          options={["分享量", "日均分享量", "变化率"]}
          onChange={(v) => setMetric(String(v))}
        />
        <Button
          onClick={() =>
            exportCSV("A4_" + current.id + "_" + days + "d", [
              [
                "事件",
                "类型",
                "天数",
                "组别",
                "前窗起UTC",
                "事件日UTC",
                "后窗止UTC(不含)",
                "前窗分享量",
                "后窗分享量",
                "前窗日均",
                "后窗日均",
                "增减",
                "变化率(%)",
                "前窗状态",
                "后窗状态",
              ],
              ...rows.map((r) => [
                current.name,
                current.role,
                days,
                r.g,
                w.pre.window_start_utc,
                current.id,
                w.post.window_end_utc,
                r.before,
                r.after,
                r.before / days,
                r.after / days,
                r.delta ?? "样本不足",
                r.rate ?? "样本不足",
                w.pre.status,
                w.post.status,
              ]),
            ])
          }
        >
          导出事件 CSV
        </Button>
        <EvidenceButton label="窗口内事件摘录" query={{kind:"event_window_example",event:current.id,start:w.pre.window_start_utc,end:w.post.window_end_utc}}/>
        <EvidenceButton label="查前窗分享" query={{index:true,start:w.pre.window_start_utc,end:current.id}}/>
        <EvidenceButton label="查后窗分享" query={{index:true,start:current.id,end:w.post.window_end_utc}}/>
        <Tag color={status(w).includes("不足") ? "red" : "blue"}>
          前 / 后　{status(w)}
        </Tag>
      </Space>
      <Chart
        notMerge
        style={{ height: 280 }}
        option={{
          ...layout,
          xAxis: {
            type: "category",
            data: byRate ? ["变化率"] : ["事件前", "事件后（含当天）"],
          },
          yAxis: byRate ? axis : { type: "value", name: metric },
          series: rows.map((r, i) => ({
            name: names[r.g],
            type: "bar",
            barMaxWidth: 54,
            data: byRate
              ? [rate(w, i)]
              : [r.before, r.after].map((n) =>
                  Number((n / divisor).toFixed(2)),
                ),
          })),
        }}
      />
      <Table
        size="small"
        rowKey="g"
        pagination={false}
        dataSource={rows}
        scroll={{ x: 640 }}
        columns={[
          { title: "社区", render: (_, r) => names[r.g] },
          { title: "前窗分享量", dataIndex: "before" },
          { title: "后窗分享量", dataIndex: "after" },
          { title: "前窗日均", render: (_, r) => fmt(r.before / days) },
          { title: "后窗日均", render: (_, r) => fmt(r.after / days) },
          { title: "增减", render: (_, r) => r.delta ?? "样本不足" },
          { title: "变化率", render: (_, r) => fmt(r.rate, "%") },
        ]}
      />
      <h3>窗口敏感性 · 分享量变化率</h3>
      <Chart
        notMerge
        style={{ height: 250 }}
        option={{
          ...layout,
          yAxis: axis,
          xAxis: {
            type: "category",
            data: widths.map((n) => "各 " + n + " 天"),
          },
          series: groups.map((g, i) => ({
            type: "line",
            name: names[g],
            connectNulls: false,
            data: current.windows.map((pair) => rate(pair, i)),
          })),
        }}
      />
      <p style={note}>
        {current.windows.map((pair) => (
          <Tag key={pair.days}>
            {pair.days} 天 · {status(pair)}
          </Tag>
        ))}
      </p>

      <h3>
        主题份额变化　<Tag color="blue">固定前后各 28 天</Tag>
      </h3>
      <p style={note}>
        A4 仅提供 28
        天主题变化，切换上方天数不会改变此表。按份额变化绝对值排序，单位为百分点。
        任一窗口不足 100 条、基期份额低于 2%
        或任一份额非正时，相对变化不可计算。
      </p>
      <Segmented
        value={group}
        options={groups.map((g) => ({ label: names[g], value: g }))}
        onChange={(v) => setGroup(v === "C" ? "C" : "L")}
      />
      <p>
        前窗 {topics[0].n_before} 条 · 后窗 {topics[0].n_after} 条 ·{" "}
        {statusText[topics[0].status]}
      </p>
      <Table
        rowKey="topic_id"
        size="small"
        pagination={false}
        scroll={{ x: 1020 }}
        dataSource={topics}
        columns={[
          { title: "主题", render: (_, c) => c.topic_id + " " + c.topic_label },
          { title: "前窗", render: (_, c) => fmt(c.share_before * 100, "%") },
          { title: "后窗", render: (_, c) => fmt(c.share_after * 100, "%") },
          {
            title: "变化（百分点）",
            render: (_, c) => (
              <strong style={{ color: c.delta_pp < 0 ? "#b45309" : "#086959" }}>
                {c.delta_pp > 0 ? "+" : ""}
                {fmt(c.delta_pp)}
              </strong>
            ),
          },
          {
            title: "变化置信区间",
            render: (_, c) =>
              c.ci_low == null || c.ci_high == null
                ? "暂无区间"
                : fmt(c.ci_low) + " 至 " + fmt(c.ci_high),
          },
          { title: "相对变化", render: (_, c) => fmt(relative(c), "%") },
          {
            title: "q_BH",
            render: (_, c) => c.q_BH?.toPrecision(3) ?? "暂无数据",
          },
          {
            title: "证据等级",
            render: (_, c) => (
              <>
                {tier[c.tier]}
                {c.pre_trend_flag && <Tag color="gold">已有前趋势</Tag>}
              </>
            ),
          },
        ]}
      />
      <p style={note}>
        等级沿用 A4 稳健性检验。B 级有统计信号，但部分稳健性条件未通过。
        前趋势提示事件发生前已经存在变化。等级仅用于描述，新闻正文时间未通过有效性审计。
      </p>
    </Card>
  );
}
