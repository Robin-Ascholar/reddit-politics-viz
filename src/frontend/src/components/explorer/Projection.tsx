import { decode } from "../../services/a6";
import { useEffect, useMemo, useRef, useState } from "react";
import "./projection.css";
type Point = {
  bodyHash: string;
  bodyId: number;
  x: number;
  y: number;
  clusterId: number;
  primaryTopic: string;
  quarter: string;
  date: string;
  source: string;
  shareTotal: number;
  shareByGroup: { liberal: number; conservative: number };
};
type Cluster = {
  clusterId: number;
  keywords: string[];
  representativeNews: {
    bodyId: number;
    source: string;
    date: string;
    url: string;
    excerpt: string | null;
  }[];
  topTopics: { label: string }[];
};
type Data = {
  total: number;
  variance: number;
  points: Point[];
  clusters: Cluster[];
  quarters: string[];
  topics: {
    topic: string;
    label: string;
    series: { weight: number; share: number }[];
  }[];
};
type Method = "umap" | "pca";
async function read(method: Method, signal: AbortSignal): Promise<Data> {
  const [manifest, news, groups, river] = await Promise.all(
    ["manifest", "news_points", "clusters", "topic_river"].map(async (file) => {
      const res = await fetch(
        import.meta.env.BASE_URL +
          "data/a7/" +
          method +
          "/a7_" +
          file +
          (file === "news_points" ? ".json.gz" : ".json"),
        { signal },
      );
      if (!res.ok) throw Error(file + " 加载失败");
      return file === "news_points" ? decode(await res.arrayBuffer()) : res.json();
    }),
  );
  if (
    manifest.isMock !== false ||
    manifest.source !== "index" ||
    manifest.config.projection !== method ||
    news.count !== news.points.length ||
    manifest.qualityChecks.metrics.totalBodies !== news.totalBodies ||
    manifest.qualityChecks.metrics.points !== news.count ||
    news.source !== "index" ||
    news.projection !== method ||
    news.sampled !== true ||
    !manifest.qualityChecks.allPass ||
    news.points.some(
      (p: Point) =>
        !Number.isFinite(p.x) ||
        !Number.isFinite(p.y) ||
        p.shareTotal !== p.shareByGroup.liberal + p.shareByGroup.conservative,
    )
  )
    throw Error("正式数据标识或数据校验失败");
  return {
    total: news.totalBodies,
    variance:
      (manifest.qualityChecks.metrics.explainedVariance ?? []).reduce(
        (a: number, b: number) => a + b,
        0,
      ) * 100,
    points: news.points,
    clusters: groups.clusters,
    quarters: river.quarters,
    topics: river.topics,
  };
}
export default function Projection() {
  const [pair, set] = useState<Record<Method, Data>>(),
    [err, error] = useState("");
  useEffect(() => {
    const c = new AbortController();
    Promise.all([read("umap", c.signal), read("pca", c.signal)])
      .then(([umap, pca]) => {
        const ids = new Set(umap.points.map((p) => p.bodyHash));
        if (
          ids.size !== umap.points.length ||
          ids.size !== pca.points.length ||
          new Set(pca.points.map((p) => p.bodyHash)).size !== ids.size ||
          !pca.points.every((p) => ids.has(p.bodyHash))
        )
          throw Error("两套正文集合不一致");
        set({ umap, pca });
      })
      .catch((e) => {
        if (!c.signal.aborted) error(String(e));
      });
    return () => c.abort();
  }, []);
  return (
    <div className="proj">
      <header>
        <div>
          <small>REDDIT　/　V0　/　A7</small>
          <h2>新闻主题投影</h2>
        </div>
        <mark>
          {pair
            ? "A7 正式数据 · " +
              pair.umap.total.toLocaleString("en-US") +
              " 篇去重正文中按主主题分层抽取 " +
              pair.umap.points.length.toLocaleString("en-US") +
              " 篇"
            : "A7 正式数据"}
        </mark>
        <a href="?view=explorer">返回 A6 摘录探索 ↗</a>
      </header>
      {pair ? <Plot pair={pair} /> : err || "正在核对两套投影…"}
    </div>
  );
}
const palette = [
  "#138477",
  "#c87926",
  "#326ac9",
  "#bf5157",
  "#7754b9",
  "#1e96bf",
  "#af497e",
  "#8c9532",
  "#d05020",
  "#42559a",
  "#84725c",
  "#409f66",
  "#745684",
];
const home = { x: 0, y: 0, k: 1 };
function Plot({ pair }: { pair: Record<Method, Data> }) {
  const [method, change] = useState<Method>("umap"),
    [keep, retain] = useState(false),
    [topic, tag] = useState(""),
    [cluster, focus] = useState<number>(),
    [range, time] = useState<number[]>(),
    [selection, pick] = useState<Set<string>>(),
    [v, view] = useState(home),
    [pan, move] = useState(false),
    [color, encode] = useState("主题"),
    [detail, inspect] = useState<Point>(),
    [hover, over] = useState<Point>(),
    [bounds, box] = useState<number[]>(),
    [w, size] = useState(800);
  const hits = useRef<number[][]>([]);
  const canvas = useRef<HTMLCanvasElement>(null),
    mini = useRef<HTMLCanvasElement>(null),
    drag = useRef<number[]>();
  const h = 440,
    { points, topics, quarters, clusters } = pair[method];
  const idx = (p: Point) => topics.findIndex((t) => t.topic === p.primaryTopic);
  const ink = (p: Point) =>
    color === "主题"
      ? palette[idx(p)]
      : color === "聚类"
        ? palette[p.clusterId]
        : p.shareByGroup.liberal === 0
          ? "#cf3339"
          : p.shareByGroup.conservative === 0
            ? "#1677ff"
            : "#8c8c8c";
  useEffect(() => {
    const observer = new ResizeObserver(([a]) => {
      size(a.contentRect.width);
      view(home);
    });
    observer.observe(canvas.current!);
    return () => observer.disconnect();
  }, []);
  const all = useMemo(() => {
    const xs = points.map((p) => p.x),
      ys = points.map((p) => p.y),
      l = Math.min(...xs),
      r = Math.max(...xs),
      top = Math.max(...ys),
      bottom = Math.min(...ys),
      s = Math.min((w - 66) / (r - l), (h - 64) / (top - bottom));
    return points.map((p) => ({
      ...p,
      X: w / 2 + (p.x - (l + r) / 2) * s,
      Y: h / 2 - (p.y - (top + bottom) / 2) * s,
    }));
  }, [points, w]);
  const active = useMemo(
    () =>
      all.filter(
        (p) =>
          (cluster === undefined || cluster === p.clusterId) &&
          (!selection || selection.has(p.bodyHash)) &&
          (!topic || topic === p.primaryTopic) &&
          (!range ||
            (quarters.indexOf(p.quarter) >= range[0] &&
              quarters.indexOf(p.quarter) <= range[1])),
      ),
    [all, cluster, selection, topic, range],
  );
  const centers = useMemo(
    () =>
      clusters.map((c) => {
        const list = all.filter((p) => p.clusterId === c.clusterId);
        return {
          ...c,
          list,
          X: list.reduce((s, p) => s + p.X, 0) / list.length,
          Y: list.reduce((s, p) => s + p.Y, 0) / list.length,
        };
      }),
    [all],
  );
  function chooseTopic(key: string) {
    if (!keep) pick(undefined);
    tag(key);
    jump();
  }
  function fitSelection() {
    if (!active.length) return;
    const xs = active.map((p) => p.X),
      ys = active.map((p) => p.Y);
    const left = Math.min(...xs),
      right = Math.max(...xs),
      top = Math.min(...ys),
      bottom = Math.max(...ys);
    const k = Math.max(
      1,
      Math.min(
        60,
        (w - 80) / Math.max(1, right - left),
        (h - 80) / Math.max(1, bottom - top),
      ),
    );
    view({
      k,
      x: w / 2 - (k * (left + right)) / 2,
      y: h / 2 - (k * (top + bottom)) / 2,
    });
  }
  const previousMethod = useRef(method);
  useEffect(() => {
    if (previousMethod.current === method) return;
    previousMethod.current = method;
    if (selection || cluster !== undefined) fitSelection();
  }, [method, active]);
  function jump(id?: number) {
    if (id !== undefined) {
      if (!keep) pick(undefined);
      tag("");
    }
    focus(id);
    inspect(undefined);
    over(undefined);
    const c = centers.find((t) => t.clusterId === id);
    if (!c) {
      view(home);
      return;
    }
    const rad = Math.max(
      ...c.list.map((p) => Math.hypot(p.X - c.X, p.Y - c.Y)),
    );
    const k = Math.min(
      60,
      Math.max(1, (0.42 * Math.min(w, h)) / Math.max(rad, 1)),
    );
    view({ k, x: w / 2 - c.X * k, y: h / 2 - c.Y * k });
  }
  function reset() {
    jump();
    tag("");
    retain(false);
    pick(undefined);
    time(undefined);
  }
  function zoom(f: number, a = w / 2, b = h / 2) {
    const k = Math.min(60, Math.max(1, v.k * f));
    view(
      k === 1
        ? home
        : { k, x: a - ((a - v.x) * k) / v.k, y: b - ((b - v.y) * k) / v.k },
    );
  }
  function pos(e: React.PointerEvent<HTMLCanvasElement>) {
    const b = e.currentTarget.getBoundingClientRect();
    return [e.clientX - b.left, e.clientY - b.top];
  }
  function hit(a: number, b: number) {
    let found: Point | undefined,
      d = 81;
    for (const p of active) {
      const r = (v.x + p.X * v.k - a) ** 2 + (v.y + p.Y * v.k - b) ** 2;
      if (r < d) {
        d = r;
        found = p;
      }
    }
    return found;
  }
  useEffect(() => {
    const el = canvas.current!;
    function wheel(e: WheelEvent) {
      e.preventDefault();
      zoom(e.deltaY < 0 ? 1.35 : 1 / 1.35, e.offsetX, e.offsetY);
    }
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [v, w]);
  useEffect(() => {
    const set = new Set(active);
    for (const small of [false, true]) {
      const el = (small ? mini : canvas).current!,
        g = el.getContext("2d")!,
        d = devicePixelRatio;
      el.width = el.clientWidth * d;
      el.height = el.clientHeight * d;
      g.scale((d * el.clientWidth) / w, (d * el.clientHeight) / h);
      const { x, y, k } = small ? home : v;
      for (const pass of [false, true])
        for (const p of all) {
          if (set.has(p) !== pass) continue;
          if (
            !small &&
            (p.X * k + x < -20 ||
              p.X * k + x > w + 20 ||
              p.Y * k + y < -20 ||
              p.Y * k + y > h + 20)
          )
            continue;
          g.fillStyle = ink(p);
          g.globalAlpha = pass ? Math.min(0.85, 0.51 + 0.09 * k) : 0.052;
          g.beginPath();
          g.arc(
            p.X * k + x,
            p.Y * k + y,
            small
              ? 3
              : 0.55 +
                  Math.sqrt(p.shareTotal) * Math.min(2.5, Math.sqrt(k) * 0.78),
            0,
            Math.PI * 2,
          );
          g.fill();
        }
      g.globalAlpha = 1;
      g.strokeStyle = "#006456";
      if (small) {
        g.lineWidth = 6;
        g.strokeRect(-v.x / v.k, -v.y / v.k, w / v.k, h / v.k);
        continue;
      }
      hits.current = [];
      if (method === "umap" && k < 2.4) {
        const visible = centers
          .map((c) => ({
            c,
            a: c.X * k + x,
            b: c.Y * k + y,
            count: c.list.filter((p) => set.has(p)).length,
          }))
          .filter(
            (t) => t.count && t.a >= 0 && t.a <= w && t.b >= 0 && t.b <= h,
          );
        g.font = "600 12px system-ui";
        g.lineWidth = 1;
        for (const side of [-1, 1]) {
          const rows = visible
            .filter((t) => (t.a < w / 2 ? -1 : 1) === side)
            .sort((a, b) => a.b - b.b);
          let last = -15;
          rows.forEach(({ c, a, b, count }, i) => {
            const id = c.clusterId,
              key = "C" + id;
            const label =
              w >= 790
                ? key +
                  "  " +
                  c.topTopics[0].label +
                  "  " +
                  count.toLocaleString("en-US")
                : key + " · " + count;
            const width = g.measureText(label).width + 18;
            const left = side < 0 ? 6 : w - width - 6;
            const Y = Math.min(
              h - 16 - 28 * (rows.length - i - 1),
              Math.max(last + 28, b),
            );
            last = Y;
            g.strokeStyle = "#45677788";
            g.beginPath();
            g.moveTo(a, b);
            g.lineTo(side < 0 ? left + width : left, Y);
            g.stroke();
            g.fillStyle = "#17394b";
            g.beginPath();
            g.arc(a, b, 4, 0, Math.PI * 2);
            g.fill();
            g.strokeStyle = "white";
            g.stroke();
            g.fillStyle = "#f1f6f9f5";
            g.fillRect(left, Y - 11, width, 22);
            g.fillStyle = "#14394a";
            g.textAlign = "left";
            g.fillText(label, left + 9, Y + 4);
            hits.current.push([left, Y, width, id]);
          });
        }
      }
      if (bounds) {
        const [a, b, u, t] = bounds;
        g.strokeStyle = "#087563";
        g.fillStyle = "#08756322";
        g.fillRect(a, b, u - a, t - b);
        g.strokeRect(a, b, u - a, t - b);
      }
    }
  }, [active, v, bounds, color, w]);
  const L = active.reduce((s, p) => s + p.shareByGroup.liberal, 0),
    C = active.reduce((s, p) => s + p.shareByGroup.conservative, 0);
  const selectedCluster = clusters.find((c) => c.clusterId === cluster);
  const info = hover || active.find((p) => p.bodyHash === detail?.bodyHash);
  return (
    <>
      <main>
        <aside>
          <header>
            <b>主主题</b>
            <button onClick={reset}>重置</button>
          </header>
          {topics.map((t, i) => (
            <button
              className="prow"
              key={t.topic}
              aria-pressed={topic === t.topic}
              onClick={() => {
                chooseTopic(topic === t.topic ? "" : t.topic);
              }}
            >
              <i style={{ background: palette[i] }} />
              {t.label}
              <span>
                {active.filter((p) => p.primaryTopic === t.topic).length}
              </span>
            </button>
          ))}
          <hr />
          <small>
            每点为一篇去重正文，大小表示全期分享次数。位置来自 13
            维主题权重，簇间距离不能直接解释为立场差异。
          </small>
        </aside>
        <section>
          <header>
            <div>
              {(["umap", "pca"] as const).map((m) => (
                <button
                  key={m}
                  aria-pressed={method === m}
                  onClick={() => {
                    if (m === method) return;
                    change(m);
                    inspect(undefined);
                    view(home);
                    over(undefined);
                  }}
                >
                  {m.toUpperCase()}
                </button>
              ))}
            </div>
            <select
              aria-label="点色"
              value={color}
              onChange={(e) => encode(e.target.value)}
            >
              {["主题", "社区", "聚类"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <div>
              <button aria-pressed={!pan} onClick={() => move(false)}>
                框选
              </button>
              <button aria-pressed={pan} onClick={() => move(true)}>
                平移
              </button>
              <button onClick={() => pick(undefined)}>清除框选</button>
            </div>
            <div>
              <button onClick={() => zoom(0.7)}>−</button>
              {v.k.toFixed(1)}×<button onClick={() => zoom(1.5)}>＋</button>
              <button onClick={() => jump()}>全景</button>
            </div>
          </header>
          <div className="filters7">
            <label>
              <input
                type="checkbox"
                checked={keep}
                onChange={(e) => retain(e.target.checked)}
              />
              切换主题或簇时保留框选
            </label>
            {cluster !== undefined && (
              <button onClick={() => jump()}>簇 C{cluster} ×</button>
            )}
            {topic && (
              <button onClick={() => tag("")}>
                {topics.find((t) => t.topic === topic)?.label} ×
              </button>
            )}
            {selection && (
              <button onClick={() => pick(undefined)}>
                框选 {selection.size} 篇 ×
              </button>
            )}
            {range && (
              <button onClick={() => time(undefined)}>
                {quarters[range[0]]} – {quarters[range[1]]} ×
              </button>
            )}
            {!active.length ? (
              <button onClick={reset}>无匹配，重置筛选</button>
            ) : (
              <button onClick={fitSelection}>定位结果</button>
            )}
          </div>
          <small>
            {color === "社区"
              ? "蓝为自由派独有，红为保守派独有，灰为两组共有。"
              : color === "主题"
                ? "点色对应左侧主主题。"
                : "点色对应右侧簇编号。"}{" "}
            {cluster !== undefined
              ? "已聚焦 C" + cluster + " · 全景退出"
              : method === "umap"
                ? "点击两侧簇标签放大 · 数字为匹配篇数 · 点选正文"
                : "PCA 前两维累计解释 " +
                  pair.pca.variance.toFixed(2) +
                  "% 方差"}
          </small>
          <canvas
            className="plot7"
            ref={canvas}
            style={{ height: h, cursor: pan ? "grab" : "crosshair" }}
            onPointerDown={(e) => {
              e.currentTarget.setPointerCapture(e.pointerId);
              drag.current = [...pos(e), v.x, v.y];
              over(undefined);
            }}
            onPointerMove={(e) => {
              const [a, b] = pos(e);
              if (!drag.current) {
                over(hit(a, b));
                return;
              }
              const [u, t, x, y] = drag.current;
              if (pan) view({ ...v, x: x + a - u, y: y + b - t });
              else box([u, t, a, b]);
            }}
            onPointerCancel={() => {
              drag.current = undefined;
              box(undefined);
            }}
            onPointerLeave={() => over(undefined)}
            onPointerUp={(e) => {
              if (!drag.current) return;
              const [a, b] = pos(e),
                [u, t] = drag.current;
              drag.current = undefined;
              box(undefined);
              if (Math.hypot(a - u, b - t) < 5) {
                const p = hit(a, b);
                if (method === "umap" && v.k < 2.4) {
                  const label = hits.current.find(
                    ([l, y, width]) =>
                      a >= l && a <= l + width && Math.abs(b - y) <= 11,
                  );
                  if (label) {
                    jump(label[3]);
                    return;
                  }
                  const c = centers.find(
                    (c) =>
                      Math.hypot(c.X * v.k + v.x - a, c.Y * v.k + v.y - b) <
                        15 && active.some((p) => p.clusterId === c.clusterId),
                  );
                  if (c) {
                    jump(c.clusterId);
                    return;
                  }
                }
                inspect(p);
              } else if (!pan)
                pick(
                  new Set(
                    active
                      .filter(
                        (p) =>
                          (p.X * v.k + v.x - a) * (p.X * v.k + v.x - u) <= 0 &&
                          (p.Y * v.k + v.y - b) * (p.Y * v.k + v.y - t) <= 0,
                      )
                      .map((p) => p.bodyHash),
                  ),
                );
            }}
          />
          <header>
            <canvas
              ref={mini}
              className="mini7"
              onClick={(e) => {
                const b = e.currentTarget.getBoundingClientRect(),
                  k = Math.max(2, v.k);
                view({
                  x: w * (0.5 - (k * (e.clientX - b.left)) / b.width),
                  y: h * (0.5 - (k * (e.clientY - b.top)) / b.height),
                  k,
                });
              }}
            />
            <small>缩略图定位 · 滚轮缩放 · 切换投影保留选区</small>
          </header>
          <River7
            data={pair[method]}
            range={range}
            time={time}
            topic={topic}
            tag={chooseTopic}
          />
        </section>
        <aside>
          <b>当前选区 · 抽样正文</b>
          <h2>
            <span>{active.length.toLocaleString("en-US")} 篇</span>
            <span>{(L + C).toLocaleString("en-US")} 次分享</span>
          </h2>
          <div style={{ height: 7, background: L + C ? "#cf3339" : "#eee" }}>
            <div
              style={{
                height: 7,
                background: "#1677ff",
                width: (100 * L) / (L + C || 1) + "%",
              }}
            />
          </div>
          <header>
            <span style={{ color: "#1677ff" }}>自由派 {L}</span>
            <span style={{ color: "#cf3339" }}>保守派 {C}</span>
          </header>
          <hr />
          <b>聚类定位</b>
          <div className="clist">
            {centers.map((c) => (
              <button
                className="prow"
                key={c.clusterId}
                aria-pressed={cluster === c.clusterId}
                onClick={() =>
                  jump(cluster === c.clusterId ? undefined : c.clusterId)
                }
              >
                <i style={{ background: palette[c.clusterId] }} />C{c.clusterId}{" "}
                · {c.topTopics[0].label}
                <span>{c.list.length}</span>
              </button>
            ))}
          </div>
          <small>簇列表为全样本篇数，点击切换至该簇，保留季度范围。</small>
          <hr />
          {selectedCluster && (
            <div className="cluster7" key={selectedCluster.clusterId}>
              <b>C{cluster} · 全簇关键词</b>
              <p>{selectedCluster.keywords.slice(0, 8).join(" · ")}</p>
              <details>
                <summary>全簇代表新闻 · 不随框选变化</summary>
                {selectedCluster.representativeNews.map((n) => (
                  <article key={n.bodyId}>
                    {/^https?:\/\//i.test(n.url) ? (
                      <a href={n.url} target="_blank" rel="noopener noreferrer">
                        {n.source} ↗
                      </a>
                    ) : (
                      n.source
                    )}{" "}
                    · {n.date}
                    <p>{n.excerpt || "暂无摘录"}</p>
                  </article>
                ))}
              </details>
            </div>
          )}
          {info ? (
            <div>
              <b>
                #{info.bodyId} · {info.source}
              </b>
              <p>
                首次分享 {info.date}
                <br />
                {topics[idx(info)].label} · C{info.clusterId}
                <br />
                自由派 {info.shareByGroup.liberal} / 保守派{" "}
                {info.shareByGroup.conservative}
              </p>
              <small>
                簇关键词 ·{" "}
                {clusters
                  .find((c) => c.clusterId === info.clusterId)
                  ?.keywords.slice(0, 4)
                  .join(" / ")}
              </small>
            </div>
          ) : active.length ? (
            "悬停预览，点选保留详情。"
          ) : (
            "筛选无结果，请重置。"
          )}
        </aside>
      </main>
    </>
  );
}
function River7({
  data,
  range,
  time,
  topic,
  tag,
}: {
  data: Data;
  range?: number[];
  time: (r?: number[]) => void;
  topic: string;
  tag: (t: string) => void;
}) {
  const [relative, normalize] = useState(false);
  const [start, set] = useState<number>(),
    [hot, highlight] = useState<number>();
  const { quarters: q, topics } = data,
    w = 800 / q.length;
  const sum = q.map((_, i) =>
      topics.reduce((s, t) => s + t.series[i].weight, 0),
    ),
    scale = 94 / Math.max(...sum),
    y = sum.map((n) => (relative && n > 0 ? 3 : 50 - (n * scale) / 2));
  const at = (e: React.PointerEvent<SVGSVGElement>) => {
    const b = e.currentTarget.getBoundingClientRect();
    return Math.min(
      q.length - 1,
      Math.max(0, Math.floor(((e.clientX - b.left) * q.length) / b.width)),
    );
  };
  const span = start !== undefined ? [start, hot ?? start] : range;
  return (
    <>
      <hr />
      <header>
        <b>A7 主题河流</b>
        <div>
          <button aria-pressed={!relative} onClick={() => normalize(false)}>
            季度权重和
          </button>
          <button aria-pressed={relative} onClick={() => normalize(true)}>
            季度占比
          </button>
        </div>
        {hot !== undefined && q[hot]}
        <button onClick={() => time()}>
          {range ? q[range[0]] + " – " + q[range[1]] + " ×" : "全部季度"}
        </button>
      </header>
      <svg
        viewBox="0 0 800 100"
        preserveAspectRatio="none"
        style={{
          width: "100%",
          height: 104,
          touchAction: "none",
          cursor: "crosshair",
        }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          set(at(e));
          highlight(at(e));
        }}
        onPointerMove={(e) => highlight(at(e))}
        onPointerLeave={() => highlight(undefined)}
        onPointerCancel={() => set(undefined)}
        onPointerUp={(e) => {
          if (start === undefined) return;
          const i = at(e);
          if (i === start) {
            const key = document
              .elementFromPoint(e.clientX, e.clientY)
              ?.getAttribute("data-band");
            if (key) tag(topic === key ? "" : key);
            else time([i, i]);
          } else time([Math.min(i, start), Math.max(i, start)]);
          set(undefined);
        }}
      >
        {topics.map((t, j) => {
          const a = y.map((val, i) => (i + 0.5) * w + "," + val),
            b = y.map((val, i) => {
              y[i] =
                val +
                t.series[i].weight *
                  (relative ? (sum[i] ? 94 / sum[i] : 0) : scale);
              return (i + 0.5) * w + "," + y[i];
            });
          return (
            <polygon
              key={t.topic}
              data-band={t.topic}
              points={a.concat(b.reverse()).join(" ")}
              fill={palette[j]}
              opacity={!topic || topic === t.topic ? 1 : 0.18}
            />
          );
        })}
        {span && (
          <rect
            pointerEvents="none"
            x={Math.min(...span) * w}
            width={(1 + Math.abs(span[0] - span[1])) * w}
            height={100}
            fill="#00665522"
            stroke="#064"
          />
        )}
      </svg>
      <header>
        {q
          .filter((_, i) => i % 5 === 0)
          .map((t) => (
            <small key={t}>{t}</small>
          ))}
      </header>
      <small>
        {relative && "各主题权重占当季总权重的比例，低总量季度请谨慎解读。"}
        点击色带筛主主题，横拖按首次分享季度筛点。河流保留全局，右侧显示匹配正文的全期分享量。
      </small>
    </>
  );
}
