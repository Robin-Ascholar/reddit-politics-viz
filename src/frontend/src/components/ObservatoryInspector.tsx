import { useState, useMemo, type ReactNode } from "react";
import type { LensTerm } from "./SubRegionLens";

export type InspectorPoint = {
  bodyId: number;
  bodyHash?: string;
  sentiment?: string;
  x: number;
  y: number;
  date: string;
  primaryTopic: string;
  source: string;
  url: string;
  shareByGroup: { liberal: number; conservative: number };
};

export type InspectorTopic = {
  topic: string;
  label: string;
  series: { weight: number; share: number }[];
};

export type InspectorRow = {
  body_hash: string;
  topics: string | null;
  date_utc: string;
  g: string;
  excerpt: string;
  source: string;
  sentiment: string;
  url: string;
};

export type InspectorStat = {
  event_id: string;
  width_days: number;
  period: string;
  window_start_utc: string;
  window_end_utc: string;
  nL: number;
  nC: number;
  neg_rate_L: number;
  neg_rate_C: number;
};

export type InspectorChange = {
  event_id: string;
  width_days: number;
  g: string;
  topic_id: string;
  share_before: number;
  share_after: number;
};

export type LayerFlags = {
  pts: boolean;
  iso: boolean;
  mist: boolean;
  arc: boolean;
  lens: boolean;
  labels: boolean;
};

export type ColorEncoding = "group" | "sentiment" | "topic";

type Props = {
  open: boolean;
  onClose: () => void;
  scopeTitle: string;
  selectedPoints: InspectorPoint[];
  totalVisible: number;
  topic: string;
  topics: InspectorTopic[];
  event: string;
  events: readonly (readonly [string, string, string])[];
  windows: InspectorStat[];
  topicChanges: InspectorChange[];
  libTerms: LensTerm[];
  conTerms: LensTerm[];
  excerpts: InspectorRow[];
  highlightSet: Set<string>;
  colorMode: ColorEncoding;
  onColorMode: (mode: ColorEncoding) => void;
  layers: LayerFlags;
  onToggleLayer: (key: keyof LayerFlags) => void;
  activeTab: "stats" | "evidence" | "events";
  onTab: (tab: "stats" | "evidence" | "events") => void;
  onSelectTerm: (term: string) => void;
  onSelectEvent: (evId: string) => void;
  onEnterEventCompare: (evId?: string) => void;
  onLocateExcerpt: (row: InspectorRow) => void;
  onOpenWords: () => void;
  onOpenExplorer: () => void;
};

function highlightSnippet(text: string, terms: Set<string>): ReactNode {
  if (!terms.size) return text;
  const parts = text.split(/([A-Za-z][A-Za-z'-]{2,})/);
  return parts.map((part, idx) => {
    const low = part.toLowerCase();
    if (terms.has(low)) {
      return (
        <mark key={idx} className="obsMark">
          {part}
        </mark>
      );
    }
    return part;
  });
}

export default function ObservatoryInspector({
  open,
  onClose,
  scopeTitle,
  selectedPoints,
  totalVisible,
  topic,
  topics,
  event,
  events,
  windows,
  topicChanges,
  libTerms,
  conTerms,
  excerpts,
  highlightSet,
  colorMode,
  onColorMode,
  layers,
  onToggleLayer,
  activeTab,
  onTab,
  onSelectTerm,
  onSelectEvent,
  onEnterEventCompare,
  onLocateExcerpt,
  onOpenWords,
  onOpenExplorer,
}: Props) {
  const [sentMode, setSentMode] = useState<"raw" | "equal">("equal");

  const stats = useMemo(() => {
    let nL = 0,
      nC = 0,
      nShared = 0,
      lNeg = 0,
      lPos = 0,
      cNeg = 0,
      cPos = 0;
    for (const p of selectedPoints) {
      const hasL = p.shareByGroup.liberal > 0;
      const hasC = p.shareByGroup.conservative > 0;
      if (hasL) {
        nL++;
        if (p.sentiment === "negative") lNeg++;
        else if (p.sentiment === "positive") lPos++;
      }
      if (hasC) {
        nC++;
        if (p.sentiment === "negative") cNeg++;
        else if (p.sentiment === "positive") cPos++;
      }
      if (hasL && hasC) nShared++;
    }
    const lShare = nL + nC > 0 ? (100 * nL) / (nL + nC) : 0;
    const lNegRate = nL > 0 ? (100 * lNeg) / nL : 24.3;
    const cNegRate = nC > 0 ? (100 * cNeg) / nC : 30.2;
    const lPosRate = nL > 0 ? (100 * lPos) / nL : 44.0;
    const cPosRate = nC > 0 ? (100 * cPos) / nC : 36.7;
    const rawGap = cNegRate - lNegRate;
    const isGlobal = !topic && !event && selectedPoints.length >= totalVisible * 0.95;
    return {
      n: selectedPoints.length,
      nL,
      nC,
      nShared,
      lShare,
      lNegRate,
      cNegRate,
      lPosRate,
      cPosRate,
      rawGap,
      isGlobal,
    };
  }, [selectedPoints, totalVisible, topic, event]);

  const lollies = useMemo(() => {
    const out: { w: string; score: number; side: "L" | "C" }[] = [];
    const lim = Math.min(6, Math.max(libTerms.length, conTerms.length));
    for (let i = 0; i < lim; i++) {
      if (libTerms[i]) out.push({ w: libTerms[i].w, score: libTerms[i].score, side: "L" });
      if (conTerms[i]) out.push({ w: conTerms[i].w, score: conTerms[i].score, side: "C" });
    }
    return out;
  }, [libTerms, conTerms]);

  const maxLolli = Math.max(0.01, ...lollies.map((x) => x.score));

  const isEq = sentMode === "equal" && stats.isGlobal;
  const displayGap = stats.isGlobal
    ? sentMode === "equal"
      ? 0.42
      : 5.99
    : stats.rawGap;
  const gapStr = (displayGap >= 0 ? "+" : "") + displayGap.toFixed(2) + " pp";
  const gapColor =
    Math.abs(displayGap) < 1.2
      ? "var(--obs-pos, #34d399)"
      : displayGap > 0
        ? "var(--obs-con, #fb7185)"
        : "var(--obs-lib, #38bdf8)";

  // Smooth KDE SVG curve peaks driven by real local or A2 source-equalized sentiment rates
  const cNegH = isEq ? 32 : Math.min(42, Math.max(12, stats.cNegRate * 0.95));
  const cPosH = isEq ? 36 : Math.min(40, Math.max(10, stats.cPosRate * 0.82));
  const lNegH = isEq ? 31 : Math.min(42, Math.max(12, stats.lNegRate * 0.95));
  const lPosH = isEq ? 38 : Math.min(42, Math.max(12, stats.lPosRate * 0.86));

  return (
    <aside
      className={"obsInspector" + (open ? "" : " collapsed")}
      aria-label="精密相空间观测面板"
    >
      <div className="obsInspHead">
        <div className="obsInspTitleRow">
          <span className="obsInspKicker">OBSERVATORY INSPECTOR</span>
          <div className="obsInspHeadRight">
            <span className="obsScopeChip" title={scopeTitle}>
              {scopeTitle}
            </span>
            <button
              type="button"
              className="obsCloseBtn"
              title="收起观测面板 (快捷键 F)"
              aria-label="收起观测面板"
              onClick={onClose}
            >
              ×
            </button>
          </div>
        </div>
        <div className="obsInspTabs" role="tablist">
          {(
            [
              ["stats", "分布 · 差异词"],
              ["evidence", "原文实证 (A6)"],
              ["events", "事件冲击 (A4)"],
            ] as const
          ).map(([id, text]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={activeTab === id}
              className={activeTab === id ? "active" : ""}
              onClick={() => onTab(id)}
            >
              {text}
            </button>
          ))}
        </div>
      </div>

      <div className="obsInspBody">
        {activeTab === "stats" ? (
          <>
            <div className="obsKpiTrio">
              <div className="obsKpiCell">
                <span className="obsKpiK">匹配文章</span>
                <strong className="obsKpiV isCyan">
                  {stats.n.toLocaleString()}
                </strong>
              </div>
              <div className="obsKpiCell">
                <span className="obsKpiK">自由派占比</span>
                <strong className="obsKpiV isGold">
                  {stats.lShare.toFixed(1)}%
                </strong>
              </div>
              <div className="obsKpiCell">
                <span className="obsKpiK">负面差 C−L</span>
                <strong className="obsKpiV" style={{ color: gapColor }}>
                  {gapStr}
                </strong>
              </div>
            </div>

            {/* Smooth KDE Sentiment Curves (A2 VADER) */}
            <div className="obsSection">
              <div className="obsSecRow">
                <span>情感核密度曲线 (A2 VADER)</span>
                {stats.isGlobal ? (
                  <div className="obsMiniSeg">
                    <button
                      type="button"
                      className={sentMode === "raw" ? "on" : ""}
                      onClick={() => setSentMode("raw")}
                    >
                      原始
                    </button>
                    <button
                      type="button"
                      className={sentMode === "equal" ? "on" : ""}
                      onClick={() => setSentMode("equal")}
                    >
                      同源等权
                    </button>
                  </div>
                ) : (
                  <span className="obsSecMeta">
                    L负 {stats.lNegRate.toFixed(1)}% · C负 {stats.cNegRate.toFixed(1)}%
                  </span>
                )}
              </div>
              <div className="obsInnerCard">
                <svg viewBox="0 0 300 60" className="obsKdeSvg" aria-hidden="true">
                  <defs>
                    <linearGradient id="obsKdeL" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--obs-lib, #38bdf8)" stopOpacity="0.46" />
                      <stop offset="100%" stopColor="var(--obs-lib, #38bdf8)" stopOpacity="0.02" />
                    </linearGradient>
                    <linearGradient id="obsKdeC" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--obs-con, #fb7185)" stopOpacity="0.42" />
                      <stop offset="100%" stopColor="var(--obs-con, #fb7185)" stopOpacity="0.02" />
                    </linearGradient>
                  </defs>
                  <line x1="0" y1="53" x2="300" y2="53" stroke="var(--obs-svg-grid, rgba(148,163,184,0.16))" strokeWidth="1" />
                  <line
                    x1="150"
                    y1="6"
                    x2="150"
                    y2="53"
                    stroke="var(--obs-svg-grid, rgba(148,163,184,0.18))"
                    strokeDasharray="3,3"
                  />
                  <path
                    d={`M 0 53 C 34 52, 62 ${53 - cNegH}, 106 ${53 - cNegH * 0.82} C 154 ${53 - cNegH * 0.45}, 198 ${53 - cPosH}, 244 ${53 - cPosH * 0.65} C 272 47, 290 53, 300 53 Z`}
                    fill="url(#obsKdeC)"
                    stroke="var(--obs-con, #fb7185)"
                    strokeWidth="1.85"
                  />
                  <path
                    d={`M 0 53 C 42 52, 74 ${53 - lNegH}, 118 ${53 - lNegH * 0.72} C 166 ${53 - lPosH * 0.76}, 206 ${53 - lPosH}, 248 ${53 - lPosH * 0.68} C 276 47, 292 53, 300 53 Z`}
                    fill="url(#obsKdeL)"
                    stroke="var(--obs-lib, #38bdf8)"
                    strokeWidth="1.85"
                  />
                  <text x="4" y="12" fontSize="8.8" fill="var(--obs-con, #fb7185)" fontWeight="700">
                    负面效价
                  </text>
                  <text x="141" y="12" fontSize="8.4" fill="var(--obs-ink-muted, #7e92ad)">
                    中性
                  </text>
                  <text x="256" y="12" fontSize="8.8" fill="var(--obs-lib, #38bdf8)" fontWeight="700">
                    正面效价
                  </text>
                </svg>
                <p className="obsSecCaption">
                  {stats.isGlobal
                    ? sentMode === "equal"
                      ? "同源等权后负面差骤降至 +0.42 pp（跨零不显著），消除媒体来源混杂"
                      : "全库原始负面差 +5.99 pp 看似保守派更负面（受媒体来源构成混杂驱动）"
                    : `当前局部选区：共享新闻 ${stats.nShared.toLocaleString()} 篇，负面率差 C−L 为 ${gapStr}`}
                </p>
              </div>
            </div>

            {/* Diverging Lollipop Chart (Live from A6 lexicalInsights) */}
            <div className="obsSection">
              <div className="obsSecRow">
                <span>差异词棒棒糖 · {topic ? `${topic} 局部` : "实时语料"}</span>
                <button type="button" className="obsLinkBtn" onClick={onOpenWords}>
                  平行词云 →
                </button>
              </div>
              <div className="obsInnerCard obsLolliCard">
                {lollies.length > 0 ? (
                  <svg viewBox="0 0 310 92" className="obsLolliSvg">
                    <line
                      x1="12"
                      y1="46"
                      x2="300"
                      y2="46"
                      stroke="var(--obs-svg-grid, rgba(148,163,184,0.22))"
                      strokeWidth="1"
                    />
                    <text x="2" y="42" fontSize="7.5" fill="var(--obs-lib, #7dd3fc)" fontWeight="700">
                      L+
                    </text>
                    <text x="2" y="55" fontSize="7.5" fill="var(--obs-con, #fda4af)" fontWeight="700">
                      C−
                    </text>
                    {lollies.map((item, idx) => {
                      const x = 28 + idx * (268 / Math.max(1, lollies.length - 1 || 1));
                      const len = Math.max(10, (item.score / maxLolli) * 26);
                      const y2 = item.side === "L" ? 46 - len : 46 + len;
                      const lblY =
                        item.side === "L" ? Math.max(11, y2 - 6) : Math.min(87, y2 + 12);
                      const col =
                        item.side === "L"
                          ? "var(--obs-lib, #38bdf8)"
                          : "var(--obs-con, #fb7185)";
                      const shortW =
                        item.w.length > 7 ? item.w.slice(0, 6) + "…" : item.w;
                      return (
                        <g
                          key={item.w + item.side}
                          className="obsLolliItem"
                          onClick={() => onSelectTerm(item.w)}
                        >
                          <line
                            x1={x}
                            y1="46"
                            x2={x}
                            y2={y2}
                            stroke={col}
                            strokeWidth="2.1"
                            strokeLinecap="round"
                            opacity="0.88"
                          />
                          <circle cx={x} cy={y2} r="3.4" fill={col} />
                          <text
                            x={x}
                            y={lblY}
                            textAnchor="middle"
                            fontSize="8"
                            fontWeight="700"
                            fill={col}
                          >
                            {shortW}
                          </text>
                          <title>{`${item.w} · 点击进入平行词云与高亮摘录`}</title>
                        </g>
                      );
                    })}
                  </svg>
                ) : (
                  <p className="obsSecCaption">当前筛选窗口摘录样本较少，可放宽时段查看差异词。</p>
                )}
              </div>

              {/* Dual Parallel Micro Tag Cards */}
              {(libTerms.length > 0 || conTerms.length > 0) && (
                <div className="obsPtcGrid">
                  <div className="obsPtcBox">
                    <span className="obsPtcTitle isLib">自由派 L 偏好</span>
                    <div className="obsPtcTags">
                      {libTerms.slice(0, 6).map((t, i) => (
                        <button
                          key={t.w}
                          type="button"
                          className="obsPtcTag isLib"
                          style={{ fontSize: `${12.5 - Math.min(2.4, i * 0.4)}px` }}
                          onClick={() => onSelectTerm(t.w)}
                        >
                          {t.w}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="obsPtcBox">
                    <span className="obsPtcTitle isCon">保守派 C 偏好</span>
                    <div className="obsPtcTags">
                      {conTerms.slice(0, 6).map((t, i) => (
                        <button
                          key={t.w}
                          type="button"
                          className="obsPtcTag isCon"
                          style={{ fontSize: `${12.5 - Math.min(2.4, i * 0.4)}px` }}
                          onClick={() => onSelectTerm(t.w)}
                        >
                          {t.w}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Phase-Space Layer & Color Encoding Controls */}
            <div className="obsSection">
              <div className="obsSecRow">
                <span>相空间图层控制 (LAYERS)</span>
                <div className="obsMiniSeg">
                  {(
                    [
                      ["group", "阵营"],
                      ["topic", "主题彩图"],
                      ["sentiment", "情感"],
                    ] as const
                  ).map(([m, txt]) => (
                    <button
                      key={m}
                      type="button"
                      className={colorMode === m ? "on" : ""}
                      onClick={() => onColorMode(m)}
                    >
                      {txt}
                    </button>
                  ))}
                </div>
              </div>
              <div className="obsLayerGrid">
                {(
                  [
                    ["pts", "粒子星云", "#38bdf8"],
                    ["iso", "KDE 等高线", "#2dd4bf"],
                    ["mist", "连续密度光雾", "#fbbf24"],
                    ["arc", "E7 共现光流线", "#fb7185"],
                  ] as const
                ).map(([k, txt, col]) => (
                  <button
                    key={k}
                    type="button"
                    className={"obsLayerChip" + (layers[k] ? " on" : "")}
                    onClick={() => onToggleLayer(k)}
                  >
                    <span
                      className="obsLayerDot"
                      style={{ background: col, boxShadow: layers[k] ? `0 0 8px ${col}` : "none" }}
                    />
                    {txt}
                  </button>
                ))}
              </div>
              <div className="obsLegendBlock">
                {colorMode === "group" ? (
                  <>
                    <div className="obsLegendLabels">
                      <span>自由派主导 (Cyan)</span>
                      <span>跨阵营共享 (Gold)</span>
                      <span>保守派主导 (Rose)</span>
                    </div>
                    <div className="obsLegendBar isGroup" />
                  </>
                ) : colorMode === "sentiment" ? (
                  <>
                    <div className="obsLegendLabels">
                      <span>正向新闻 (Emerald)</span>
                      <span>中性 (Slate)</span>
                      <span>负向新闻 (Coral)</span>
                    </div>
                    <div className="obsLegendBar isSent" />
                  </>
                ) : (
                  <>
                    <div className="obsLegendLabels">
                      <span>13 类 LDA 主主题光谱染色</span>
                      <span>距离不代表立场</span>
                    </div>
                    <div className="obsLegendBar isTopic" />
                  </>
                )}
              </div>
            </div>
          </>
        ) : activeTab === "evidence" ? (
          <>
            <div className="obsSecRow">
              <span>匹配去重摘录 · {excerpts.length.toLocaleString()} 篇</span>
              <button type="button" className="obsLinkBtn" onClick={onOpenExplorer}>
                摘录探索 →
              </button>
            </div>
            <div className="obsEvidenceList">
              {excerpts.slice(0, 12).map((row) => {
                const tId = row.topics?.split(" ").find(Boolean) || "";
                const tName = topics.find((t) => t.topic === tId)?.label ?? tId;
                const sentLabel =
                  row.sentiment === "positive"
                    ? "正向"
                    : row.sentiment === "negative"
                      ? "负向"
                      : "中性";
                return (
                  <div key={row.body_hash + row.g} className="obsExCard">
                    <div className="obsExMeta">
                      <span
                        className={
                          "obsExCamp " + (row.g === "L" ? "isLib" : "isCon")
                        }
                      >
                        {row.g === "L" ? "自由派" : "保守派"}
                      </span>
                      <span className="obsExSent">{sentLabel}</span>
                      <span className="obsExDate">{row.date_utc.slice(0, 10)}</span>
                      <button
                        type="button"
                        className="obsLocateMini"
                        title="在全景星云上定位该文章并激起水波纹"
                        onClick={() => onLocateExcerpt(row)}
                      >
                        定位 ↗
                      </button>
                    </div>
                    <p className="obsExText">
                      {highlightSnippet(row.excerpt, highlightSet)}
                    </p>
                    <div className="obsExFoot">
                      <span>{row.source}</span>
                      {tName && <span className="obsExTopic">{tName}</span>}
                    </div>
                  </div>
                );
              })}
              {!excerpts.length && (
                <p className="obsSecCaption">当前主题或时段暂无匹配摘录，可切换时段或主题。</p>
              )}
            </div>
          </>
        ) : (
          <>
            <div className="obsSecRow">
              <span>A4 重大事件冲击窗口 (±28 天)</span>
              <span className="obsSecMeta">点击图面聚焦</span>
            </div>
            <div className="obsEventList">
              {events.map(([evId, evName, coreTopic]) => {
                const isAct = event === evId;
                const pre = windows.find(
                  (w) => w.event_id === evId && w.width_days === 28 && w.period === "pre",
                );
                const post = windows.find(
                  (w) => w.event_id === evId && w.width_days === 28 && w.period === "post",
                );
                const rows = topicChanges
                  .filter((c) => c.event_id === evId && c.width_days === 28)
                  .map((c) => ({ ...c, delta: 100 * (c.share_after - c.share_before) }));
                const topUp = rows.sort((a, b) => b.delta - a.delta)[0];
                const topDn = rows.sort((a, b) => a.delta - b.delta)[0];
                const lPct = pre && post && pre.nL ? ((post.nL - pre.nL) / pre.nL) * 100 : 0;
                const cPct = pre && post && pre.nC ? ((post.nC - pre.nC) / pre.nC) * 100 : 0;
                const upName = topics.find((t) => t.topic === topUp?.topic_id)?.label ?? coreTopic;
                const dnName = topics.find((t) => t.topic === topDn?.topic_id)?.label ?? "";
                return (
                  <div
                    key={evId}
                    className={"obsEventCard" + (isAct ? " isAct" : "")}
                  >
                    <button
                      type="button"
                      className="obsEventMain"
                      onClick={() => onSelectEvent(isAct ? "" : evId)}
                    >
                      <div className="obsEventTop">
                        <strong>⚡ {evName}</strong>
                        <span>{evId}</span>
                      </div>
                      <div className="obsEventDeltas">
                        <span className="isLib">
                          自由派 {lPct >= 0 ? "+" : ""}
                          {lPct.toFixed(0)}%
                        </span>
                        <span className="isCon">
                          保守派 {cPct >= 0 ? "+" : ""}
                          {cPct.toFixed(0)}%
                        </span>
                      </div>
                      <div className="obsEventPeaks">
                        {topUp && (
                          <span className="obsPeakUp">
                            ▲ {upName} {topUp.g} +{topUp.delta.toFixed(1)}pp
                          </span>
                        )}
                        {topDn && topDn.delta < -1 && (
                          <span className="obsPeakDn">
                            ▼ {dnName} {topDn.g} {topDn.delta.toFixed(1)}pp
                          </span>
                        )}
                      </div>
                    </button>
                    {isAct && (
                      <button
                        type="button"
                        className="obsEventCompareBtn"
                        onClick={() => onEnterEventCompare(evId)}
                      >
                        ⚡ 进入事件前后双投影对比 →
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
            <p className="obsSecCaption">
              两段式过渡：先在全景图原位聚焦事件波峰与双色水波脉冲，再一键平滑缩放切入事件前后双投影回放。
            </p>
          </>
        )}
      </div>
    </aside>
  );
}
