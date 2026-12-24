export type Group = "L" | "C";
type Cell = {
  grain: string;
  period: string;
  g: Group;
  topic_id: string;
  topic_label: string;
  n_shares: number;
  share: number | null;
  status: string;
  topic_support: string;
  n_topic_hits: number;
  ci_low: number | null;
  ci_high: number | null;
};
type FileData = {
  meta: {
    scope: string;
    main_period: string;
    test_isolation: { test_rows_included: number };
  };
  records: Cell[];
};

export function parseTopics(file: FileData) {
  const { meta, records } = file;
  if (meta.scope !== "A4_time_series_nontest" ||
      meta.test_isolation.test_rows_included !== 0 ||
      meta.main_period !== "2011Q2-2021Q2") {
    throw new Error("A4 主题统计口径已变化，请核对数据版本");
  }
  const map = new Map<string, Cell>();
  for (const c of records) {
    if (c.grain !== "quarter") continue;
    const key = [c.period, c.g, c.topic_id].join("/");
    if (map.has(key)) throw new Error("季度主题重复 " + key);
    map.set(key, c);
  }
  const names: string[] = [];
  const rows = Array.from({ length: 41 }, (_, i) => {
    const year = 2011 + Math.floor((i + 1) / 4);
    const k = (i + 1) % 4;
    const q = year + "Q" + (k + 1);
    const months = [1, 2, 3].map(m =>
      year + "-" + String(k * 3 + m).padStart(2, "0"));
    function group(g: Group) {
      const cells = Array.from({ length: 13 }, (_, j) => {
        const id = "T" + String(j + 1).padStart(2, "0");
        const c = map.get([q, g, id].join("/"));
        if (!c) throw new Error("季度主题缺失 " + q + g + id);
        names[j] = id + " " + c.topic_label;
        return c;
      });
      const n = cells[0].n_shares;
      const values = cells.map(c => {
        if (n < 30 || c.status === "insufficient" || c.n_shares !== n ||
            c.share == null || !Number.isFinite(c.share) || c.share < 0 || c.share > 1) {
          throw new Error(q + " " + g + " 样本不足或主题份额不可用");
        }
        return c.share;
      });
      if (Math.abs(values.reduce((a,b) => a+b, 0) - 1) > 1e-6)
        throw new Error(q + " 主题份额合计异常");
      return { n, cells, values };
    }
    const l = group("L"), c = group("C");
    return { q, months, nL: l.n, nC: c.n, L: l.values, C: c.values,
      cells: { L: l.cells, C: c.cells } };
  });
  return { rows, names };
}

export type Topics = ReturnType<typeof parseTopics>;
export type Row = Topics["rows"][number];

export function quarters(data: Topics, months: string[]) {
  const selected = new Set(months);
  return data.rows.filter(r => r.months.every(m => selected.has(m)));
}

export function low(c: Cell) {
  return c.topic_support === "low_topic_hits";
}

export function detail(c: Cell) {
  const pct = (n: number) => (n * 100).toFixed(2) + "%";
  const share = c.share == null ? "暂无数据" :
    low(c) && c.share === 0 ? "低支持，原始值为零" : pct(c.share);
  const ci = c.ci_low == null || c.ci_high == null ? "区间不可用" :
    "置信区间 " + pct(c.ci_low) + " – " + pct(c.ci_high);
  return share + " · " + ci + "\n分享 " + c.n_shares +
    " 条 · 主题命中 " + c.n_topic_hits + " 条" +
    (low(c) ? "（低支持）" : "") +
    (c.n_shares < 200 ? " · 未达主口径样本量" : "");
}

export async function loadTopics(signal: AbortSignal) {
  const res = await fetch(import.meta.env.BASE_URL + "data/a4_topic_series.json", { signal });
  if (!res.ok) throw new Error("主题数据加载失败 HTTP " + res.status);
  return parseTopics(await res.json());
}
