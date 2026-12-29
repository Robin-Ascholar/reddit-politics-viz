import { useRef, useState, useEffect, useMemo } from "react";
import type { InspectorTopic } from "./ObservatoryInspector";

type Props = {
  quarters: string[];
  topics: InspectorTopic[];
  range: [number, number];
  onRange: (r: [number, number]) => void;
  share: boolean;
  onToggleShare: () => void;
  topic: string;
  onSelectTopic: (t: string) => void;
  event: string;
  events: readonly (readonly [string, string, string])[];
  onToggleEventOff: () => void;
  onFocusEvent: (evId: string) => void;
  zoomPct: number;
  onZoom: (factor: number) => void;
  colors: string[];
  inspectorOpen: boolean;
};

export default function ObservatoryTimelineDock({
  quarters,
  topics,
  range,
  onRange,
  share,
  onToggleShare,
  topic,
  onSelectTopic,
  event,
  events,
  onToggleEventOff,
  onFocusEvent,
  zoomPct,
  onZoom,
  colors,
  inspectorOpen,
}: Props) {
  const [playing, setPlaying] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const dragStart = useRef(-1);

  const ink = (id: string) => colors[Number(id.slice(1)) - 1] || "#38bdf8";

  // Smooth quarter-by-quarter time-lapse playback
  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => {
      onRange(
        range[1] >= quarters.length - 1
          ? [0, Math.min(3, quarters.length - 1)]
          : [Math.min(quarters.length - 4, range[0] + 1), Math.min(quarters.length - 1, range[1] + 1)],
      );
    }, 680);
    return () => window.clearInterval(timer);
  }, [playing, range, quarters.length, onRange]);

  const isFull = range[0] === 0 && range[1] === quarters.length - 1 && !event;

  const qFromRatio = (ratio: number) =>
    Math.max(0, Math.min(quarters.length - 1, Math.floor(ratio * quarters.length)));

  // Precompute ThemeRiver stacked bands for both the mini capsule sparkline & expandable full drawer
  const river = useMemo(() => {
    const weights = topics.map((t) =>
      t.series.map((s) => (share ? s.share : s.weight)),
    );
    const totals = quarters.map((_, i) =>
      weights.reduce((acc, w) => acc + (w[i] || 0), 0),
    );
    const maxTot = Math.max(1e-6, ...totals);
    const scale = 86 / maxTot;
    let y = totals.map((v) => 48 - (scale * v) / 2);
    const xOf = (i: number) => ((i + 0.5) * 1000) / Math.max(1, quarters.length);
    const bands = topics.map((t, k) => {
      const top = y.map((v, i) => `${xOf(i).toFixed(1)},${v.toFixed(1)}`);
      y = y.map((v, i) => v + scale * (weights[k][i] || 0));
      const bot = y
        .map((v, i) => `${xOf(i).toFixed(1)},${v.toFixed(1)}`)
        .reverse();
      return {
        topic: t.topic,
        label: t.label,
        color: ink(t.topic),
        d: `M${top.join("L")}L${bot.join("L")}Z`,
      };
    });
    // Also a sleek 3-line summary sparkline for the compact capsule
    const sumLine = totals
      .map((v, i) => `${xOf(i).toFixed(1)},${(38 - (v / maxTot) * 30).toFixed(1)}`)
      .join(" ");
    return { bands, sumLine, xOf };
  }, [topics, quarters, share, colors]);

  const activeX0 = (range[0] * 1000) / Math.max(1, quarters.length);
  const activeW =
    ((range[1] - range[0] + 1) * 1000) / Math.max(1, quarters.length);

  const shortEv: Record<string, string> = {
    "2016-11-08": "2016大选",
    "2020-05-25": "⚡弗洛伊德",
    "2020-11-03": "2020大选",
  };

  return (
    <div
      className={"obsTimelineWrap" + (inspectorOpen ? " withInsp" : "")}
      aria-label="时间相空间控制坞"
    >
      {/* Expandable Floating Frosted-Glass Full 13-Topic ThemeRiver Drawer */}
      {drawerOpen && (
        <div className="obsRiverDrawer" role="region" aria-label="13 主题河流展开视图">
          <div className="obsRiverDrawerHead">
            <strong>主题河流 · 13 主题季度演化</strong>
            <button
              type="button"
              className="obsDrawerPill"
              onClick={onToggleShare}
            >
              {share ? "季度占比" : "季度权重和"} ⇄
            </button>
            <span className="obsDrawerHint">
              拖选季度区间联动全景星云 · 点击色带聚焦主题
            </span>
            <button
              type="button"
              className="obsCloseBtn"
              aria-label="收起主题河流抽屉"
              onClick={() => setDrawerOpen(false)}
            >
              ×
            </button>
          </div>
          <svg
            viewBox="0 0 1000 112"
            preserveAspectRatio="none"
            className="obsRiverSvg"
            onPointerDown={(e) => {
              dragStart.current = qFromRatio(
                (e.clientX - e.currentTarget.getBoundingClientRect().left) /
                  e.currentTarget.clientWidth,
              );
              e.currentTarget.setPointerCapture(e.pointerId);
            }}
            onPointerUp={(e) => {
              const a = dragStart.current;
              const b = qFromRatio(
                (e.clientX - e.currentTarget.getBoundingClientRect().left) /
                  e.currentTarget.clientWidth,
              );
              dragStart.current = -1;
              if (a < 0) return;
              if (a !== b) {
                setPlaying(false);
                onFocusEvent("");
                onRange([Math.min(a, b), Math.max(a, b)]);
              }
            }}
          >
            {river.bands.map((b) => (
              <path
                key={b.topic}
                d={b.d}
                fill={b.color}
                opacity={!topic || topic === b.topic ? 0.86 : 0.16}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectTopic(topic === b.topic ? "" : b.topic);
                }}
              >
                <title>{b.label}</title>
              </path>
            ))}
            <rect
              x={activeX0}
              y={0}
              width={activeW}
              height={96}
              fill="var(--obs-brush-fill, rgba(56, 189, 248, 0.10))"
              stroke="var(--obs-lib, #38bdf8)"
              strokeWidth="1.5"
              pointerEvents="none"
            />
            {quarters.map((name, i) =>
              name.endsWith("Q1") ? (
                <text
                  key={name}
                  x={i === 0 ? 4 : river.xOf(i)}
                  y={109}
                  fill="var(--obs-ink-muted, #8ba6c9)"
                  fontSize="11"
                  textAnchor={i === 0 ? "start" : "middle"}
                >
                  {name.slice(0, 4)}
                </text>
              ) : null,
            )}
          </svg>
        </div>
      )}

      {/* Sleek Floating Bottom Capsule Scrubber */}
      <div className="obsCapsuleDock">
        <button
          type="button"
          className={"obsPlayBtn" + (playing ? " isPlaying" : "")}
          title={playing ? "暂停季度回放" : "播放季度语义演进"}
          aria-label={playing ? "暂停" : "播放"}
          onClick={() => {
            if (!playing) {
              onFocusEvent("");
              if (isFull) onRange([0, Math.min(3, quarters.length - 1)]);
            }
            setPlaying((p) => !p);
          }}
        >
          {playing ? "❚❚" : "▶"}
        </button>

        <div className="obsTlReadout">
          <span className="obsTlQ">
            {event
              ? events.find((e) => e[0] === event)?.[1] ?? event
              : `${quarters[range[0]]} – ${quarters[range[1]]}`}
          </span>
          <span className="obsTlSub">
            {event
              ? "±28 天事件窗口"
              : isFull
                ? `${quarters.length} 季度全期 · 拖选刷选`
                : `已选 ${range[1] - range[0] + 1} 个季度`}
          </span>
        </div>

        {/* Interactive Mini ThemeRiver Brush Track */}
        <div className="obsMiniTrack" title="水平拖动刷选季度区间">
          <svg
            viewBox="0 0 1000 44"
            preserveAspectRatio="none"
            onPointerDown={(e) => {
              dragStart.current = qFromRatio(
                (e.clientX - e.currentTarget.getBoundingClientRect().left) /
                  e.currentTarget.clientWidth,
              );
              e.currentTarget.setPointerCapture(e.pointerId);
            }}
            onPointerUp={(e) => {
              const a = dragStart.current;
              const b = qFromRatio(
                (e.clientX - e.currentTarget.getBoundingClientRect().left) /
                  e.currentTarget.clientWidth,
              );
              dragStart.current = -1;
              if (a < 0) return;
              setPlaying(false);
              onFocusEvent("");
              if (a === b) {
                onRange([Math.max(0, a - 1), Math.min(quarters.length - 1, a + 2)]);
              } else {
                onRange([Math.min(a, b), Math.max(a, b)]);
              }
            }}
          >
            <defs>
              <linearGradient id="obsSparkFill" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.42" />
                <stop offset="50%" stopColor="#2dd4bf" stopOpacity="0.46" />
                <stop offset="100%" stopColor="#fb7185" stopOpacity="0.52" />
              </linearGradient>
            </defs>
            <g transform="scale(1, 0.42) translate(0, 6)">
              {river.bands.map((b) => (
                <path
                  key={b.topic}
                  d={b.d}
                  fill={b.color}
                  opacity={!topic || topic === b.topic ? 0.56 : 0.14}
                />
              ))}
            </g>
            <polyline
              points={river.sumLine}
              fill="none"
              stroke="url(#obsSparkFill)"
              strokeWidth="2.2"
              pointerEvents="none"
            />
            <rect
              x={activeX0}
              y={1}
              width={activeW}
              height={42}
              rx={5}
              fill="var(--obs-brush-fill, rgba(56, 189, 248, 0.14))"
              stroke="var(--obs-lib, #38bdf8)"
              strokeWidth="2"
              pointerEvents="none"
            />
          </svg>
        </div>

        {/* Inline Quick Event Focus Chips */}
        <div className="obsQuickEvents">
          {events.map(([id, name]) => (
            <button
              key={id}
              type="button"
              className={"obsEvPill" + (event === id ? " on" : "")}
              aria-pressed={event===id} title={event===id ? "再次点击恢复全期全景" : `原位聚焦 ${name}`}
              onClick={() => {
                setPlaying(false);
                if (event === id) onToggleEventOff();
                else onFocusEvent(id);
              }}
            >
              {shortEv[id] ?? name}
            </button>
          ))}
        </div>

        <button
          type="button"
          className={"obsDockPill" + (drawerOpen ? " on" : "")}
          title="展开/收起完整 13 主题河流图"
          onClick={() => setDrawerOpen((v) => !v)}
        >
          ⤢ 河流
        </button>

        {!isFull && (
          <button
            type="button"
            className="obsDockPill"
            title="恢复全时段"
            onClick={() => {
              setPlaying(false);
              onFocusEvent("");
              onRange([0, quarters.length - 1]);
            }}
          >
            全期
          </button>
        )}

        <div className="obsZoomPill">
          <button
            type="button"
            className="obsZoomBtn"
            aria-label="平滑缩小"
            onClick={() => onZoom(0.78)}
          >
            −
          </button>
          <span>{(zoomPct / 100).toFixed(1)}×</span>
          <button
            type="button"
            className="obsZoomBtn"
            aria-label="平滑放大"
            onClick={() => onZoom(1.28)}
          >
            +
          </button>
        </div>
      </div>
    </div>
  );
}
