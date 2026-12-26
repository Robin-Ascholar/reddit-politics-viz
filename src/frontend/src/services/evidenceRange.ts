import type { Entry, Query } from "./a6";

// ============================================================
// V1 时间线 ↔ V6 文本证据 的纯函数规则
// - 没有自带日期的词项/主题摘录：继承 V1 当前所选月份；
// - 自带日期（事件前后窗、V1 所选月份按钮等）：保持原样，避免被滑块覆盖；
// - 日期一律按 UTC 半开区间 [start, end) 比较，与分享索引一致。
// ============================================================

export function withTimelineRange(
  query: Query,
  start: string,
  end: string,
): Query {
  const hasOwnRange = Boolean(query.start || query.end || query.event);
  return hasOwnRange ? query : { ...query, start, end };
}

export function evidenceInRange(
  records: Entry[],
  start: string,
  end: string,
): Entry[] {
  return records.filter(
    (r) =>
      (!r.date_utc || (r.date_utc >= start && r.date_utc < end)) &&
      r.is_test !== true &&
      r.default_visible !== false,
  );
}
