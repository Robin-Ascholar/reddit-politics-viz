// ============================================================
// V3 差异词云：只负责布局与视觉尺度，不重新计算任何统计量。
// 词项及其 z-score 全部来自分析端交付的 A3 正式表。
// 纯函数可被 Node 测试直接导入（见 tests/wordcloud.test.mjs）。
// ============================================================

export interface CloudTermInput {
  term: string;
  /** 加权 Log-Odds 标准化 z-score：正=自由派方向，负=保守派方向 */
  zScore: number;
}

export interface CloudWord extends CloudTermInput {
  /** 字号 px（同一张词云内共用尺度） */
  fontSize: number;
}

export interface SizedCloudWord extends CloudWord {
  width: number;
  height: number;
}

export interface CloudPlacement extends SizedCloudWord {
  /** 矩形中心 x */
  x: number;
  /** 矩形中心 y */
  y: number;
}

export interface CloudLayoutOptions {
  width: number;
  height: number;
  /** 词与词之间的最小空隙（已计入矩形） */
  gap?: number;
  /** 距离画布边缘的最小留白 */
  padding?: number;
  /** 螺旋起始角度，左右两朵云可略微错开 */
  startAngle?: number;
  maxAttempts?: number;
}

export interface CloudLayout {
  width: number;
  height: number;
  placements: CloudPlacement[];
  /** 画布内放不下而放弃的词（仍应提示用户，不静默伪造） */
  omitted: CloudWord[];
}

export const CLOUD_DEFAULT_FONT = { min: 12, max: 46 };

/**
 * 字号映射：sqrt 压缩长尾，使头部大词不至于淹没 20–30 px 的差异词。
 * 两侧共用同一组 min/max 幅度，因此同一字号在两朵云中含义一致。
 */
export function cloudFontSize(
  magnitude: number,
  minMagnitude: number,
  maxMagnitude: number,
  minFont: number = CLOUD_DEFAULT_FONT.min,
  maxFont: number = CLOUD_DEFAULT_FONT.max,
): number {
  if (!Number.isFinite(magnitude) || magnitude <= 0) return minFont;
  if (!(maxMagnitude > minMagnitude)) return maxFont;
  const lo = Math.sqrt(Math.max(0, minMagnitude));
  const hi = Math.sqrt(maxMagnitude);
  const t = (Math.sqrt(magnitude) - lo) / (hi - lo);
  const clamped = Math.max(0, Math.min(1, t));
  return Math.round((minFont + clamped * (maxFont - minFont)) * 10) / 10;
}

/**
 * 按方向拆分并各取 |z| 最高的 perSide 个词；再以两侧合并后的
 * |z| 最小/最大值为共同尺度计算字号。只做筛选、排序和视觉映射。
 */
export function selectCloudWords(
  terms: CloudTermInput[],
  perSide: number = 24,
  minFont: number = CLOUD_DEFAULT_FONT.min,
  maxFont: number = CLOUD_DEFAULT_FONT.max,
): { liberal: CloudWord[]; conservative: CloudWord[] } {
  const byAbs = (a: CloudTermInput, b: CloudTermInput) =>
    Math.abs(b.zScore) - Math.abs(a.zScore);
  const liberal = terms
    .filter((r) => Number.isFinite(r.zScore) && r.zScore > 0)
    .sort(byAbs)
    .slice(0, Math.max(0, perSide));
  const conservative = terms
    .filter((r) => Number.isFinite(r.zScore) && r.zScore < 0)
    .sort(byAbs)
    .slice(0, Math.max(0, perSide));

  const all = [...liberal, ...conservative];
  const magnitudes = all.map((r) => Math.abs(r.zScore));
  const min = magnitudes.length ? Math.min(...magnitudes) : 0;
  const max = magnitudes.length ? Math.max(...magnitudes) : 0;

  const sized = (r: CloudTermInput): CloudWord => ({
    term: r.term,
    zScore: r.zScore,
    fontSize: cloudFontSize(Math.abs(r.zScore), min, max, minFont, maxFont),
  });

  return { liberal: liberal.map(sized), conservative: conservative.map(sized) };
}

/**
 * 估算水平文字宽度（不依赖 DOM，SSR/测试结果一致）。
 * 故意略偏宽，再叠加 gap，避免真实浏览器字体度量差异造成重叠。
 */
export function estimateTextWidth(text: string, fontSize: number): number {
  let units = 0;
  for (const ch of text) {
    if (ch === " ") units += 0.32;
    else if (/[MW]/.test(ch)) units += 0.88;
    else if (/[mw]/.test(ch)) units += 0.82;
    else if (/[A-Z]/.test(ch)) units += 0.68;
    else if (/[iljI1.,'`!|:;]/.test(ch)) units += 0.32;
    else if (/[A-Za-z]/.test(ch)) units += 0.58;
    else units += 0.54;
  }
  return units * fontSize;
}

function overlaps(a: CloudPlacement, b: CloudPlacement): boolean {
  return (
    Math.abs(a.x - b.x) * 2 < a.width + b.width &&
    Math.abs(a.y - b.y) * 2 < a.height + b.height
  );
}

/**
 * 阿基米德螺旋逐词放置（水平词、无旋转）：
 * 词按传入顺序（通常 |z| 从大到小）从画布中心向外寻找第一个
 * 不越界、不重叠的位置。算法完全确定，同一输入得到同一布局。
 */
export function layoutCloud(
  words: CloudWord[],
  options: CloudLayoutOptions,
): CloudLayout {
  const { width, height } = options;
  const gap = options.gap ?? 2;
  const padding = options.padding ?? 4;
  const startAngle = options.startAngle ?? 0;
  const maxAttempts = options.maxAttempts ?? 6000;
  const placed: CloudPlacement[] = [];
  const omitted: CloudWord[] = [];
  const cx = width / 2;
  const cy = height / 2;
  const stepAngle = 0.15;
  const stepRadius = 0.42;
  const rx = 1.32;
  const ry = 0.8;

  for (const word of words) {
    const boxWidth = estimateTextWidth(word.term, word.fontSize) + gap * 2 + 4;
    const boxHeight = word.fontSize * 1.16 + gap * 2;
    let found: CloudPlacement | null = null;

    for (let i = 0; i < maxAttempts; i++) {
      const angle = startAngle + i * stepAngle;
      const radius = i * stepRadius;
      const x = cx + Math.cos(angle) * radius * rx;
      const y = cy + Math.sin(angle) * radius * ry;
      if (
        x - boxWidth / 2 < padding ||
        x + boxWidth / 2 > width - padding ||
        y - boxHeight / 2 < padding ||
        y + boxHeight / 2 > height - padding
      ) {
        continue;
      }
      const candidate: CloudPlacement = {
        ...word,
        x: Math.round(x * 10) / 10,
        y: Math.round(y * 10) / 10,
        width: boxWidth,
        height: boxHeight,
      };
      if (placed.some((other) => overlaps(candidate, other))) continue;
      found = candidate;
      break;
    }

    if (found) placed.push(found);
    else omitted.push(word);
  }

  return { width, height, placements: placed, omitted };
}
