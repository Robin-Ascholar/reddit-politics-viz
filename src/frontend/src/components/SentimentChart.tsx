import { useEffect, useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { Alert, Empty, Segmented, Space, Spin } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import { useFilteredData } from '../hooks/useFilteredData';
import {
  computeSentimentDifferences,
  computeSentimentStats,
  type SentimentCommunity,
  type SentimentDocument,
  type SentimentLabel,
  type SentimentStatResult,
} from './sentimentStats';

// ============================================================
// 视觉配置区（接口文档未规定、由 B 设定，A 有统一规范时在此修改）
// ============================================================
const V4_CONFIG = {
  // 情感配色：正面绿、中性灰、负面红
  color: {
    positive: '#52c41a',
    neutral: '#bfbfbf',
    negative: '#cf3339',
  },
  sentimentLabel: {
    positive: '正面',
    neutral: '中性',
    negative: '负面',
  },
  groupLabel: {
    liberal: '自由派',
    conservative: '保守派',
  },
  title: '两组情感占比（仅含有标签文本）',
  empty: '当前筛选条件下暂无有效情感标签数据',
  chartHeight: 240,
  barWidth: 30,
  dimOpacity: 0.3,
  rateDecimals: 1,
  renderer: 'canvas' as const,
};

const SENTIMENTS: SentimentLabel[] = ['positive', 'neutral', 'negative'];
const GROUPS = ['liberal', 'conservative'] as const;

// 数据源：真实数据（默认）/ 模拟数据。真实数据为静态总体，独立 fetch。
type DataSource = 'real' | 'mock';
const REAL_DATA_PATH = 'data/sentiment_distribution.json';

/**
 * 按净分绝对值计算对称坐标轴边界（保留零点）：取最大绝对值并留余量，
 * 向上取整到 1/2/5×10^n 的美观刻度；无有效数据回退 100，全为 0 返回 1。
 */
function symmetricBound(values: Array<number | null>): number {
  const valid = values.filter((v): v is number => v !== null);
  if (valid.length === 0) return 100;
  const maxAbs = Math.max(...valid.map((v) => Math.abs(v)), 0);
  if (maxAbs === 0) return 1;
  const raw = maxAbs * 1.5;
  const exp = Math.floor(Math.log10(raw));
  const base = 10 ** exp;
  const norm = raw / base;
  const nice = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10;
  return nice * base;
}

export default function SentimentChart({
  realOnly = false,
}: {
  realOnly?: boolean;
} = {}) {
  const { filters, setFilters } = useFilterStore();

  // ---------------- 数据源切换与真实数据加载 ----------------
  const [source, setSource] = useState<DataSource>('real');
  const [realStats, setRealStats] = useState<SentimentStatResult | null>(null);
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
        if (!cancelled) setRealStats(data as SentimentStatResult);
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

  // V4 忽略自身的 group、sentiment 条件，保留对照范围（mock 数据源使用）
  const { documents, communities } = useFilteredData(['group', 'sentiment']);

  const mockStats = useMemo(
    () =>
      computeSentimentStats(
        documents as SentimentDocument[],
        communities as SentimentCommunity[],
      ),
    [documents, communities],
  );

  // 真实数据直接读取分析端结果（结构与 SentimentStatResult 完全一致）；
  // 模拟数据由本地纯函数计算
  const stats: SentimentStatResult =
    source === 'real' && realStats ? realStats : mockStats;

  // 情感差异（净分、占比差），口径已与分析组确认
  const diff = useMemo(() => computeSentimentDifferences(stats), [stats]);

  const hasAnyValid =
    stats.liberal.validTotal > 0 || stats.conservative.validTotal > 0;
  const anySelected = filters.group !== null && filters.sentiment !== null;

  // 点击某组的某个情感区段，同时提交组别和情感；再点取消
  const handleClick = (params: { name?: string; seriesName?: string }) => {
    const groupKey = (Object.keys(V4_CONFIG.groupLabel) as Array<keyof typeof V4_CONFIG.groupLabel>)
      .find((k) => V4_CONFIG.groupLabel[k] === params.name);
    const sentimentKey = (Object.keys(V4_CONFIG.sentimentLabel) as SentimentLabel[])
      .find((k) => V4_CONFIG.sentimentLabel[k] === params.seriesName);
    if (!groupKey || !sentimentKey) return;

    if (filters.group === groupKey && filters.sentiment === sentimentKey) {
      setFilters({ group: null, sentiment: null });
    } else {
      setFilters({ group: groupKey, sentiment: sentimentKey });
    }
  };

  const option = useMemo<EChartsOption>(() => {
    const yData = GROUPS.map((g) => V4_CONFIG.groupLabel[g]);

    const series = SENTIMENTS.map((sentiment) => ({
      name: V4_CONFIG.sentimentLabel[sentiment],
      type: 'bar' as const,
      stack: 'sentiment',
      barWidth: V4_CONFIG.barWidth,
      data: GROUPS.map((group) => {
        const selected =
          filters.group === group && filters.sentiment === sentiment;
        return {
          value: stats[group].percentages[sentiment] ?? 0,
          itemStyle: {
            color: V4_CONFIG.color[sentiment],
            opacity: anySelected && !selected ? V4_CONFIG.dimOpacity : 1,
            borderColor: selected ? '#000' : 'transparent',
            borderWidth: selected ? 2 : 0,
          },
        };
      }),
    }));

    return {
      color: SENTIMENTS.map((s) => V4_CONFIG.color[s]),
      title: {
        text: V4_CONFIG.title,
        left: 'center',
        textStyle: { fontSize: 13, fontWeight: 'normal' },
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params: unknown) => {
          const list = params as Array<{
            name: string;
            seriesName: string;
            value: number;
          }>;
          const groupName = list[0].name;
          const groupKey = GROUPS.find(
            (g) => V4_CONFIG.groupLabel[g] === groupName,
          );
          if (!groupKey) return groupName;
          const s = stats[groupKey];
          const lines = [
            `<b>${groupName}</b>`,
            `有效样本：${s.validTotal.toLocaleString('zh-CN')} 条，缺失标签：${s.missing.toLocaleString('zh-CN')} 条`,
          ];
          for (const item of list) {
            const key = (Object.keys(V4_CONFIG.sentimentLabel) as SentimentLabel[])
              .find((k) => V4_CONFIG.sentimentLabel[k] === item.seriesName);
            lines.push(
              `${item.seriesName}：${item.value.toFixed(V4_CONFIG.rateDecimals)}%（${
                key ? s.counts[key] : 0
              } 条）`,
            );
          }
          return lines.join('<br/>');
        },
      },
      legend: {
        top: 24,
        data: SENTIMENTS.map((s) => V4_CONFIG.sentimentLabel[s]),
      },
      grid: { left: 8, right: 24, top: 56, bottom: 8, containLabel: true },
      xAxis: {
        type: 'value',
        max: 100,
        axisLabel: { formatter: '{value}%' },
      },
      yAxis: { type: 'category', data: yData },
      series,
    };
  }, [stats, filters.group, filters.sentiment, anySelected]);

  // 净情感得分对比（双向条形，0 居中，单位百分点；坐标轴随数据动态对称）
  const diffChartOption = useMemo<EChartsOption>(() => {
    const netValues = GROUPS.map((g) => diff.netScore[g]);
    const bound = symmetricBound(netValues);
    return {
      title: {
        text: '净情感得分对比（正面占比 − 负面占比，单位百分点）',
        left: 'center',
        textStyle: { fontSize: 12, fontWeight: 'normal' },
      },
      grid: { left: 8, right: 28, top: 38, bottom: 8, containLabel: true },
      tooltip: {
        formatter: (params: unknown) => {
          const p = params as { name: string; value: number };
          return `<b>${p.name}</b><br/>净情感得分：${p.value.toFixed(
            V4_CONFIG.rateDecimals,
          )} 百分点`;
        },
      },
      xAxis: { type: 'value', min: -bound, max: bound },
      yAxis: {
        type: 'category',
        data: GROUPS.map((g) => V4_CONFIG.groupLabel[g]),
      },
      series: [
        {
          type: 'bar',
          barWidth: 20,
          data: GROUPS.map((g) => {
            const v = diff.netScore[g];
            const isNull = v === null;
            return {
              value: v ?? 0,
              itemStyle: {
                color: g === 'liberal' ? '#1677ff' : '#cf3339',
                opacity: isNull ? 0.3 : 1,
              },
              label: {
                show: !isNull,
                position: (v ?? 0) >= 0 ? 'right' : 'left',
                formatter: (p: unknown) =>
                  Number((p as { value: number }).value).toFixed(
                    V4_CONFIG.rateDecimals,
                  ),
                fontSize: 11,
              },
            };
          }),
        },
      ],
    };
  }, [diff]);

  // 差值格式化：null 显示 —，正数补 +，统一一位小数
  const formatGap = (v: number | null) =>
    v === null
      ? '—'
      : `${v > 0 ? '+' : ''}${v.toFixed(V4_CONFIG.rateDecimals)}`;

  // 真实数据口径提示：静态总体、test 已排除、词汇效价代理
     const scopeAlert = useMemo(() => {
      if (source !== 'real') {
        return null;
      }

      const total =
        stats.liberal.validTotal +
        stats.conservative.validTotal;

      const missing =
        stats.liberal.missing +
        stats.conservative.missing;

      return (
        <Alert
          type="info"
          showIcon
          style={{
            marginTop: 16,
            borderRadius: 8,
          }}
          message={
            <span>
              A2 · VADER 词汇效价分析
              {' ｜ '}
              有效分享 {total.toLocaleString('zh-CN')} 条
              {' ｜ '}
              已隔离 670 条测试数据
              {' ｜ '}
              缺失标签 {missing.toLocaleString('zh-CN')} 条
            </span>
          }
        />
      );
    }, [source, stats]);

    // 数据加载状态
    if (source === 'real' && loading) {
      return (
        <Spin
          style={{
            display: 'block',
            padding: '48px 0',
          }}
        />
      );
    }

    // 数据加载失败
    if (source === 'real' && error) {
      return (
        <Empty
          description={`数据加载失败：${error}`}
        />
      );
    }

    // 无有效样本
    if (!hasAnyValid) {
      return (
        <Empty
          description={V4_CONFIG.empty}
          style={{
            padding: '32px 0',
          }}
        />
      );
    }
  return (
    <div>
            {!realOnly && (
        <div
          style={{
            display: 'flex',
            justifyContent: 'flex-end',
            marginBottom: 8,
          }}
        >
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
        </div>
      )}

      <ReactECharts
        option={option}
        style={{ width: '100%', height: V4_CONFIG.chartHeight }}
        onEvents={{ click: handleClick }}
        opts={{ renderer: V4_CONFIG.renderer }}
      />

      {/* 每组有效评论数与情感占比明细，填补图表下方留白 */}
      <div style={{ marginTop: 12, fontSize: 12 }}>
        {GROUPS.map((group) => {
          const s = stats[group];
          return (
            <div
              key={group}
              style={{
                padding: '8px 0',
                borderTop: '1px solid #f0f0f0',
              }}
            >
              <div style={{ fontWeight: 600, marginBottom: 4 }}>
                {V4_CONFIG.groupLabel[group]}
                {source === 'real' ? '社区：有效分享 ' : '：有效评论 '}
                {s.validTotal.toLocaleString('zh-CN')} 条
                {s.missing > 0 ? `，缺失标签 ${s.missing} 条` : ''}
              </div>
              <Space size={14} wrap>
                {SENTIMENTS.map((sentiment) => (
                  <span key={sentiment}>
                    <span style={{ color: V4_CONFIG.color[sentiment] }}>●</span>{' '}
                    {V4_CONFIG.sentimentLabel[sentiment]}{' '}
                    {s.counts[sentiment].toLocaleString('zh-CN')} 条（
                    {s.percentages[sentiment] === null
                      ? '—'
                      : s.percentages[sentiment]?.toFixed(V4_CONFIG.rateDecimals) + '%'}
                    ）
                  </span>
                ))}
              </Space>
            </div>
          );
        })}
      </div>

      {/* 情感差异：净分对比图 + 组间占比差 */}
      <div
        style={{
          marginTop: 16,
          paddingTop: 12,
          borderTop: '1px solid #f0f0f0',
        }}
      >
        <ReactECharts
          option={diffChartOption}
          style={{ width: '100%', height: 150 }}
          opts={{ renderer: V4_CONFIG.renderer }}
        />
        <div style={{ fontSize: 12, marginTop: 6 }}>
          <div style={{ fontWeight: 600, marginBottom: 4 }}>
            组间占比差（自由派 − 保守派，单位百分点）
          </div>
          <Space size={18} wrap>
            <span>正面 {formatGap(diff.positiveGap)}</span>
            <span>负面 {formatGap(diff.negativeGap)}</span>
            <span>净情感得分差 {formatGap(diff.netScoreGap)}</span>
          </Space>
        </div>
      </div>

      {scopeAlert}
    </div>
  );
}
