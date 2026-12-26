import { useContext, useRef } from 'react';
import { EvidenceContext } from './EvidencePanel';
import { useEffect, useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { Alert, Empty, Input, Segmented, Spin } from 'antd';
import type { EChartsOption } from 'echarts';
import { useFilterStore } from '../store/useFilterStore';
import DifferenceWordCloud from './DifferenceWordCloud';
import {
  selectA3Terms,
  selectTerms,
  type A3File,
  type A3TermRecord,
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
  // 真实数据词数过千，默认窗口只展示前 30 个，靠 dataZoom 浏览其余
  topN: 30,
  renderer: 'canvas' as const,
  text: {
    title: '差异词加权 Log-Odds（z-score，右：自由派 · 左：保守派）',
    empty: '当前筛选下暂无符合条件的差异词',
  },
};

// 数据源：A3 正式（默认）/ 模拟；正式数据下分自然、R3 两个口径
type Source = 'a3' | 'mock';
type Scope = 'natural' | 'r3';

const A3_PATHS: Record<Scope, string> = {
  natural: 'data/term_comparison_natural.json',
  r3: 'data/term_comparison_r3.json',
};
const MOCK_PATH = 'data/mock/term_comparison.json';

const FILTER_OPTIONS: Array<{ label: string; value: PreferenceFilter }> = [
  { label: '全部', value: 'all' },
  { label: '明显偏好（|z|≥2）', value: 'distinct' },
  { label: '强偏好（|z|≥3）', value: 'strong' },
];

// q 值下溢为 0 时的展示，避免误读成真实概率恰为 0
function formatQ(q: number): string {
  return q === 0 ? '0（源表下溢，<最小可表示值）' : q.toExponential(2);
}

export default function TermComparison({
  realOnly = false,
  rangeLabel,
}: {
  realOnly?: boolean;
  /** V1 当前所选月份区间；用于说明并约束词项→摘录的时间范围 */
  rangeLabel?: string;
} = {}) {
  const { filters, setFilters, clearFilter } = useFilterStore();

  const [source, setSource] = useState<Source>('a3');
  const [scope, setScope] = useState<Scope>('natural');
  const [mode, setMode] = useState<PreferenceFilter>('distinct');
  // 必选技术「对比型文本可视化」：默认展示差异词云，可切换回原双向条形图。
  const [view, setView] = useState<'cloud' | 'bar'>('cloud');

  const [a3File, setA3File] = useState<A3File | null>(null);
  const [mockRecords, setMockRecords] = useState<TermComparisonRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // 切换数据源或口径时重新 fetch
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    const base = import.meta.env.BASE_URL;
    const path = source === 'a3' ? A3_PATHS[scope] : MOCK_PATH;

    fetch(base + path)
      .then((res) => {
        if (!res.ok) throw new Error(path + ' ' + res.status);
        return res.json();
      })
      .then((data) => {
        if (cancelled) return;
        if (source === 'a3') setA3File(data as A3File);
        else setMockRecords(data as TermComparisonRecord[]);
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
  }, [source, scope]);

  // 正式版与模拟分别走对应纯函数，三档 mode 共用
  const a3Rows = useMemo(
    () => (a3File ? selectA3Terms(a3File.records, mode) : []),
    [a3File, mode],
  );
  const mockRows = useMemo(
    () => selectTerms(mockRecords, mode),
    [mockRecords, mode],
  );

  const isA3 = source === 'a3';
  const displayTerms = isA3
    ? a3Rows.map((r) => r.term)
    : mockRows.map((r) => r.term);
  const cloudTerms = isA3 ? a3Rows : mockRows;

  // 词云悬浮说明：只复用当前已加载的统计量，不新增任何推断。
  const describeTerm = (term: string): string => {
    if (isA3) {
      const r = a3Rows.find((x) => x.term === term);
      if (!r) return '';
      return [
        r.direction === 'liberal' ? '偏自由派' : '偏保守派',
        '加权 Log-Odds z=' + r.zScore.toFixed(2),
        'delta=' + r.delta.toFixed(3) +
          '（95% CI ' + r.ciLow.toFixed(3) + ' ~ ' + r.ciHigh.toFixed(3) + '）',
        '正文出现率 自由派 ' + (r.liberal.rate * 100).toFixed(2) +
          '% vs 保守派 ' + (r.conservative.rate * 100).toFixed(2) + '%',
        'q_BH=' + formatQ(r.qBh),
        r.weighted ? 'R3 来源加权量，不可与自然榜拼接' : '自然构成原始计数',
      ].join(' · ');
    }
    const r = mockRows.find((x) => x.term === term);
    if (!r) return '';
    return (
      'z-score ' + r.zScore.toFixed(2) +
      ' · log-odds ' + r.logOdds.toFixed(2) +
      ' · 每万词 自由派 ' + r.liberal.per10k.toFixed(2) +
      ' vs 保守派 ' + r.conservative.per10k.toFixed(2)
    );
  };

  const chartRef = useRef<ReactECharts>(null);
  const down = useRef<[number,number] | null>(null);
  const evidenceMode = realOnly && isA3;
  // 正式页面按类目轴定位整行。模拟页保留原有柱形联动。
  const showEvidence = useContext(EvidenceContext);
  const handleClick = (params: { name?: string }) => {
    const word = params.name;
    if (!word) return;
    if (realOnly && isA3) {
      showEvidence({kind:'term_occurrence_example',term:word});
      return;
    }
    if (filters.keyword === word) clearFilter('keyword');
    else setFilters({ keyword: word });
  };

  // ---------------- 正式版 Tooltip ----------------
  const a3Tooltip = (r: A3TermRecord): string => {
    const w = r.weighted;
    const groupLine = (key: 'liberal' | 'conservative', label: string, color: string) => {
      const g = r[key];
      const nums = w ? g.count.toFixed(2) : g.count.toFixed(0);
      const docs = w ? g.docCount.toFixed(2) : g.docCount.toFixed(0);
      return `<span style="color:${color}">●</span> ${label}：${w ? '加权' : ''}次数 ${nums}，正文 ${docs} 篇，出现率 ${(g.rate * 100).toFixed(2)}%`;
    };
    return [
      `<b>${r.term}</b>（${r.direction === 'liberal' ? '偏自由派' : '偏保守派'}，wloMain=${r.wloMain}）`,
      `z=${r.zScore.toFixed(2)}，delta=${r.delta.toFixed(3)}（95%CI ${r.ciLow.toFixed(3)} ~ ${r.ciHigh.toFixed(3)}）`,
      `q_BH=${formatQ(r.qBh)}`,
      groupLine('liberal', '自由派', V3_CONFIG.color.liberal),
      groupLine('conservative', '保守派', V3_CONFIG.color.conservative),
      w ? 'R3 为来源加权量，非原始频次，不能与自然榜拼接' : '自然构成，原始计数',
    ].join('<br/>');
  };

  // ---------------- 模拟版 Tooltip ----------------
  const mockTooltip = (r: TermComparisonRecord): string => {
    const groupLine = (key: 'liberal' | 'conservative', label: string, color: string) => {
      const g = r[key];
      return `<span style="color:${color}">●</span> ${label}：每万词 ${g.per10k.toFixed(2)}，文档出现率 ${(g.docRate * 100).toFixed(2)}%（${g.docFreq}/${g.docTotal} 篇，原始 ${g.rawCount} 次）`;
    };
    return [
      `<b>${r.term}</b>（z-score ${r.zScore.toFixed(2)}，log-odds ${r.logOdds.toFixed(2)}）`,
      groupLine('liberal', '自由派', V3_CONFIG.color.liberal),
      groupLine('conservative', '保守派', V3_CONFIG.color.conservative),
    ].join('<br/>');
  };

  const option = useMemo<EChartsOption>(() => {
    const yData = displayTerms;

    const itemStyleFor = (color: string, word: string) => {
      const selected = filters.keyword === word;
      return {
        color,
        borderColor: selected ? '#000' : 'transparent',
        borderWidth: selected ? 2 : 0,
        opacity: filters.keyword && !selected ? 0.35 : 1,
      };
    };

    // 取当前词的 zScore（两种记录都有该字段）
    const zOf = (term: string): number => {
      if (isA3) return a3Rows.find((r) => r.term === term)?.zScore ?? 0;
      return mockRows.find((r) => r.term === term)?.zScore ?? 0;
    };

    const liberalData = yData.map((term) => {
      const z = zOf(term);
      return {
        name: term,
        value: z >= 0 ? z : 0,
        itemStyle: itemStyleFor(V3_CONFIG.color.liberal, term),
      };
    });
    const conservativeData = yData.map((term) => {
      const z = zOf(term);
      return {
        name: term,
        value: z < 0 ? z : 0,
        itemStyle: itemStyleFor(V3_CONFIG.color.conservative, term),
      };
    });

    return {
      color: [V3_CONFIG.color.liberal, V3_CONFIG.color.conservative],
      title: {
        text: V3_CONFIG.text.title,
        left: 'center',
        textStyle: { fontSize: V3_CONFIG.titleFontSize, fontWeight: 'normal' },
      },
      legend: {
        top: 24,
        data: [V3_CONFIG.groupLabel.liberal, V3_CONFIG.groupLabel.conservative],
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params: unknown) => {
          const word = (params as Array<{ name: string }>)[0]?.name;
          if (!word) return '';
          if (isA3) {
            const r = a3Rows.find((x) => x.term === word);
            return r ? a3Tooltip(r) : '';
          }
          const r = mockRows.find((x) => x.term === word);
          return r ? mockTooltip(r) : '';
        },
      },
      grid: { left: 8, right: 44, top: 64, bottom: 8, containLabel: true },
      xAxis: {
        type: 'value',
        axisLabel: { formatter: (value: number) => Math.abs(value).toString() },
      },
      yAxis: { type: 'category', data: yData, inverse: true },
      // 长词表：右侧滑块 + 滚轮/拖动，默认窗口仅前 topN 个，条形保持可读可点
      dataZoom: [
        {
          type: 'slider',
          yAxisIndex: 0,
          right: 2,
          width: 14,
          startValue: 0,
          endValue: Math.min(V3_CONFIG.topN - 1, yData.length - 1),
          showDetail: false,
          brushSelect: false,
        },
        {
          type: 'inside',
          yAxisIndex: 0,
          startValue: 0,
          endValue: Math.min(V3_CONFIG.topN - 1, yData.length - 1),
          zoomOnMouseWheel: true,
          moveOnMouseWheel: false,
          moveOnMouseMove: true,
        },
      ],
      series: [
        { name: V3_CONFIG.groupLabel.liberal, type: 'bar', data: liberalData },
        { name: V3_CONFIG.groupLabel.conservative, type: 'bar', data: conservativeData },
      ],
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [displayTerms, filters.keyword, isA3, a3Rows, mockRows]);

  // ---------------- 正式版口径提示 ----------------
  const scopeAlert = useMemo(() => {
    if (!isA3 || !a3File) return null;
    const total = a3File.records.length;
    if (scope === 'natural') {
      return (
        <Alert
          type="info"
          showIcon
          style={{ marginTop: 10 }}
          message={
            'A3 正式·自然构成（overall_dev_natural），主榜 ' +
            total +
            ' 个词全部通过 wloMain 主检验（qBh<0.05 且 95%CI 不含 0）· 原始计数，两组文档分母 C 198,642 / L 21,471 · 静态总体不随筛选重算；|z| 两档仅为探索性排序'
          }
        />
      );
    }
    return (
      <Alert
        type="info"
        showIcon
        style={{ marginTop: 10 }}
        message={
          'A3 正式·来源平衡 R3（96 个共同来源重加权），主榜 ' +
          total +
          ' 个词全部通过 wloMain · 数值为加权量、非原始频次，不能与自然榜拼接 · 静态总体不随筛选重算；|z| 两档仅为探索性排序'
        }
      />
    );
  }, [isA3, a3File, scope]);

  return (
    <div>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 8,
          marginBottom: 8,
        }}
      >
        {/* 数据源 + 正式口径切换 */}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {!realOnly && (
            <Segmented
              size="small"
              value={source}
              onChange={(val) => setSource(val as Source)}
              options={[
                { label: '正式数据', value: 'a3' },
                { label: '模拟数据', value: 'mock' },
              ]}
            />
          )}
          {isA3 && (
            <Segmented
              size="small"
              value={scope}
              onChange={(val) => setScope(val as Scope)}
              options={[
                { label: '自然构成', value: 'natural' },
                { label: '来源平衡 R3', value: 'r3' },
              ]}
            />
          )}
          <Segmented
            size="small"
            value={view}
            onChange={(val) => setView(val as 'cloud' | 'bar')}
            options={[
              { label: '差异词云', value: 'cloud' },
              { label: '双向条形图', value: 'bar' },
            ]}
          />
        </div>
        {/* 三档探索筛选，按钮始终保留 */}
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
      ) : displayTerms.length === 0 ? (
        <Empty description={V3_CONFIG.text.empty} style={{ padding: '40px 0' }} />
      ) : (
        <>
          {evidenceMode && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 12 }}>
              <span>
                点击词项查看摘录。A6 仅预选 115 个词项，摘录数与正文命中数不同。
                {rangeLabel
                  ? ' 摘录检索继承 V1 当前所选时段：' + rangeLabel + '。'
                  : ''}
              </span>
              <Input.Search
                aria-label="查词项证据"
                style={{ width: 300, maxWidth: '100%' }}
                placeholder="输入词项，如 thirds"
                enterButton="查证据"
                allowClear
                onSearch={value => {
                  const name = value.trim().toLowerCase();
                  if (name) handleClick({ name });
                }}
              />
            </div>
          )}
          {view === 'cloud' ? (
            <>
              <DifferenceWordCloud
                terms={cloudTerms}
                selectedTerm={evidenceMode ? null : filters.keyword}
                onSelect={(term) => handleClick({ name: term })}
                describe={describeTerm}
                rangeLabel={rangeLabel}
              />
              <div
                style={{
                  marginTop: 8,
                  color: '#64748b',
                  fontSize: 12,
                  lineHeight: 1.8,
                }}
              >
                {isA3
                  ? '词云用于对比两群体的相对用词偏好，字号只编码 |z|；显著性、区间与原始出现率请切换「双向条形图」或悬浮词项查看。'
                  : '模拟数据词云，仅用于验证交互与视觉编码。'}
                {rangeLabel
                  ? ' 词项差异统计为全期静态口径，不随月份重算；点击词项后的原文摘录限定为 V1 所选时段 ' +
                    rangeLabel +
                    '。'
                  : ''}
              </div>
            </>
          ) : (
            <div
              style={{ cursor: evidenceMode ? 'pointer' : undefined }}
              onPointerDownCapture={e => {
                down.current = e.button === 0 ? [e.clientX, e.clientY] : null;
              }}
              onPointerCancel={() => { down.current = null; }}
              onClickCapture={e => {
                const start = down.current;
                down.current = null;
                if (!evidenceMode || !start || !chartRef.current) return;
                if (Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 5) return;
                const chart = chartRef.current.getEchartsInstance();
                const rect = chart.getDom().getBoundingClientRect();
                const x = (e.clientX - rect.left) * chart.getWidth() / rect.width;
                const y = (e.clientY - rect.top) * chart.getHeight() / rect.height;
                // 排除标题、图例、右侧缩放条和底部轴刻度，保留左侧词名区域。
                if (x < 0 || x > chart.getWidth() - 44 ||
                    !chart.containPixel({ gridIndex: 0 }, [chart.getWidth() / 2, y])) return;
                const i = chart.convertFromPixel({ yAxisIndex: 0 }, y);
                const name = displayTerms[Math.round(i)];
                if (name) handleClick({ name });
              }}
            >
              <ReactECharts
                ref={chartRef}
                option={option}
                style={{ width: '100%', height: V3_CONFIG.chartHeight }}
                onEvents={evidenceMode ? {} : { click: handleClick }}
                opts={{ renderer: V3_CONFIG.renderer }}
              />
            </div>
          )}
        </>
      )}
      {scopeAlert}
    </div>
  );
}
