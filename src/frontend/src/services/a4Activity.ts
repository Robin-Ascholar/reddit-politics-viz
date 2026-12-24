// ========================================
// A4 正式活动量数据处理
// ========================================

export type ActivityGroup = "L" | "C";

export interface ActivityRecord {
  grain: string;
  period: string;

  period_start: string;
  period_end: string;

  g: ActivityGroup;

  n_shares: number;
  n_bodies: number;
  n_sources: number;

  n_valid_sentiment: number;

  rel_change_prev_pct: number | null;
  rel_change_allowed: boolean;

  status: string;
}

export interface ActivityFile {
  meta: {
    schema: string;
    contract_version: string;
    a6_version: string;
    source: string;
    row_count: number;
    main_period: string;
    content_time_valid: boolean;
  };

  records: ActivityRecord[];
}

export interface ActivityMonth {
  month: string;

  liberal: number | null;
  conservative: number | null;

  liberalStatus: string;
  conservativeStatus: string;
}

export interface ActivityPeriod {
  key: string;

  from: string;
  to: string;

  n: number;
  available: number;

  liberal: number | null;
  conservative: number | null;

  liberalStatus: string[];
  conservativeStatus: string[];
}


// ========================================
// 数据加载
// ========================================

let activityPromise:
  Promise<ActivityFile> | undefined;

export function loadActivity():
  Promise<ActivityFile> {

  if (!activityPromise) {
    const path =
      import.meta.env.BASE_URL +
      "data/a4_activity.json";

    activityPromise = fetch(path)
      .then(async response => {
        if (!response.ok) {
          throw new Error(
            `A4 活动量加载失败：${response.status}`,
          );
        }

        const result =
          await response.json() as ActivityFile;

        if (
          !Array.isArray(result.records) ||
          result.meta?.schema !==
            "reddit-politics-viz.a4-activity.v1"
        ) {
          throw new Error(
            "A4 活动量数据格式异常",
          );
        }

        return result;
      })
      .catch(error => {
        activityPromise = undefined;

        throw error;
      });
  }

  return activityPromise;
}


// ========================================
// 生成连续的月份时间轴
// ========================================

export function buildMonths(
  records: ActivityRecord[],
): ActivityMonth[] {

  const rows = records.filter(
    row => row.grain === "month",
  );

  if (rows.length === 0) {
    return [];
  }

  const lookup =
    new Map<string, ActivityRecord>();

  const periods: string[] = [];

  for (const row of rows) {
    const month =
      row.period.slice(0, 7);

    const key = month + "_" + row.g;

    if (lookup.has(key)) {
      throw new Error(
        "发现重复月份：" + key,
      );
    }

    lookup.set(key, row);

    periods.push(month);
  }

  periods.sort();

  const first = periods[0];

  const last =
    periods[periods.length - 1];

  const current = new Date(
    first + "-01T00:00:00Z",
  );

  const end = new Date(
    last + "-01T00:00:00Z",
  );

  const result: ActivityMonth[] = [];

  while (current <= end) {
    const month = current
      .toISOString()
      .slice(0, 7);

    const liberal =
      lookup.get(month + "_L");

    const conservative =
      lookup.get(month + "_C");

    result.push({
      month,

      liberal:
        liberal?.n_shares ?? null,

      conservative:
        conservative?.n_shares ?? null,

      liberalStatus:
        liberal?.status ?? "missing",

      conservativeStatus:
        conservative?.status ?? "missing",
    });

    current.setUTCMonth(
      current.getUTCMonth() + 1,
    );
  }

  return result;
}


// ========================================
// 月度与年度聚合
// ========================================

export function aggregateActivity(
  months: ActivityMonth[],
  start: number,
  end: number,
  annual: boolean,
): ActivityPeriod[] {

  const result: ActivityPeriod[] = [];

  const selected = months.slice(
    start,
    end + 1,
  );

  for (const item of selected) {
    const key = annual
      ? item.month.slice(0, 4)
      : item.month;

    if (result.at(-1)?.key !== key) {
      result.push({
        key,

        from: item.month,
        to: item.month,

        n: 0,
        available: 0,

        liberal: null,
        conservative: null,

        liberalStatus: [],
        conservativeStatus: [],
      });
    }

    const row =
      result[result.length - 1];

    row.n++;

    row.to = item.month;

    if (
      item.liberal !== null &&
      item.conservative !== null
    ) {
      row.available++;
    }

    if (item.liberal !== null) {
      row.liberal =
        (row.liberal ?? 0) +
        item.liberal;
    }

    if (item.conservative !== null) {
      row.conservative =
        (row.conservative ?? 0) +
        item.conservative;
    }

    if (
      !row.liberalStatus.includes(
        item.liberalStatus,
      )
    ) {
      row.liberalStatus.push(
        item.liberalStatus,
      );
    }

    if (
      !row.conservativeStatus.includes(
        item.conservativeStatus,
      )
    ) {
      row.conservativeStatus.push(
        item.conservativeStatus,
      );
    }
  }

  return result;
}


// ========================================
// 数据支持状态
// ========================================

export function activityStatus(
  status: string,
): string {

  const labels: Record<string, string> = {
    primary: "主要分析期",

    event_ok: "满足事件分析条件",

    exploratory: "探索性数据",

    insufficient: "样本支持不足",

    missing: "暂无数据",
  };

  return labels[status] ?? status;
}


// ========================================
// 顶部统计卡片
// ========================================

export function activitySummary(
  rows: ActivityPeriod[],
) {
  let liberal = 0;
  let conservative = 0;

  let available = 0;
  let totalMonths = 0;

  let hasLiberal = false;
  let hasConservative = false;

  for (const row of rows) {
    if (row.liberal !== null) {
      liberal += row.liberal;
      hasLiberal = true;
    }

    if (row.conservative !== null) {
      conservative += row.conservative;
      hasConservative = true;
    }

    available += row.available;
    totalMonths += row.n;
  }

  return {
    liberal:
      hasLiberal ? liberal : null,

    conservative:
      hasConservative
        ? conservative
        : null,

    total:
      hasLiberal || hasConservative
        ? liberal + conservative
        : null,

    available,

    totalMonths,

    missing:
      totalMonths - available,
  };
}


// ========================================
// 趋势显示值计算
// ========================================

export function activityValues(
  rows: ActivityPeriod[],

  group: "liberal" | "conservative",

  mode: "count" | "normalized" | "share",
): (number | null)[] {

  const maximum = Math.max(
    0,
    ...rows.map(
      row => row[group] ?? 0,
    ),
  );

  return rows.map(row => {
    const value = row[group];

    if (value === null) {
      return null;
    }

    if (mode === "count") {
      return value;
    }

    if (mode === "normalized") {
      return maximum > 0
        ? Number(
            (
              value * 100 / maximum
            ).toFixed(2),
          )
        : null;
    }

    if (
      row.liberal === null ||
      row.conservative === null
    ) {
      return null;
    }

    const total =
      row.liberal + row.conservative;

    return total > 0
      ? Number(
          (
            value * 100 / total
          ).toFixed(2),
        )
      : null;
  });
}