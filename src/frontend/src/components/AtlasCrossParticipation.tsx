import { useEffect, useMemo, useState } from 'react';
import {
  buildDailySeries,
  buildTopicBars,
  getIncludedEvidence,
  getOtherCandidateEvidence,
  getUnclassifiedEvidence,
  getVisibleCrossPairs,
  summarizeCrossPair,
  type CrossCommunityFilter,
  type CrossParticipationData,
} from './crossParticipationStats';

const CROSS_DATA_PATH = 'data/cross_participation_2024.json';

/**
 * 默认 Atlas 的 V5 跨阵营补充视图（深色主题，无 ECharts/AntD 依赖）。
 * 数据是 2024 补充参考层，独立于上方 A7 的 2008–2021 时间与主题筛选。
 */
export default function AtlasCrossParticipation() {
  const [data, setData] = useState<CrossParticipationData | null>(null);
  const [error, setError] = useState('');
  const [pairKey, setPairKey] = useState<string | null>(null);
  const [community, setCommunity] = useState<CrossCommunityFilter>('all');

  useEffect(() => {
    let cancelled = false;
    fetch(import.meta.env.BASE_URL + CROSS_DATA_PATH)
      .then((res) => {
        if (!res.ok) throw new Error(CROSS_DATA_PATH + ' ' + res.status);
        return res.json();
      })
      .then((json) => {
        if (!cancelled) setData(json as CrossParticipationData);
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const pairs = useMemo(() => getVisibleCrossPairs(data), [data]);
  const pair = pairs.find((p) => p.pair === pairKey) ?? pairs[0] ?? null;
  const taxonomy = data?.topic_taxonomy ?? {};
  const bars = useMemo(
    () => (pair ? buildTopicBars(pair, taxonomy) : []),
    [pair, taxonomy],
  );
  const daily = useMemo(
    () =>
      pair
        ? buildDailySeries(pair, community, taxonomy)
        : { dates: [], series: [] },
    [pair, community, taxonomy],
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

  if (error) {
    return (
      <div className="xnotice" role="status">
        跨阵营补充数据加载失败：{error}
      </div>
    );
  }
  if (!data || !pair) {
    return <div className="xloading">正在载入逐条复核的跨阵营补充数据…</div>;
  }

  const maxBar = Math.max(...bars.map((b) => b.count), 1);
  const columns = daily.dates.map((date, i) => {
    const segments = daily.series
      .map((s) => ({
        code: s.code,
        label: s.label,
        color: s.color,
        value: s.data[i],
      }))
      .filter((s) => s.value > 0);
    return {
      date,
      total: segments.reduce((sum, s) => sum + s.value, 0),
      segments,
    };
  });
  const maxDay = Math.max(...columns.map((c) => c.total), 1);
  const labelEvery = Math.max(1, Math.ceil(columns.length / 8));

  const included = getIncludedEvidence(data);
  const otherCandidates = getOtherCandidateEvidence(data);
  const unclassified = getUnclassifiedEvidence(data);
  const directional = data.classification.included_directions;
  const sideText = directional
    .map((direction) => {
      const names = included
        .filter((c) => c.candidate === direction)
        .map((c) => c.community);
      return `${direction}：${names.join('、')}`;
    })
    .join('；');
  const supported = pairs.filter((p) => p.support === 'supported');
  const supportedText = supported.length
    ? supported.map((p) => `${p.a} ↔ ${p.b}`).join('、')
    : '无';
  const split = [pair.a, pair.b]
    .map((name) => {
      const row = pair.by_community.find((x) => x.community === name);
      return `${name} ${row?.messages ?? 0}`;
    })
    .join(' + ');
  const scopeLabel =
    community === 'a' ? pair.a : community === 'b' ? pair.b : '两社区合计';

  return (
    <section className="xatlas" id="atlas-cross-participation" aria-label="跨阵营共同参与及讨论话题">
      <div className="xhead">
        <strong>跨阵营共同参与及讨论话题</strong>
        <span className="xtag">A5 补充参考层</span>
        <span className="xtag">方向候选 · 待独立复核</span>
        <small>独立于上方 A7 时间/主题筛选 · 2024-07-01 至 2024-12-01（UTC，左闭右开）</small>
      </div>

      <details className="scopeFold"><summary>统计口径 · 共同参与不等于直接回复，社区方向不代表个人立场</summary>
      <div className="xnotice">
        <b>
          仅 {data.classification.included_count}/{data.communities.length} 个社区纳入两党方向对照；
          {data.classification.unclassified_count} 个未分类（未分类 ≠ 中立）。
        </b>{' '}
        {sideText}。另有 {otherCandidates.map((c) => `${c.community}（${c.candidate}，${c.confidence}）`).join('、')}
        有方向线索但不并入跨阵营对照。社区方向均为待独立复核的候选，<b>不代表成员个人立场</b>。
        {supported.length > 0 ? (
          <>
            {' '}这批组合中达到 A5 支持门槛的是 <b>{supportedText}</b>；其余为低支持，仅作探索。
          </>
        ) : (
          ' 这批组合均未达到 A5 支持门槛。'
        )}{' '}
        原始语料没有父节点 ID，<b>direct_replies 不可观测</b>；共同活跃账号数与消息数都不是直接回复次数。
        </div>
      </details>

      <div className="xpairs" role="group" aria-label="暂定跨阵营组合">
        <small>暂定跨阵营组合</small>
        {pairs.map((p) => (
          <button
            key={p.pair}
            className={pairs.indexOf(p) === pairs.indexOf(pair) ? 'on' : ''}
            onClick={() => {
              setPairKey(p.pair);
              setCommunity('all');
            }}
          >
            {p.a} ↔ {p.b} · {p.support === 'supported' ? '达到支持门槛' : '低支持'}
          </button>
        ))}
      </div>

      {pair.support !== 'supported' && (
        <div className="xlow">
          低支持组：仅 {pair.shared_accounts} 个共同活跃账号、{pair.messages} 条消息；
          按 A5 口径不进入默认结论，只作探索展示。
        </div>
      )}

      <div className="xmetrics">
        <div className="xmetric">
          <small>共同活跃账号</small>
          <b>{pair.shared_accounts} 个</b>
          <span>全期在两社区都发过消息；不是同日必须活跃</span>
        </div>
        <div className="xmetric">
          <small>两社区合计消息</small>
          <b>{pair.messages} 条</b>
          <span>{split}</span>
        </div>
        <div className="xmetric">
          <small>多标签消息</small>
          <b>{summary.multiLabelMessages} 条</b>
          <span>
            占 {((summary.multiLabelMessages / pair.messages) * 100).toFixed(1)}%；多标签额外命中{' '}
            {summary.extraHits} 次
          </span>
        </div>
        <div className="xmetric">
          <small>主题命中次数</small>
          <b>{summary.topicHits} 次</b>
          <span>
            含 O 其他 {pair.topics.O ?? 0} 次、U 语境不足 {pair.topics.U ?? 0} 次
          </span>
        </div>
      </div>

      <div className="xcharts">
        <div className="xcard">
          <h4>讨论话题 · 逐条语境多标签</h4>
          <div className="xbars">
            {bars.map((b) => (
              <div
                className="xbar"
                key={b.code}
                title={`${b.label}（${b.code}）：${b.count} 条，占该对消息 ${(b.share * 100).toFixed(1)}%（多标签，比例不可相加）`}
              >
                <span className="xbar-label">
                  {b.label}
                  <small>{b.code}</small>
                </span>
                <span className="xbar-track">
                  <span
                    className="xbar-fill"
                    style={{ width: `${(b.count / maxBar) * 100}%`, background: b.color }}
                  />
                </span>
                <b>{b.count}</b>
              </div>
            ))}
          </div>
          <small className="xcap">
            同一条消息可命中多个主题，所以各主题计数之和大于消息数；O（其他）与 U（语境不足）互斥并单独使用。
            标题同文的 {pair.title_matches} 条消息仍计入分母。
          </small>
        </div>

        <div className="xcard">
          <div className="xday-tools">
            <h4>按日讨论话题 · {scopeLabel}</h4>
            <div role="group" aria-label="按日话题的社区范围">
              {(
                [
                  ['all', '两社区合计'],
                  ['a', `仅 ${pair.a}`],
                  ['b', `仅 ${pair.b}`],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  className={community === key ? 'on' : ''}
                  onClick={() => setCommunity(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="xlegend" aria-hidden="true">
            {daily.series.map((s) => (
              <span key={s.code}>
                <i style={{ background: s.color }} />
                {s.label}
              </span>
            ))}
          </div>
          {columns.length === 0 ? (
            <p>该社区范围没有消息。</p>
          ) : (
            <div className="xday-scroll">
              <div
                className="xday-plot"
                style={{ minWidth: Math.max(columns.length * 12, 420) }}
                role="img"
                aria-label={`按日话题堆叠柱图，${columns.length} 个有发言的日期，单日最高 ${maxDay} 次主题命中`}
              >
                {columns.map((col, i) => (
                  <div
                    className="xday-col"
                    key={col.date}
                    title={`${col.date}｜${col.segments
                      .map((s) => `${s.label} ${s.value} 次`)
                      .join('；')}｜合计 ${col.total} 次（多标签）`}
                  >
                    <div className="xday-stack">
                      {col.segments.map((s) => (
                        <span
                          key={s.code}
                          className="xday-seg"
                          style={{
                            height: `${(s.value / maxDay) * 100}%`,
                            background: s.color,
                          }}
                        />
                      ))}
                    </div>
                    <small className="xday-date">
                      {i % labelEvery === 0 ? col.date.slice(5) : '\u00a0'}
                    </small>
                  </div>
                ))}
              </div>
            </div>
          )}
          <small className="xcap">
            纵轴为话题代码的命中次数（含 O/U）；同一条消息可命中多个主题而重复计入，不能当作消息条数，
            也不能据此反推每日共同账号数。单日最高 {maxDay} 次。
          </small>
        </div>
      </div>

      <details className="xdetails">
        <summary>查看逐条复核主题定义、23 个社区方向证据与口径</summary>
        <p>
          <b>标注方法：</b>
          {data.review.annotation_method}；独立复核状态：{data.review.independent_review}。
          逐条阅读正文、标题及同一消息串前文后给出多标签代码；O 与 U 互斥并单独使用。
        </p>
        <div className="xdefs">
          {Object.entries(data.topic_taxonomy).map(([code, label]) => (
            <span key={code}>
              <b>
                {code} · {label}
              </b>
              ：{data.topic_definitions[code] ?? '—'}
            </span>
          ))}
        </div>
        <div className="xtable-wrap">
          <table className="xtable">
            <thead>
              <tr>
                <th>社区</th>
                <th>候选方向</th>
                <th>置信度</th>
                <th>纳入对照</th>
                <th>2024 年证据</th>
                <th>来源</th>
              </tr>
            </thead>
            <tbody>
              {data.communities.map((c) => (
                <tr key={c.community}>
                  <td>r/{c.community}</td>
                  <td>{c.candidate}</td>
                  <td>{c.confidence}</td>
                  <td>{c.in_directional_comparison ? '是' : '否'}</td>
                  <td>{c.evidence_2024}</td>
                  <td>{c.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          <b>未分类（{unclassified.length} 个）：</b>
          {unclassified.map((c) => c.community).join('、')}。
        </p>
        <p>{data.method}</p>
        <p>{data.counting}</p>
        <p>{data.limitation}</p>
      </details>
    </section>
  );
}
