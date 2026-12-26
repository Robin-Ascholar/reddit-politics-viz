import { useContext, useEffect, useMemo, useState } from "react";
import { Alert, Button, Segmented, Space, Spin, Tag } from "antd";

import { EvidenceContext } from "./EvidencePanel";
import {
  kinds,
  loadEvidenceRecords,
  type Entry,
} from "../services/a6";
import { evidenceInRange } from "../services/evidenceRange";

// ============================================================
// V1 时间线 → V6 文本证据 的常驻联动预览
// - 拖动月份滑块时，start / end 变化，本组件立即按日期重新筛选；
// - 只读取 A6 的 1,222 条预选摘录（非概率样本），不用于估计总体比例；
// - 「查看全部」与「检索全部分享」复用 V6 同一个 EvidencePanel 抽屉。
// ============================================================

type GroupFilter = "all" | "L" | "C";

const GROUP_LABEL: Record<string, string> = {
  L: "自由派",
  C: "保守派",
};

const PREVIEW_COUNT = 4;

function shortExcerpt(text: string, limit = 230): string {
  if (text.length <= limit) return text;
  const cut = text.slice(0, limit);
  const lastSpace = cut.lastIndexOf(" ");
  return (lastSpace > limit * 0.6 ? cut.slice(0, lastSpace) : cut) + "…";
}

export default function RangeEvidencePreview({
  start,
  end,
  rangeLabel,
}: {
  /** 起始日 UTC，含 */
  start: string;
  /** 结束日 UTC，不含 */
  end: string;
  rangeLabel: string;
}) {
  const openEvidence = useContext(EvidenceContext);
  const [rows, setRows] = useState<Entry[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [error, setError] = useState("");
  const [group, setGroup] = useState<GroupFilter>("all");

  useEffect(() => {
    let alive = true;
    setStatus("loading");
    loadEvidenceRecords()
      .then((records) => {
        if (!alive) return;
        setRows(records);
        setStatus("ready");
      })
      .catch((reason) => {
        if (!alive) return;
        setError(String(reason));
        setStatus("error");
      });
    return () => {
      alive = false;
    };
  }, []);

  const inRange = useMemo(
    () =>
      evidenceInRange(rows, start, end)
        .slice()
        .sort((a, b) =>
          (b.date_utc || "").localeCompare(a.date_utc || "") ||
          (a.evidence_id || "").localeCompare(b.evidence_id || ""),
        ),
    [rows, start, end],
  );

  const counts = useMemo(
    () => ({
      all: inRange.length,
      L: inRange.filter((r) => r.g === "L").length,
      C: inRange.filter((r) => r.g === "C").length,
    }),
    [inRange],
  );

  const filtered = useMemo(
    () => (group === "all" ? inRange : inRange.filter((r) => r.g === group)),
    [inRange, group],
  );
  // 「全部」时按自由派、保守派交错取最新记录，避免按日期倒序被单一一侧占满。
  const preview = useMemo(() => {
    if (group !== "all") return filtered.slice(0, PREVIEW_COUNT);
    const liberal = filtered.filter((r) => r.g === "L");
    const conservative = filtered.filter((r) => r.g === "C");
    const out: Entry[] = [];
    for (let i = 0; out.length < PREVIEW_COUNT; i++) {
      if (i < liberal.length) out.push(liberal[i]);
      if (out.length < PREVIEW_COUNT && i < conservative.length)
        out.push(conservative[i]);
      if (i >= liberal.length && i >= conservative.length) break;
    }
    return out;
  }, [filtered, group]);

  const query = {
    start,
    end,
    ...(group === "all" ? {} : { g: group }),
  };

  return (
    <section
      aria-label="V1 时间线联动的文本摘录预览"
      style={{
        margin: "4px 0 16px",
        border: "1px solid #d7e5f0",
        borderRadius: 10,
        padding: "12px 14px",
        background: "#fbfdff",
      }}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 8,
        }}
      >
        <Space wrap size={8}>
          <Tag color="green" style={{ marginInlineEnd: 0 }}>
            时间线联动
          </Tag>
          <strong>所选时段文本摘录</strong>
          <span style={{ color: "#086959", fontWeight: 600 }}>{rangeLabel}</span>
        </Space>
        {status === "ready" && (
          <span role="status" style={{ color: "#64748b", fontSize: 12 }}>
            A6 预选代表摘录 {counts.all} 条（非概率样本）
          </span>
        )}
      </div>

      <p
        style={{
          margin: "6px 0 8px",
          color: "#64748b",
          fontSize: 12,
          lineHeight: 1.8,
        }}
      >
        拖动上方月份滑块或点击事件按钮后，这里会自动更新为所选时段的原文摘录；
        点击摘录或下方按钮进入 V6 证据抽屉。
      </p>

      {status === "loading" && (
        <div role="status" style={{ padding: "10px 0", color: "#64748b" }}>
          <Spin size="small" /> 正在读取预选摘录…
        </div>
      )}

      {status === "error" && (
        <Alert
          type="error"
          showIcon
          message="预选摘录加载失败"
          description={error}
        />
      )}

      {status === "ready" && (
        <>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
            }}
          >
            <Segmented
              size="small"
              value={group}
              onChange={(value) => setGroup(value as GroupFilter)}
              options={[
                { label: "全部 " + counts.all, value: "all" },
                { label: "自由派 " + counts.L, value: "L" },
                { label: "保守派 " + counts.C, value: "C" },
              ]}
            />
            <span style={{ color: "#94a3b8", fontSize: 12 }}>
              组内按日期倒序 · 展示 {preview.length} / {filtered.length} 条
            </span>
          </div>

          {preview.length === 0 ? (
            <Alert
              type="info"
              showIcon
              style={{ marginTop: 10 }}
              message="当前所选时段没有匹配的预选摘录"
              description="A6 只预选少量代表例，没有摘录不代表该时段没有相关分享；可检索下方全部分享索引。"
            />
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns:
                  "repeat(auto-fit, minmax(min(100%, 250px), 1fr))",
                gap: 8,
                marginTop: 10,
              }}
            >
              {preview.map((r) => (
                <article
                  key={r.evidence_id || r.share_id}
                  style={{
                    minWidth: 0,
                    border: "1px solid #e5eaf0",
                    borderRadius: 8,
                    padding: "8px 10px",
                    background: "#ffffff",
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      flexWrap: "wrap",
                      alignItems: "center",
                      gap: 6,
                      fontSize: 12,
                    }}
                  >
                    <Tag
                      color={r.g === "L" ? "blue" : "red"}
                      style={{ marginInlineEnd: 0 }}
                    >
                      {GROUP_LABEL[r.g] ?? r.g}
                    </Tag>
                    <strong>{r.date_utc}</strong>
                    {r.evidence_type && (
                      <Tag style={{ marginInlineEnd: 0 }}>
                        {kinds[r.evidence_type]}
                      </Tag>
                    )}
                    {r.source && (
                      <span style={{ color: "#64748b" }}>{r.source}</span>
                    )}
                  </div>

                  {(r.term || r.topic_id || r.event_id) && (
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: 4,
                        marginTop: 6,
                      }}
                    >
                      {r.term && (
                        <Tag color="gold" style={{ marginInlineEnd: 0 }}>
                          词项 {r.term}
                        </Tag>
                      )}
                      {r.topic_id && (
                        <Tag color="cyan" style={{ marginInlineEnd: 0 }}>
                          {r.topic_id}
                        </Tag>
                      )}
                      {r.event_id && (
                        <Tag color="purple" style={{ marginInlineEnd: 0 }}>
                          {r.event_id}
                          {r.phase ? " · " + r.phase : ""}
                        </Tag>
                      )}
                    </div>
                  )}

                  <p
                    lang="en"
                    style={{
                      margin: "6px 0 4px",
                      color: "#334155",
                      fontSize: 13,
                      lineHeight: 1.7,
                    }}
                  >
                    {shortExcerpt(r.excerpt || "")}
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      openEvidence({
                        start,
                        end,
                        ...(r.g ? { g: r.g } : {}),
                        ...(r.term ? { term: r.term } : {}),
                        ...(r.evidence_type
                          ? { kind: r.evidence_type }
                          : {}),
                      })
                    }
                    style={{
                      border: 0,
                      padding: 0,
                      background: "transparent",
                      color: "#086959",
                      cursor: "pointer",
                      fontSize: 12,
                    }}
                  >
                    在证据抽屉中继续筛选 →
                  </button>
                </article>
              ))}
            </div>
          )}

          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 8,
              alignItems: "center",
              marginTop: 10,
            }}
          >
            <Button
              size="small"
              type="primary"
              onClick={() => openEvidence(query)}
            >
              查看该时段预选摘录（{filtered.length}）
            </Button>
            <Button
              size="small"
              onClick={() => openEvidence({ index: true, ...query })}
            >
              检索该时段全部分享索引
            </Button>
            <span style={{ color: "#94a3b8", fontSize: 12 }}>
              摘录为特定规则选例，不能用于估算总体比例；索引仅元数据。
            </span>
          </div>
        </>
      )}
    </section>
  );
}
