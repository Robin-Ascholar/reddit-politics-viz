export const widths = [7, 14, 28, 56];
export const groups = ["L", "C"] as const;
export type Group = (typeof groups)[number];
export const names = { L: "自由派", C: "保守派" };
export const statusText = {
  primary: "主口径",
  event_ok: "事件窗口可用",
  exploratory: "探索性",
  insufficient: "样本不足",
};
type Status = keyof typeof statusText;
type EventRow = {
  event_id: string;
  label: string;
  role: "primary" | "background" | "alternate";
};
type WindowRow = {
  event_id: string;
  width_days: number;
  period: "pre" | "post";
  window_start_utc: string;
  window_end_utc: string;
  nC: number;
  nL: number;
  status: Status;
};
export type Change = {
  event_id: string;
  width_days: number;
  g: Group;
  topic_id: string;
  topic_label: string;
  n_before: number;
  n_after: number;
  share_before: number;
  share_after: number;
  delta_pp: number;
  ci_low: number | null;
  ci_high: number | null;
  tier: "A" | "B" | "C";
  status: Status;
  q_BH: number | null;
  rel_allowed: boolean;
  rel_pct: number | null;
  pre_trend_flag: boolean;
};
type FileData = {
  meta: { scope: string; test_isolation: { test_rows_included: number } };
  events: EventRow[];
  windows: WindowRow[];
  topic_changes: Change[];
};
export function relative(c: Change) {
  return c.rel_allowed &&
    Math.min(c.n_before, c.n_after) >= 100 &&
    c.share_before >= 0.02 &&
    c.share_after > 0 &&
    Number.isFinite(c.rel_pct)
    ? c.rel_pct
    : null;
}
export function parseEvents(d: FileData) {
  if (
    d.meta.scope !== "A4_time_series_nontest" ||
    d.meta.test_isolation.test_rows_included !== 0
  )
    throw Error("A4 事件数据口径不符");
  const active = d.events.filter((e) => e.role !== "alternate");
  if (
    active.length !== 7 ||
    new Set(active.map((e) => e.event_id)).size !== 7 ||
    d.windows.length !== 56 ||
    d.topic_changes.length !== 182
  )
    throw Error("A4 事件版本或记录数量不符");
  const events = active.map(({ event_id: id, label, role }) => {
    const windows = widths.map((days) => {
      function find(period: "pre" | "post") {
        const matches = d.windows.filter(
          (w) =>
            w.event_id === id && w.width_days === days && w.period === period,
        );
        const w = matches[0];
        if (
          matches.length !== 1 ||
          (period === "pre" ? w.window_end_utc : w.window_start_utc) !== id ||
          Date.parse(w.window_end_utc) - Date.parse(w.window_start_utc) !==
            days * 86400000 ||
          ![w.nL, w.nC].every((n) => Number.isInteger(n) && n >= 0) ||
          !statusText[w.status]
        )
          throw Error(id + " 事件窗口异常");
        return w;
      }
      return { days, pre: find("pre"), post: find("post") };
    });
    const topics = d.topic_changes.filter(
      (c) => c.event_id === id && c.width_days === 28,
    );
    const base = windows.find((w) => w.days === 28)!;
    for (const g of groups) {
      const rows = topics.filter((c) => c.g === g);
      if (
        new Set(rows.map((c) => c.topic_id)).size !== 13 ||
        rows.some(
          (c) =>
            c.n_before !== base.pre[`n${g}`] ||
            c.n_after !== base.post[`n${g}`],
        )
      )
        throw Error(id + " 主题统计与窗口不一致");
    }
    return { id, name: label, month: id.slice(0, 7), role, windows, topics };
  });
  return { events, alternates: d.events.filter((e) => e.role === "alternate") };
}
export type EventData = ReturnType<typeof parseEvents>;
export type Pair = EventData["events"][number]["windows"][number];

export function counts(w: Pair, g: Group) {
  const before = w.pre[`n${g}`],
    after = w.post[`n${g}`];
  const valid = Math.min(before, after) >= 30;
  return {
    before,
    after,
    delta: valid ? after - before : null,
    rate: valid ? (100 * (after - before)) / before : null,
  };
}
export async function loadEvents(signal: AbortSignal) {
  const response = await fetch(
    import.meta.env.BASE_URL + "data/a4_event_stats.json",
    { signal },
  );
  if (!response.ok) throw Error("事件统计加载失败 HTTP " + response.status);
  return parseEvents(await response.json());
}
