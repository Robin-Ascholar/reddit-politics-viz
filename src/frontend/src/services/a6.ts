export const kinds = {
  topic_highweight_example: "主题高分",
  term_occurrence_example: "词项出现",
  event_window_example: "事件窗口",
  topic_pair_highweight_example: "议题对",
};
export type Query = {
  index?: boolean;
  g?: string;
  start?: string;
  end?: string;
  topic?: string;
  kind?: keyof typeof kinds;
  event?: string;
  term?: string;
  text?: string;
  hash?: string;
};
export type Entry = {
  share_id: string;
  body_hash: string;
  date_utc: string;
  g: string;
  source: string;
  url: string;
  topics: string;
  sentiment?: string;
  evidence_id?: string;
  evidence_type?: keyof typeof kinds;
  topic_id?: string;
  term?: string;
  event_id?: string;
  excerpt?: string;
  selection_rule?: string;
  caveat?: string;
  pair_a?: string;
  pair_b?: string;
  phase?: string;
  is_test?: boolean;
  default_visible?: boolean;
};
type Shard = {
  path: string;
  shard_key: string;
  row_count: number;
  date_min: string;
  date_max: string;
  g: string;
};

export function matches(r: Entry, q: Query) {
  if (
    r.is_test === true ||
    r.default_visible === false ||
    (q.index && (r.is_test !== false || r.default_visible !== true))
  )
    return false;
  if (
    (q.g && r.g !== q.g) ||
    (q.start && r.date_utc < q.start) ||
    (q.end && r.date_utc >= q.end)
  )
    return false;
  if (
    (q.kind && r.evidence_type !== q.kind) ||
    (q.event && r.event_id !== q.event) ||
    (q.hash && r.body_hash !== q.hash)
  )
    return false;
  if (q.term && r.term?.toLowerCase() !== q.term.trim().toLowerCase())
    return false;
  if (
    q.topic &&
    !(
      q.index ? (r.topics || "").split(/\s+/) : [r.topic_id, r.pair_a, r.pair_b]
    ).includes(q.topic)
  )
    return false;
  const text = q.text?.trim().toLowerCase();
  return (
    !text ||
    [
      r.share_id,
      r.body_hash,
      r.source,
      r.url,
      r.evidence_id,
      r.excerpt,
      r.term,
    ].some((s) => s?.toLowerCase().includes(text))
  );
}

export function relevant(s: Shard, q: Query) {
  return (
    (!q.g || q.g === s.g) &&
    (!q.start || s.date_max >= q.start) &&
    (!q.end || s.date_min < q.end)
  );
}
export function webUrl(url: string) {
  try {
    const u = new URL(url);
    return ["http:", "https:"].includes(u.protocol) ? u.href : undefined;
  } catch {
    return undefined;
  }
}
export async function decode(bytes: ArrayBuffer) {
  const b = new Uint8Array(bytes);
  if (b[0] !== 31 || b[1] !== 139)
    return JSON.parse(new TextDecoder().decode(b));
  if (typeof DecompressionStream === "undefined")
    throw Error("请使用支持 gzip 解压的新版浏览器");
  return new Response(
    new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip")),
  ).json();
}
// 预选摘录是静态文件（1,222 行），V1 时间线联动预览会在滑块拖动时反复筛选。
// 这里缓存一次校验后的记录，避免每次拖动都重新下载、解析 2.3 MB JSON。
let evidenceCache: Promise<Entry[]> | null = null;

export function loadEvidenceRecords(): Promise<Entry[]> {
  if (evidenceCache) return evidenceCache;
  evidenceCache = fetch(import.meta.env.BASE_URL + "data/a6_evidence.json")
    .then(async (res) => {
      if (!res.ok) throw Error("a6_evidence.json 加载失败 " + res.status);
      const file = await res.json();
      if (
        file.meta.all_rows_nontest !== true ||
        file.meta.test_isolation.test_rows_included !== 0 ||
        file.records.length !== 1222
      )
        throw Error("摘录版本或隔离标识不符");
      return file.records as Entry[];
    })
    .catch((error) => {
      evidenceCache = null;
      throw error;
    });
  return evidenceCache;
}

export async function searchA6(
  q: Query,
  signal: AbortSignal,
  progress: (s: string, completed: number) => void,
) {
  if (q.start && q.end && q.start >= q.end) throw Error("结束日须晚于起始日");
  const read = async (path: string) => {
    const res = await fetch(import.meta.env.BASE_URL + "data/" + path, {
      signal,
    });
    if (!res.ok) throw Error(path + " 加载失败 " + res.status);
    return res;
  };
  if (!q.index) {
    const records = await loadEvidenceRecords();
    signal.throwIfAborted();
    return records.filter((r) => matches(r, q));
  }
  const manifest = await (await read("a6_share_index_manifest.json")).json();
  const shards: Shard[] = manifest.shards;
  if (
    manifest.meta.test_isolation.test_rows_included !== 0 ||
    shards.length !== 104 ||
    new Set(shards.map((s) => s.shard_key)).size !== 104 ||
    shards.reduce((a, s) => a + s.row_count, 0) !== 220162
  )
    throw Error("分享索引清单不完整");
  const selected = shards.filter((s) => relevant(s, q));
  const results: Entry[] = [];
  for (const [i, s] of selected.entries()) {
    signal.throwIfAborted();
    progress(
      "读取分享索引 " + (i + 1) + " / " + selected.length + " · " + s.shard_key,
      Math.floor((i * 100) / selected.length),
    );
    if (!/^a6_index\/\d{4}Q[1-4]_[CL]\.json\.gz$/.test(s.path))
      throw Error("分片路径异常");
    const f = await decode(await (await read(s.path)).arrayBuffer());
    signal.throwIfAborted();
    if (
      f.meta.shard_key !== s.shard_key ||
      f.meta.test_rows_included !== 0 ||
      f.records.length !== s.row_count
    )
      throw Error(s.shard_key + " 分片校验失败");
    for (const r of f.records as Entry[]) {
      if (r.g !== s.g || r.is_test !== false || r.default_visible !== true)
        throw Error("分片含不可展示记录");
      if (matches(r, q)) {
        const {
          share_id,
          body_hash,
          date_utc,
          g,
          source,
          url,
          topics,
          sentiment,
        } = r;
        results.push({
          share_id,
          body_hash,
          date_utc,
          g,
          source,
          url,
          topics,
          sentiment,
        });
      }
    }
  }
  return results;
}

export function csvRow(r: Entry) {
  return [
    r.share_id,
    r.body_hash,
    r.date_utc,
    r.g,
    r.source,
    r.url,
    r.topics,
    r.sentiment,
    r.evidence_id,
    r.evidence_type,
    r.topic_id,
    r.pair_a,
    r.pair_b,
    r.term,
    r.event_id,
    r.phase,
    r.excerpt,
    r.selection_rule,
    r.caveat,
  ].map((x) => x ?? "");
}
export const headers =
  "share_id body_hash date_utc g source url topics sentiment evidence_id evidence_type topic_id pair_a pair_b term event_id phase excerpt selection_rule caveat".split(
    " ",
  );

export const topicNames: Record<string, string> = {
  T01: "经济与环境政策",
  T02: "社会与教育",
  T03: "国会与政治资金",
  T04: "外交与移民",
  T05: "公共安全",
  T06: "选举与民调",
  T07: "特朗普与拜登",
  T08: "医疗与公共卫生",
  T09: "社会价值观",
  T10: "俄罗斯干预选举调查",
  T11: "司法与法律",
  T12: "克林顿与桑德斯",
  T13: "罗姆尼",
};

export function topicTags(row: Entry) {
  return [
    ...new Set(
      [
        row.topic_id,
        row.pair_a,
        row.pair_b,
        ...(row.topics || "").split(/\s+/),
      ].filter((id): id is string => !!id),
    ),
  ];
}

export function highlightedParts(text: string, term?: string) {
  if (!term?.trim()) return [text];
  const escaped = term.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return text.split(
    new RegExp("(?<![a-z0-9_])(" + escaped + ")(?![a-z0-9_])", "gi"),
  );
}
