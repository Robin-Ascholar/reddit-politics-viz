// B 负责的社区互动纯统计逻辑。
// 不依赖 React、ECharts 或全局状态，输入筛选后的互动、社区与文档，
// 输出有向社区对统计、跨组方向汇总与矩阵所需社区列表，可独立用样例手算核对。

/** 互动记录（只取计算需要的字段，结构与共享类型兼容） */
export interface StatInteraction {
  interactionId: string;
  date: string;
  sourceCommunityId: string;
  targetCommunityId: string;
  /** 互动类型，如 reference / reply / participation，不同类型分开计数 */
  type: string;
  evidenceDocId: string | null;
}

/** 社区 */
export interface InteractionCommunity {
  communityId: string;
  name: string;
  group: string;
}

/** 一个有向社区对的统计结果 */
export interface CommunityPairStat {
  sourceCommunityId: string;
  targetCommunityId: string;
  /** 去重后的互动总数 */
  count: number;
  /** 按互动类型分开的计数 */
  byType: Record<string, number>;
  /** 有可追溯文本证据的互动数 */
  evidenceCount: number;
  /** 证据覆盖率（百分比），count 为 0 时为 null */
  evidenceCoverage: number | null;
  /** 去重后的互动 ID，便于追溯 */
  interactionIds: string[];
}

/** 一个跨组方向的汇总（可能由多个具体社区对组成） */
export interface DirectionStat {
  direction: string;
  count: number;
  byType: Record<string, number>;
  evidenceCount: number;
  evidenceCoverage: number | null;
  interactionIds: string[];
}

export interface InteractionStatResult {
  /** 所有有向社区对，按去重互动数降序 */
  pairs: CommunityPairStat[];
  /** 跨组两个方向的汇总 */
  directions: DirectionStat[];
  /** 参与互动的社区 ID（矩阵的行/列） */
  communityIds: string[];
}

interface MutablePair {
  sourceCommunityId: string;
  targetCommunityId: string;
  count: number;
  byType: Record<string, number>;
  evidenceCount: number;
  interactionIds: string[];
}

export function computeInteractionStats(
  interactions: StatInteraction[],
  communities: InteractionCommunity[],
  documents?: Array<{ docId: string }>,
): InteractionStatResult {
  // 传入文档时，证据必须指向真实存在的 docId；不传则只要求 evidenceDocId 非空
  const validDocIds = documents
    ? new Set(documents.map((d) => d.docId))
    : null;

  const communityGroup = new Map<string, string>();
  for (const c of communities) {
    communityGroup.set(c.communityId, c.group);
  }

  const seenInteractionIds = new Set<string>();
  const pairMap = new Map<string, MutablePair>();
  const communityIdSet = new Set<string>();

  const keyOf = (source: string, target: string) => `${source}=>${target}`;

  for (const it of interactions) {
    if (seenInteractionIds.has(it.interactionId)) continue; // 按 interactionId 去重
    seenInteractionIds.add(it.interactionId);

    communityIdSet.add(it.sourceCommunityId);
    communityIdSet.add(it.targetCommunityId);

    const key = keyOf(it.sourceCommunityId, it.targetCommunityId);
    let pair = pairMap.get(key);
    if (!pair) {
      pair = {
        sourceCommunityId: it.sourceCommunityId,
        targetCommunityId: it.targetCommunityId,
        count: 0,
        byType: {},
        evidenceCount: 0,
        interactionIds: [],
      };
      pairMap.set(key, pair);
    }

    pair.count++;
    pair.byType[it.type] = (pair.byType[it.type] ?? 0) + 1;
    pair.interactionIds.push(it.interactionId);

    const hasEvidence =
      it.evidenceDocId != null &&
      (validDocIds === null || validDocIds.has(it.evidenceDocId));
    if (hasEvidence) pair.evidenceCount++;
  }

  // 组装社区对并计算覆盖率
  const pairs: CommunityPairStat[] = Array.from(pairMap.values()).map((p) => ({
    sourceCommunityId: p.sourceCommunityId,
    targetCommunityId: p.targetCommunityId,
    count: p.count,
    byType: p.byType,
    evidenceCount: p.evidenceCount,
    evidenceCoverage:
      p.count > 0 ? (p.evidenceCount / p.count) * 100 : null,
    interactionIds: p.interactionIds,
  }));
  pairs.sort((a, b) => b.count - a.count);

  // 跨组方向汇总：A→B 与 B→A 分开
  const buildDirection = (
    fromGroup: string,
    toGroup: string,
  ): DirectionStat | null => {
    const matched = pairs.filter(
      (p) =>
        communityGroup.get(p.sourceCommunityId) === fromGroup &&
        communityGroup.get(p.targetCommunityId) === toGroup,
    );
    if (matched.length === 0) return null;

    const byType: Record<string, number> = {};
    const interactionIds: string[] = [];
    let count = 0;
    let evidenceCount = 0;
    for (const p of matched) {
      count += p.count;
      evidenceCount += p.evidenceCount;
      interactionIds.push(...p.interactionIds);
      for (const [t, c] of Object.entries(p.byType)) {
        byType[t] = (byType[t] ?? 0) + c;
      }
    }

    return {
      direction: `${fromGroup}->${toGroup}`,
      count,
      byType,
      evidenceCount,
      evidenceCoverage: count > 0 ? (evidenceCount / count) * 100 : null,
      interactionIds,
    };
  };

  const directions = [
    buildDirection('liberal', 'conservative'),
    buildDirection('conservative', 'liberal'),
  ].filter((d): d is DirectionStat => d !== null);

  return {
    pairs,
    directions,
    communityIds: Array.from(communityIdSet),
  };
}

// ============================================================
// 网络图构建：把有向社区对统计转换为 ECharts Graph 的节点与边。
// 节点大小按社区互动总量归一化，边的线宽按互动次数归一化；
// 颜色等视觉样式由组件根据 group 映射，这里只输出数据，不依赖 ECharts。
// ============================================================

/** 力导向网络图节点 */
export interface NetworkNode {
  id: string;
  name: string;
  group: string;
  /** 该社区作为来源或目标的互动总数（入+出） */
  interactionTotal: number;
  /** 归一化后的节点直径 */
  symbolSize: number;
}

/** 力导向网络图有向边 */
export interface NetworkLink {
  source: string;
  target: string;
  count: number;
  /** 归一化后的连线粗细 */
  lineWidth: number;
}

export interface NetworkGraph {
  nodes: NetworkNode[];
  links: NetworkLink[];
}

/** 网络图归一化参数 */
export interface NetworkGraphConfig {
  nodeSizeMin: number;
  nodeSizeMax: number;
  edgeWidthMin: number;
  edgeWidthMax: number;
}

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

export function buildNetworkGraph(
  pairs: CommunityPairStat[],
  communities: InteractionCommunity[],
  config: NetworkGraphConfig,
): NetworkGraph {
  if (pairs.length === 0) return { nodes: [], links: [] };

  const communityInfo = new Map(
    communities.map((c) => [c.communityId, c]),
  );

  // 累计每个社区的互动总量（入+出）
  const totals = new Map<string, number>();
  for (const p of pairs) {
    totals.set(
      p.sourceCommunityId,
      (totals.get(p.sourceCommunityId) ?? 0) + p.count,
    );
    totals.set(
      p.targetCommunityId,
      (totals.get(p.targetCommunityId) ?? 0) + p.count,
    );
  }

  const nodeIds = Array.from(totals.keys()).sort();
  const totalValues = nodeIds.map((id) => totals.get(id) ?? 0);
  const nodeMin = Math.min(...totalValues);
  const nodeMax = Math.max(...totalValues);

  const countMin = pairs.reduce((m, p) => Math.min(m, p.count), Infinity);
  const countMax = pairs.reduce((m, p) => Math.max(m, p.count), 0);

  const nodes: NetworkNode[] = nodeIds.map((id) => {
    const info = communityInfo.get(id);
    return {
      id,
      name: info?.name ?? id,
      group: info?.group ?? 'unknown',
      interactionTotal: totals.get(id) ?? 0,
      symbolSize: normalize(
        totals.get(id) ?? 0,
        nodeMin,
        nodeMax,
        config.nodeSizeMin,
        config.nodeSizeMax,
      ),
    };
  });

  const links: NetworkLink[] = pairs.map((p) => ({
    source: p.sourceCommunityId,
    target: p.targetCommunityId,
    count: p.count,
    lineWidth: normalize(
      p.count,
      countMin,
      countMax,
      config.edgeWidthMin,
      config.edgeWidthMax,
    ),
  }));

  return { nodes, links };
}
