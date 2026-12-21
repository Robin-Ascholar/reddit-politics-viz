import { useEffect, useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { Empty, Segmented, Spin } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import {
  selectTerms,
  type PreferenceFilter,
  type TermComparisonRecord,
} from './termStats';

// ============================================================
// 视觉配置区（与 A 对齐色板 / 布局时只需修改这一块）
// ============================================================
const V3_CONFIG = {
  color: {
    liberal: '#1677ff',
    conservative: '#cf3339',
  },
  groupLabel: {
    liberal: '自由派',
    conservative: '保守派',
  },
  chartHeight: 560,
  titleFontSize: 13,
  rateDecimals: 2,
  renderer: 'canvas' as const,
  text: {
    title: '差异词加权 Log-Odds（z-score，右：自由派 · 左：保守派）',
    empty: '当前筛选下暂无符合条件的差异词',
  },
};

const FILTER_OPTIONS: Array<{ label: string; value: PreferenceFilter }> = [
  { label: '全部', value: 'all' },
  { label: '明显偏好（|z|≥2）', value: 'distinct' },
  { label: '强偏好（|z|≥3）', value: 'strong' },
];

export default function TermComparison() {
  const { filters, setFilters, clearFilter } = useFilterStore();

  // 分析端交付的差异词数据（独立于全局 store，正式文件到位后直接替换该 JSON）
  const [records, setRecords] = useState<TermComparisonRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<PreferenceFilter>('distinct');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetch(import.meta.env.BASE_URL + 'data/mock/term_comparison.json')
      .then((res) => {
        if (!res.ok) throw new Error('term_comparison.json ' + res.status);
        return res.json();
      })
      .then((data: unknown) => {
        if (!cancelled) {
          setRecords(data as TermComparisonRecord[]);
          setError(null);
        }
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
  }, []);

  // 视图内偏好筛选 + 按 |z| 降序（纯函数）
  const displayRows = useMemo(
    () => selectTerms(records, mode),
    [records, mode],
  );

  // 点击条形：设置/取消全局 keyword，联动其他视图
  const handleClick = (params: { name?: string }) => {
    const word = params.name;
    if (!word) return;
    if (filters.keyword === word) {
      clearFilter('keyword');
    } else {
      setFilters({ keyword: word });
    }
  };

  const option = useMemo<EChartsOption>(() => {
    const yData = displayRows.map((r) => r.term);

    // 选中词描边、其余在有选中时降低透明度
    const itemStyleFor = (color: string, word: string) => {
      const selected = filters.keyword === word;
      return {
        color,
        borderColor: selected ? '#000' : 'transparent',
        borderWidth: selected ? 2 : 0,
        opacity: filters.keyword && !selected ? 0.35 : 1,
      };
    };

    // 两个系列：自由派只放 z≥0（向右），保守派只放 z<0（向左）
    const liberalData = displayRows.map((r) => ({
      value: r.zScore >= 0 ? r.zScore : 0,
      itemStyle: itemStyleFor(V3_CONFIG.color.liberal, r.term),
    }));
    const conservativeData = displayRows.map((r) => ({
      value: r.zScore < 0 ? r.zScore : 0,
      itemStyle: itemStyleFor(V3_CONFIG.color.conservative, r.term),
    }));

    return {
      color: [V3_CONFIG.color.liberal, V3_CONFIG.color.conservative],
      title: {
        text: V3_CONFIG.text.title,
        left: 'center',
        textStyle: {
          fontSize: V3_CONFIG.titleFontSize,
          fontWeight: 'normal',
        },
      },
      legend: {
        top: 24,
        data: [
          V3_CONFIG.groupLabel.liberal,
          V3_CONFIG.groupLabel.conservative,
        ],
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params: unknown) => {
          const list = params as Array<{ name: string }>;
          const word = list[0]?.name;
          const row = displayRows.find((r) => r.term === word);
          if (!row) return word;

          const groupLine = (
            key: 'liberal' | 'conservative',
            label: string,
            color: string,
          ) => {
            const g = row[key];
            const rate = (g.docRate * 100).toFixed(V3_CONFIG.rateDecimals);
            return `<span style="color:${color}">●</span> ${label}：每万词 ${g.per10k.toFixed(
              2,
            )}，文档出现率 ${rate}%（${g.docFreq}/${g.docTotal} 篇，原始 ${g.rawCount} 次）`;
          };

          return [
            `<b>${row.term}</b>（z-score ${row.zScore.toFixed(2)}，log-odds ${row.logOdds.toFixed(
              2,
            )}）`,
            groupLine(
              'liberal',
              V3_CONFIG.groupLabel.liberal,
              V3_CONFIG.color.liberal,
            ),
            groupLine(
              'conservative',
              V3_CONFIG.groupLabel.conservative,
              V3_CONFIG.color.conservative,
            ),
          ].join('<br/>');
        },
      },
      grid: { left: 8, right: 24, top: 64, bottom: 8, containLabel: true },
      xAxis: {
        type: 'value',
        // 两侧都显示绝对值，不显示负号
        axisLabel: { formatter: (value: number) => Math.abs(value).toString() },
      },
      yAxis: { type: 'category', data: yData, inverse: true },
      series: [
        {
          name: V3_CONFIG.groupLabel.liberal,
          type: 'bar',
          data: liberalData,
        },
        {
          name: V3_CONFIG.groupLabel.conservative,
          type: 'bar',
          data: conservativeData,
        },
      ],
    };
  }, [displayRows, filters.keyword]);

  return (
    <div>
      {/* 筛选按钮始终保留，空结果时也能切回其他档位 */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'flex-end',
          marginBottom: 8,
        }}
      >
        <Segmented
          size="small"
          value={mode}
          onChange={(val) => setMode(val as PreferenceFilter)}
          options={FILTER_OPTIONS}
        />
      </div>
      {loading ? (
        <Spin style={{ display: 'block', padding: '48px 0' }} />
      ) : error ? (
        <Empty description={`数据加载失败：${error}`} />
      ) : displayRows.length === 0 ? (
        <Empty
          description={V3_CONFIG.text.empty}
          style={{ padding: '40px 0' }}
        />
      ) : (
        <ReactECharts
          option={option}
          style={{ width: '100%', height: V3_CONFIG.chartHeight }}
          onEvents={{ click: handleClick }}
          opts={{ renderer: V3_CONFIG.renderer }}
        />
      )}
    </div>
  );
}
