// B 负责的情感分布纯统计逻辑。
// 不依赖 React、ECharts 或全局状态，输入筛选后的文档与社区，
// 输出两组正/中/负的数量与占比，可独立用样例手算核对。

export type SentimentLabel = 'positive' | 'neutral' | 'negative';

/** 文档（只取计算需要的字段，结构与共享类型兼容） */
export interface SentimentDocument {
  docId: string;
  communityId: string;
  sourceType: string;
  sentiment: SentimentLabel | null;
}

/** 社区 */
export interface SentimentCommunity {
  communityId: string;
  name: string;
  group: string;
}

export interface SentimentCounts {
  positive: number;
  neutral: number;
  negative: number;
}

/** 单个组的情感统计结果 */
export interface SentimentGroupStat {
  group: string;
  counts: SentimentCounts;
  /** 分母：组内有有效情感标签的文档数 */
  validTotal: number;
  /** 缺失情感标签的文档数 */
  missing: number;
  /** 各情感占比（百分比），validTotal 为 0 时为 null */
  percentages: {
    positive: number | null;
    neutral: number | null;
    negative: number | null;
  };
}

export interface SentimentStatResult {
  liberal: SentimentGroupStat;
  conservative: SentimentGroupStat;
}

const LABELS: SentimentLabel[] = ['positive', 'neutral', 'negative'];

function emptyGroup(group: string): SentimentGroupStat {
  return {
    group,
    counts: { positive: 0, neutral: 0, negative: 0 },
    validTotal: 0,
    missing: 0,
    percentages: { positive: null, neutral: null, negative: null },
  };
}

function isLabel(value: unknown): value is SentimentLabel {
  return typeof value === 'string' && (LABELS as string[]).includes(value);
}

export function computeSentimentStats(
  documents: SentimentDocument[],
  communities: SentimentCommunity[],
): SentimentStatResult {
  // communityId -> 组别
  const communityGroup = new Map<string, string>();
  for (const c of communities) {
    communityGroup.set(c.communityId, c.group);
  }

  const acc: Record<string, SentimentGroupStat> = {
    liberal: emptyGroup('liberal'),
    conservative: emptyGroup('conservative'),
  };

  for (const d of documents) {
    const g = communityGroup.get(d.communityId);
    if (g !== 'liberal' && g !== 'conservative') continue; // 未知组单列
    if (isLabel(d.sentiment)) {
      acc[g].counts[d.sentiment]++;
      acc[g].validTotal++;
    } else {
      acc[g].missing++; // 缺失标签单独计数，不计入分母
    }
  }

  // 口径：分母为组内有有效标签的文档数
  for (const g of ['liberal', 'conservative']) {
    const stat = acc[g];
    if (stat.validTotal > 0) {
      for (const label of LABELS) {
        stat.percentages[label] =
          (stat.counts[label] / stat.validTotal) * 100;
      }
    }
  }

  return { liberal: acc.liberal, conservative: acc.conservative };
}
