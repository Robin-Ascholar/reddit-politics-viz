import type { RefObject } from "react";

export type LensPoint = {
  primaryTopic: string;
  sentiment?: string;
  shareByGroup: { liberal: number; conservative: number };
};

export type LensTerm = {
  w: string;
  score: number;
};

export type SubRegionLensProps = {
  lensRef?: RefObject<HTMLDivElement>;
  title: string;
  subtitle: string;
  badgeText?: string;
  points: LensPoint[];
  topics: { topic: string; label: string }[];
  libTerms: LensTerm[];
  conTerms: LensTerm[];
  eventCTA?: {
    label: string;
    summary: string;
    onEnter: () => void;
  };
  onSelectTerm: (term: string) => void;
  onCompareWords: () => void;
  onViewExcerpts: () => void;
  onClose: () => void;
};

export default function SubRegionLens({
  lensRef,
  title,
  subtitle,
  badgeText,
  points,
  topics,
  libTerms,
  conTerms,
  eventCTA,
  onSelectTerm,
  onCompareWords,
  onViewExcerpts,
  onClose,
}: SubRegionLensProps) {
  const n = points.length;
  let libCnt = 0;
  let conCnt = 0;
  let posCnt = 0;
  let negCnt = 0;
  let libPos = 0;
  let libNeg = 0;
  let conPos = 0;
  let conNeg = 0;
  const topicCounts = new Map<string, number>();

  for (const p of points) {
    const isL = p.shareByGroup.liberal > 0;
    const isC = p.shareByGroup.conservative > 0;
    if (isL) libCnt++;
    if (isC) conCnt++;
    if (p.sentiment === "positive") {
      posCnt++;
      if (isL) libPos++;
      if (isC) conPos++;
    } else if (p.sentiment === "negative") {
      negCnt++;
      if (isL) libNeg++;
      if (isC) conNeg++;
    }
    topicCounts.set(p.primaryTopic, (topicCounts.get(p.primaryTopic) || 0) + 1);
  }

  const libPct = libCnt + conCnt > 0 ? ((100 * libCnt) / (libCnt + conCnt)).toFixed(1) : "0.0";
  const posPct = n > 0 ? ((100 * posCnt) / n).toFixed(1) : "0.0";
  const negPct = n > 0 ? ((100 * negCnt) / n).toFixed(1) : "0.0";

  // Smooth KDE posterior peak heights driven by local Liberal & Conservative sentiment ratios
  const lPosRate = libCnt > 0 ? libPos / libCnt : posCnt / (n || 1);
  const cNegRate = conCnt > 0 ? conNeg / conCnt : negCnt / (n || 1);
  const lNegRate = libCnt > 0 ? libNeg / libCnt : negCnt / (n || 1);
  const cPosRate = conCnt > 0 ? conPos / conCnt : posCnt / (n || 1);

  const lPeakY = Math.max(8, Math.min(36, 40 - (14 + lPosRate * 28)));
  const lLeftY = Math.max(12, Math.min(38, 41 - (10 + lNegRate * 24)));
  const cPeakY = Math.max(8, Math.min(36, 40 - (14 + cNegRate * 28)));
  const cRightY = Math.max(12, Math.min(38, 41 - (10 + cPosRate * 24)));

  const topTopics = [...topicCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3);

  const maxTerm = Math.max(
    0.01,
    ...libTerms.map((x) => x.score),
    ...conTerms.map((x) => x.score),
  );

  return (
    <div className="subLens" ref={lensRef} role="region" aria-label="原位局部语义镜头">
      <div className="subLensHead">
        <div>
          <div className="subLensTitle">SUB-REGION LENS · {title}</div>
          <div className="subLensSub">{subtitle}</div>
        </div>
        <button
          className="subLensClose"
          type="button"
          onClick={onClose}
          title="关闭局部镜头"
          aria-label="关闭局部镜头"
        >
          ×
        </button>
      </div>

      <div className="subLensKpis">
        <div className="subLensKpi">
          <span>自由派占比</span>
          <strong className="isLib">{libPct}%</strong>
        </div>
        <div className="subLensKpi">
          <span>正面用词</span>
          <strong className="isPos">{posPct}%</strong>
        </div>
        <div className="subLensKpi">
          <span>负面用词</span>
          <strong className="isNeg">{negPct}%</strong>
        </div>
      </div>

      <div className="subLensKde">
        <div className="subLensKdeHead">
          <span>局部情感后验密度 (KDE)</span>
          {badgeText && <em>{badgeText}</em>}
        </div>
        <svg viewBox="0 0 264 46" aria-hidden="true">
          <defs>
            <linearGradient id="atlasLensL" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--obs-lib, #38bdf8)" stopOpacity="0.44" />
              <stop offset="100%" stopColor="var(--obs-lib, #38bdf8)" stopOpacity="0.02" />
            </linearGradient>
            <linearGradient id="atlasLensC" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--obs-con, #fb7185)" stopOpacity="0.42" />
              <stop offset="100%" stopColor="var(--obs-con, #fb7185)" stopOpacity="0.02" />
            </linearGradient>
          </defs>
          <line x1="0" y1="42" x2="264" y2="42" stroke="var(--obs-svg-grid, rgba(148,163,184,0.2))" strokeWidth="1" />
          <line x1="132" y1="4" x2="132" y2="42" stroke="var(--obs-svg-grid, rgba(148,163,184,0.16))" strokeDasharray="3 3" />
          <path
            d={`M 0 42 C 36 42, 54 ${cPeakY}, 94 ${cPeakY} C 138 ${cPeakY}, 168 ${cRightY}, 264 42 Z`}
            fill="url(#atlasLensC)"
            stroke="var(--obs-con, #fb7185)"
            strokeWidth="1.65"
          />
          <path
            d={`M 0 42 C 62 ${lLeftY}, 122 ${lPeakY}, 172 ${lPeakY} C 212 ${lPeakY}, 230 39, 264 42 Z`}
            fill="url(#atlasLensL)"
            stroke="var(--obs-lib, #38bdf8)"
            strokeWidth="1.65"
          />
        </svg>
      </div>

      {(libTerms.length > 0 || conTerms.length > 0) && (
        <div className="subLensTerms">
          <div>
            <span className="subLensTermHead isLib">◀ 自由派 L 特征词</span>
            {libTerms.slice(0, 3).map((item) => (
              <button
                key={item.w}
                type="button"
                className="subLensTermRow"
                onClick={() => onSelectTerm(item.w)}
                title={`点击在用词与情感中查看 ${item.w}`}
              >
                <b>{item.w}</b>
                <span className="subLensBar">
                  <i
                    className="isLib"
                    style={{ width: `${Math.max(16, (item.score / maxTerm) * 100)}%` }}
                  />
                </span>
              </button>
            ))}
          </div>
          <div>
            <span className="subLensTermHead isNeg">保守派 C 特征词 ▶</span>
            {conTerms.slice(0, 3).map((item) => (
              <button
                key={item.w}
                type="button"
                className="subLensTermRow"
                onClick={() => onSelectTerm(item.w)}
                title={`点击在用词与情感中查看 ${item.w}`}
              >
                <b>{item.w}</b>
                <span className="subLensBar">
                  <i
                    className="isNeg"
                    style={{ width: `${Math.max(16, (item.score / maxTerm) * 100)}%` }}
                  />
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {topTopics.length > 0 && (
        <div className="subLensTags">
          {topTopics.map(([tid, cnt]) => {
            const name = topics.find((t) => t.topic === tid)?.label ?? tid;
            return (
              <span key={tid}>
                {tid} {name} · {Math.round((cnt / (n || 1)) * 100)}%
              </span>
            );
          })}
        </div>
      )}

      {eventCTA && (
        <div className="subLensEventBox">
          <small>{eventCTA.summary}</small>
          <button
            type="button"
            className="subLensPrimaryBtn"
            onClick={eventCTA.onEnter}
          >
            {eventCTA.label}
          </button>
        </div>
      )}

      <div className="subLensActions">
        <button type="button" onClick={onCompareWords}>
          进入用词对比 →
        </button>
        <button type="button" onClick={onViewExcerpts}>
          核对摘录 →
        </button>
      </div>
    </div>
  );
}
