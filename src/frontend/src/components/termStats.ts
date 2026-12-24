// V3 差异词：前端直接读取分析端交付的 term_comparison.json，
// 不在前端实现加权 Log-Odds；本文件只定义交付数据类型与视图内偏好筛选纯函数，
// 纯函数可独立用样例核对（见 termStats.samples.ts）。

/** 单个组在某个词上的统计（分析端交付） */
export interface TermGroupStats {
  /** 原始出现次数 */
  rawCount: number;
  /** 组内全部词数（每万词频次的分母） */
  tokenTotal: number;
  /** 每万词频次 */
  per10k: number;
  /** 出现该词的文档数（同一篇出现多次只计一次） */
  docFreq: number;
  /** 组内文档总数 */
  docTotal: number;
  /** 文档出现率，0~1 小数，前端转百分比展示 */
  docRate: number;
}

/** 分析端交付的一条差异词记录 */
export interface TermComparisonRecord {
  term: string;
  /** 加权 Log-Odds 标准化 z-score：正=自由派方向，负=保守派方向 */
  zScore: number;
  /** 原始 log-odds，保留供核查 */
  logOdds: number;
  /** 分析端标注的偏好组：liberal / conservative / neutral */
  preferredGroup: 'liberal' | 'conservative' | 'neutral';
  liberal: TermGroupStats;
  conservative: TermGroupStats;
}

/** 偏好分级（探索性可视化口径，非经多重检验校正的统计显著性结论） */
export type PreferenceLevel =
  | 'strong-liberal'
  | 'liberal'
  | 'neutral'
  | 'conservative'
  | 'strong-conservative';

export const STRONG_THRESHOLD = 3;
export const PREFERENCE_THRESHOLD = 2;

/** 按 z-score 判定偏好级别 */
export function classifyPreference(z: number): PreferenceLevel {
  if (z >= STRONG_THRESHOLD) return 'strong-liberal';
  if (z >= PREFERENCE_THRESHOLD) return 'liberal';
  if (z <= -STRONG_THRESHOLD) return 'strong-conservative';
  if (z <= -PREFERENCE_THRESHOLD) return 'conservative';
  return 'neutral';
}

/** 视图内偏好筛选模式 */
export type PreferenceFilter = 'all' | 'distinct' | 'strong';

/**
 * 按偏好模式筛选并排序：
 * - all：全部词
 * - distinct：|z| ≥ 2（默认）
 * - strong：|z| ≥ 3
 * 结果统一按 |z| 降序返回（不修改原数组）。
 */
export function selectTerms(
  records: TermComparisonRecord[],
  mode: PreferenceFilter,
): TermComparisonRecord[] {
  const filtered = records.filter((r) => {
    const abs = Math.abs(r.zScore);
    if (mode === 'strong') return abs >= STRONG_THRESHOLD;
    if (mode === 'distinct') return abs >= PREFERENCE_THRESHOLD;
    return true;
  });
  return [...filtered].sort(
    (a, b) => Math.abs(b.zScore) - Math.abs(a.zScore),
  );
}

// ============================================================
// A3 正式版（natural / R3 双口径）类型与筛选纯函数。
// 数据由分析端导出为 {meta, records}，符号已统一为前端方向
// （zScore 正=自由派、负=保守派），前端不再翻转。
// ============================================================

/** 正式版单组统计（R3 下为加权量，可能为小数） */
export interface A3GroupStats {
  /** token 出现次数（R3 为加权次数） */
  count: number;
  /** 至少出现该词一次的正文数（R3 为加权正文数） */
  docCount: number;
  /** 正文出现率，0~1 小数 */
  rate: number;
}

/** A3 正式版一条差异词记录 */
export interface A3TermRecord {
  term: string;
  /** 是否通过主检验：qBh<0.05 且 95% CI 不含 0（主榜全为 true） */
  wloMain: boolean;
  /** BH 校正后的双侧自助法 q 值；极小值可能下溢为 0 */
  qBh: number;
  /** 标准化 z-score：正=自由派，负=保守派 */
  zScore: number;
  /** 取反后的 log-odds 差值，与 zScore 同向 */
  delta: number;
  /** 95% bootstrap 区间下界/上界 */
  ciLow: number;
  ciHigh: number;
  direction: 'liberal' | 'conservative';
  /** true=R3 来源平衡（加权），false=自然构成（原始） */
  weighted: boolean;
  conservative: A3GroupStats;
  liberal: A3GroupStats;
}

/** 正式版文件元信息（只声明界面用到的字段） */
export interface A3Meta {
  scope: string;
  weighted: boolean;
  staticPopulation: boolean;
  orientation: { positive: string; negative: string };
}

export interface A3File {
  meta: A3Meta;
  records: A3TermRecord[];
}

/**
 * 正式版三档探索筛选，复用 |z| 阈值：
 * - all：全部主榜词
 * - distinct：|z| ≥ 2（默认）
 * - strong：|z| ≥ 3
 * 主榜记录均已通过 wloMain 显著性检验，这里的 |z| 档位仅作探索性
 * 排序与筛选，不是新的显著性结论。结果按 |z| 降序返回（不改原数组）。
 */
export function selectA3Terms(
  records: A3TermRecord[],
  mode: PreferenceFilter,
): A3TermRecord[] {
  const filtered = records.filter((r) => {
    const abs = Math.abs(r.zScore);
    if (mode === 'strong') return abs >= STRONG_THRESHOLD;
    if (mode === 'distinct') return abs >= PREFERENCE_THRESHOLD;
    return true;
  });
  return [...filtered].sort(
    (a, b) => Math.abs(b.zScore) - Math.abs(a.zScore),
  );
}
