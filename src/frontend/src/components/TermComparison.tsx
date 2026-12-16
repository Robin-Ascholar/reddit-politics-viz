import { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import { Empty } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import { useFilteredData } from '../hooks/useFilteredData';
import {
  computeTermComparison,
  type StatCommunity,
  type StatDocument,
  type StatTerm,
  type TermComparisonRow,
} from './termStats';

// ============================================================
// 视觉配置区
// 以下均为接口文档未规定、由 B 按通用可视化惯例设定的参数。
// 与 A 对齐色板 / 布局时只需修改这一块，不影响统计与联动逻辑。
// ============================================================
const V3_CONFIG = {
  // 两组配色（美国政治惯例：自由派蓝、保守派红）
  color: {
    liberal: '#1677ff',
    conservative: '#cf3339',
  },
  // 两组中文显示名（图例与提示框使用）
  groupLabel: {
    liberal: '自由派',
    conservative: '保守派',
  },
  // 最多展示差异最大的词数；图表高度（px）
  topN: 30,
  chartHeight: 560,
  // 选中高亮：描边颜色与宽度；未选中条形的透明度
  highlight: {
    borderColor: '#000',
    borderWidth: 2,
    dimOpacity: 0.35,
  },
  // 各处文案
  text: {
    title: '每万词频次（左：保守派 · 右：自由派）',
    xAxisName: '每万词频次',
    empty: '当前筛选条件下暂无差异词数据',
  },
  titleFontSize: 13,
  // 绘图区内边距
  grid: { left: 8, right: 24, top: 64, bottom: 8 },
  // 两组条形间距
  barGap: '10%',
  // 提示框数值保留小数位
  rateDecimals: 2,
  // 图表渲染方式
  renderer: 'canvas' as const,
};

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

  const displayRows = rows.slice(0, V3_CONFIG.topN);

  const formatRate = (value: number | null): string =>
    value === null
      ? '暂无数据'
      : value.toFixed(V3_CONFIG.rateDecimals);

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
      borderColor: isSelected
        ? V3_CONFIG.highlight.borderColor
        : 'transparent',
      borderWidth: isSelected ? V3_CONFIG.highlight.borderWidth : 0,
      opacity:
        filters.keyword && !isSelected
          ? V3_CONFIG.highlight.dimOpacity
          : 1,
    });

    // 自由派向右（正值），保守派向左（负值），提示框中再展示真实正值
    const liberalData = displayRows.map((r) => ({
      value: r.liberal.per10k ?? 0,
      itemStyle: itemStyleFor(
        r.term,
        V3_CONFIG.color.liberal,
        filters.keyword === r.term,
      ),
    }));
    const conservativeData = displayRows.map((r) => ({
      value: r.conservative.per10k === null ? 0 : -r.conservative.per10k,
      itemStyle: itemStyleFor(
        r.term,
        V3_CONFIG.color.conservative,
        filters.keyword === r.term,
      ),
    }));

    return {
      color: [
        V3_CONFIG.color.liberal,
        V3_CONFIG.color.conservative,
      ],
      title: {
        text: V3_CONFIG.text.title,
        left: 'center',
        textStyle: {
          fontSize: V3_CONFIG.titleFontSize,
          fontWeight: 'normal',
        },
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
            `每万词频次差：${row.diffAbs.toFixed(V3_CONFIG.rateDecimals)}`,
            `<span style="color:${V3_CONFIG.color.liberal}">●</span> ${
              V3_CONFIG.groupLabel.liberal
            }：${formatRate(row.liberal.per10k)}（原始 ${row.liberal.rawCount} 次 / 分母 ${row.liberal.tokenTotal} 词）`,
            `<span style="color:${V3_CONFIG.color.conservative}">●</span> ${
              V3_CONFIG.groupLabel.conservative
            }：${formatRate(row.conservative.per10k)}（原始 ${row.conservative.rawCount} 次 / 分母 ${row.conservative.tokenTotal} 词）`,
          ].join('<br/>');
        },
      },
      legend: {
        data: [
          V3_CONFIG.groupLabel.liberal,
          V3_CONFIG.groupLabel.conservative,
        ],
        top: 24,
      },
      grid: { ...V3_CONFIG.grid, containLabel: true },
      xAxis: {
        type: 'value',
        name: V3_CONFIG.text.xAxisName,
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
          name: V3_CONFIG.groupLabel.liberal,
          type: 'bar',
          data: liberalData,
          barGap: V3_CONFIG.barGap,
        },
        {
          name: V3_CONFIG.groupLabel.conservative,
          type: 'bar',
          data: conservativeData,
        },
      ],
    };
  }, [displayRows, filters.keyword]);

  if (displayRows.length === 0) {
    return (
      <Empty
        description={V3_CONFIG.text.empty}
        style={{ padding: '40px 0' }}
      />
    );
  }

  return (
    <ReactECharts
      option={option}
      style={{ width: '100%', height: V3_CONFIG.chartHeight }}
      onEvents={{ click: handleClick }}
      // 容器缩放时自动调整，图表宽度跟随容器
      opts={{ renderer: V3_CONFIG.renderer }}
    />
  );
}
