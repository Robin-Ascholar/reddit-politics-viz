// V5 跨阵营共同参与（2024 补充参考层）的纯逻辑适配。
// 输入来自分析端经逐条复核后的 cross_participation_2024.json；
// 前端不重算显著性，也不推断账号或个人的政治倾向。

export interface CrossParticipationData {
  schema_version: number;
  source: string;
  period_utc: string[];
  method: string;
  counting: string;
  /** 原始语料无父节点 ID，始终为 null：不可观测，不能当 0 */
  direct_replies: null;
  limitation: string;
  review: {
    source_id: string;
    source_role: string;
    period_utc: string[];
    period_end_exclusive: boolean;
    unit: string;
    relation: string;
    direct_replies: null;
    direct_replies_status: string;
    sample_status: string;
    annotation_method: string;
    independent_review: string;
    original_keyword_labels: null;
    community_ideology_status: string;
    summary: string;
  };
  classification: {
    status: string;
    included_directions: string[];
    included_communities: string[];
    included_count: number;
    candidate_count: number;
    unclassified_count: number;
    rule: string;
  };
  /** code -> 中文主题名 */
  topic_taxonomy: Record<string, string>;
  /** code -> 编码范围说明 */
  topic_definitions: Record<string, string>;
  /** community -> 候选方向（保守方向 / 自由派方向 / 左翼非两党 / 进步派候选 / 未分类） */
  labels: Record<string, string>;
  communities: CrossCommunityEvidence[];
  unique_shared_accounts: number;
  pairs: CrossParticipationPair[];
}

export interface CrossCommunityEvidence {
  community: string;
  candidate: string;
  confidence: string;
  evidence_2024: string;
  source: string;
  distinct_titles: number;
  trump_titles: number;
  harris_titles: number;
  review_status: string;
  /** 是否纳入两党方向跨阵营对照（仅 3 个高/中置信方向候选） */
  in_directional_comparison: boolean;
}

export interface CrossPairCommunityBreakdown {
  community: string;
  messages: number;
  accounts: number;
  title_matches: number;
  multi_label_messages: number;
  topics: Record<string, number>;
}

export interface CrossDailyRow {
  date: string;
  community: string;
  /** 主题代码，如 E、P、EM */
  topic: string;
  message_count: number;
}

export interface CrossParticipationPair {
  pair: string;
  a: string;
  b: string;
  /** 全期在两社区都发过消息的主样本账号数 */
  shared_accounts: number;
  jaccard: number;
  /** supported = 达到 A5 支持门槛；low_support = 低支持，仅供参考 */
  support: 'supported' | 'low_support' | string;
  /** 共同账号在两社区的合计消息数，不是回复数 */
  messages: number;
  title_matches: number;
  /** 含两个及以上主题代码的消息数 */
  multi_label_messages: number;
  /** 主题代码 -> 消息数；多标签可重复计入，每条每类最多一次 */
  topics: Record<string, number>;
  by_community: CrossPairCommunityBreakdown[];
  daily: CrossDailyRow[];
}

/** 固定的主题配色：同一代码在条形图与按日堆叠图中保持一致；O/U 用灰色，不抢主色 */
export const CROSS_TOPIC_COLORS: Record<string, string> = {
  E: '#5B8FF9',
  P: '#F6BD16',
  I: '#E8684A',
  M: '#5AD8A6',
  S: '#9270CA',
  F: '#6DC8EC',
  J: '#FF9D4D',
  V: '#FF6B81',
  O: '#9CA3AF',
  U: '#C2CAD6',
};

const FALLBACK_COLOR = '#8C8C8C';
/** 兜底类别：其他 O / 语境不足 U，均互斥且不与别的代码并用 */
export const RESIDUAL_TOPIC_CODES = new Set(['O', 'U']);

/**
 * 仅展示实际有共同账号的暂定跨阵营组合（本数据为 2 组）。
 * 达到支持门槛的在前，其后按共同账号数降序。
 */
export function getVisibleCrossPairs(
  data: CrossParticipationData | null | undefined,
): CrossParticipationPair[] {
  if (!data) return [];
  return data.pairs
    .filter((p) => p.shared_accounts > 0)
    .sort((x, y) => {
      const sx = x.support === 'supported' ? 1 : 0;
      const sy = y.support === 'supported' ? 1 : 0;
      return sy - sx || y.shared_accounts - x.shared_accounts;
    });
}

/** 默认选达到支持门槛且共同账号最多的那一对；没有则回退到共同账号最多的一对 */
export function selectDefaultCrossPair(
  data: CrossParticipationData | null | undefined,
): CrossParticipationPair | null {
  return getVisibleCrossPairs(data)[0] ?? null;
}

/** 纳入两党方向对照的 3 个社区证据 */
export function getIncludedEvidence(
  data: CrossParticipationData | null | undefined,
): CrossCommunityEvidence[] {
  return (data?.communities ?? [])
    .filter((c) => c.in_directional_comparison)
    .sort((a, b) => a.community.localeCompare(b.community));
}

/** 有方向线索但不纳入跨阵营对照的社区（socialism、progressive） */
export function getOtherCandidateEvidence(
  data: CrossParticipationData | null | undefined,
): CrossCommunityEvidence[] {
  return (data?.communities ?? []).filter(
    (c) => !c.in_directional_comparison && c.candidate !== '未分类',
  );
}

/** 未分类社区（不等于中立） */
export function getUnclassifiedEvidence(
  data: CrossParticipationData | null | undefined,
): CrossCommunityEvidence[] {
  return (data?.communities ?? []).filter((c) => c.candidate === '未分类');
}

function topicOrder(
  totals: Record<string, number>,
  taxonomy: Record<string, string>,
): string[] {
  return Object.keys(totals).sort((x, y) => {
    const rx = RESIDUAL_TOPIC_CODES.has(x);
    const ry = RESIDUAL_TOPIC_CODES.has(y);
    if (rx !== ry) return rx ? 1 : -1;
    return (
      (totals[y] ?? 0) - (totals[x] ?? 0) ||
      (taxonomy[x] ?? x).localeCompare(taxonomy[y] ?? y, 'zh-Hans-CN')
    );
  });
}

export interface CrossTopicBar {
  code: string;
  label: string;
  count: number;
  color: string;
  isResidual: boolean;
  /** 占该对全部消息的比例；多标签可叠加，不能据此加总为 100% */
  share: number;
}

/**
 * 条形图顺序：主题按命中数降序；兜底类别 O/U 固定排最后并用灰色区分。
 * `taxonomy` 来自 JSON 的 topic_taxonomy（code -> 中文主题名）。
 */
export function buildTopicBars(
  pair: CrossParticipationPair,
  taxonomy: Record<string, string>,
): CrossTopicBar[] {
  return topicOrder(pair.topics, taxonomy).map((code) => ({
    code,
    label: taxonomy[code] ?? code,
    count: pair.topics[code],
    color: CROSS_TOPIC_COLORS[code] ?? FALLBACK_COLOR,
    isResidual: RESIDUAL_TOPIC_CODES.has(code),
    share: pair.messages > 0 ? pair.topics[code] / pair.messages : 0,
  }));
}

export interface CrossPairSummary {
  messages: number;
  /** 全部主题代码的命中次数（含 O/U；多标签相加） */
  topicHits: number;
  /** 含两个及以上主题代码的消息数 */
  multiLabelMessages: number;
  /** 多标签带来的额外命中次数 = topicHits - messages */
  extraHits: number;
  titleMatches: number;
  /** 主题仅为 O（其他）或 U（语境不足）的兜底消息数（二者互斥） */
  residualMessages: number;
}

export function summarizeCrossPair(pair: CrossParticipationPair): CrossPairSummary {
  const topicHits = Object.values(pair.topics).reduce((sum, n) => sum + n, 0);
  return {
    messages: pair.messages,
    topicHits,
    multiLabelMessages: pair.multi_label_messages,
    extraHits: Math.max(topicHits - pair.messages, 0),
    titleMatches: pair.title_matches,
    residualMessages: (pair.topics.O ?? 0) + (pair.topics.U ?? 0),
  };
}

export type CrossCommunityFilter = 'all' | 'a' | 'b';

export interface CrossDailySeries {
  dates: string[];
  series: Array<{ code: string; label: string; color: string; data: number[] }>;
}

/**
 * 把 daily（date × community × topic code）聚合成按日堆叠条形图。
 * community 传 'all' 表示两个社区合计；传 'a'/'b' 表示只看一侧。
 * 只返回有数据的日期；没有行时返回空结构，由组件显示缺数据状态。
 */
export function buildDailySeries(
  pair: CrossParticipationPair,
  community: CrossCommunityFilter,
  taxonomy: Record<string, string>,
): CrossDailySeries {
  const targetCommunity =
    community === 'a' ? pair.a : community === 'b' ? pair.b : null;
  const rows = pair.daily.filter(
    (r) => targetCommunity === null || r.community === targetCommunity,
  );
  if (rows.length === 0) return { dates: [], series: [] };

  const dates = Array.from(new Set(rows.map((r) => r.date))).sort();
  const dateIndex = new Map(dates.map((d, i) => [d, i]));

  // 顺序与条形图一致：实质主题按总数降序，O/U 放最后；总数来自当前社区范围，
  // 避免某侧没有某主题时还画全零序列。
  const totals: Record<string, number> = {};
  for (const r of rows) {
    totals[r.topic] = (totals[r.topic] ?? 0) + r.message_count;
  }
  const codes = topicOrder(totals, taxonomy);

  const series = codes.map((code) => {
    const data = new Array<number>(dates.length).fill(0);
    for (const r of rows) {
      if (r.topic !== code) continue;
      const i = dateIndex.get(r.date);
      if (i !== undefined) data[i] += r.message_count;
    }
    return {
      code,
      label: taxonomy[code] ?? code,
      color: CROSS_TOPIC_COLORS[code] ?? FALLBACK_COLOR,
      data,
    };
  });

  return { dates, series };
}

/** 数据自检用：daily 按主题汇总后应与 topics 完全一致 */
export function summarizeDailyByTopic(
  pair: CrossParticipationPair,
): Record<string, number> {
  const out: Record<string, number> = {};
  for (const r of pair.daily) {
    out[r.topic] = (out[r.topic] ?? 0) + r.message_count;
  }
  return out;
}
