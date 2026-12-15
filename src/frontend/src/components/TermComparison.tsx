import { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import { Empty } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import { useFilteredData } from '../hooks/useFilteredData';
import {
  computeTermComparison,
  LIBERAL,
  CONSERVATIVE,
  type StatCommunity,
  type StatDocument,
  type StatTerm,
  type TermComparisonRow,
} from './termStats';

// 两组颜色（美国政治惯例：自由派蓝、保守派红）。
// 若 A 提供统一色板，只需在此替换。
const LIBERAL_COLOR = '#1677ff';
const CONSERVATIVE_COLOR = '#cf3339';

// 首版最多展示差异最大的词数，避免词表过长
const TOP_N = 30;
const CHART_HEIGHT = 560;

const formatRate = (value: number | null): string =>
  value === null ? '暂无数据' : value.toFixed(2);

export default function TermComparison() {
  const { filters, setFilters, clearFilter } = useFilterStore();

  // V3 忽略自身的 keyword 条件，保留该图的对照范围
  const { documents, terms, communities } = useFilteredData(['keyword']);

  const rows = useMemo<TermComparisonRow[]>(
    () =>
      computeTermComparison(
        documents as StatDocument[],
        terms as StatTerm[],
        communities as StatCommunity[],
      ),
    [documents, terms, communities],
  );

  const displayRows = rows.slice(0, TOP_N);

  const handleClick = (params: { name?: string }) => {
    const word = params.name;
    if (!word) return;
    if (filters.keyword === word) {
      clearFilter('keyword'); // 重复点击取消
    } else {
      setFilters({ keyword: word });
    }
  };

  const option = useMemo<EChartsOption>(() => {
    // ECharts 条形自下而上排列，inverse 让差异最大的词显示在顶部
    const termsAxis = displayRows.map((r) => r.term);

    // 选中词加描边高亮，其余略微降低透明度
    const itemStyleFor = (word: string, color: string, isSelected: boolean) => ({
      color,
      borderColor: isSelected ? '#000' : 'transparent',
      borderWidth: isSelected ? 2 : 0,
      opacity: filters.keyword && !isSelected ? 0.35 : 1,
    });

    // 自由派向右（正值），保守派向左（负值），tooltip 中再展示真实正值
    const liberalData = displayRows.map((r) => ({
      value: r.liberal.per10k ?? 0,
      itemStyle: itemStyleFor(r.term, LIBERAL_COLOR, filters.keyword === r.term),
    }));
    const conservativeData = displayRows.map((r) => ({
      value: r.conservative.per10k === null ? 0 : -r.conservative.per10k,
      itemStyle: itemStyleFor(r.term, CONSERVATIVE_COLOR, filters.keyword === r.term),
    }));

    return {
      title: {
        text: '每万词频次（左：保守派 · 右：自由派）',
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params: unknown) => {
          const list = params as Array<{ name: string }>;
          const word = list[0]?.name;
          const row = displayRows.find((r) => r.term === word);
          if (!row) return word;
          return [
            `<b>${row.term}</b>`,
            `每万词频次差：${row.diffAbs.toFixed(2)}`,
            `<span style="color:${LIBERAL_COLOR}">●</span> 自由派：${formatRate(
              row.liberal.per10k,
            )}（原始 ${row.liberal.rawCount} 次 / 分母 ${row.liberal.tokenTotal} 词）`,
            `<span style="color:${CONSERVATIVE_COLOR}">●</span> 保守派：${formatRate(
              row.conservative.per10k,
            )}（原始 ${row.conservative.rawCount} 次 / 分母 ${row.conservative.tokenTotal} 词）`,
          ].join('<br/>');
        },
      },
      legend: {
        data: ['自由派', '保守派'],
        top: 24,
      },
      grid: { left: 8, right: 24, top: 64, bottom: 8, containLabel: true },
      xAxis: {
        type: 'value',
        name: '每万词频次',
        nameLocation: 'middle',
        nameGap: 28,
        axisLabel: {
          // 左侧负值去掉负号，只显示绝对值
          formatter: (value: number) => Math.abs(value).toString(),
        },
      },
      yAxis: {
        type: 'category',
        data: termsAxis,
        inverse: true,
      },
      series: [
        {
          name: '自由派',
          type: 'bar',
          data: liberalData,
          barGap: '10%',
        },
        {
          name: '保守派',
          type: 'bar',
          data: conservativeData,
        },
      ],
    };
  }, [displayRows, filters.keyword]);

  if (displayRows.length === 0) {
    return <Empty description="当前筛选条件下暂无差异词数据" style={{ padding: '40px 0' }} />;
  }

  return (
    <ReactECharts
      option={option}
      style={{ width: '100%', height: CHART_HEIGHT }}
      onEvents={{ click: handleClick }}
      // 容器缩放时自动调整，图表宽度跟随容器
      opts={{ renderer: 'canvas' }}
    />
  );
}
