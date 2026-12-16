// B 负责的差异词纯统计逻辑。
// 不依赖 React、ECharts 或全局状态，输入筛选后的集合，输出可直接画图的对照结果，
// 可独立用样例手算核对（见 termStats.samples.ts）。

/** 文档（只取计算需要的字段，结构与共享类型兼容） */
export interface StatDocument {
  docId: string;
  communityId: string;
  tokenCount: number;
}

/** 词频记录 */
export interface StatTerm {
  docId: string;
  term: string;
  count: number;
}

/** 社区 */
export interface StatCommunity {
  communityId: string;
  name: string;
  group: string;
}

/** 单个组在某个词上的统计结果 */
export interface TermGroupStat {
  /** 该组该词的原始出现次数 */
  rawCount: number;
  /** 分母：该组全部入选文档的 tokenCount 之和（每篇只计一次） */
  tokenTotal: number;
  /** 每万词频次；分母为 0 时为 null */
  per10k: number | null;
}

/** 一个词在两组上的对照结果 */
export interface TermComparisonRow {
  term: string;
  liberal: TermGroupStat;
  conservative: TermGroupStat;
  /** 两组每万词频次之差的绝对值，用于排序 */
  diffAbs: number;
}

export const LIBERAL = 'liberal';
export const CONSERVATIVE = 'conservative';

const PER_TEN_THOUSAND = 10_000;

/**
 * 常见英文停用词（约 40 个高频冠词、代词、介词、连词、助动词）。
 * 停用词不进入差异词榜单；分母仍按全部 tokenCount 计算，不改变每万词频次口径。
 */
export const STOP_WORDS = new Set<string>([
  // 冠词
  'the', 'a', 'an',
  // be 动词 / 助动词
  'is', 'am', 'are', 'was', 'were', 'be', 'been',
  'do', 'does', 'did', 'have', 'has', 'had',
  // 介词
  'of', 'to', 'in', 'on', 'at', 'by', 'for', 'with', 'from',
  // 连词
  'and', 'or', 'but', 'if', 'so', 'as',
  // 代词
  'it', 'this', 'that', 'these', 'those',
  'i', 'you', 'he', 'she', 'we', 'they',
  // 情态动词
  'will', 'would', 'can', 'could',
]);

export function computeTermComparison(
  documents: StatDocument[],
  terms: StatTerm[],
  communities: StatCommunity[],
): TermComparisonRow[] {
  // 1. communityId -> 组别
  const communityGroup = new Map<string, string>();
  for (const c of communities) {
    communityGroup.set(c.communityId, c.group);
  }

  // docId -> 组别；同时累计两组分母。
  // 口径：分母是该组全部入选文档的 tokenCount 之和，
  // 每篇只计一次，未出现目标词的文档也计入分母。
  const docGroup = new Map<string, string>();
  const tokenTotals: Record<string, number> = {
    [LIBERAL]: 0,
    [CONSERVATIVE]: 0,
  };

  for (const d of documents) {
    const g = communityGroup.get(d.communityId);
    if (g !== LIBERAL && g !== CONSERVATIVE) continue; // 未知组单列，不计入两组
    docGroup.set(d.docId, g);
    tokenTotals[g] += d.tokenCount;
  }

  // 2. 累加每个词在两组的原始次数
  const rawCounts: Record<string, Record<string, number>> = {};
  for (const t of terms) {
    const g = docGroup.get(t.docId);
    if (g !== LIBERAL && g !== CONSERVATIVE) continue;
    if (STOP_WORDS.has(t.term)) continue; // 停用词不进入差异词榜单
    if (!rawCounts[t.term]) {
      rawCounts[t.term] = { [LIBERAL]: 0, [CONSERVATIVE]: 0 };
    }
    rawCounts[t.term][g] += t.count;
  }

  // 3. 组装每个词的对照行
  const buildGroupStat = (group: string, rawCount: number): TermGroupStat => {
    const tokenTotal = tokenTotals[group];
    return {
      rawCount,
      tokenTotal,
      per10k: tokenTotal > 0 ? (rawCount / tokenTotal) * PER_TEN_THOUSAND : null,
    };
  };

  const rows: TermComparisonRow[] = Object.keys(rawCounts).map((term) => {
    const raw = rawCounts[term];
    const liberal = buildGroupStat(LIBERAL, raw[LIBERAL] ?? 0);
    const conservative = buildGroupStat(CONSERVATIVE, raw[CONSERVATIVE] ?? 0);
    const liberalValue = liberal.per10k ?? 0;
    const conservativeValue = conservative.per10k ?? 0;
    return {
      term,
      liberal,
      conservative,
      diffAbs: Math.abs(liberalValue - conservativeValue),
    };
  });

  // 4. 按每万词频次差的绝对值降序
  rows.sort((a, b) => b.diffAbs - a.diffAbs);
  return rows;
}
