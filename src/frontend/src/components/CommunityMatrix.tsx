import { useEffect, useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { Alert, Button, Empty, Segmented, Spin } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import { useFilteredData } from '../hooks/useFilteredData';
import {
  buildNetworkGraph,
  computeInteractionStats,
  type InteractionCommunity,
  type StatInteraction,
} from './interactionStats';
import {
  buildCoActivityNetwork,
  buildSymmetricMatrix,
  selectSupportedPairs,
  type CoActivityData,
  type CoActivityPair,
} from './coActivityStats';
import CrossParticipation from './CrossParticipation';

// ============================================================
// 视觉配置区（接口文档未规定、由 B 设定，A 有统一规范时在此修改）
// ============================================================

// 模拟数据（有向 reference/reply）配置
const V5_MOCK = {
  matrixTitle: '跨社区互动矩阵（行=来源，列=目标，去重计数）',
  networkTitle: '社区互动网络图（节点=社区，连线粗细=互动次数，箭头=方向）',
  empty: '当前筛选条件下暂无互动记录',
  pairListTitle: '跨组社区对排名',
  heatColors: ['#f0f5ff', '#1677ff'],
  groupColor: {
    liberal: '#1677ff',
    conservative: '#cf3339',
    unknown: '#8c8c8c',
  } as Record<string, string>,
  groupLegend: [
    { key: 'liberal', label: '自由派' },
    { key: 'conservative', label: '保守派' },
    { key: 'unknown', label: '未知' },
  ],
  edgeColor: '#8c8c8c',
  graph: {
    nodeSizeMin: 26,
    nodeSizeMax: 52,
    edgeWidthMin: 1.5,
    edgeWidthMax: 7,
    repulsion: 620,
    edgeLength: 150,
    gravity: 0.04,
    friction: 0.6,
    bidirectionalCurveness: 0.28,
    singleCurveness: 0.08,
  },
  matrixHeight: 340,
  networkHeight: 470,
  topN: 5,
  rateDecimals: 1,
  renderer: 'canvas' as const,
};

// 真实数据（无向共同活跃）配置
const V5_REAL = {
  matrixTitle: '跨社区共同活跃矩阵（无向对称，颜色=Jaccard 相似度）',
  networkTitle: '跨社区共同活跃网络（无向，节点=社区，连线粗细=Jaccard）',
  pairListTitle: '跨社区共同活跃对排名（默认仅含有支持对，按 Jaccard 降序）',
  heatColors: ['#f0f5ff', '#1677ff'],
  // 节点无政治分组字段，统一用中性紫色，不代表立场
  nodeColor: '#722ed1',
  edgeColor: '#8c8c8c',
  graph: {
    nodeSizeMin: 16,
    nodeSizeMax: 54,
    edgeWidthMin: 1,
    edgeWidthMax: 8,
    repulsion: 520,
    edgeLength: 90,
    gravity: 0.08,
    friction: 0.6,
  },
  matrixHeight: 420,
  networkHeight: 480,
  topN: 5,
  renderer: 'canvas' as const,
};

const TIER_LABEL: Record<string, string> = {
  A_双基线一致: 'A 双基线一致',
  B_仅配置零模型: 'B 仅配置零模型',
  C_描述性未校准: 'C 描述性未校准',
  NA_低支持: 'NA 低支持',
};

type ViewMode = 'matrix' | 'network';
type DataSource = 'real' | 'mock';
const REAL_DATA_PATH = 'data/community_interaction.json';

export default function CommunityMatrix({
  realOnly = false,
}: {
  realOnly?: boolean;
} = {}) {
  const { filters, setFilters, clearFilter } = useFilterStore();

  // 本地 UI 状态：数据源、矩阵/网络切换、排名是否展开
  const [source, setSource] = useState<DataSource>('real');
  const [viewMode, setViewMode] = useState<ViewMode>('matrix');
  const [expanded, setExpanded] = useState(false);

  // ---------------- 真实数据加载 ----------------
  const [realData, setRealData] = useState<CoActivityData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (source !== 'real') return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    const base = import.meta.env.BASE_URL;
    fetch(base + REAL_DATA_PATH)
      .then((res) => {
        if (!res.ok) throw new Error(REAL_DATA_PATH + ' ' + res.status);
        return res.json();
      })
      .then((data) => {
        if (!cancelled) setRealData(data as CoActivityData);
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [source]);

  // ---------------- 模拟数据（现有有向逻辑，完整保留） ----------------
  const { documents, interactions, communities } =
    useFilteredData(['communityPair']);

  const mockResult = useMemo(
    () =>
      computeInteractionStats(
        interactions as StatInteraction[],
        communities as InteractionCommunity[],
        documents as Array<{ docId: string }>,
      ),
    [interactions, communities, documents],
  );

  const mockGraph = useMemo(
    () =>
      buildNetworkGraph(
        mockResult.pairs,
        communities as InteractionCommunity[],
        {
          nodeSizeMin: V5_MOCK.graph.nodeSizeMin,
          nodeSizeMax: V5_MOCK.graph.nodeSizeMax,
          edgeWidthMin: V5_MOCK.graph.edgeWidthMin,
          edgeWidthMax: V5_MOCK.graph.edgeWidthMax,
        },
      ),
    [mockResult.pairs, communities],
  );

  // ============================================================
  // 模拟数据：交互与 option（原有逻辑）
  // ============================================================
  const isCurrentPair = (s: string, t: string) =>
    filters.communityPair !== null &&
    filters.communityPair[0] === s &&
    filters.communityPair[1] === t;

  const selectPair = (s: string, t: string) => {
    if (!s || !t) return;
    if (isCurrentPair(s, t)) clearFilter('communityPair');
    else setFilters({ communityPair: [s, t] });
  };

  const handleHeatClick = (params: { data?: unknown }) => {
    const d = params.data as [number, number, number] | undefined;
    if (!d) return;
    const s = mockResult.communityIds[d[1]];
    const t = mockResult.communityIds[d[0]];
    selectPair(s, t);
  };

  const handleGraphClick = (params: unknown) => {
    const p = params as { dataType?: string; data?: unknown };
    if (p.dataType !== 'edge') return;
    const d = p.data as { source?: string; target?: string };
    if (d.source && d.target) selectPair(d.source, d.target);
  };

  const mockMatrixOption = useMemo<EChartsOption>(() => {
    const communityIds = mockResult.communityIds;
    const heatData: Array<[number, number, number]> = [];
    for (const p of mockResult.pairs) {
      const x = communityIds.indexOf(p.targetCommunityId);
      const y = communityIds.indexOf(p.sourceCommunityId);
      if (x >= 0 && y >= 0) heatData.push([x, y, p.count]);
    }
    const maxCount = mockResult.pairs.reduce((m, p) => Math.max(m, p.count), 0);

    return {
      title: {
        text: V5_MOCK.matrixTitle,
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      tooltip: {
        formatter: (params: unknown) => {
          const d = (params as { data?: unknown }).data as
            | [number, number, number]
            | undefined;
          if (!d) return '';
          const s = communityIds[d[1]];
          const t = communityIds[d[0]];
          const pair = mockResult.pairs.find(
            (p) => p.sourceCommunityId === s && p.targetCommunityId === t,
          );
          if (!pair) return '';
          return [
            `<b>${s} → ${t}</b>`,
            `互动：${pair.count} 条（${Object.entries(pair.byType)
              .map(([ty, c]) => `${ty} ${c}`)
              .join('，')}）`,
            `文本证据：${pair.evidenceCount} 条，覆盖率 ${pair.evidenceCoverage?.toFixed(
              V5_MOCK.rateDecimals,
            )}%`,
          ].join('<br/>');
        },
      },
      grid: { left: 8, right: 16, top: 48, bottom: 80, containLabel: true },
      xAxis: { type: 'category', data: communityIds, splitArea: { show: true } },
      yAxis: {
        type: 'category',
        data: communityIds,
        inverse: true,
        splitArea: { show: true },
      },
      visualMap: {
        min: 0,
        max: maxCount,
        calculable: true,
        orient: 'horizontal',
        left: 'center',
        bottom: 14,
        inRange: { color: V5_MOCK.heatColors },
      },
      series: [
        {
          name: '互动次数',
          type: 'heatmap',
          data: heatData,
          label: { show: true },
          emphasis: { itemStyle: { shadowBlur: 8, shadowColor: 'rgba(0,0,0,0.3)' } },
        },
      ],
    };
  }, [mockResult]);

  const mockNetworkOption = useMemo<EChartsOption>(() => {
    const categoryIndex = (group: string) => {
      const i = V5_MOCK.groupLegend.findIndex((g) => g.key === group);
      if (i >= 0) return i;
      return V5_MOCK.groupLegend.findIndex((g) => g.key === 'unknown');
    };

    const nodeData = mockGraph.nodes.map((n) => ({
      id: n.id,
      name: n.name,
      symbolSize: n.symbolSize,
      interactionTotal: n.interactionTotal,
      group: n.group,
      category: categoryIndex(n.group),
      itemStyle: {
        color: V5_MOCK.groupColor[n.group] ?? V5_MOCK.groupColor.unknown,
      },
    }));

    const directedKeys = new Set(mockGraph.links.map((l) => `${l.source}=>${l.target}`));
    const linkData = mockGraph.links.map((l) => {
      const hasReverse = directedKeys.has(`${l.target}=>${l.source}`);
      const curveness = hasReverse
        ? V5_MOCK.graph.bidirectionalCurveness
        : V5_MOCK.graph.singleCurveness;
      return {
        source: l.source,
        target: l.target,
        count: l.count,
        lineStyle: {
          width: l.lineWidth,
          color: V5_MOCK.edgeColor,
          curveness,
        },
      };
    });

    return {
      title: {
        text: V5_MOCK.networkTitle,
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      legend: { top: 24, left: 'center', data: V5_MOCK.groupLegend.map((g) => g.label) },
      tooltip: {
        formatter: (params: unknown) => {
          const p = params as { dataType?: string; data?: unknown };
          if (p.dataType === 'edge') {
            const d = p.data as { source: string; target: string; count: number };
            const pair = mockResult.pairs.find(
              (x) => x.sourceCommunityId === d.source && x.targetCommunityId === d.target,
            );
            if (!pair) return '';
            return [
              `<b>${d.source} → ${d.target}</b>`,
              `互动：${pair.count} 条（${Object.entries(pair.byType)
                .map(([ty, c]) => `${ty} ${c}`)
                .join('，')}）`,
              `文本证据：${pair.evidenceCount} 条，覆盖率 ${pair.evidenceCoverage?.toFixed(
                V5_MOCK.rateDecimals,
              )}%`,
            ].join('<br/>');
          }
          const d = p.data as { name: string; interactionTotal: number; group: string };
          return [
            `<b>${d.name}</b>`,
            `互动总量：${d.interactionTotal} 条`,
            `分组：${d.group}`,
          ].join('<br/>');
        },
      },
      series: [
        {
          name: '社区互动',
          type: 'graph',
          layout: 'force',
          roam: true,
          draggable: true,
          categories: V5_MOCK.groupLegend.map((g) => ({
            name: g.label,
            itemStyle: { color: V5_MOCK.groupColor[g.key] },
          })),
          label: { show: true, position: 'right', fontSize: 11 },
          labelLayout: { hideOverlap: true },
          edgeSymbol: ['none', 'arrow'],
          edgeSymbolSize: 10,
          lineStyle: { color: V5_MOCK.edgeColor },
          force: {
            repulsion: V5_MOCK.graph.repulsion,
            edgeLength: V5_MOCK.graph.edgeLength,
            gravity: V5_MOCK.graph.gravity,
            friction: V5_MOCK.graph.friction,
          },
          emphasis: { focus: 'adjacency' },
          data: nodeData,
          links: linkData,
        },
      ],
    };
  }, [mockGraph, mockResult.pairs]);

  // ============================================================
  // 真实数据：无向共同活跃
  // ============================================================
  const realNodeIds = useMemo(
    () => (realData ? realData.nodes.map((n) => n.id) : []),
    [realData],
  );

  const realNetwork = useMemo(
    () =>
      realData
        ? buildCoActivityNetwork(realData, {
            nodeSizeMin: V5_REAL.graph.nodeSizeMin,
            nodeSizeMax: V5_REAL.graph.nodeSizeMax,
            edgeWidthMin: V5_REAL.graph.edgeWidthMin,
            edgeWidthMax: V5_REAL.graph.edgeWidthMax,
          })
        : { nodes: [], links: [] },
    [realData],
  );

  const realSupported = useMemo(
    () => (realData ? selectSupportedPairs(realData.pairs) : []),
    [realData],
  );

  // 无向选中：两个方向视为同一对
  const isCurrentUndirected = (a: string, b: string) =>
    filters.communityPair !== null &&
    ((filters.communityPair[0] === a && filters.communityPair[1] === b) ||
      (filters.communityPair[0] === b && filters.communityPair[1] === a));

  const selectUndirected = (a: string, b: string) => {
    if (isCurrentUndirected(a, b)) clearFilter('communityPair');
    else setFilters({ communityPair: [a, b] });
  };

  const findRealPair = (a: string, b: string): CoActivityPair | undefined =>
    realData?.pairs.find((p) => p.pair === `${a}--${b}`);

  // 无向边 Tooltip（矩阵与网络共用）
  const pairTooltip = (p: CoActivityPair): string => {
    const liftText = p.lift === null ? '—' : p.lift.toFixed(2);
    return [
      `<b>${p.a} ↔ ${p.b}</b>`,
      `Jaccard=${p.jaccard.toFixed(4)}（95%CI ${p.jaccard_ci_low.toFixed(
        4,
      )} ~ ${p.jaccard_ci_high.toFixed(4)}）`,
      `共同活跃账号 c_ab=${p.c_ab}（n_a=${p.n_a}, n_b=${p.n_b}, N=${p.N_active}）`,
      `Lift=${liftText}；分级=${TIER_LABEL[p.tier] ?? p.tier}`,
      '共同活跃≠直接回复、≠跨政治倾向、≠因果',
    ].join('<br/>');
  };

  const handleRealMatrixClick = (params: { data?: unknown }) => {
    const d = (params as { data?: unknown }).data as
      | [number, number, number]
      | undefined;
    if (!d || !realData) return;
    const a = realNodeIds[d[0]];
    const b = realNodeIds[d[1]];
    const p = findRealPair(a, b);
    if (p) selectUndirected(p.a, p.b);
  };

  const handleRealGraphClick = (params: unknown) => {
    const pp = params as { dataType?: string; data?: unknown };
    if (pp.dataType !== 'edge') return;
    const d = pp.data as { a?: string; b?: string };
    if (d.a && d.b) selectUndirected(d.a, d.b);
  };

  const realMatrixOption = useMemo<EChartsOption>(() => {
    if (!realData) return {};
    const cells = buildSymmetricMatrix(realData, realNodeIds);
    const heatData = cells.map((c) => [c.x, c.y, c.jaccard]);
    const maxJ = realSupported.reduce((m, p) => Math.max(m, p.jaccard), 0);

    return {
      title: {
        text: V5_REAL.matrixTitle,
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      tooltip: {
        formatter: (params: unknown) => {
          const d = (params as { data?: unknown }).data as
            | [number, number, number]
            | undefined;
          if (!d) return '';
          const a = realNodeIds[d[0]];
          const b = realNodeIds[d[1]];
          const p = findRealPair(a, b);
          return p ? pairTooltip(p) : '';
        },
      },
      grid: { left: 8, right: 16, top: 48, bottom: 84, containLabel: true },
      xAxis: { type: 'category', data: realNodeIds, splitArea: { show: true } },
      yAxis: {
        type: 'category',
        data: realNodeIds,
        inverse: true,
        splitArea: { show: true },
      },
      visualMap: {
        min: 0,
        max: maxJ,
        calculable: true,
        orient: 'horizontal',
        left: 'center',
        bottom: 14,
        inRange: { color: V5_REAL.heatColors },
        formatter: (v: unknown) => Number(v).toFixed(3),
      },
      series: [
        {
          name: 'Jaccard',
          type: 'heatmap',
          data: heatData,
          // 23 节点标签易重叠，关闭数值标签，靠 Tooltip 展示
          label: { show: false },
          emphasis: { itemStyle: { shadowBlur: 8, shadowColor: 'rgba(0,0,0,0.3)' } },
        },
      ],
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [realData, realNodeIds, realSupported]);

  const realNetworkOption = useMemo<EChartsOption>(() => {
    if (!realData) return {};

    const nodeData = realNetwork.nodes.map((n) => ({
      id: n.id,
      name: n.name,
      symbolSize: n.symbolSize,
      nActive: n.nActive,
      itemStyle: { color: V5_REAL.nodeColor },
    }));

    const linkData = realNetwork.links.map((l) => ({
      a: l.a,
      b: l.b,
      source: l.a,
      target: l.b,
      lineStyle: {
        width: l.lineWidth,
        color: V5_REAL.edgeColor,
        curveness: 0,
      },
    }));

    return {
      title: {
        text: V5_REAL.networkTitle,
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      tooltip: {
        formatter: (params: unknown) => {
          const p = params as { dataType?: string; data?: unknown };
          if (p.dataType === 'edge') {
            const d = p.data as { a: string; b: string };
            const pair = findRealPair(d.a, d.b);
            return pair ? pairTooltip(pair) : '';
          }
          const d = p.data as { name: string; nActive: number };
          const node = realData.nodes.find((n) => n.id === d.name);
          const liftText =
            node && node.mean_lift_supported !== null
              ? node.mean_lift_supported.toFixed(2)
              : '—';
          return [
            `<b>${d.name}</b>`,
            `活跃账号 n_active=${d.nActive}`,
            `共享连接度=${node?.degree_with_shared ?? 0}；平均 Lift=${liftText}`,
          ].join('<br/>');
        },
      },
      series: [
        {
          name: '共同活跃',
          type: 'graph',
          layout: 'force',
          roam: true,
          draggable: true,
          label: { show: true, position: 'right', fontSize: 10 },
          labelLayout: { hideOverlap: true },
          // 无向：两端都不画箭头
          edgeSymbol: ['none', 'none'],
          lineStyle: { color: V5_REAL.edgeColor },
          force: {
            repulsion: V5_REAL.graph.repulsion,
            edgeLength: V5_REAL.graph.edgeLength,
            gravity: V5_REAL.graph.gravity,
            friction: V5_REAL.graph.friction,
          },
          emphasis: { focus: 'adjacency' },
          data: nodeData,
          links: linkData,
        },
      ],
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [realNetwork, realData]);

  // 真实数据补充参考提示
  const realScopeAlert = useMemo(() => {
    if (source !== 'real' || !realData) return null;
    const m = realData.meta;
    return (
      <Alert
        type="warning"
        showIcon
        style={{ marginTop: 12 }}
        message={
          '补充参考层（source=' +
          m.source_role +
          '，非课程主数据、不能与课程新闻计数相加）· 2024 补充语料 ' +
          m.period_utc[0].slice(0, 10) +
          ' 至 ' +
          m.period_utc[1].slice(0, 10) +
          '，' +
          m.active_accounts_total +
          ' 个活跃账号、' +
          m.node_count +
          ' 个社区 · 默认仅 ' +
          m.supported_pair_count +
          ' 个有支持对（A 级 ' +
          (m.tier_counts['A_双基线一致'] ?? 0) +
          '），另 ' +
          m.low_support_pair_count +
          ' 个低支持对不进结论 · 无向共同活跃，不画箭头、不称回复次数'
        }
      />
    );
  }, [source, realData]);

  // ============================================================
  // 渲染
  // ============================================================
  if (source === 'real' && loading) {
    return <Spin style={{ display: 'block', padding: '48px 0' }} />;
  }
  if (source === 'real' && error) {
    return <Empty description={`数据加载失败：${error}`} />;
  }
  if (source === 'mock' && mockResult.pairs.length === 0) {
    return (
      <div>
        <DataSourceSwitch />
        <Empty description={V5_MOCK.empty} style={{ padding: '32px 0' }} />
      </div>
    );
  }

  function DataSourceSwitch() {
    return (
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 8,
          marginBottom: 8,
        }}
      >
        {!realOnly && (
          <Segmented
            size="small"
            value={source}
            onChange={(val) =>
              setSource(val as DataSource)
            }
            options={[
              { label: '真实数据', value: 'real' },
              { label: '模拟数据', value: 'mock' },
            ]}
          />
        )}
        <Segmented
          size="small"
          value={viewMode}
          onChange={(val) => setViewMode(val as ViewMode)}
          options={[
            { label: '矩阵', value: 'matrix' },
            { label: '网络图', value: 'network' },
          ]}
        />
      </div>
    );
  }

  // ---------------- 真实数据渲染 ----------------
  if (source === 'real' && realData) {
    const visiblePairs = expanded
      ? realSupported
      : realSupported.slice(0, V5_REAL.topN);

    return (
      <div>
        <DataSourceSwitch />
        {viewMode === 'matrix' ? (
          <ReactECharts
            option={realMatrixOption}
            notMerge
            style={{ width: '100%', height: V5_REAL.matrixHeight }}
            onEvents={{ click: handleRealMatrixClick }}
            opts={{ renderer: V5_REAL.renderer }}
          />
        ) : (
          <ReactECharts
            option={realNetworkOption}
            notMerge
            style={{ width: '100%', height: V5_REAL.networkHeight }}
            onEvents={{ click: handleRealGraphClick }}
            opts={{ renderer: V5_REAL.renderer }}
          />
        )}

        <div style={{ fontSize: 12 }}>
          <div style={{ fontWeight: 600, margin: '8px 0 4px' }}>
            {V5_REAL.pairListTitle}
          </div>
          {visiblePairs.map((p) => {
            const selected = isCurrentUndirected(p.a, p.b);
            return (
              <div
                key={p.pair}
                onClick={() => selectUndirected(p.a, p.b)}
                style={{
                  cursor: 'pointer',
                  padding: '3px 6px',
                  borderRadius: 4,
                  background: selected ? '#f9f0ff' : 'transparent',
                  border: selected
                    ? '1px solid #722ed1'
                    : '1px solid transparent',
                }}
              >
                {p.a} ↔ {p.b}：Jaccard {p.jaccard.toFixed(4)}，共同活跃 {p.c_ab} 账号（
                {TIER_LABEL[p.tier] ?? p.tier}）
              </div>
            );
          })}
          {realSupported.length > V5_REAL.topN && (
            <Button
              type="link"
              size="small"
              style={{ padding: '4px 6px' }}
              onClick={() => setExpanded((v) => !v)}
            >
              {expanded
                ? '收起'
                : `展开全部（共 ${realSupported.length} 条）`}
            </Button>
          )}
        </div>
        {realScopeAlert}
        <CrossParticipation />
      </div>
    );
  }

  // ---------------- 模拟数据渲染 ----------------
  const visibleMockPairs = expanded
    ? mockResult.pairs
    : mockResult.pairs.slice(0, V5_MOCK.topN);

  return (
    <div>
      <DataSourceSwitch />
      {viewMode === 'matrix' ? (
        <ReactECharts
          option={mockMatrixOption}
          notMerge
          style={{ width: '100%', height: V5_MOCK.matrixHeight }}
          onEvents={{ click: handleHeatClick }}
          opts={{ renderer: V5_MOCK.renderer }}
        />
      ) : (
        <ReactECharts
          option={mockNetworkOption}
          notMerge
          style={{ width: '100%', height: V5_MOCK.networkHeight }}
          onEvents={{ click: handleGraphClick }}
          opts={{ renderer: V5_MOCK.renderer }}
        />
      )}

      <div style={{ fontSize: 12 }}>
        <div style={{ fontWeight: 600, margin: '8px 0 4px' }}>
          {V5_MOCK.pairListTitle}
        </div>
        {visibleMockPairs.map((p) => {
          const selected = isCurrentPair(p.sourceCommunityId, p.targetCommunityId);
          return (
            <div
              key={`${p.sourceCommunityId}->${p.targetCommunityId}`}
              onClick={() => selectPair(p.sourceCommunityId, p.targetCommunityId)}
              style={{
                cursor: 'pointer',
                padding: '3px 6px',
                borderRadius: 4,
                background: selected ? '#e6f4ff' : 'transparent',
                border: selected
                  ? '1px solid #1677ff'
                  : '1px solid transparent',
              }}
            >
              {p.sourceCommunityId} → {p.targetCommunityId}：{p.count} 条（
              {Object.entries(p.byType)
                .map(([ty, c]) => `${ty} ${c}`)
                .join('，')}
              ，证据覆盖率 {p.evidenceCoverage?.toFixed(V5_MOCK.rateDecimals)}%）
            </div>
          );
        })}
        {mockResult.pairs.length > V5_MOCK.topN && (
          <Button
            type="link"
            size="small"
            style={{ padding: '4px 6px' }}
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded ? '收起' : `展开全部（共 ${mockResult.pairs.length} 条）`}
          </Button>
        )}
      </div>
    </div>
  );
}
