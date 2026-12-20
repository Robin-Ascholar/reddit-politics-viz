import { useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { Button, Empty, Segmented } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import { useFilteredData } from '../hooks/useFilteredData';
import {
  buildNetworkGraph,
  computeInteractionStats,
  type InteractionCommunity,
  type StatInteraction,
} from './interactionStats';

// ============================================================
// 视觉配置区（接口文档未规定、由 B 设定，A 有统一规范时在此修改）
// ============================================================
const V5_CONFIG = {
  matrixTitle: '跨社区互动矩阵（行=来源，列=目标，去重计数）',
  networkTitle: '社区互动网络图（节点=社区，连线粗细=互动次数，箭头=方向）',
  empty: '当前筛选条件下暂无互动记录',
  pairListTitle: '跨组社区对排名',
  // 热力图由浅到深
  heatColors: ['#f0f5ff', '#1677ff'],
  // 网络图节点分组颜色（口径与全局一致）
  groupColor: {
    liberal: '#1677ff',
    conservative: '#cf3339',
    unknown: '#8c8c8c',
  } as Record<string, string>,
  // 图例分组名称（顺序固定，索引即 graph category）
  groupLegend: [
    { key: 'liberal', label: '自由派' },
    { key: 'conservative', label: '保守派' },
    { key: 'unknown', label: '未知' },
  ],
  // 加深边与箭头颜色，方向更清晰
  edgeColor: '#8c8c8c',
  graph: {
    // 节点大小映射范围（适当收窄，避免大节点遮挡）
    nodeSizeMin: 26,
    nodeSizeMax: 52,
    edgeWidthMin: 1.5,
    edgeWidthMax: 7,
    // 增大斥力与边长、降低重力，让节点向四周分散
    repulsion: 620,
    edgeLength: 150,
    gravity: 0.04,
    friction: 0.6,
    // 双向边用正负相反的弯曲度向两侧分开；单边轻微弯曲
    bidirectionalCurveness: 0.28,
    singleCurveness: 0.08,
  },
  matrixHeight: 340,
  networkHeight: 470,
  topN: 5,
  rateDecimals: 1,
  renderer: 'canvas' as const,
};

type ViewMode = 'matrix' | 'network';

export default function CommunityMatrix() {
  const { filters, setFilters, clearFilter } = useFilterStore();

  // 本地 UI 状态：矩阵/网络图切换、排名是否展开
  const [viewMode, setViewMode] = useState<ViewMode>('matrix');
  const [expanded, setExpanded] = useState(false);

  // V5 忽略自身的 communityPair 条件
  const { documents, interactions, communities } =
    useFilteredData(['communityPair']);

  const result = useMemo(
    () =>
      computeInteractionStats(
        interactions as StatInteraction[],
        communities as InteractionCommunity[],
        documents as Array<{ docId: string }>,
      ),
    [interactions, communities, documents],
  );

  const communityIds = result.communityIds;

  // 网络图节点/边（归一化在纯函数内完成）
  const graph = useMemo(
    () =>
      buildNetworkGraph(result.pairs, communities as InteractionCommunity[], {
        nodeSizeMin: V5_CONFIG.graph.nodeSizeMin,
        nodeSizeMax: V5_CONFIG.graph.nodeSizeMax,
        edgeWidthMin: V5_CONFIG.graph.edgeWidthMin,
        edgeWidthMax: V5_CONFIG.graph.edgeWidthMax,
      }),
    [result.pairs, communities],
  );

  const isCurrentPair = (source: string, target: string) =>
    filters.communityPair !== null &&
    filters.communityPair[0] === source &&
    filters.communityPair[1] === target;

  const selectPair = (source: string, target: string) => {
    if (!source || !target) return;
    if (isCurrentPair(source, target)) {
      clearFilter('communityPair');
    } else {
      setFilters({ communityPair: [source, target] });
    }
  };

  // 矩阵热力图点击：heatmap 数据为 [x(目标), y(来源), value]
  const handleHeatClick = (params: { data?: unknown }) => {
    const d = params.data as [number, number, number] | undefined;
    if (!d) return;
    const source = communityIds[d[1]];
    const target = communityIds[d[0]];
    selectPair(source, target);
  };

  // 网络图点击：仅响应边（节点不联动），点边设置 communityPair 联动 V6
  const handleGraphClick = (params: unknown) => {
    const p = params as { dataType?: string; data?: unknown };
    if (p.dataType !== 'edge') return;
    const d = p.data as { source?: string; target?: string };
    if (d.source && d.target) selectPair(d.source, d.target);
  };

  // ---------------- 矩阵 option ----------------
  const matrixOption = useMemo<EChartsOption>(() => {
    const heatData: Array<[number, number, number]> = [];
    for (const p of result.pairs) {
      const x = communityIds.indexOf(p.targetCommunityId);
      const y = communityIds.indexOf(p.sourceCommunityId);
      if (x >= 0 && y >= 0) heatData.push([x, y, p.count]);
    }
    const maxCount = result.pairs.reduce(
      (m, p) => Math.max(m, p.count),
      0,
    );

    return {
      title: {
        text: V5_CONFIG.matrixTitle,
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      tooltip: {
        formatter: (params: unknown) => {
          const d = (params as { data?: unknown }).data as
            | [number, number, number]
            | undefined;
          if (!d) return '';
          const source = communityIds[d[1]];
          const target = communityIds[d[0]];
          const pair = result.pairs.find(
            (p) =>
              p.sourceCommunityId === source && p.targetCommunityId === target,
          );
          if (!pair) return '';
          return [
            `<b>${source} → ${target}</b>`,
            `互动：${pair.count} 条（${Object.entries(pair.byType)
              .map(([t, c]) => `${t} ${c}`)
              .join('，')}）`,
            `文本证据：${pair.evidenceCount} 条，覆盖率 ${pair.evidenceCoverage?.toFixed(
              V5_CONFIG.rateDecimals,
            )}%`,
          ].join('<br/>');
        },
      },
      grid: { left: 8, right: 16, top: 48, bottom: 80, containLabel: true },
      xAxis: {
        type: 'category',
        data: communityIds,
        splitArea: { show: true },
      },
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
        inRange: { color: V5_CONFIG.heatColors },
      },
      series: [
        {
          name: '互动次数',
          type: 'heatmap',
          data: heatData,
          label: { show: true },
          emphasis: {
            itemStyle: { shadowBlur: 8, shadowColor: 'rgba(0,0,0,0.3)' },
          },
        },
      ],
    };
  }, [result, communityIds]);

  // ---------------- 网络图 option ----------------
  const networkOption = useMemo<EChartsOption>(() => {
    // 分组 -> category 索引（未知组兜底）
    const categoryIndex = (group: string) => {
      const i = V5_CONFIG.groupLegend.findIndex((g) => g.key === group);
      if (i >= 0) return i;
      return V5_CONFIG.groupLegend.findIndex((g) => g.key === 'unknown');
    };

    const nodeData = graph.nodes.map((n) => ({
      id: n.id,
      name: n.name,
      symbolSize: n.symbolSize,
      interactionTotal: n.interactionTotal,
      group: n.group,
      category: categoryIndex(n.group),
      itemStyle: {
        color: V5_CONFIG.groupColor[n.group] ?? V5_CONFIG.groupColor.unknown,
      },
    }));

    // 有向边集合，用于判断是否存在反向边
    const directedKeys = new Set(
      graph.links.map((l) => `${l.source}=>${l.target}`),
    );
    const linkData = graph.links.map((l) => {
      const hasReverse = directedKeys.has(`${l.target}=>${l.source}`);
      // 双向边按字典序确定性分配正负弯曲度，使两条反向弧线对称分开；单边轻微弯曲
      const curveness = hasReverse
        ? l.source < l.target
          ? V5_CONFIG.graph.bidirectionalCurveness
          : -V5_CONFIG.graph.bidirectionalCurveness
        : V5_CONFIG.graph.singleCurveness;
      return {
        source: l.source,
        target: l.target,
        count: l.count,
        lineStyle: {
          width: l.lineWidth,
          color: V5_CONFIG.edgeColor,
          curveness,
        },
      };
    });

    return {
      title: {
        text: V5_CONFIG.networkTitle,
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      legend: {
        top: 24,
        left: 'center',
        data: V5_CONFIG.groupLegend.map((g) => g.label),
      },
      tooltip: {
        formatter: (params: unknown) => {
          const p = params as { dataType?: string; data?: unknown };
          if (p.dataType === 'edge') {
            const d = p.data as {
              source: string;
              target: string;
              count: number;
            };
            const pair = result.pairs.find(
              (x) =>
                x.sourceCommunityId === d.source &&
                x.targetCommunityId === d.target,
            );
            if (!pair) return '';
            return [
              `<b>${d.source} → ${d.target}</b>`,
              `互动：${pair.count} 条（${Object.entries(pair.byType)
                .map(([t, c]) => `${t} ${c}`)
                .join('，')}）`,
              `文本证据：${pair.evidenceCount} 条，覆盖率 ${pair.evidenceCoverage?.toFixed(
                V5_CONFIG.rateDecimals,
              )}%`,
            ].join('<br/>');
          }
          const d = p.data as {
            name: string;
            interactionTotal: number;
            group: string;
          };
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
          categories: V5_CONFIG.groupLegend.map((g) => ({
            name: g.label,
            itemStyle: { color: V5_CONFIG.groupColor[g.key] },
          })),
          label: { show: true, position: 'right', fontSize: 11 },
          // 标签重叠时自动隐藏兜底，主要靠节点分散避免遮挡
          labelLayout: { hideOverlap: true },
          edgeSymbol: ['none', 'arrow'],
          edgeSymbolSize: 10,
          lineStyle: { color: V5_CONFIG.edgeColor },
          force: {
            repulsion: V5_CONFIG.graph.repulsion,
            edgeLength: V5_CONFIG.graph.edgeLength,
            gravity: V5_CONFIG.graph.gravity,
            friction: V5_CONFIG.graph.friction,
          },
          emphasis: { focus: 'adjacency' },
          data: nodeData,
          links: linkData,
        },
      ],
    };
  }, [graph, result.pairs]);

  if (result.pairs.length === 0) {
    return (
      <Empty
        description={V5_CONFIG.empty}
        style={{ padding: '32px 0' }}
      />
    );
  }

  const visiblePairs = expanded
    ? result.pairs
    : result.pairs.slice(0, V5_CONFIG.topN);

  return (
    <div>
      <div
        style={{
          display: 'flex',
          justifyContent: 'flex-end',
          marginBottom: 8,
        }}
      >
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

      {viewMode === 'matrix' ? (
        <ReactECharts
          option={matrixOption}
          notMerge
          style={{ width: '100%', height: V5_CONFIG.matrixHeight }}
          onEvents={{ click: handleHeatClick }}
          opts={{ renderer: V5_CONFIG.renderer }}
        />
      ) : (
        <ReactECharts
          option={networkOption}
          notMerge
          style={{ width: '100%', height: V5_CONFIG.networkHeight }}
          onEvents={{ click: handleGraphClick }}
          opts={{ renderer: V5_CONFIG.renderer }}
        />
      )}

      <div style={{ fontSize: 12 }}>
        <div style={{ fontWeight: 600, margin: '8px 0 4px' }}>
          {V5_CONFIG.pairListTitle}
        </div>
        {visiblePairs.map((p) => {
          const selected = isCurrentPair(
            p.sourceCommunityId,
            p.targetCommunityId,
          );
          return (
            <div
              key={`${p.sourceCommunityId}->${p.targetCommunityId}`}
              onClick={() =>
                selectPair(p.sourceCommunityId, p.targetCommunityId)
              }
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
                .map(([t, c]) => `${t} ${c}`)
                .join('，')}
              ，证据覆盖率 {p.evidenceCoverage?.toFixed(V5_CONFIG.rateDecimals)}%）
            </div>
          );
        })}
        {result.pairs.length > V5_CONFIG.topN && (
          <Button
            type="link"
            size="small"
            style={{ padding: '4px 6px' }}
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded
              ? '收起'
              : `展开全部（共 ${result.pairs.length} 条）`}
          </Button>
        )}
      </div>
    </div>
  );
}
