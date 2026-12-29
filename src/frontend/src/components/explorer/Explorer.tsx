import { highlightedParts } from "../../services/a6";
import { useState, useEffect, useMemo, useRef } from "react";
import {
  searchA6,
  Entry,
  topicNames,
  topicTags,
  webUrl,
} from "../../services/a6";
import "./explorer.css";
const labels = { ...topicNames, other: "未标注" } as Record<string, string>;
const ids = Object.keys(labels);
const colors = { L: "#62acff", C: "#ff8075" };
type XY = { x: number; y: number };
const initial = { x: 0, y: 0, k: 1 };
function arrange(rows: Entry[], width: number) {
  const groups = ids.map(() => [] as Entry[]);
  for (const r of rows) {
    const tag = topicTags(r).find((t) => ids.includes(t)) || "other";
    groups[ids.indexOf(tag)].push(r);
  }
  return groups.map((list, i) => {
    const x =
        (width / 800) *
        (i % 7 < 4 ? 100 + 200 * (i % 7) : 200 + 200 * ((i % 7) - 4)),
      y = 78 + 155 * (Math.floor(i / 7) * 2 + Number(i % 7 >= 4));
    return {
      x,
      y,
      id: ids[i],
      dots: list.map((r, j) => {
        const a = j * 2.399963,
          d = Math.sqrt(j) * Math.min(6, 56 / Math.sqrt(list.length));
        return {
          r,
          x: x + d * Math.cos(a),
          y: y + d * Math.sin(a),
          id: ids[i],
          color: colors[r.g as "C" | "L"],
        };
      }),
    };
  });
}
type Dot = ReturnType<typeof arrange>[number]["dots"][number];
import Projection from "./Projection";
export default function Explorer(){return new URLSearchParams(location.search).get("space")==="a7"?<Projection/>:<EvidenceSpace/>}
let evidenceCache: Entry[] | undefined;
export function EvidenceSpace({scope,rails,folded=0}:{rails?:React.ReactNode;folded?:number;scope?:{low:string;high:string;topic:string;word:string;group:string;source:string;limited:boolean}}) {
  const [dated, setDated] = useState(!!scope?.limited);
  const [linkedWord, setLinkedWord] = useState(scope?.word || "");
  const [inherited, setInherited] = useState(!!scope?.topic);
  const period = dated && scope
    ? scope.low + " 至 " + new Date(Date.parse(scope.high)-86400000).toISOString().slice(0,10)
    : "";

  const [rows, setRows] = useState<Entry[]>(()=>evidenceCache || []),
    [error, fail] = useState(""),
    [tag, select] = useState(scope?.topic || ""),
    [g, group] = useState(scope?.group||""),
    [q, search] = useState(""),
    [year, setYear] = useState(""),
    [v, view] = useState(initial),
    [brush, mode] = useState<false | true | "free">(false),
    [path, line] = useState<XY[]>([]),
    [box, draw] = useState<XY & { width: number; height: number }>(),
    [picked, pick] = useState<Dot[]>(),
    [hover, over] = useState<Dot>(),
    [index, page] = useState(0);
  const drag = useRef<{ p: XY; v: typeof initial; topic?: string; d?: Dot }>();
  useEffect(() => {
    if(evidenceCache)return;
    const c = new AbortController();
    searchA6({}, c.signal, () => {})
      .then(data=>{evidenceCache=data;setRows(data)})
      .catch((e) => {
        if (!c.signal.aborted) fail(String(e));
      });
    return () => c.abort();
  }, []);

  const [event, eventSet] = useState(""),
    [phase, phaseSet] = useState(""),
    [run, play] = useState(false);
  const [wide, setWide] = useState(() => window.innerWidth >= 1350);
  useEffect(() => {
    const f = () => {
      if (window.innerWidth >= 1350 !== wide) {
        setWide(!wide);
        clear();
        view(initial);
      }
    };
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, [wide]);
  const width = wide ? 1060 : 800;
  const layout = useMemo(() => arrange(rows, width), [rows, width]);
  // Facet counts exclude the selected topic. Playback also ignores the incoming dates.
  const pool = useMemo(() => layout.flatMap(t => t.dots).filter(({r}) =>
            (!linkedWord || r.excerpt?.toLowerCase().match(/[a-z]+/g)?.includes(linkedWord)) &&
            (!g || g === r.g) &&
            (!event ||
              (r.event_id === event && (!phase || phase === r.phase))) &&
            [r.excerpt, r.source, r.term, r.share_id]
              .join(" ")
              .toLowerCase()
              .includes(q.trim().toLowerCase()),
        ),
    [layout, g, event, phase, q, linkedWord],
  );
  const inPeriod = (d: Dot) => !dated || !scope ||
    (d.r.date_utc >= scope.low && d.r.date_utc < scope.high);
  const available = pool.filter(d => inPeriod(d) && d.r.date_utc.startsWith(year));
  const matching = pool.filter(d => !tag || (inherited
    ? d.r.topics?.split(/\s+/).includes(tag) : d.id === tag));
  const context = matching.filter(inPeriod);
  const years = [...new Set(matching.map(d=>d.r.date_utc.slice(0,4)))].sort();
  const nextYear = years.find(y => y > year);
  useEffect(() => {
    if (!run) return;
    const timer = setTimeout(() => {
      if (!nextYear) { play(false); return; }
      over(undefined);
      page(0);
      setYear(nextYear);
    }, 1400);
    return () => clearTimeout(timer);
  }, [run, year, nextYear]);

  function toggleTopic(id:string) {
    clear();
    setInherited(false);
    select(tag === id ? "" : id);
    view(initial);
  }
  const active = context.filter(d => d.r.date_utc.startsWith(year));
  const set = new Set(active),
    chosen = picked ?? active,
    lit = new Set(chosen),
    focus = hover ?? chosen[index],
    r = focus?.r;
  const n = chosen.filter((d) => d.r.g === "L").length;
  const [trail, back] = useState<{ dots: Dot[] | undefined; label: string }[]>(
    [],
  );
  function drill(dots: Dot[], label: string) {
    play(false);
    back([...trail, { dots: picked, label }]);
    pick(dots);
    page(0);
    over(undefined);
  }
  function clear() {
    play(false);
    back([]);
    pick(undefined);
    page(0);
    over(undefined);
    draw(undefined);
    line([]);
  }
  function reset() {
    setDated(false); setLinkedWord(""); setInherited(false);
    encode(false);
    clear();
    view(initial);
    select("");
    group("");
    search("");
    setYear("");
    mode(false);
    eventSet("");
    phaseSet("");
  }
  function zoom(scale: number, x = width / 2, y = 310) {
    const k = Math.max(1, Math.min(6, v.k * scale));
    view(
      k === 1
        ? initial
        : { x: x - ((x - v.x) * k) / v.k, y: y - ((y - v.y) * k) / v.k, k },
    );
  }
  function pos(
    e: React.PointerEvent<SVGSVGElement> | React.WheelEvent<SVGSVGElement>,
  ) {
    return new DOMPoint(e.clientX, e.clientY).matrixTransform(
      e.currentTarget.getScreenCTM()!.inverse(),
    );
  }
  function rect(a: XY, b: XY) {
    return {
      x: Math.min(a.x, b.x),
      y: Math.min(a.y, b.y),
      width: Math.abs(a.x - b.x),
      height: Math.abs(a.y - b.y),
    };
  }
  const [byTopic, encode] = useState(false);
  const sparse = chosen.length <= 60;
  const keyword = trail
    .filter((step) => step.label.startsWith("#"))
    .at(-1)
    ?.label.slice(1);
  const totals = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const row of rows) {
      const y = row.date_utc.slice(0, 4);
      counts[y] = (counts[y] || 0) + 1;
    }
    return counts;
  }, [rows]);
  if (!rows.length)
    return (
      <div className="atlas">
        {error || "正在读取 A6 摘录…"} <a href="?">返回分析页</a>
      </div>
    );
  return (
    <div className="atlas">
      <header className="eTitle">
        <strong>摘录探索 <small>　A6 预选摘录 · 按记录计数，正文可重复</small></strong>
        <div>
          {scope && (period || inherited || linkedWord || (g && g===scope.group)) && (
            <button title="清除筛选并查看全部摘录，不影响原页面" onClick={reset}>
              来自{scope.source} · 解除联动
            </button>
          )}
          {period && <button onClick={()=>{clear();setDated(false)}}>{period} ×</button>}
          {tag && <button onClick={()=>toggleTopic(tag)}>{labels[tag]} ×</button>}
          {linkedWord && <button onClick={()=>{clear();setLinkedWord("")}}>{linkedWord} ×</button>}
        </div>
      </header>
      <Compare
        dots={chosen}
        pause={() => play(false)}
        description={
          [
            period, linkedWord,
            event,
            phase === "before" ? "事件前" : phase === "after" ? "事件后" : "",
            year,
            g === "L" ? "自由派" : g === "C" ? "保守派" : "",
            labels[tag],
            q,
            ...trail.map((t) => t.label),
            picked && !trail.length ? "图中选择" : "",
          ]
            .filter(Boolean)
            .join(" · ") || "全部摘录"
        }
      />
      <main className={rails ? "atlasRails fold"+folded : undefined}>
        <aside>
          <header>
            <b>筛选摘录</b>
            <button onClick={reset}>重置</button>
          </header>
          <select
            aria-label="事件样例"
            value={event}
            onChange={(e) => {
              clear();
              setDated(false); setLinkedWord(""); setInherited(false);
              eventSet(e.target.value);
              phaseSet("");
              setYear("");
              select("");
              group("");
              search("");
              view(initial);
            }}
          >
            <option value="">全部摘录 · 事件聚焦</option>
            {Object.entries({
              "2016-11-08": "2016 总统选举",
              "2017-01-20": "2017 总统就职",
              "2018-11-06": "2018 中期选举",
              "2020-05-25": "George Floyd 死亡",
              "2020-11-03": "2020 总统选举",
              "2021-01-06": "国会大厦骚乱",
            }).map(([id, label]) => (
              <option value={id} key={id}>
                {label}
              </option>
            ))}
          </select>
          {event && (
            <div className="phase">
              <small>{event} · 预选事件样例</small>
              <div>
                {["", "before", "after"].map((v, i) => (
                  <button
                    key={v}
                    aria-pressed={v === phase}
                    onClick={() => {
                      clear();
                      phaseSet(v);
                    }}
                  >
                    {["前后", "事件前", "事件后"][i]}
                  </button>
                ))}
              </div>
              <small>前后各预选 18 条，数量不代表热度</small>
            </div>
          )}
          <input
            placeholder="搜索摘录、来源或编号"
            value={q}
            onChange={(e) => {
              clear();
              search(e.target.value);
            }}
          />
          <select
            disabled={!!event}
            value={year}
            onChange={(e) => {
              clear();
              setDated(false);
              setYear(e.target.value);
            }}
          >
            <option value="">{dated ? "联动时段 · UTC" : "全部年份 · UTC"}</option>
            {[...new Set(rows.map((r) => r.date_utc.slice(0, 4)))]
              .sort()
              .reverse()
              .map((y) => (
                <option key={y}>{y}</option>
              ))}
          </select>
          <div>
            {["", "L", "C"].map((a, i) => (
              <button
                key={a}
                aria-pressed={a === g}
                onClick={() => {
                  clear();
                  group(a);
                }}
              >
                {["全部", "自由派", "保守派"][i]}
              </button>
            ))}
          </div>
          <h3>主题分组</h3>
          {layout.map((t) => (
            <button
              className="item"
              key={t.id}
              aria-pressed={tag === t.id}
              onClick={() => toggleTopic(t.id)}
            >
              {labels[t.id]}{" "}
              <span>{available.filter((d) => d.id === t.id).length}</span>
            </button>
          ))}
          <Words dots={chosen} drill={drill} />
        </aside>
        {rails}
        <section>
          <header>
            <div>
              <button aria-pressed={!brush} onClick={() => mode(false)}>
                平移
              </button>
              <button aria-pressed={brush === true} onClick={() => mode(true)}>
                框选
              </button>
              <button
                aria-pressed={brush === "free"}
                onClick={() => mode("free")}
              >
                套索
              </button>
            </div>
            <div>
              <button
                aria-pressed={byTopic}
                title="切换点的颜色编码，主题色对应河流图图例"
                onClick={() => encode(!byTopic)}
              >
                {byTopic ? "点色 · 主题" : "点色 · 社区"}
              </button>
              <button onClick={() => zoom(0.75)}>−</button> {v.k.toFixed(1)}×{" "}
              <button onClick={() => zoom(1.4)}>＋</button>
              <button onClick={() => view(initial)}>全景</button>
            </div>
          </header>
          <div className="sky">
            <svg
              viewBox={`0 0 ${width} 620`}
              style={{
                touchAction: "none",
                cursor: brush ? "crosshair" : "grab",
                width: "100%",
                display: "block",
              }}
              onWheel={(e) => {
                const p = pos(e);
                zoom(e.deltaY > 0 ? 0.85 : 1.18, p.x, p.y);
              }}
              onPointerDown={(e) => {
                if (e.button !== 0) return;
                if (brush === "free") line([pos(e)]);
                play(false);
                const topic = (e.target as Element).closest("[data-topic]")?.getAttribute("data-topic");
                drag.current = { p: pos(e), v, d: hover, topic: topic || undefined };
                over(undefined);
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
              onPointerMove={(e) => {
                const a = drag.current;
                if (!a) return;
                const b = pos(e);
                if (brush === "free") line((old) => [...old, b]);
                else if (brush) draw(rect(a.p, b));
                else
                  view({
                    ...v,
                    x: a.v.x + b.x - a.p.x,
                    y: a.v.y + b.y - a.p.y,
                  });
              }}
              onPointerCancel={() => {
                drag.current = undefined;
                draw(undefined);
                line([]);
              }}
              onPointerUp={(e) => {
                const a = drag.current;
                if (!a) return;
                drag.current = undefined;
                const b = rect(a.p, pos(e));
                draw(undefined);
                line([]);
                if (brush === "free" && path.length >= 3) {
                  drill(
                    chosen.filter((d) =>
                      inside(path, d.x * v.k + v.x, d.y * v.k + v.y),
                    ),
                    "套索",
                  );
                } else if (b.width + b.height < 5) {
                  view(a.v);
                  clear();
                  if (a.d && set.has(a.d)) pick([a.d]);
                  else if (!brush && a.topic) toggleTopic(a.topic);
                } else if (brush) {
                  page(0);
                  back([]);
                  pick(
                    active.filter((d) => {
                      const x = d.x * v.k + v.x,
                        y = d.y * v.k + v.y;
                      return (
                        x >= b.x &&
                        x <= b.x + b.width &&
                        y >= b.y &&
                        y <= b.y + b.height
                      );
                    }),
                  );
                }
              }}
            >
              <g transform={`translate(${v.x} ${v.y}) scale(${v.k})`}>
                {layout.map((t) => (
                  <g key={t.id} data-topic={t.id}>
                    {!brush && <circle cx={t.x} cy={t.y} r={62} fill="transparent" cursor="pointer" />}
                    {sparse && t.dots.some((d) => lit.has(d)) && (
                      <circle
                        cx={t.x}
                        cy={t.y}
                        r={63}
                        fill="#13857309"
                        stroke="#76b9ae"
                        strokeDasharray="3 5"
                        pointerEvents="none"
                      />
                    )}
                    {t.dots.map((d) => (
                      <circle
                        key={d.r.evidence_id}
                        cx={d.x}
                        cy={d.y}
                        r={
                          sparse && lit.has(d)
                            ? focus === d
                              ? 6
                              : 4.5
                            : focus === d
                              ? 4.3
                              : 2.65
                        }
                        fill={
                          byTopic
                            ? bands.find((b) => b.slice(2).includes(t.id))?.[1]
                            : d.color
                        }
                        opacity={
                          lit.has(d)
                            ? 1
                            : sparse
                              ? 0.115
                              : set.has(d)
                                ? 0.23
                                : 0.08
                        }
                        stroke={focus === d ? "#ffffff" : "none"}
                        style={{
                          cursor: "pointer",
                          pointerEvents: set.has(d) ? "auto" : "none",
                        }}
                        onPointerEnter={() => {
                          if (!drag.current) over(d);
                        }}
                        onPointerLeave={() => over(undefined)}
                      />
                    ))}
                    <text
                      x={t.x}
                      y={t.y + 75}
                      role="button" tabIndex={0} aria-pressed={tag===t.id}
                      style={{cursor:"pointer"}}
                      onKeyDown={e=>{
                        if(e.key==="Enter" || e.key===" "){e.preventDefault(); toggleTopic(t.id)}
                      }}
                      textAnchor="middle"
                      fontSize="14"
                      opacity={t.dots.some((d) => lit.has(d)) ? 1 : 0.46}
                      fill={tag === t.id ? "#77ceff" : "#c1d8f1"}
                    >
                      {labels[t.id]}
                      {sparse && t.dots.some((d) => lit.has(d))
                        ? " · " + t.dots.filter((d) => lit.has(d)).length
                        : ""}
                    </text>
                  </g>
                ))}
              </g>
              {path.length > 1 && (
                <polygon
                  points={path.map((p) => p.x + "," + p.y).join(" ")}
                  fillRule="evenodd"
                  fill="#77ceff25"
                  stroke="#77ceff"
                  strokeWidth="2"
                />
              )}
              {box && <rect {...box} fill="#0a91772a" stroke="#77ceff" />}
            </svg>
          </div>
          {!event && (
            <div className="clock">
              <button disabled={!years.length}
                title="按年播放会解除联动日期，保留主题、社区和关键词，跳过无匹配的年份"
                onClick={() => {
                  if (run) {
                    play(false);
                    return;
                  }
                  clear();
                  setDated(false);
                  setYear(year && nextYear ? nextYear : years[0]);
                  play(years.length > 1);
                }}
              >
                {run ? "Ⅱ 暂停" : !years.length ? "无匹配年份" : years.length===1 ? "仅 "+years[0]+" 年" : "▶ 按年播放"}
              </button>
              <b style={{color:"var(--camp-l)"}} aria-live="polite">{year || (dated ? "联动时段" : "全期")}</b>
              <input
                type="range"
                aria-label="播放年份"
                min={0}
                max={years.length}
                aria-valuetext={year || period || "全期"}
                value={year ? years.indexOf(year)+1 : 0}
                onChange={(e) => {
                  clear();
                  setDated(false);
                  setYear(years[Number(e.target.value)-1] || "");
                }}
              />
              <button
                onClick={() => {
                  clear();
                  setDated(false);
                  setYear("");
                }}
              >
                全期
              </button>
            </div>
          )}
          <River
            current={year}
            dots={year && !picked ? context : chosen}
            rows={rows}
            drill={(ds, label) => {
              if (year && !picked) {
                setYear("");
                play(false);
              }
              drill(ds, label);
            }}
          />
          <footer>
            <span>点击主题名切换分组 · 点击亮点查看摘录 · 点击空白取消选择</span>
            <svg
              width="108"
              viewBox={`0 0 ${width} 620`}
              style={{ background: "#0a1626" }}
            >
              {layout.map((t) => (
                <circle key={t.id} cx={t.x} cy={t.y} r="39" fill="#97b2bf" />
              ))}
              <rect
                x={-v.x / v.k}
                y={-v.y / v.k}
                width={width / v.k}
                height={620 / v.k}
                stroke="#00866e"
                strokeWidth="13"
                fill="#00866e15"
              />
            </svg>
          </footer>
        </section>
        <aside>
          <header>
            <b>{picked ? "已选摘录" : "匹配摘录"}</b>
            <button onClick={clear}>取消选择</button>
          </header>
          <strong>{chosen.length}</strong>{" "}
          <span style={{ whiteSpace: "nowrap" }}>
            条 · {new Set(chosen.map((d) => d.r.share_id)).size} 条分享
          </span>
          {!chosen.length && <div role="status">
            {picked ? "选区内没有摘录" : "当前筛选下暂无摘录"}{" "}
            {picked ? <button onClick={clear}>清除选区</button>
              : matching.length && (dated || year)
                ? <button onClick={()=>{clear();setDated(false);setYear("")}}>查看全期 · {matching.length} 条</button>
                : <button onClick={reset}>查看全部摘录</button>}
          </div>}
          <div
            className="ratio"
            style={{ background: chosen.length ? colors.C : "#eee" }}
          >
            <div
              style={{
                width: (n / (chosen.length || 1)) * 100 + "%",
                background: colors.L,
                height: "100%",
              }}
            />
          </div>
          <header>
            <b style={{ color: colors.L }}>自由派 {n}</b>
            <b style={{ color: colors.C }}>保守派 {chosen.length - n}</b>
          </header>
          <div className="profile">
            <small>仅统计 A6 预选摘录，不能推算总体比例</small>
            {trail.length > 0 && (
              <header>
                <b>{trail.map((t) => t.label).join(" / ")}</b>
                <button
                  onClick={() => {
                    pick(trail[trail.length - 1].dots);
                    back(trail.slice(0, -1));
                    page(0);
                    over(undefined);
                  }}
                >
                  ← 上一级
                </button>
              </header>
            )}
            {chosen.length > 0 && (
              <Profile totals={totals} dots={chosen} drill={drill} />
            )}
          </div>
          <hr />
          {r && focus ? (
            <>
              <small>
                {hover ? "悬停预览" : `摘录 ${index + 1} / ${chosen.length}`}
                {" · "}
                {r.share_id}
              </small>
              <h3>
                {labels[focus.id]} · {r.g === "L" ? "自由派" : "保守派"}
              </h3>
              {r.date_utc}
              {" · "}
              <a href={webUrl(r.url)} target="_blank" rel="noreferrer">
                {r.source} ↗
              </a>
              <p key={r.evidence_id}>
                {highlightedParts(r.excerpt || "", keyword || q || linkedWord).map(
                  (part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part),
                )}
              </p>
              <button disabled={!index} onClick={() => page(index - 1)}>
                上一条
              </button>
              <button
                disabled={index + 1 >= chosen.length}
                onClick={() => page(index + 1)}
              >
                下一条
              </button>
            </>
          ) : (
            <p>暂无摘录，请取消框选或重置筛选。</p>
          )}
        </aside>
      </main>
      <p>
        每点代表一条预选摘录。同一分享可对应多条摘录，数量不能估计总体占比。按选例主题或首个可用标签分组，组内位置仅用于排布，距离没有语义含义。
      </p>
    </div>
  );
}

function Profile({
  totals,
  dots,
  drill,
}: {
  totals: Record<string, number>;
  dots: Dot[];
  drill: (d: Dot[], l: string) => void;
}) {
  const { top, years } = useMemo(() => {
    const top = ids
      .map((id) => ({
        label: labels[id],
        list: dots.filter((d) => d.id === id),
      }))
      .filter((t) => t.list.length)
      .sort((a, b) => b.list.length - a.list.length)
      .slice(0, 5);
    const dates = dots.map((d) => Number(d.r.date_utc.slice(0, 4)));
    const start = Math.min(...Object.keys(totals).map(Number));
    const years = Array.from(
      { length: Math.max(...Object.keys(totals).map(Number)) - start + 1 },
      (_, i) => ({
        label: String(start + i),
        list: dots.filter((_, j) => dates[j] === start + i),
      }),
    );
    return { top, years };
  }, [dots, totals]);
  const max = Math.max(...Object.values(totals));
  const parts = (list: Dot[]) => {
    const n = list.filter((d) => d.r.g === "L").length;
    return (
      <>
        <i style={{ flex: n, background: colors.L }} />
        <i style={{ flex: list.length - n, background: colors.C }} />
      </>
    );
  };
  function props(label: string, list: Dot[]) {
    const l = list.filter((d) => d.r.g === "L").length;
    const title =
      label +
      " · " +
      list.length +
      " 条（自由派 " +
      l +
      "，保守派 " +
      (list.length - l) +
      "）";
    return {
      title,
      "aria-label": title,
      disabled: !list.length || list.length === dots.length,
      onClick: () => drill(list, label),
    };
  }
  return (
    <>
      <header>
        <b>主题分组 · 前五</b>
        <small>点击图条继续筛选</small>
      </header>
      {top.map(({ label, list }) => (
        <button className="rank" key={label} {...props(label, list)}>
          <span>{label}</span>
          <span className="track">
            <span
              style={{ width: (list.length / top[0].list.length) * 100 + "%" }}
            >
              {parts(list)}
            </span>
          </span>
          <b>{list.length}</b>
        </button>
      ))}
      <header>
        <b>摘录年份 · UTC</b>
        <small>灰底为全样本 · 峰值 {max} 条</small>
      </header>
      <div className="years">
        {years.map(({ label, list }) => (
          <button
            key={label}
            {...props(label, list)}
            title={
              props(label, list).title + " / 全样本 " + totals[label] + " 条"
            }
            style={{
              background:
                "linear-gradient(to top,#324862 " +
                (totals[label] / max) * 100 +
                "%,transparent 0)",
            }}
          >
            <span
              style={{
                height: (list.length / max) * 100 + "%",
                minHeight: list.length ? 3 : 0,
              }}
            >
              {parts(list)}
            </span>
          </button>
        ))}
      </div>
      <header>
        <small>{years[0].label}</small>
        {years.length > 1 && <small>{years[years.length - 1].label}</small>}
      </header>
    </>
  );
}

function inside(poly: XY[], x: number, y: number) {
  let hit = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[i],
      b = poly[j];
    if (
      a.y > y !== b.y > y &&
      x < ((b.x - a.x) * (y - a.y)) / (b.y - a.y) + a.x
    )
      hit = !hit;
  }
  return hit;
}
const bands = [
  ["政治与制度", "#3966ac", "T03", "T06", "T11"],
  ["经济与民生", "#178675", "T01", "T08"],
  ["社会与文化", "#d69a35", "T02", "T05", "T09"],
  ["国际事务", "#c16454", "T04", "T10"],
  ["政治人物", "#8464b6", "T07", "T12", "T13"],
  ["未标注", "#a2afbd", "other"],
];
function River({
  current,
  dots,
  rows,
  drill,
}: {
  current: string;
  dots: Dot[];
  rows: Entry[];
  drill: (d: Dot[], l: string) => void;
}) {
  const [span, setSpan] = useState<number[]>(),
    [hot, setHot] = useState<number>();
  const year = (r: Entry) => Number(r.date_utc.slice(0, 4));
  const { years, max, paths, counts } = useMemo(() => {
    const dates = rows.map(year),
      first = Math.min(...dates);
    const years = Array.from(
      { length: Math.max(...dates) - first + 1 },
      (_, i) => first + i,
    );
    const counts = years.map((y) => dots.filter((d) => year(d.r) === y).length);
    const max = Math.max(1, ...counts);
    const offset = counts.map((c) => 50 - (c * 48) / max);
    const paths = bands.map(([, color, ...tags]) => {
      const list = dots.filter((d) => tags.includes(d.id));
      const upper: string[] = [],
        lower: string[] = [];
      years.forEach((y, i) => {
        const x = ((i + 0.5) * 800) / years.length;
        upper.push(x + "," + offset[i]);
        offset[i] += (list.filter((d) => year(d.r) === y).length * 96) / max;
        lower.unshift(x + "," + offset[i]);
      });
      return { color, list, points: [...upper, ...lower].join(" ") };
    });
    return { years, max, paths, counts };
  }, [dots, rows]);
  function col(e: React.PointerEvent<SVGSVGElement>) {
    const b = e.currentTarget.getBoundingClientRect();
    return Math.max(
      0,
      Math.min(
        years.length - 1,
        Math.floor(((e.clientX - b.left) * years.length) / b.width),
      ),
    );
  }
  const w = 800 / years.length;
  return (
    <div className="river">
      <header>
        <b>主题河流 · {current ? "年份定位" : "A6 摘录数"}</b>
        <small>
          {span
            ? years[Math.min(...span)] + " — " + years[Math.max(...span)]
            : hot !== undefined
              ? years[hot] + " 年 · " + counts[hot] + " 条"
              : "横拖选择年份 · 点击图例筛选主题"}
        </small>
      </header>
      <svg
        viewBox="0 0 800 100"
        preserveAspectRatio="none"
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          setSpan([col(e), col(e)]);
        }}
        onPointerMove={(e) => {
          const i = col(e);
          setHot(i);
          if (span) setSpan([span[0], i]);
        }}
        onPointerLeave={() => setHot(undefined)}
        onPointerCancel={() => setSpan(undefined)}
        onPointerUp={(e) => {
          if (!span) return;
          const a = years[Math.min(span[0], col(e))],
            b = years[Math.max(span[0], col(e))];
          setSpan(undefined);
          setHot(undefined);
          drill(
            dots.filter((d) => year(d.r) >= a && year(d.r) <= b),
            a === b ? String(a) : a + "–" + b,
          );
        }}
      >
        {paths.map((p) => (
          <polygon key={p.color} points={p.points} fill={p.color} />
        ))}
        {current && (
          <rect
            x={years.indexOf(+current) * w}
            width={w}
            height="100"
            stroke="#094e47"
            strokeWidth="2"
            fill="#00675721"
          />
        )}
        {(span || hot !== undefined) && (
          <rect
            x={(span ? Math.min(...span) : (hot ?? 0)) * w}
            width={span ? (Math.abs(span[1] - span[0]) + 1) * w : w}
            height="100"
            fill="#16576522"
            stroke="#0b6657"
          />
        )}
      </svg>
      <div className="ticks">
        {years.map((y) => (
          <small key={y}>{y}</small>
        ))}
      </div>
      {bands.map(([name, color], i) => (
        <button
          key={name}
          disabled={
            !paths[i].list.length || paths[i].list.length === dots.length
          }
          onClick={() => drill(paths[i].list, name)}
        >
          <span style={{ color }}>● </span>
          {name} {paths[i].list.length}
        </button>
      ))}
    </div>
  );
}

const stop = new Set(
  "that this with have from they their been were which would there about more what will when into some than these them said also could other your over only after just those most many like because make such even before very does where first should while much being then same years time every through people under against well during still dont each both between know take back year here made whether another including going says".split(
    " ",
  ),
);
function Words({
  dots,
  drill,
}: {
  dots: Dot[];
  drill: (d: Dot[], label: string) => void;
}) {
  const words = useMemo(
    () =>
      wordIndex(dots)
        .filter(([, list]) => list.length >= 2 && list.length < dots.length)
        .slice(0, 6),
    [dots],
  );
  return words.length ? (
    <div className="terms">
      <b>摘录常见词</b>
      <small>按含词摘录数 · 点击筛选</small>
      {words.map(([w, list]) => (
        <button key={w} onClick={() => drill(list, "#" + w)}>
          {w} <b>{list.length}</b>
        </button>
      ))}
    </div>
  ) : null;
}

function wordIndex(dots: Dot[]) {
  const index = new Map<string, Dot[]>();
  for (const d of dots) {
    for (const w of new Set(
      (d.r.excerpt || "").toLowerCase().match(/\b[a-z]{4,}\b/g) || [],
    )) {
      if (stop.has(w)) continue;
      if (!index.has(w)) index.set(w, []);
      index.get(w)!.push(d);
    }
  }
  return [...index].sort(
    (a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]),
  );
}

type Snapshot = { description: string; dots: Dot[] };
function Compare({
  dots,
  description,
  pause,
}: {
  dots: Dot[];
  description: string;
  pause: () => void;
}) {
  const [slots, save] = useState<(Snapshot | null)[]>([null, null]);
  const [opened, show] = useState(false);
  const modal = useRef<HTMLDialogElement>(null);
  const [a, b] = slots;
  return (
    <div className="compare">
      <div className="slots">
        {slots.map((slot, i) => {
          const name = i ? "B" : "A";
          return (
            <div key={name}>
              <button
                disabled={!dots.length}
                onClick={() => {
                  pause();
                  save(
                    slots.map((old, j) =>
                      j === i ? { description, dots: [...dots] } : old,
                    ),
                  );
                }}
              >
                {slot ? "更新" : "保存"} {name}
              </button>
              <span title={slot?.description}>
                {slot
                  ? slot.description + " · " + slot.dots.length + " 条"
                  : "当前结果存入 " + name}
              </span>
              {slot && (
                <button
                  aria-label={"清空 " + name}
                  onClick={() =>
                    save(slots.map((s, j) => (i === j ? null : s)))
                  }
                >
                  ×
                </button>
              )}
            </div>
          );
        })}
        <button
          className="openCompare"
          disabled={!a || !b}
          onClick={() => {
            pause();
            show(true);
            modal.current?.showModal();
          }}
        >
          对比 A / B
        </button>
      </div>
      <dialog onClose={() => show(false)} ref={modal} aria-label="双选区对比">
        <header>
          <b>双选区对比</b>
          <button onClick={() => modal.current?.close()}>关闭</button>
        </header>
        {opened && a && b && <Comparison a={a} b={b} />}
      </dialog>
    </div>
  );
}
function Comparison({ a, b }: { a: Snapshot; b: Snapshot }) {
  const [tab, setTab] = useState("主题"),
    [filter, choose] = useState("");
  const groups = [a, b];
  const keys = new Set(a.dots.map((d) => d.r.evidence_id));
  const overlap = b.dots.filter((d) => keys.has(d.r.evidence_id)).length;
  const terms = groups.map((g) => new Map(wordIndex(g.dots)));
  const names =
    tab === "主题"
      ? ids
      : tab === "社区"
        ? ["L", "C"]
        : tab === "年份"
          ? [
              ...new Set(
                groups.flatMap((g) =>
                  g.dots.map((d) => d.r.date_utc.slice(0, 4)),
                ),
              ),
            ].sort()
          : [...new Set(terms.flatMap((m) => [...m.keys()].slice(0, 8)))];
  const data = names
    .map((key) => {
      const lists = groups.map((g, i) =>
        tab === "常见词"
          ? terms[i].get(key) || []
          : g.dots.filter((d) =>
              tab === "主题"
                ? d.id === key
                : tab === "社区"
                  ? d.r.g === key
                  : d.r.date_utc.startsWith(key),
            ),
      );
      const pct = lists.map((l, i) => (100 * l.length) / groups[i].dots.length);
      return {
        key,
        label:
          tab === "主题"
            ? labels[key]
            : tab === "社区"
              ? key === "L"
                ? "自由派"
                : "保守派"
              : key,
        lists,
        pct,
        diff: pct[1] - pct[0],
      };
    })
    .filter((r) => r.lists.some((l) => l.length));
  if (tab !== "年份") data.sort((u, v) => Math.abs(v.diff) - Math.abs(u.diff));
  const selected = data.find((r) => r.key === filter);
  return (
    <>
      <div className="pair">
        {groups.map((g, i) => (
          <div key={i}>
            <b>
              {i ? "B" : "A"}　{g.description}
            </b>
            <br />
            {g.dots.length} 条摘录 ·{" "}
            {new Set(g.dots.map((d) => d.r.share_id)).size} 条分享
          </div>
        ))}
      </div>
      <p>
        重叠 {overlap} 条摘录。占比按各选区的摘录总数计算，仅描述 A6
        预选样例。点击一行查看摘录和对应的事件统计。
      </p>
      {groups.some((g) => g.dots.some((d) => d.r.event_id)) && (
        <div className="note6">
          事件摘录按显著主题的份额变化幅度和文章主题权重选取。0
          表示当前样例未命中，同一分享可多次入选。请用 A4 查看事件前后变化。
        </div>
      )}
      {["主题", "社区", "年份", "常见词"].map((t) => (
        <button
          key={t}
          aria-pressed={tab === t}
          onClick={() => {
            setTab(t);
            choose("");
          }}
        >
          {t}
        </button>
      ))}
      {tab === "常见词" && (
        <p>两组各前 8 个常见词的并集。同一摘录内重复出现只计一次。</p>
      )}
      <div className="compareRow">
        <b>{tab}</b>
        <b>A · 条数 / 占比</b>
        <b>B · 条数 / 占比</b>
        <b>B − A（百分点）</b>
      </div>
      <div className="ranks" key={"rows-" + tab}>
        {data.map(({ key, label, pct, lists, diff }) => (
          <button
            key={key}
            className="compareRow"
            aria-pressed={key === filter}
            onClick={() => choose(key === filter ? "" : key)}
          >
            <span>{label}</span>
            {pct.map((v, i) => (
              <span
                key={i}
                style={{
                  background:
                    "linear-gradient(90deg," +
                    (i ? "#51416c" : "#194465") +
                    " " +
                    v +
                    "%,transparent 0)",
                }}
              >
                {lists[i].length} · {v.toFixed(1)}%
              </span>
            ))}
            <b className="diff6">
              <i aria-hidden="true">
                <em
                  style={{
                    left: Math.min(50, 50 + diff / 2) + "%",
                    width: Math.abs(diff) / 2 + "%",
                    background: diff > 0 ? "#8761be" : "#148579",
                  }}
                />
              </i>
              {diff > 0 ? "+" : ""}
              {diff.toFixed(1)}
            </b>
          </button>
        ))}
        {!data.length && <p>没有可比较的词项。</p>}
      </div>
      {selected && tab === "主题" && filter !== "other" && (
        <Context6 a={a} b={b} topic={filter} />
      )}
      <header>
        <b>{selected?.label || "全部"} · 摘录对照</b>
        {selected && <button onClick={() => choose("")}>查看全部</button>}
      </header>
      <div className="pair" key={tab + filter}>
        {groups.map((g, i) => (
          <Sample
            key={i}
            side={i ? "B" : "A"}
            list={selected ? selected.lists[i] : g.dots}
            term={tab === "常见词" ? filter : ""}
          />
        ))}
      </div>
    </>
  );
}
function Sample({
  side,
  list,
  term,
}: {
  side: string;
  list: Dot[];
  term: string;
}) {
  const [index, page] = useState(0);
  const r = list[index]?.r;
  if (!r)
    return (
      <div>
        <b>{side} · 当前选区没有匹配摘录</b>
        <p>仅表示该组选例未覆盖此项。点击「查看全部」可返回整组选例。</p>
      </div>
    );
  return (
    <div>
      <header>
        <b>
          {side} · {index + 1} / {list.length} ·{" "}
          {new Set(list.map((d) => d.r.share_id)).size} 条分享
        </b>
        <span>
          <button disabled={!index} onClick={() => page(index - 1)}>
            上一条
          </button>
          <button
            disabled={index + 1 >= list.length}
            onClick={() => page(index + 1)}
          >
            下一条
          </button>
        </span>
      </header>
      <small>
        {r.date_utc} · {r.share_id} ·{" "}
        <a href={webUrl(r.url)} target="_blank" rel="noreferrer">
          {r.source} ↗
        </a>
      </small>
      <p>
        {highlightedParts(r.excerpt || "", term).map((x, i) =>
          i % 2 ? <mark key={i}>{x}</mark> : x,
        )}
      </p>
    </div>
  );
}

type Change6 = {
  event_id: string;
  topic_id: string;
  g: string;
  width_days: number;
  delta_pp: number;
  share_before: number;
  share_after: number;
  tier: string;
};
function Context6({
  a,
  b,
  topic,
}: {
  a: Snapshot;
  b: Snapshot;
  topic: string;
}) {
  const events = [a, b].map((s) => {
    const ids = new Set(s.dots.map((d) => d.r.event_id));
    return ids.size === 1 ? s.dots[0].r.event_id : undefined;
  });
  const show = events.some(Boolean);
  const [stats, load] = useState<Change6[]>(),
    [error, fail] = useState(false);
  useEffect(() => {
    if (!show) return;
    const c = new AbortController();
    fetch(import.meta.env.BASE_URL + "data/a4_event_stats.json", {
      signal: c.signal,
    })
      .then(async (res) => {
        if (!res.ok) throw Error();
        const file = await res.json();
        if (!Array.isArray(file.topic_changes)) throw Error();
        load(file.topic_changes);
      })
      .catch(() => {
        if (!c.signal.aborted) fail(true);
      });
    return () => c.abort();
  }, [show]);
  if (!show) return null;
  return (
    <div className="context6">
      <b>A4 · {labels[topic]} · 事件前后各 28 天的主题份额</b>
      <div>
        独立统计整个事件窗口，不随摘录筛选变化。括号内为后窗减前窗的百分点差。
      </div>
      {error ? (
        "未能读取 A4 事件统计"
      ) : !stats ? (
        "加载中…"
      ) : (
        <div className="pair">
          {events.map((id, i) => (
            <div key={i}>
              <b>
                {i ? "B" : "A"} · {id || "未限定单一事件"}
              </b>
              {id &&
                ["L", "C"].map((g) => {
                  const r = stats.find(
                    (t) =>
                      t.event_id === id &&
                      t.topic_id === topic &&
                      t.width_days === 28 &&
                      t.g === g,
                  );
                  return (
                    <div key={g}>
                      {g === "L" ? "自由派" : "保守派"}　
                      {r &&
                      [r.share_before, r.share_after, r.delta_pp].every(
                        Number.isFinite,
                      ) ? (
                        <>
                          {(r.share_before * 100).toFixed(2)}% →{" "}
                          {(r.share_after * 100).toFixed(2)}%{" "}
                          <b>
                            ({r.delta_pp > 0 ? "+" : ""}
                            {r.delta_pp.toFixed(2)})
                          </b>{" "}
                          · {r.tier} 级
                        </>
                      ) : (
                        "无可用统计"
                      )}
                    </div>
                  );
                })}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
