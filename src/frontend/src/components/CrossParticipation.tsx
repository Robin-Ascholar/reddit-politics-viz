import { useEffect, useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';
import { Alert, Empty, Segmented, Spin, Tag } from 'antd';
import {
  buildDailySeries,
  buildTopicBars,
  getIncludedEvidence,
  getOtherCandidateEvidence,
  getUnclassifiedEvidence,
  getVisibleCrossPairs,
  selectDefaultCrossPair,
  summarizeCrossPair,
  type CrossCommunityEvidence,
  type CrossCommunityFilter,
  type CrossParticipationData,
  type CrossParticipationPair,
} from './crossParticipationStats';

const CROSS_DATA_PATH = 'data/cross_participation_2024.json';
const CHART_HEIGHT = 320;

function Metric({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div
      style={{
        background: '#fafafa',
        border: '1px solid #f0f0f0',
        borderRadius: 8,
        padding: '8px 12px',
        minWidth: 0,
      }}
    >
      <div style={{ color: '#8c8c8c', fontSize: 12 }}>{label}</div>
      <div style={{ fontSize: 20, fontWeight: 600, lineHeight: 1.5 }}>{value}</div>
      {hint && <div style={{ color: '#8c8c8c', fontSize: 11 }}>{hint}</div>}
    </div>
  );
}

function supportLabel(pair: CrossParticipationPair): string {
  return pair.support === 'supported' ? '达到支持门槛' : '低支持 · 仅探索';
}

function communityLine(c: CrossCommunityEvidence): string {
  return `r/${c.community}（${c.candidate}，置信度${c.confidence}；${c.review_status}）`;
}

/**
 * V5 的跨阵营补充视图：读取经逐条复核后的 cross_participation_2024.json。
 * 社区只有 3/23 个纳入两党方向对照；不推断账号立场，不把共同参与写成直接回复。
 */
export default function CrossParticipation() {
  const [data, setData] = useState<CrossParticipationData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pairKey, setPairKey] = useState<string | null>(null);
  const [community, setCommunity] = useState<CrossCommunityFilter>('all');

  useEffect(() => {
    let cancelled = false;
    const base = import.meta.env.BASE_URL;
    setLoading(true);
    setError(null);
    fetch(base + CROSS_DATA_PATH)
      .then((res) => {
        if (!res.ok) throw new Error(CROSS_DATA_PATH + ' ' + res.status);
        return res.json();
      })
      .then((json) => {
        if (!cancelled) setData(json as CrossParticipationData);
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

  const visiblePairs = useMemo(() => getVisibleCrossPairs(data), [data]);
  const taxonomy = data?.topic_taxonomy ?? {};

  useEffect(() => {
    if (visiblePairs.length === 0) {
      setPairKey(null);
      return;
    }
    if (!pairKey || !visiblePairs.some((p) => p.pair === pairKey)) {
      setPairKey(selectDefaultCrossPair(data)?.pair ?? null);
      setCommunity('all');
    }
  }, [data, visiblePairs, pairKey]);

  const pair = visiblePairs.find((p) => p.pair === pairKey) ?? null;

  const topicBars = useMemo(
    () => (pair ? buildTopicBars(pair, taxonomy) : []),
    [pair, taxonomy],
  );
  const summary = useMemo(
    () =>
      pair
        ? summarizeCrossPair(pair)
        : {
            messages: 0,
            topicHits: 0,
            multiLabelMessages: 0,
            extraHits: 0,
            titleMatches: 0,
            residualMessages: 0,
          },
    [pair],
  );
  const daily = useMemo(
    () =>
      pair
        ? buildDailySeries(pair, community, taxonomy)
        : { dates: [], series: [] },
    [pair, community, taxonomy],
  );

  const topicOption = useMemo<EChartsOption>(() => {
    if (!pair) return {};
    return {
      title: {
        text: '讨论话题（逐条语境多标签）',
        left: 0,
        top: 0,
        textStyle: { fontSize: 13, fontWeight: 600 },
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [params];
          const first = list[0] as { dataIndex?: number } | undefined;
          const bar =
            first?.dataIndex !== undefined ? topicBars[first.dataIndex] : undefined;
          if (!bar) return '';
          const extra = bar.isResidual
            ? '<br/>兜底类别（O 其他 / U 语境不足），单独使用，不与别的代码并用'
            : '';
          return (
            `<b>${bar.label}（${bar.code}）</b><br/>` +
            `${bar.count} 条消息（占该对消息 ${(bar.share * 100).toFixed(1)}%）` +
            `<br/>同一条消息可命中多类，比例不可相加${extra}`
          );
        },
      },
      grid: { left: 8, right: 56, top: 40, bottom: 8, containLabel: true },
      xAxis: {
        type: 'value',
        minInterval: 1,
        splitLine: { lineStyle: { type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        data: topicBars.map((b) => b.label),
        inverse: true,
        axisTick: { show: false },
      },
      series: [
        {
          name: '消息数',
          type: 'bar',
          barMaxWidth: 22,
          data: topicBars.map((b) => ({
            value: b.count,
            itemStyle: { color: b.color, borderRadius: [0, 4, 4, 0] },
          })),
          label: { show: true, position: 'right' },
        },
      ],
    };
  }, [pair, topicBars]);

  const dailyOption = useMemo<EChartsOption>(() => {
    return {
      title: {
        text: '按日讨论话题（逐条复核，堆叠，UTC）',
        left: 0,
        top: 0,
        textStyle: { fontSize: 13, fontWeight: 600 },
      },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params: unknown) => {
          const list = (Array.isArray(params) ? params : [params]) as Array<{
            axisValue?: string;
            seriesName?: string;
            value?: number;
          }>;
          if (list.length === 0) return '';
          const rows = list.filter((x) => Number(x.value ?? 0) > 0);
          const total = rows.reduce((sum, x) => sum + Number(x.value ?? 0), 0);
          return [
            `<b>${list[0].axisValue ?? ''}</b>`,
            ...rows.map((x) => `${x.seriesName}：${x.value} 次`),
            `合计 ${total} 次（多标签重复计入各主题）`,
          ].join('<br/>');
        },
      },
      legend: {
        type: 'plain',
        top: 26,
        left: 0,
        right: 0,
        itemWidth: 12,
        itemHeight: 8,
        itemGap: 8,
        textStyle: { fontSize: 11 },
      },
      grid: { left: 8, right: 16, top: 98, bottom: 8, containLabel: true },
      xAxis: {
        type: 'category',
        data: daily.dates,
        axisLabel: { hideOverlap: true, formatter: (value: string) => value.slice(5) },
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        splitLine: { lineStyle: { type: 'dashed' } },
      },
      series: daily.series.map((s) => ({
        name: s.label,
        type: 'bar',
        stack: 'topic',
        barMaxWidth: 18,
        itemStyle: { color: s.color },
        emphasis: { focus: 'series' },
        data: s.data,
      })),
    };
  }, [daily]);

  if (loading) {
    return <Spin style={{ display: 'block', padding: '24px 0' }} />;
  }
  if (error) {
    return (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={`跨阵营补充数据加载失败：${error}`}
        style={{ marginTop: 16 }}
      />
    );
  }
  if (!data || !pair) return null;

  const included = getIncludedEvidence(data);
  const otherCandidates = getOtherCandidateEvidence(data);
  const unclassified = getUnclassifiedEvidence(data);
  const totalCommunities = data.communities.length;
  const directional = data.classification.included_directions;
  const sideText = directional
    .map((direction) => {
      const names = included
        .filter((c) => c.candidate === direction)
        .map((c) => c.community);
      return `${direction} ${names.join('、')}`;
    })
    .join('；');
  const otherText = otherCandidates
    .map((c) => `${c.community}（${c.candidate}，${c.confidence}）`)
    .join('、');
  const noSharedPairs = data.pairs.length - visiblePairs.length;
  const supportedNames = visiblePairs
    .filter((p) => p.support === 'supported')
    .map((p) => `${p.a} ↔ ${p.b}`);
  const split = [pair.a, pair.b]
    .map((name) => {
      const row = pair.by_community.find((x) => x.community === name);
      return `${name} ${row?.messages ?? 0}`;
    })
    .join(' + ');
  const oCount = pair.topics.O ?? 0;
  const uCount = pair.topics.U ?? 0;
  const multiShare =
    pair.messages > 0 ? ((summary.multiLabelMessages / pair.messages) * 100).toFixed(1) : '0.0';

  return (
    <div
      id="cross-participation"
      role="region"
      aria-label="跨阵营共同参与及讨论话题"
      style={{
        marginTop: 20,
        paddingTop: 16,
        borderTop: '1px solid #f0f0f0',
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 8,
          marginBottom: 8,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span style={{ fontWeight: 600, fontSize: 15 }}>跨阵营共同参与及讨论话题</span>
          <Tag color="purple">A5 补充参考层</Tag>
          <Tag color="gold">方向候选 · 待独立复核</Tag>
        </div>
        <span style={{ color: '#8c8c8c', fontSize: 12 }}>
          统计期 {data.period_utc[0]} 至 {data.period_utc[1]}（UTC，左闭右开）
        </span>
      </div>

      <Alert
        type="warning"
        showIcon
        message={`仅 ${data.classification.included_count}/${totalCommunities} 个社区纳入两党方向对照；${data.classification.unclassified_count} 个未分类（未分类 ≠ 中立）`}
        description={
          <span>
            {sideText}。{otherText} 有方向线索但不并入跨阵营对照。所有社区方向均为待独立复核的候选，
            <strong>不代表成员个人立场</strong>。
            {supportedNames.length > 0 ? (
              <>
                {' '}这批暂定跨阵营组合中，达到 A5 支持门槛的是{' '}
                <strong>{supportedNames.join('、')}</strong>；其余为低支持。
              </>
            ) : (
              ' 这批暂定跨阵营组合均未达到 A5 支持门槛。'
            )}{' '}
            原始语料没有父节点 ID，<strong>direct_replies 不可观测</strong>；
            共同活跃账号数与消息数都不是直接回复次数，也不是直接互动人数。
          </span>
        }
      />

      <div style={{ marginTop: 12, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <span style={{ color: '#595959', fontSize: 12 }}>暂定跨阵营组合</span>
        <div style={{ maxWidth: '100%', overflowX: 'auto' }}>
          <Segmented
            size="small"
            value={pair.pair}
            onChange={(value) => {
              setPairKey(String(value));
              setCommunity('all');
            }}
            options={visiblePairs.map((p) => ({
              label: `${p.a} ↔ ${p.b} · ${supportLabel(p)}`,
              value: p.pair,
            }))}
          />
        </div>
      </div>
      {noSharedPairs > 0 && (
        <div style={{ color: '#8c8c8c', fontSize: 12, marginTop: 6 }}>
          另有 {noSharedPairs} 个纳入对照的社区组合共同账号为 0 且为低支持，按 A5
          口径不能当作“已确认无关系”，这里不展示。
        </div>
      )}

      {pair.support !== 'supported' && (
        <Alert
          type="warning"
          showIcon
          style={{ marginTop: 10 }}
          message={`低支持组：仅 ${pair.shared_accounts} 个共同活跃账号、${pair.messages} 条消息；按 A5 口径不进入默认结论，只作探索展示。`}
        />
      )}

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
          gap: 8,
          marginTop: 12,
        }}
      >
        <Metric
          label="共同活跃账号"
          value={`${pair.shared_accounts} 个`}
          hint="全期在两社区都发过消息；不是同日必须活跃"
        />
        <Metric
          label="两社区合计消息"
          value={`${pair.messages} 条`}
          hint={split}
        />
        <Metric
          label="多标签消息"
          value={`${summary.multiLabelMessages} 条`}
          hint={`占 ${multiShare}%；多标签额外命中 ${summary.extraHits} 次`}
        />
        <Metric
          label="主题命中次数"
          value={`${summary.topicHits} 次`}
          hint={`含 O 其他 ${oCount} 次、U 语境不足 ${uCount} 次`}
        />
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))',
          gap: 16,
          marginTop: 12,
        }}
      >
        <ReactECharts
          option={topicOption}
          notMerge
          style={{ width: '100%', height: CHART_HEIGHT }}
          opts={{ renderer: 'canvas' }}
        />
        <div>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              flexWrap: 'wrap',
              marginBottom: 4,
            }}
          >
            <span style={{ color: '#8c8c8c', fontSize: 12 }}>话题曲线的社区范围</span>
            <Segmented
              size="small"
              value={community}
              onChange={(value) => setCommunity(value as CrossCommunityFilter)}
              options={[
                { label: '两社区合计', value: 'all' },
                { label: `仅 ${pair.a}`, value: 'a' },
                { label: `仅 ${pair.b}`, value: 'b' },
              ]}
            />
          </div>
          {daily.dates.length === 0 ? (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description="该社区范围没有消息"
              style={{ padding: '48px 0' }}
            />
          ) : (
            <ReactECharts
              option={dailyOption}
              notMerge
              style={{ width: '100%', height: CHART_HEIGHT }}
              opts={{ renderer: 'canvas' }}
            />
          )}
          <div style={{ color: '#8c8c8c', fontSize: 12 }}>
            纵轴为话题代码的命中次数（含 O/U 兜底类别）；同一条消息可命中多个主题而重复计入，
            不能当作消息条数，也不能据此反推每日共同账号数。标题同文的 {pair.title_matches} 条消息保留在分母中。
          </div>
        </div>
      </div>

      <details style={{ marginTop: 10, color: '#8c8c8c', fontSize: 12 }}>
        <summary style={{ cursor: 'pointer' }}>
          查看逐条复核主题定义、23 个社区证据与口径
        </summary>
        <div style={{ marginTop: 6, lineHeight: 1.9 }}>
          <div>
            <strong>标注方法：</strong>
            {data.review.annotation_method}；独立复核状态：{data.review.independent_review}
            。逐条阅读正文、标题及同一消息串前文后给出多标签代码；O 与 U 互斥并单独使用。
          </div>
          <ul style={{ margin: '6px 0', paddingLeft: 18 }}>
            {Object.entries(data.topic_taxonomy).map(([code, label]) => (
              <li key={code}>
                <strong>
                  {code} · {label}
                </strong>
                ：{data.topic_definitions[code] ?? '—'}
              </li>
            ))}
          </ul>
          <div style={{ overflowX: 'auto' }}>
            <table
              style={{
                width: '100%',
                borderCollapse: 'collapse',
                fontSize: 11,
                lineHeight: 1.6,
              }}
            >
              <thead>
                <tr>
                  <th style={{ textAlign: 'left', padding: '4px 6px' }}>社区</th>
                  <th style={{ textAlign: 'left', padding: '4px 6px' }}>候选方向</th>
                  <th style={{ textAlign: 'left', padding: '4px 6px' }}>置信度</th>
                  <th style={{ textAlign: 'left', padding: '4px 6px' }}>纳入对照</th>
                  <th style={{ textAlign: 'left', padding: '4px 6px' }}>2024 年证据</th>
                  <th style={{ textAlign: 'left', padding: '4px 6px' }}>来源</th>
                </tr>
              </thead>
              <tbody>
                {data.communities.map((c) => (
                  <tr key={c.community} style={{ borderTop: '1px solid #f0f0f0' }}>
                    <td style={{ padding: '4px 6px', whiteSpace: 'nowrap' }}>r/{c.community}</td>
                    <td style={{ padding: '4px 6px', whiteSpace: 'nowrap' }}>{c.candidate}</td>
                    <td style={{ padding: '4px 6px', whiteSpace: 'nowrap' }}>{c.confidence}</td>
                    <td style={{ padding: '4px 6px', whiteSpace: 'nowrap' }}>
                      {c.in_directional_comparison ? '是' : '否'}
                    </td>
                    <td style={{ padding: '4px 6px' }}>{c.evidence_2024}</td>
                    <td style={{ padding: '4px 6px', wordBreak: 'break-all' }}>{c.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div style={{ marginTop: 6 }}>
            纳入对照：{included.map(communityLine).join('；')}。
          </div>
          <div>
            有方向线索但不纳入：{otherCandidates.map(communityLine).join('；')}。
          </div>
          <div>
            未分类：{unclassified.map((c) => c.community).join('、')}。
          </div>
          <div style={{ marginTop: 6 }}>{data.method}</div>
          <div>{data.counting}</div>
          <div>{data.limitation}</div>
          <div style={{ marginTop: 4 }}>
            {pair.title_matches} 条消息的正文与标题相同，仍保留在消息分母中按可见标题编码。
          </div>
        </div>
      </details>
    </div>
  );
}
