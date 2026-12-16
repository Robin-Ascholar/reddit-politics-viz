import { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import { Empty } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import { useFilteredData } from '../hooks/useFilteredData';
import {
  computeInteractionStats,
  type InteractionCommunity,
  type StatInteraction,
} from './interactionStats';

// ============================================================
// 视觉配置区（接口文档未规定、由 B 设定，A 有统一规范时在此修改）
// ============================================================
const V5_CONFIG = {
  title: '跨社区互动矩阵（行=来源，列=目标，去重计数）',
  empty: '当前筛选条件下暂无互动记录',
  pairListTitle: '跨组社区对排名',
  // 热力图由浅到深
  heatColors: ['#f0f5ff', '#1677ff'],
  chartHeight: 340,
  rateDecimals: 1,
  renderer: 'canvas' as const,
};

export default function CommunityMatrix() {
  const { filters, setFilters, clearFilter } = useFilterStore();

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

  const isCurrentPair = (source: string, target: string) =>
    filters.communityPair !== null &&
    filters.communityPair[0] === source &&
    filters.communityPair[1] === target;

  // 点击热力单元格：heatmap 数据为 [x(目标), y(来源), value]
  const handleHeatClick = (params: { data?: unknown }) => {
    const d = params.data as [number, number, number] | undefined;
    if (!d) return;
    const source = communityIds[d[1]];
    const target = communityIds[d[0]];
    selectPair(source, target);
  };

  const selectPair = (source: string, target: string) => {
    if (!source || !target) return;
    if (isCurrentPair(source, target)) {
      clearFilter('communityPair');
    } else {
      setFilters({ communityPair: [source, target] });
    }
  };

  const option = useMemo<EChartsOption>(() => {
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
        text: V5_CONFIG.title,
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
        name: '目标',
        splitArea: { show: true },
      },
      yAxis: {
        type: 'category',
        data: communityIds,
        name: '来源',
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

  if (result.pairs.length === 0) {
    return (
      <Empty
        description={V5_CONFIG.empty}
        style={{ padding: '32px 0' }}
      />
    );
  }

  return (
    <div>
      <ReactECharts
        option={option}
        style={{ width: '100%', height: V5_CONFIG.chartHeight }}
        onEvents={{ click: handleHeatClick }}
        opts={{ renderer: V5_CONFIG.renderer }}
      />
      <div style={{ fontSize: 12 }}>
        <div style={{ fontWeight: 600, margin: '8px 0 4px' }}>
          {V5_CONFIG.pairListTitle}
        </div>
        {result.pairs.map((p) => {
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
      </div>
    </div>
  );
}
