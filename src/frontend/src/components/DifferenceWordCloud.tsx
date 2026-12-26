import { useMemo, useState } from "react";

import {
  layoutCloud,
  selectCloudWords,
  type CloudLayout,
  type CloudPlacement,
  type CloudTermInput,
  type CloudWord,
} from "./wordCloudLayout";

// ============================================================
// V3 对比型文本可视化：差异词云
// - 左：偏保守派词（红）；右：偏自由派词（蓝）
// - 字号：sqrt(|加权 Log-Odds 的 z-score|)，两侧共用同一尺度
// - 位置：词项偏好的群体；颜色：偏好方向
// - 点击：回查原文摘录（与条形图共用同一个 EvidenceContext）
// 统计量不在前端重算，只消费 A3 正式导出。
// ============================================================

const COLORS = {
  liberal: "#1677ff",
  conservative: "#cf3339",
};

const LABELS = {
  liberal: "偏自由派词",
  conservative: "偏保守派词",
};

const SIDE_HINT = {
  liberal: "右 · 自由派社区相对多用",
  conservative: "左 · 保守派社区相对多用",
};

const WIDTH = 620;
const HEIGHT = 440;

export type DifferenceWordCloudProps = {
  /** 已按当前口径和三档 |z| 筛选后的 A3 正式词项（或 mock 记录） */
  terms: CloudTermInput[];
  /** 每侧最多展示的高 |z| 词数，默认 24 */
  perSide?: number;
  /** 当前高亮词（如模拟页的全局关键词筛选） */
  selectedTerm?: string | null;
  /** 点击词项：真实页打开 V6 证据抽屉；模拟页写回全局关键词 */
  onSelect?: (term: string) => void;
  /** 悬浮/选中词项的统计说明（纯文本），不传则只显示 z-score */
  describe?: (term: string) => string;
  /** 当前 V1 时间范围；给出时提示摘录会受时间线约束 */
  rangeLabel?: string;
};

function CloudCanvas({
  side,
  layout,
  onSelect,
  selectedTerm,
  hovered,
  setHovered,
}: {
  side: "liberal" | "conservative";
  layout: CloudLayout;
  onSelect?: (term: string) => void;
  selectedTerm?: string | null;
  hovered: string | null;
  setHovered: (update: (previous: string | null) => string | null) => void;
}) {
  const color = COLORS[side];
  const placements = layout.placements;

  return (
    <svg
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      role="img"
      aria-label={
        LABELS[side] +
        "差异词云，共 " +
        placements.length +
        " 个词，字号表示加权 Log-Odds 的 z-score 绝对值"
      }
      style={{ width: "100%", height: "auto", display: "block" }}
    >
      {placements.map((p: CloudPlacement) => {
        const active = hovered === p.term || selectedTerm === p.term;
        const dim = !!selectedTerm && selectedTerm !== p.term && !active;
        return (
          <text
            key={p.term}
            x={p.x}
            y={p.y + p.fontSize * 0.34}
            textAnchor="middle"
            fontFamily='Arial, "Helvetica Neue", Helvetica, sans-serif'
            fontSize={p.fontSize}
            fontWeight={p.fontSize >= 26 ? 700 : p.fontSize >= 18 ? 600 : 500}
            fill={color}
            fillOpacity={dim ? 0.3 : active ? 1 : 0.88}
            stroke={active ? "#19354a" : undefined}
            strokeWidth={active ? 1.1 : undefined}
            style={{
              cursor: onSelect ? "pointer" : "default",
              userSelect: "none",
              transition: "fill-opacity 120ms ease",
            }}
            role={onSelect ? "button" : undefined}
            tabIndex={onSelect ? 0 : undefined}
            aria-label={
              p.term +
              "，" +
              (p.zScore > 0 ? "偏自由派" : "偏保守派") +
              "，z-score " +
              p.zScore.toFixed(2) +
              (onSelect ? "，点击查看原文摘录" : "")
            }
            onClick={() => onSelect?.(p.term)}
            onKeyDown={(event) => {
              if (!onSelect) return;
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                onSelect(p.term);
              }
            }}
            onMouseEnter={() => setHovered((previous) => p.term)}
            onMouseLeave={() =>
              setHovered((previous) =>
                previous === p.term ? null : previous,
              )
            }
            onFocus={() => setHovered(() => p.term)}
            onBlur={() =>
              setHovered((previous) =>
                previous === p.term ? null : previous,
              )
            }
          >
            {p.term}
          </text>
        );
      })}
    </svg>
  );
}

export default function DifferenceWordCloud({
  terms,
  perSide = 24,
  selectedTerm = null,
  onSelect,
  describe,
  rangeLabel,
}: DifferenceWordCloudProps) {
  const [hovered, setHovered] = useState<string | null>(null);

  const { liberal, conservative, liberalLayout, conservativeLayout } =
    useMemo(() => {
      const sized = selectCloudWords(terms, perSide);
      return {
        liberal: sized.liberal,
        conservative: sized.conservative,
        liberalLayout: layoutCloud(sized.liberal, {
          width: WIDTH,
          height: HEIGHT,
          startAngle: 0.4,
        }),
        conservativeLayout: layoutCloud(sized.conservative, {
          width: WIDTH,
          height: HEIGHT,
          startAngle: 2.6,
        }),
      };
    }, [terms, perSide]);

  const omitted = [
    ...conservativeLayout.omitted.map((w: CloudWord) => w.term),
    ...liberalLayout.omitted.map((w: CloudWord) => w.term),
  ];
  const shown = liberal.length + conservative.length;

  const activeTerm = hovered ?? selectedTerm ?? null;
  const activeRecord = activeTerm
    ? terms.find((term) => term.term === activeTerm) ?? null
    : null;

  const fallbackDescription = (term: string) => {
    const record = terms.find((item) => item.term === term);
    if (!record) return "";
    return (
      "加权 Log-Odds 标准化 z-score " +
      record.zScore.toFixed(2) +
      "（" +
      (record.zScore > 0 ? "偏自由派" : "偏保守派") +
      "）"
    );
  };

  return (
    <div>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "4px 16px",
          alignItems: "center",
          margin: "2px 0 8px",
          color: "#64748b",
          fontSize: 12,
          lineHeight: 1.8,
        }}
      >
        <span>
          <strong style={{ color: COLORS.conservative }}>● 红色</strong>{" "}
          偏保守派（左）
        </span>
        <span>
          <strong style={{ color: COLORS.liberal }}>● 蓝色</strong>{" "}
          偏自由派（右）
        </span>
        <span>字号 = √|z-score|，两侧共用同一尺度</span>
        <span>词项统计为 A3 全期静态口径，不按月份重算</span>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 290px), 1fr))",
          gap: 8,
          border: "1px solid #e5eaf0",
          borderRadius: 10,
          padding: "6px 8px",
          background: "#fbfdff",
        }}
      >
        {(
          [
            { side: "conservative", layout: conservativeLayout, words: conservative },
            { side: "liberal", layout: liberalLayout, words: liberal },
          ] as const
        ).map(({ side, layout, words }) => (
          <div key={side} aria-label={SIDE_HINT[side]}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 8,
                padding: "4px 6px 0",
                fontSize: 12,
                color: COLORS[side],
                fontWeight: 600,
              }}
            >
              <span>{SIDE_HINT[side]}</span>
              <span style={{ color: "#64748b", fontWeight: 400 }}>
                {words.length} 个词
              </span>
            </div>
            <CloudCanvas
              side={side}
              layout={layout}
              onSelect={onSelect}
              selectedTerm={selectedTerm}
              hovered={hovered}
              setHovered={setHovered}
            />
          </div>
        ))}
      </div>

      <div
        aria-live="polite"
        style={{
          minHeight: 44,
          marginTop: 8,
          padding: "8px 12px",
          background: "#f5f8fb",
          borderRadius: 8,
          color: "#475569",
          fontSize: 13,
          lineHeight: 1.7,
        }}
      >
        {activeRecord ? (
          <>
            <strong
              lang="en"
              style={{
                color:
                  activeRecord.zScore > 0
                    ? COLORS.liberal
                    : COLORS.conservative,
              }}
            >
              {activeRecord.term}
            </strong>
            {"　"}
            {(describe ?? fallbackDescription)(activeRecord.term)}
          </>
        ) : (
          <span style={{ color: "#64748b" }}>
            悬浮词项查看统计；点击词项回查原文摘录
            {rangeLabel
              ? "（摘录检索限定为当前 V1 所选时段 " + rangeLabel + "）"
              : ""}
            。
          </span>
        )}
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          gap: 4,
          marginTop: 4,
          color: "#94a3b8",
          fontSize: 12,
          lineHeight: 1.7,
        }}
      >
        <span>
          每侧仅展示当前筛选下 |z| 最高的 {perSide} 个词，共 {shown} 个。
        </span>
        {omitted.length > 0 && (
          <span>
            画布内未放下 {omitted.length} 个词：{omitted.join("、")}
          </span>
        )}
      </div>
    </div>
  );
}
