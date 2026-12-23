// B 负责的 V5 跨社区共同活跃纯逻辑（真实数据适配）。
// 对应分析端 A5 交付的 community_interaction.json：无向共同活跃，
// 主效应 Jaccard、体量 c_ab。本文件不依赖 React、ECharts 或全局状态，
// 只做筛选、归一化与视图数据适配，可独立用样例手算核对。

// ============================================================
// 真实 JSON 类型（字段与分析端交付一一对应）
// ============================================================

/** 元信息：只声明界面用到的口径与限制字段 */
export interface CoActivityMeta {
  contract_version: string;
  display_name: string;
  source_id: string;
  /** supplementary_reference 表示补充参考，不是课程主数据 */
  source_role: string;
  official_course_dataset: boolean;
  period_utc: string[];
  directed: boolean;
  primary_metric: string;
  volume_metric: string;
  node_count: number;
  pair_count: number;
  supported_pair_count: number;
  low_support_pair_count: number;
  active_accounts_total: number;
  tier_counts: Record<string, number>;
  required_tooltips: string[];
  forbidden: string[];
  empty_state_course_only: string;
}

/** 节点（社区） */
export interface CoActivityNode {
  id: string;
  community: string;
  n_active: number;
  degree_with_shared: number;
  strength_raw_c: number;
  strength_jaccard: number;
  /** progressive 节点无支持对，该字段为 null，不能补 0 */
  mean_lift_supported: number | null;
  eigenvector_jaccard_exploratory: number;
  pagerank_jaccard_exploratory: number;
}

/** 无向社区对（规范顺序 a < b，没有 source/target，不画箭头） */
export interface CoActivityPair {
  a: string;
  b: string;
  pair: string;
  N_active: number;
  n_a: number;
  n_b: number;
  /** 共同活跃账号数（体量，不是回复数/互动次数） */
  c_ab: number;
  expected_c: number;
  c_null_mean: number;
  c_null_sd: number;
  c_ci_low: number;
  c_ci_high: number;
  /** 主效应及其 95% 区间 */
  jaccard: number;
  jaccard_ci_low: number;
  jaccard_ci_high: number;
  /** 低支持对上 lift 为 null，显示时不能当 0 */
  lift: number | null;
  lift_ci_low: number | null;
  lift_ci_high: number | null;
  p_hypergeom_two_sided: number;
  q_BH_hypergeom: number;
  config_excess: number;
  p_config_upper: number;
  p_config_two_sided: number;
  q_BH_config: number;
  support_ok: boolean;
  support_status: string;
  config_enriched: boolean;
  independence_enriched: boolean;
  independence_below: boolean;
  signal_both_baselines: boolean;
  /** 分级：A_双基线一致 / B_仅配置零模型 / C_描述性未校准 / NA_低支持 */
  tier: string;
  tier_order: number;
  claim_label: string;
}

export interface CoActivityData {
  meta: CoActivityMeta;
  nodes: CoActivityNode[];
  pairs: CoActivityPair[];
}

// ============================================================
// 筛选
// ============================================================

/**
 * 默认视图只保留 support_ok=true 的社区对。
 * 源表已按 tier_order 升序、同级 Jaccard 降序排列，故过滤结果
 * 即按 Jaccard 降序，这里保持源顺序，不再重排。
 */
export function selectSupportedPairs(pairs: CoActivityPair[]): CoActivityPair[] {
  return pairs.filter((p) => p.support_ok);
}

// ============================================================
// 归一化与视图数据适配
// ============================================================

/** 线性归一化；输入范围相同时返回输出区间中点，避免除零 */
function normalize(
  value: number,
  inMin: number,
  inMax: number,
  outMin: number,
  outMax: number,
): number {
  if (inMax === inMin) return (outMin + outMax) / 2;
  return outMin + ((value - inMin) / (inMax - inMin)) * (outMax - outMin);
}

/** 无向网络图节点 */
export interface CoActivityNetworkNode {
  id: string;
  name: string;
  /** 该社区活跃账号数 */
  nActive: number;
  /** 归一化后的节点直径 */
  symbolSize: number;
}

/** 无向网络图边（无方向，只记录两个社区端点） */
export interface CoActivityNetworkLink {
  a: string;
  b: string;
  jaccard: number;
  cAb: number;
  tier: string;
  /** 归一化后的连线粗细 */
  lineWidth: number;
}

export interface CoActivityNetwork {
  nodes: CoActivityNetworkNode[];
  links: CoActivityNetworkLink[];
}

export interface CoActivityNetworkConfig {
  nodeSizeMin: number;
  nodeSizeMax: number;
  edgeWidthMin: number;
  edgeWidthMax: number;
}

/**
 * 构建无向共同活跃网络图数据：
 * 节点直径按 n_active 线性归一化；边只取 supported 对，
 * 线宽按 Jaccard 线性归一化。节点无政治分组字段，不按立场着色。
 */
export function buildCoActivityNetwork(
  data: CoActivityData,
  config: CoActivityNetworkConfig,
): CoActivityNetwork {
  const supported = selectSupportedPairs(data.pairs);

  const nActiveValues = data.nodes.map((n) => n.n_active);
  const nodeMin = Math.min(...nActiveValues);
  const nodeMax = Math.max(...nActiveValues);

  const nodes: CoActivityNetworkNode[] = data.nodes.map((n) => ({
    id: n.id,
    name: n.community,
    nActive: n.n_active,
    symbolSize: normalize(
      n.n_active,
      nodeMin,
      nodeMax,
      config.nodeSizeMin,
      config.nodeSizeMax,
    ),
  }));

  const jaccardValues = supported.map((p) => p.jaccard);
  const edgeMin = jaccardValues.length ? Math.min(...jaccardValues) : 0;
  const edgeMax = jaccardValues.length ? Math.max(...jaccardValues) : 0;

  const links: CoActivityNetworkLink[] = supported.map((p) => ({
    a: p.a,
    b: p.b,
    jaccard: p.jaccard,
    cAb: p.c_ab,
    tier: p.tier,
    lineWidth: normalize(
      p.jaccard,
      edgeMin,
      edgeMax,
      config.edgeWidthMin,
      config.edgeWidthMax,
    ),
  }));

  return { nodes, links };
}

// ============================================================
// 对称矩阵适配（无向 → 矩阵对称，值为 Jaccard）
// ============================================================

/** 热力图单元格：x/y 为节点索引，无向对在两个对称位置各填一格 */
export interface CoActivityMatrixCell {
  x: number;
  y: number;
  jaccard: number;
  cAb: number;
  pair: string;
  tier: string;
}

/**
 * 把 supported 社区对展开为对称矩阵单元格。
 * 每个无向对 a-b 同时写入 (x=a,y=b) 与 (x=b,y=a)，
 * 因此热力图沿对角线对称；对角线（自身）不填。
 */
export function buildSymmetricMatrix(
  data: CoActivityData,
  nodeIds: string[],
): CoActivityMatrixCell[] {
  const cells: CoActivityMatrixCell[] = [];
  for (const p of selectSupportedPairs(data.pairs)) {
    const x = nodeIds.indexOf(p.a);
    const y = nodeIds.indexOf(p.b);
    if (x < 0 || y < 0) continue;
    cells.push({
      x,
      y,
      jaccard: p.jaccard,
      cAb: p.c_ab,
      pair: p.pair,
      tier: p.tier,
    });
    cells.push({
      x: y,
      y: x,
      jaccard: p.jaccard,
      cAb: p.c_ab,
      pair: p.pair,
      tier: p.tier,
    });
  }
  return cells;
}
