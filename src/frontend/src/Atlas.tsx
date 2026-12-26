import { EvidenceSpace } from "./components/explorer/Explorer";
import AtlasCrossParticipation from "./components/AtlasCrossParticipation";
import { useEffect, useState, useRef, useMemo } from "react";
import "./atlas.css";
import { useLayoutEffect } from "react";
import { flushSync } from "react-dom";
type Point = {
  bodyId: number;
  sentiment?: string;
  x: number;
  y: number;
  date: string;
  primaryTopic: string;
  source: string;
  url: string;
  shareByGroup: { liberal: number; conservative: number };
};
type Row = {
  body_hash: string;
  topics: string | null;
  date_utc: string;
  g: string;
  excerpt: string;
  source: string;
  sentiment: string;
  url: string;
};
type Topic = {
  topic: string;
  label: string;
  series: { weight: number; share: number }[];
};
type Pair = {
  n_a: number;
  n_b: number;
  a: string;
  b: string;
  c_ab: number;
  jaccard: number;
};
type Stat = {
  event_id: string;
  width_days: number;
  period: string;
  window_start_utc: string;
  window_end_utc: string;
  nL: number;
  nC: number;
  neg_rate_L: number;
  neg_rate_C: number;
};
type Change = {
  event_id: string;
  width_days: number;
  g: string;
  topic_id: string;
  share_before: number;
  share_after: number;
};
type Data = {
  points: Point[];
  topics: Topic[];
  quarters: string[];
  records: Row[];
  pairs: Pair[];
  windows: Stat[];
  topic_changes: Change[];
};
const colors =
  "5adcc0 f8b967 78b6ff fa8278 b39afb 43d3ef ff96bc bed972 f39262 929ffc d5af91 88edaa de91f6"
    .split(" ")
    .map((x) => "#" + x);
const events = [
  ["2016-11-08", "2016 大选", "T06"],
  ["2020-05-25", "George Floyd 事件", "T05"],
  ["2020-11-03", "2020 大选", "T06"],
];
const pct = (n: number) =>
  Number.isFinite(n) ? (100 * n).toFixed(1) + "%" : "—";
const ink = (id: string) => colors[Number(id.slice(1)) - 1];
async function get(path: string) {
  const r = await fetch(import.meta.env.BASE_URL + "data/" + path);
  if (!r.ok) throw Error(path);
  if (!path.endsWith(".gz")) return r.json();
  const b = await r.arrayBuffer();
  return new Uint8Array(b)[0] === 31
    ? new Response(
        new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip")),
      ).json()
    : JSON.parse(new TextDecoder().decode(b));
}
type Brush = {
  ids: Set<number> | null;
  change: (v: Set<number> | null) => void;
};
function MapView({
  method,
  brush,
  today,
  topics,
  all,
  points,
  topic,
  pick,
}: {
  method?: string;
  brush?: Brush;
  today?: string;
  all: Point[];
  points: Point[];
  topic: string;
  topics: Topic[];
  pick: (id: string) => void;
}) {
  const [tool, setTool] = useState("平移");
  const lastMethod = useRef(method);
  const positions = useRef(new Map<number, { x: number; y: number }>());
  const camera = useRef({ k: 1, x: 0, y: 0 });
  const percent = useRef<HTMLOutputElement>(null);
  const dragged = useRef(false);
  const zoom = useRef((_factor: number) => {});
  const [lens, L] = useState(false),
    [terrain, D] = useState(true),
    [labels, N] = useState(true);
  const halo = useRef<HTMLDivElement>(null),
    ref = useRef<HTMLCanvasElement>(null),
    tip = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = ref.current!,
      info = tip.current!,
      c = el.getContext("2d")!;
    const xs = all.map((p) => p.x),
      ys = all.map((p) => p.y),
      x0 = Math.min(...xs),
      x1 = Math.max(...xs),
      y0 = Math.min(...ys),
      y1 = Math.max(...ys);
    let raf = 0,
      timer = 0,
      single = 0;
    let flight = 0;
    const cam = camera.current;
    let path: number[][] = [],
      action = "",
      moved = false;
    function draw() {
      cancelAnimationFrame(raf);
      const w = el.clientWidth,
        h = el.clientHeight;
      if (!w || !h) return;
      cancelAnimationFrame(flight);
      flight = 0;
      const switching = method !== lastMethod.current;
      lastMethod.current = method;
      if (switching) Object.assign(cam, { k: 1, x: 0, y: 0 });
      const animate =
        switching &&
        positions.current.size &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches;
      el.style.transform = "";
      if (percent.current)
        percent.current.textContent = Math.round(cam.k * 100) + "%";
      const scale = cam.k * 0.92 * Math.min(w / (x1 - x0), h / (y1 - y0));
      el.width = 2 * w;
      el.height = 2 * h;
      c.scale(2, 2);
      const dots = points.map((p) => ({
        p,
        x: w / 2 + cam.x * w + scale * (p.x - (x1 + x0) / 2),
        y: h / 2 + cam.y * h - scale * (p.y - (y1 + y0) / 2),
        on:
          (!topic || topic === p.primaryTopic) &&
          (!brush?.ids || brush.ids.has(p.bodyId)),
      }));
      if (brush) {
        // Use projected coordinates so the transition respects pan and zoom.
        const centers: Record<string, number[]> = {};
        for (const { p, x, y } of dots) {
          if (x < 0 || y < 0 || x > w || y > h) continue;
          const sum = (centers[p.primaryTopic] ??= [0, 0, 0]);
          sum[0] += x;
          sum[1] += y;
          sum[2]++;
        }
        el.dataset.centers = JSON.stringify(centers);
      }
      const chosen = dots.filter((d) => d.on);
      if (today && halo.current) {
        halo.current.replaceChildren(
          ...chosen
            .filter(
              (d) =>
                d.p.date.slice(0, 10) === today &&
                d.x >= 0 &&
                d.x < w &&
                d.y >= 0 &&
                d.y < h,
            )
            .map((d) => {
              const mark = document.createElement("i");
              mark.style.left = d.x + "px";
              mark.style.top = d.y + "px";
              return mark;
            }),
        );
      }
      const anchors: {
        id: string;
        x: number;
        y: number;
        count: number;
        name: string;
      }[] = [];
      for (const t of topics) {
        const group = chosen.filter(
          (d) =>
            d.p.primaryTopic === t.topic &&
            (!brush || (d.x >= 0 && d.x < w && d.y >= 0 && d.y < h)),
        );
        if (!group.length) continue;
        const x = group.reduce((s, d) => s + d.x, 0) / group.length,
          y = group.reduce((s, d) => s + d.y, 0) / group.length;
        anchors.push({ id: t.topic, x, y, count: group.length, name: t.label });
        const radius = Math.max(
          28,
          Math.min(h * 0.3, Math.sqrt(group.length) * 4),
        );
        const g = c.createRadialGradient(x, y, 0, x, y, radius);
        g.addColorStop(0, ink(t.topic) + "37");
        g.addColorStop(1, ink(t.topic) + "00");
        c.fillStyle = g;
        c.fillRect(x - radius, y - radius, 2 * radius, 2 * radius);
      }
      if (terrain && chosen.length) {
        // Gaussian density on a four-pixel grid. Levels are relative to this view.
        const step = 4,
          n = Math.ceil(w / step) + 1,
          m = Math.ceil(h / step) + 1;
        const field = new Float32Array(n * m),
          kernel = Array.from({ length: 15 }, (_, i) =>
            Math.exp(-((i - 7) ** 2) / 12),
          );
        for (const d of chosen) {
          const a = Math.round(d.x / step),
            b = Math.round(d.y / step);
          for (let j = Math.max(0, b - 7); j <= Math.min(m - 1, b + 7); j++)
            for (let i = Math.max(0, a - 7); i <= Math.min(n - 1, a + 7); i++)
              field[j * n + i] += kernel[i - a + 7] * kernel[j - b + 7];
        }
        const peak = field.reduce((a, b) => Math.max(a, b), 0);
        for (const f of [0.016, 0.055, 0.14, 0.31, 0.58]) {
          const level = peak * f;
          c.beginPath();
          for (let j = 0; j < m - 1; j++)
            for (let i = 0; i < n - 1; i++) {
              const a = j * n + i,
                v = [field[a], field[a + 1], field[a + n + 1], field[a + n]];
              let start = true;
              for (let e = 0; e < 4; e++) {
                const u = v[e],
                  z = v[(e + 1) % 4];
                if (u >= level === z >= level) continue;
                const t = (level - u) / (z - u),
                  x = step * (i + [t, 1, 1 - t, 0][e]),
                  y = step * (j + [0, t, 1, 1 - t][e]);
                if (start) c.moveTo(x, y);
                else c.lineTo(x, y);
                start = !start;
              }
            }
          c.strokeStyle = "rgba(158,210,255," + (0.29 + f * 0.42) + ")";
          c.lineWidth = 0.85;
          c.stroke();
        }
      }
      for (const d of dots) {
        c.fillStyle = ink(d.p.primaryTopic);
        c.globalAlpha = d.on ? (points.length > 5000 ? 0.69 : 0.9) : 0.08;
        c.beginPath();
        c.arc(d.x, d.y, points.length > 5000 ? 1.08 : 2, 0, Math.PI * 2);
        c.fill();
      }
      c.globalAlpha = 1;
      const tags: { id: string; x: number; y: number }[] = [];
      anchors.sort((a, b) => a.x - b.x);
      const split =
        anchors.length < 4
          ? anchors.filter((a) => a.x < w / 2).length
          : Math.ceil(anchors.length / 2);
      if (labels && w > 660 && h > 260)
        for (const left of [true, false]) {
          const side = anchors
            .filter((_, i) => i < split === left)
            .sort((a, b) => a.y - b.y);
          const gap = Math.min(31, (h - 40) / side.length);
          let prev = 12;
          side.forEach((a, i) => {
            const y = Math.min(
                h - 18 - (side.length - i - 1) * gap,
                Math.max(prev + gap, a.y),
              ),
              x = left ? 14 : w - 14;
            prev = y;
            const col = ink(a.id),
              end = left ? 165 : w - 165;
            c.strokeStyle = col + "88";
            c.beginPath();
            c.moveTo(a.x, a.y);
            c.lineTo(end, y);
            c.lineTo(x, y);
            c.stroke();
            c.fillStyle = "#081426";
            c.fillRect(left ? x : x - 150, y - 12, 150, 24);
            c.fillStyle = col;
            c.beginPath();
            c.arc(a.x, a.y, 3.5, 0, Math.PI * 2);
            c.fill();
            c.strokeStyle = "#fff";
            c.stroke();
            c.font = "600 12px system-ui";
            c.textAlign = left ? "left" : "right";
            c.fillText(a.name, x + (left ? 4 : -4), y + 4, 98);
            c.textAlign = left ? "right" : "left";
            c.fillText(
              a.count.toLocaleString(),
              x + (left ? 146 : -146),
              y + 4,
            );
            tags.push({ x: left ? x : x - 150, y, id: a.id });
          });
        }
      const base = document.createElement("canvas");
      base.width = el.width;
      base.height = el.height;
      base.getContext("2d")!.drawImage(el, 0, 0);
      function clear() {
        info.hidden = true;
        c.clearRect(0, 0, w, h);
        c.drawImage(base, 0, 0, w, h);
      }
      function inspect(x: number, y: number, click = false) {
        clear();
        const tag = tags.find(
          (t) => x >= t.x && x < t.x + 150 && Math.abs(y - t.y) < 12,
        );
        if (tag) {
          if (click) pick(tag.id);
          return;
        }
        let near: Point | undefined,
          best = 100,
          count = 0,
          blue = 0,
          red = 0;
        if (lens) {
          c.save();
          c.beginPath();
          c.arc(x, y, 78, 0, Math.PI * 2);
          c.clip();
          c.fillStyle = "#061123";
          c.fillRect(x - 78, y - 78, 156, 156);
        }
        for (const d of dots) {
          const dx = d.x - x,
            dy = d.y - y,
            r = dx * dx + dy * dy;
          if (r < best) {
            best = r;
            near = d.p;
          }
          if (r > 26 * 26) continue;
          if (d.on) {
            count++;
            blue += Number(d.p.shareByGroup.liberal > 0);
            red += Number(d.p.shareByGroup.conservative > 0);
          }
          if (lens) {
            c.fillStyle = ink(d.p.primaryTopic) + (d.on ? "ff" : "33");
            c.beginPath();
            c.arc(x + dx * 3, y + dy * 3, 2.1, 0, Math.PI * 2);
            c.fill();
          }
        }
        if (lens) {
          c.restore();
          c.strokeStyle = "#95d9ff";
          c.lineWidth = 1.5;
          c.beginPath();
          c.arc(x, y, 78, 0, Math.PI * 2);
          c.stroke();
        }
        if (click) {
          if (near) pick(near.primaryTopic);
          return;
        }
        if (!near && !lens) return;
        info.textContent = lens
          ? "3× 局部 · " +
            count +
            " 篇匹配正文\n自由派 " +
            blue +
            "　保守派 " +
            red +
            "（可重叠）"
          : "";
        info.style.borderColor = "#6196cb";
        if (near && !lens) {
          const color = ink(near.primaryTopic);
          const title = document.createElement("strong");
          title.style.color = color;
          title.textContent =
            (topics.find((t) => t.topic === near?.primaryTopic)?.label ??
              near.primaryTopic) +
            "  ·  #" +
            near.bodyId;
          const tone =
            (
              { positive: "正向", neutral: "中性", negative: "负向" } as Record<
                string,
                string
              >
            )[near.sentiment ?? ""] ?? "未标注";
          info.style.borderColor = color;
          info.replaceChildren(
            title,
            "\n" +
              near.source +
              "  ·  " +
              near.date +
              "\n正文情感  " +
              tone +
              "\n自由派 " +
              near.shareByGroup.liberal +
              " 次分享　保守派 " +
              near.shareByGroup.conservative +
              " 次分享",
          );
          const hit = dots.find((d) => d.p === near);
          if (hit) {
            c.beginPath();
            c.arc(hit.x, hit.y, 5, 0, 2 * Math.PI);
            c.strokeStyle = "#fff";
            c.lineWidth = 1.4;
            c.stroke();
          }
        }
        info.hidden = false;
        info.style.left =
          Math.max(
            0,
            Math.min(
              w - info.offsetWidth,
              x > w / 2 ? x - info.offsetWidth - 16 : x + 16,
            ),
          ) + "px";
        info.style.top =
          Math.max(
            0,
            y > h / 2
              ? y - info.offsetHeight - (lens ? 82 : 16)
              : Math.min(h - info.offsetHeight, y + (lens ? 82 : 16)),
          ) + "px";
      }
      const initial = { ...cam };
      function preview() {
        info.hidden = true;
        const ratio = cam.k / initial.k;
        el.style.transform =
          "translate(" +
          (cam.x - initial.x * ratio) * w +
          "px," +
          (cam.y - initial.y * ratio) * h +
          "px) scale(" +
          ratio +
          ")";
        if (percent.current)
          percent.current.textContent = Math.round(cam.k * 100) + "%";
      }
      function adjust(f: number, x = w / 2, y = h / 2) {
        if (action) return;
        window.clearTimeout(single);
        cancelAnimationFrame(raf);
        const k = Math.min(16, Math.max(1, cam.k * f)),
          ratio = k / cam.k;
        cam.x = k === 1 ? 0 : cam.x * ratio + (x / w - 0.5) * (1 - ratio);
        cam.y = k === 1 ? 0 : cam.y * ratio + (y / h - 0.5) * (1 - ratio);
        cam.k = k;
        preview();
        window.clearTimeout(timer);
        timer = window.setTimeout(draw, 90);
      }
      zoom.current = adjust;
      if (brush) {
        el.onwheel = (e) => {
          if (e.ctrlKey || e.metaKey) return;
          e.preventDefault();
          e.stopPropagation();
          const r = el.parentElement!.getBoundingClientRect();
          adjust(
            Math.exp(
              -Math.max(
                -180,
                Math.min(180, e.deltaY * (e.deltaMode ? 16 : 1)),
              ) * 0.0025,
            ),
            e.clientX - r.left,
            e.clientY - r.top,
          );
        };
        function pos(e: PointerEvent) {
          const r = el.parentElement!.getBoundingClientRect();
          return [e.clientX - r.left, e.clientY - r.top];
        }
        el.onpointerdown = (e) => {
          if (e.button !== 0 || action) return;
          if (el.style.transform) {
            window.clearTimeout(timer);
            draw();
            el.onpointerdown!.call(el, e);
            return;
          }
          cancelAnimationFrame(raf);
          cancelAnimationFrame(flight);
          flight = 0;
          clear();
          moved = dragged.current = false;
          action = e.shiftKey ? "框选" : e.altKey ? "套索" : tool;
          path = [pos(e)];
          el.setPointerCapture(e.pointerId);
        };
        el.onpointermove = (e) => {
          if (!action) return;
          const [x, y] = pos(e),
            [a, b] = path[0];
          if (!moved && Math.hypot(x - a, y - b) < 4) return;
          moved = dragged.current = true;
          if (action === "平移") {
            cam.x = initial.x + (x - a) / w;
            cam.y = initial.y + (y - b) / h;
            preview();
            return;
          }
          clear();
          c.beginPath();
          if (action === "框选") c.rect(a, b, x - a, y - b);
          else {
            path.push([x, y]);
            for (const pt of path) c.lineTo(pt[0], pt[1]);
            c.closePath();
          }
          c.fillStyle = "#6bdcff26";
          c.strokeStyle = "#85eaff";
          c.lineWidth = 1.5;
          c.fill();
          c.stroke();
        };
        el.onpointerup = (e) => {
          if (!action) return;
          const pan = action === "平移";
          action = "";
          el.releasePointerCapture(e.pointerId);
          if (!moved) return;
          if (pan) {
            draw();
            return;
          }
          const ids = new Set<number>();
          for (const d of dots)
            if (
              d.x >= 0 &&
              d.x <= w &&
              d.y >= 0 &&
              d.y <= h &&
              (!topic || topic === d.p.primaryTopic) &&
              c.isPointInPath(d.x * 2, d.y * 2)
            )
              ids.add(d.p.bodyId);
          clear();
          brush.change(ids);
        };
        el.onpointercancel = () => {
          action = "";
          draw();
        };
        el.ondblclick = (e) => {
          window.clearTimeout(single);
          const hit = dots.some(
            (d) => d.on && Math.hypot(d.x - e.offsetX, d.y - e.offsetY) < 16,
          );
          if (!hit) {
            adjust(0);
            return;
          }
          const k = Math.min(16, cam.k * 2.4);
          cam.x = ((cam.x + 0.5 - e.offsetX / w) * k) / cam.k;
          cam.y = ((cam.y + 0.5 - e.offsetY / h) * k) / cam.k;
          cam.k = k;
          draw();
        };
      }
      el.onmousemove = (e) => {
        if (flight || action || el.style.transform) return;
        cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => inspect(e.offsetX, e.offsetY));
      };
      el.onmouseleave = () => {
        cancelAnimationFrame(raf);
        if (!flight && !action) clear();
      };
      el.onclick = (e) => {
        if (!brush) {
          inspect(e.offsetX, e.offsetY, true);
          return;
        }
        if (moved || dragged.current) return;
        window.clearTimeout(single);
        const x = e.offsetX,
          y = e.offsetY;
        if (e.detail < 2)
          single = window.setTimeout(() => inspect(x, y, true), 260);
      };
      clear();
      if (!method) return;
      const previous = positions.current;
      const target = new Map(dots.map((d) => [d.p.bodyId, { x: d.x, y: d.y }]));
      positions.current = target;
      if (!animate || !dots.length) return;
      // Keep the displayed positions for a reversal mid-flight.
      const tracks = dots.map((d) => {
        const start = previous.get(d.p.bodyId) ?? d;
        return {
          start,
          end: d,
          current: target.get(d.p.bodyId)!,
          color: ink(d.p.primaryTopic),
        };
      });
      const began = performance.now();
      const size = points.length > 5000 ? 2 : 3.6;
      function frame() {
        const t = Math.min(1, (performance.now() - began) / 640);
        const k = t * t * (3 - 2 * t);
        c.clearRect(0, 0, w, h);
        for (const { start, end, current, color } of tracks) {
          current.x = start.x + (end.x - start.x) * k;
          current.y = start.y + (end.y - start.y) * k;
          if (t === 1) continue;
          c.fillStyle = color;
          c.globalAlpha = end.on ? (size === 2 ? 0.69 : 0.9) : 0.08;
          c.fillRect(current.x - size / 2, current.y - size / 2, size, size);
        }
        c.globalAlpha = 1;
        if (t === 1) {
          flight = 0;
          clear();
          return;
        }
        if (t > 0.84) {
          c.globalAlpha = (t - 0.84) / 0.16;
          c.drawImage(base, 0, 0, w, h);
          c.globalAlpha = 1;
        }
        flight = requestAnimationFrame(frame);
      }
      frame();
    }
    draw();
    const obs = new ResizeObserver(() => {
      if (el.width !== 2 * el.clientWidth || el.height !== 2 * el.clientHeight)
        draw();
    });
    obs.observe(el);
    return () => {
      window.clearTimeout(timer);
      window.clearTimeout(single);
      obs.disconnect();
      cancelAnimationFrame(flight);
      cancelAnimationFrame(raf);
    };
  }, [
    method,
    tool,
    brush,
    today,
    all,
    points,
    topics,
    topic,
    pick,
    labels,
    lens,
    terrain,
  ]);
  return (
    <>
      {brush && (
        <div className="mapTools">
          {["平移", "框选", "套索"].map((t) => (
            <button
              key={t}
              className={tool === t ? "on" : ""}
              onClick={() => setTool(t)}
            >
              {t}
            </button>
          ))}
          <button disabled={!brush.ids} onClick={() => brush.change(null)}>
            清除选区
          </button>
          <button aria-label="缩小" onClick={() => zoom.current(0.8)}>
            −
          </button>
          <output ref={percent}>100%</output>
          <button aria-label="放大" onClick={() => zoom.current(1.25)}>
            ＋
          </button>
          <button onClick={() => zoom.current(0)}>全景</button>
        </div>
      )}
      <div className="amap">
        <canvas
          ref={ref}
          style={
            brush
              ? {
                  touchAction: "none",
                  cursor: tool === "平移" ? "grab" : "crosshair",
                }
              : undefined
          }
        />
        {today && <div className="dayGlow" ref={halo} />}
        <div className="lensInfo" ref={tip} hidden />
        {!points.length && <small>该窗口无抽样正文</small>}
        <div className="layers">
          <button
            aria-pressed={terrain}
            title="相对密度按当前视图峰值归一化"
            onClick={() => D(!terrain)}
          >
            等高线
          </button>
          <button aria-pressed={lens} onClick={() => L(!lens)}>
            放大镜
          </button>
          <button aria-pressed={labels} onClick={() => N(!labels)}>
            标注
          </button>
        </div>
      </div>
    </>
  );
}
function Constellation({ points }: { points?: Point[] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current!,
      ctx = el.getContext("2d")!,
      cover = el.previousElementSibling as HTMLElement,
      desk = document.getElementById("desk")!;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const sample = (points || []).filter((_, i) => i % 4 === 0);
    const bounds = (v: number[]) => [Math.min(...v), Math.max(...v)];
    const [l, r] = bounds((points || []).map((p) => p.x)),
      [b, t] = bounds((points || []).map((p) => p.y));
    let frame = 0;
    function paint(ms: number) {
      frame = 0;
      const w = innerWidth,
        h = innerHeight,
        d = Math.min(devicePixelRatio, 1.5);
      const k = Math.min(
        1,
        Math.max(0, 1 - desk.getBoundingClientRect().top / cover.offsetHeight),
      );
      const u = k * k * (3 - 2 * k);
      cover.style.opacity = String(Math.max(0, 1 - u * 1.7));
      desk.style.opacity = String(0.35 + 0.65 * u);
      el.style.opacity = String(Math.min(1, (1 - u) * 7));
      if (k >= 1 || !points) return;
      if (el.width !== Math.round(w * d) || el.height !== Math.round(h * d)) {
        el.width = w * d;
        el.height = h * d;
      }
      ctx.setTransform(d, 0, 0, d, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const rect = desk.querySelector(".amap")?.getBoundingClientRect();
      const x = rect ? rect.left + rect.width / 2 : w * 0.5,
        y = rect ? rect.top + rect.height / 2 : h * 0.48;
      const scale =
        0.92 *
        Math.min(
          (rect?.width || w * 0.6) / (r - l),
          (rect?.height || h * 0.6) / (t - b),
        );
      const clock = reduced.matches ? 0 : ms * 0.00023;
      sample.forEach((p, i) => {
        const a = i * 2.39996,
          rad = Math.sqrt(((i * 733) % 4999) / 4999),
          side = i % 2 ? 1 : -1;
        const angle = a + clock * side * 0.35 + rad * 0.75;
        const px = rad * Math.cos(angle),
          py = rad * Math.sin(angle);
        const cx =
          w * (w < 800 ? 0.54 : 0.735) +
          Math.min(w * 0.2, h * 0.34) * (px + side * 0.38);
        const cy =
          h * (w < 800 ? 0.8 : 0.5) +
          Math.min(w * 0.23, h * 0.34) *
            (py + side * 0.14 + 0.08 * Math.sin(clock * 3 + a));
        const tx = x + (p.x - (l + r) / 2) * scale,
          ty = y - (p.y - (b + t) / 2) * scale;
        const size = 1.1 + 1.35 * (1 - rad) + 0.55 * Math.cos(a + clock * 4);
        ctx.globalAlpha = 0.48 + 0.45 * (1 - rad);
        ctx.fillStyle =
          u > i / sample.length
            ? ink(p.primaryTopic)
            : side > 0
              ? "#ff5776"
              : "#4da2ff";
        const burst = reduced.matches ? 0 : Math.sin(Math.PI * u) ** 4;
        const expand = reduced.matches
          ? 0
          : Math.sin(Math.PI * Math.max(0, (u - 0.5) * 2)) ** 3;
        const X =
          (cx * (1 - u) + tx * u) * (1 - burst) +
          burst * (w * 0.5 + px * 30) +
          expand * px * w * 0.38;
        const Y =
          (cy * (1 - u) + ty * u) * (1 - burst) +
          burst * (h * 0.5 + py * 24) +
          expand * py * h * 0.49;
        ctx.fillRect(X, Y, size, size);
        if (i % 4 === 0 && burst + expand > 0.1) {
          ctx.strokeStyle = ctx.fillStyle;
          ctx.beginPath();
          ctx.moveTo(X, Y);
          ctx.lineTo(
            X + px * 48 * (burst - expand),
            Y + py * 48 * (burst - expand),
          );
          ctx.stroke();
        }
      });
      if (!reduced.matches) frame = requestAnimationFrame(paint);
    }
    function wake() {
      if (!frame) frame = requestAnimationFrame(paint);
    }
    let travel = 0;
    function jump() {
      if (travel) return;
      const start = scrollY,
        delta = desk.getBoundingClientRect().top,
        at = performance.now();
      function advance(now: number) {
        const q = Math.min(1, Math.max(0, (now - at) / 480));
        window.scrollTo({
          top: start + delta * q * q * (3 - 2 * q),
          behavior: "instant",
        });
        travel = q < 1 ? requestAnimationFrame(advance) : 0;
      }
      travel = requestAnimationFrame(advance);
    }
    function wheel(e: WheelEvent) {
      if (
        e.ctrlKey ||
        reduced.matches ||
        Math.abs(e.deltaX) > Math.abs(e.deltaY)
      )
        return;
      if (e.deltaY < 0) {
        cancelAnimationFrame(travel);
        travel = 0;
        return;
      }
      if (e.deltaY > 0 && (travel || scrollY < 4)) {
        e.preventDefault();
        jump();
      }
    }
    function enter(e: MouseEvent) {
      if (!reduced.matches && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        jump();
      }
    }
    const link = cover.querySelector("a")!;
    link.addEventListener("click", enter);
    window.addEventListener("wheel", wheel, { passive: false });
    wake();
    window.addEventListener("scroll", wake);
    window.addEventListener("resize", wake);
    return () => {
      cancelAnimationFrame(frame);
      cancelAnimationFrame(travel);
      link.removeEventListener("click", enter);
      window.removeEventListener("wheel", wheel);
      window.removeEventListener("scroll", wake);
      window.removeEventListener("resize", wake);
    };
  }, [points]);
  return <canvas className="dust" ref={ref} aria-hidden="true" />;
}
function Replay({
  all,
  wins,
  visible,
  topic,
  topics,
  pick,
}: {
  wins: Stat[];
  visible: Point[];
  topic: string;
  topics: Topic[];
  pick: (id: string) => void;
} & { all: Point[] }) {
  const [zoom, Z] = useState(true);
  const [day, set] = useState(28),
    [playing, run] = useState(false);
  useEffect(() => {
    if (!playing) return;
    if (day >= 28) {
      run(false);
      return;
    }
    const id = setTimeout(() => set(day + 1), 520);
    return () => clearTimeout(id);
  }, [day, playing]);
  const slot = (p: Point, w: Stat) =>
    Math.floor(
      (Date.parse(p.date) - Date.parse(w.window_start_utc)) / 86400000,
    );
  const groups = wins.map((w) =>
    visible.filter(
      (p) => p.date >= w.window_start_utc && p.date < w.window_end_utc,
    ),
  );
  const daily = groups.map((ps, i) =>
    Array.from(
      { length: 28 },
      (_, j) =>
        ps.filter(
          (p) => (!topic || topic === p.primaryTopic) && slot(p, wins[i]) === j,
        ).length,
    ),
  );
  const samples = groups.flat().filter((p) => p.primaryTopic === topic);
  const canZoom = !!topic && samples.length >= 5;
  function extent(k: "x" | "y") {
    const values = samples.map((p) => p[k]).sort((a, b) => a - b);
    const trim = Math.floor(values.length * 0.03);
    const lo = values[trim],
      hi = values[values.length - 1 - trim];
    const pad = Math.max(0.001, (hi - lo) * 0.2);
    return [lo - pad, hi + pad];
  }
  function frame() {
    if (!canZoom || !zoom) return all;
    const x = extent("x"),
      y = extent("y");
    return x.map((v, i) => ({ ...samples[0], x: v, y: y[i] }));
  }
  const bounds = frame();
  const peak = Math.max(1, ...daily.flat());
  return (
    <>
      <div className="playhead">
        <button
          className="on"
          onClick={() => {
            if (day === 28) set(1);
            run(!playing);
          }}
        >
          {playing ? "Ⅱ 暂停" : "▶ 回放"}
        </button>
        {canZoom && (
          <button aria-pressed={zoom} onClick={() => Z(!zoom)}>
            {zoom ? "切回全景" : "聚焦主题"}
          </button>
        )}
        <b>第 {day} / 28 天</b>
        <input
          aria-label="两窗口累计天数"
          type="range"
          min="1"
          max="28"
          value={day}
          onChange={(e) => {
            run(false);
            set(+e.target.value);
          }}
        />
        <button
          onClick={() => {
            run(false);
            set(28);
          }}
        >
          完整窗口
        </button>
      </div>
      <div className="asplit replay">
        {groups.map((ps, i) => {
          const w = wins[i],
            upto = (j: number) =>
              new Date(Date.parse(w.window_start_utc) + j * 86400000)
                .toISOString()
                .slice(0, 10);
          const current = ps.filter((p) => slot(p, w) < day);
          return (
            <section key={i}>
              <div className="period">
                <b>{i ? "事件后" : "事件前"}</b>
                <span>
                  {w.window_start_utc} → {upto(day - 1)}
                </span>
                <span className="increment" key={day}>
                  当日 +{daily[i][day - 1]}
                </span>
                <strong>
                  {
                    current.filter((p) => !topic || p.primaryTopic === topic)
                      .length
                  }{" "}
                  / {current.length} 篇
                </strong>
              </div>
              <MapView
                all={bounds}
                today={upto(day - 1)}
                points={current}
                topic={topic}
                topics={topics}
                pick={pick}
              />
              <div className="spark">
                {daily[i].map((n, j) => (
                  <button
                    key={j}
                    aria-label={upto(j) + " 新增 " + n + " 篇"}
                    title={upto(j) + " · " + n + " 篇"}
                    className={j === day - 1 ? "lit now" : j < day ? "lit" : ""}
                    onClick={() => {
                      run(false);
                      set(j + 1);
                    }}
                  >
                    <i style={{ height: (100 * n) / peak + "%" }} />
                  </button>
                ))}
              </div>
            </section>
          );
        })}
      </div>
      <small>
        {canZoom && zoom && "近景统计包含画外样本。"}
        光圈与柱高表示当日新增。图上方为 A7 累计匹配篇数 / 累计总篇数，两侧为 A4
        完整 28 天统计。
      </small>
    </>
  );
}
function Contrast({
  detail,
  a,
  b,
  word,
  choose,
}: {
  detail: boolean;
  a: Row[];
  b: Row[];
  word: string;
  choose: (s: string) => void;
}) {
  if (!a.length || !b.length)
    return <small>一侧没有摘录，请扩大时间范围。</small>;
  const count = (rows: Row[]) => {
    const f = new Map<string, number>();
    for (const row of rows)
      for (const w of new Set(tokens(row))) f.set(w, (f.get(w) || 0) + 1);
    return f;
  };
  const l = count(a),
    r = count(b);
  const scores = [...new Set([...l.keys(), ...r.keys()])]
    .map((w) => ({
      w,
      x: (l.get(w) || 0) / a.length,
      y: (r.get(w) || 0) / b.length,
    }))
    .filter((e) => (l.get(e.w) || 0) + (r.get(e.w) || 0) >= 2)
    .sort((p, q) => q.x - q.y - p.x + p.y);
  if (detail)
    return (
      <div className="gapView">
        <small>
          按覆盖率差的绝对值排序 · 至少出现在两篇摘录中 · 点击查看原文
        </small>
        <div>
          <span>自由派 · {a.length} 篇</span>
          <b>词语</b>
          <em>保守派 · {b.length} 篇</em>
        </div>
        {scores
          .slice()
          .sort((p, q) => Math.abs(q.x - q.y) - Math.abs(p.x - p.y))
          .slice(0, 12)
          .map((e) => (
            <button key={e.w} onClick={() => choose(e.w)}>
              <span>
                {pct(e.x)} <i style={{ width: 60 * e.x + "%" }} />
              </span>
              <b>{e.w}</b>
              <em>
                <i style={{ width: 60 * e.y + "%" }} /> {pct(e.y)}
              </em>
            </button>
          ))}
        {!scores.length && <p>当前样本中没有满足条件的词。</p>}
      </div>
    );
  const view = word
    ? [
        {
          w: word,
          x: (l.get(word) || 0) / a.length,
          y: (r.get(word) || 0) / b.length,
        },
      ]
    : [
        scores.find((e) => e.x > e.y),
        scores
          .slice()
          .reverse()
          .find((e) => e.x < e.y),
      ];
  return (
    <div className="findings">
      {word ? "所选词覆盖率" : "各组覆盖率优势词"}　
      {view.map(
        (e) =>
          e && (
            <button key={e.w} onClick={() => choose(word ? "" : e.w)}>
              {e.w}　<span>{pct(e.x)}</span> / <em>{pct(e.y)}</em>{" "}
              <small>
                差 {Math.abs((e.x - e.y) * 100).toFixed(1)} 个百分点
              </small>
            </button>
          ),
      )}
      　负向文本　
      <span>
        {pct(a.filter((r) => r.sentiment === "negative").length / a.length)}
      </span>{" "}
      /{" "}
      <em>
        {pct(b.filter((r) => r.sentiment === "negative").length / b.length)}
      </em>
    </div>
  );
}
type Reply = {
  date: string;
  liberal: string;
  conservative: string;
  topic: string;
  count: number;
};
function Replies({
  topics,
  low,
  high,
  topic,
  rows,
  save,
}: {
  topics: Topic[];
  low: string;
  high: string;
  topic: string;
  rows: Reply[];
  save: (v: Reply[]) => void;
}) {
  const [err, set] = useState(""),
    [key, focus] = useState("");
  const groups = new Map<
    string,
    { name: string; total: number; dist: Map<string, number> }
  >();
  for (const v of rows) {
    if (v.date < low || v.date >= high || (topic && topic !== v.topic))
      continue;
    const name = v.liberal + " × " + v.conservative;
    const item = groups.get(name) || {
      name,
      total: 0,
      dist: new Map<string, number>(),
    };
    item.total += v.count;
    item.dist.set(v.topic, (item.dist.get(v.topic) || 0) + v.count);
    groups.set(name, item);
  }
  const rank = [...groups.values()].sort((a, b) => b.total - a.total),
    active = groups.get(key) || rank[0];
  return (
    <>
      <strong>跨倾向直接回复　/　社区对排名与主话题</strong>
      <small>
        仅接收已核验社区倾向的回复汇总。每条回复只计一次，按一个主主题归类，双向合计。沿用顶部主题和底部时间范围。
      </small>
      <label>
        本地导入 JSON　
        <input
          type="file"
          accept=".json"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            try {
              const v = JSON.parse(await file.text());
              if (
                !Array.isArray(v) ||
                !v.length ||
                !v.every(
                  (o) =>
                    o &&
                    typeof o.date === "string" &&
                    new Date(o.date).toISOString().slice(0, 10) === o.date &&
                    [o.liberal, o.conservative].every(
                      (n) => typeof n === "string" && n.trim(),
                    ) &&
                    o.liberal !== o.conservative &&
                    Number.isSafeInteger(o.count) &&
                    o.count > 0 &&
                    topics.some((t) => t.topic === o.topic),
                )
              )
                throw Error();
              save(v);
              focus("");
              set("");
            } catch {
              set("文件格式无效，未替换数据。");
            }
          }}
        />
      </label>
      {err}
      {!rows.length ? (
        <p>尚未导入回复数据。当前 A7 只能识别共同分享，V5 只能识别共同参与。</p>
      ) : !active ? (
        <p>当前条件无回复记录。</p>
      ) : (
        <div className="asplit">
          <section>
            {rank.map((item) => (
              <button
                key={item.name}
                className={item === active ? "on" : ""}
                onClick={() => focus(item.name)}
              >
                {item.name}　{item.total} 次
              </button>
            ))}
          </section>
          <section>
            <b>{active.name}</b>
            {[...active.dist]
              .sort((a, b) => b[1] - a[1])
              .map(([id, n]) => (
                <p key={id}>
                  {topics.find((t) => t.topic === id)?.label}　{n} 次 ·{" "}
                  {pct(n / active.total)}
                  <br />
                  <i
                    style={{
                      width: pct(n / active.total),
                      background: ink(id),
                    }}
                  />
                </p>
              ))}
          </section>
        </div>
      )}
      <small>
        字段示例（仅说明格式）　
        {JSON.stringify([
          {
            date: "2020-11-03",
            liberal: "A",
            conservative: "B",
            topic: "T06",
            count: 1,
          },
        ])}
      </small>
    </>
  );
}
function ContextLines({
  rows,
  term,
  open,
}: {
  rows: Row[];
  term: string;
  open: (n: number, occurrence: number) => void;
}) {
  const lines = rows.flatMap((r, index) =>
    Array.from(r.excerpt.matchAll(/[a-z]+/gi))
      .filter((m) => m[0].toLowerCase() === term)
      .map((m, occurrence) => ({
        r,
        index,
        occurrence,
        start: m.index!,
        text: m[0],
      })),
  );
  return (
    <div className="contexts">
      <b>
        {term} · {rows.length} 篇 / {lines.length} 处
      </b>
      {lines.length === 0 && <p>本组无匹配摘录</p>}
      {lines.map(({ r, index, occurrence, start, text }, i) => (
        <button
          key={i}
          onClick={() => open(index, occurrence)}
          title={r.source + " · " + r.date_utc + " · 查看原文摘录"}
        >
          <span>{r.excerpt.slice(Math.max(0, start - 60), start)}</span>
          <mark>{text}</mark>
          <span>
            {r.excerpt.slice(start + text.length, start + text.length + 60)}
          </span>
        </button>
      ))}
    </div>
  );
}
function Words({
  contexts,
  close,
  rows,
  word,
  choose,
}: {
  contexts: boolean;
  close: () => void;
  rows: Row[];
  word: string;
  choose: (w: string) => void;
}) {
  const [page, set] = useState(0);
  const matchIndex = useRef(0);
  const quote = useRef<HTMLAnchorElement>(null);
  const counts = new Map<string, number>();
  for (const r of rows)
    for (const w of new Set(tokens(r))) counts.set(w, (counts.get(w) || 0) + 1);
  const ctx = document.createElement("canvas").getContext("2d")!;
  const boxes: { x: number; y: number; w: number; h: number }[] = [];
  const cloud = [...counts]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 48)
    .map(([term, n]) => {
      const size = Math.min(54, 12 + (86 * n) / rows.length, 370 / term.length);
      ctx.font = "600 " + size + "px Arial";
      const w = ctx.measureText(term).width + 10,
        h = size * 1.03 + 4;
      for (let i = 0; i < 1900; i++) {
        const r = 3.2 * Math.sqrt(i),
          x = 240 + 1.73 * r * Math.cos(i * 0.27),
          y = 139 + r * Math.sin(i * 0.27);
        if (
          x < w / 2 ||
          x > 480 - w / 2 ||
          y < h / 2 ||
          y > 278 - h / 2 ||
          boxes.some(
            (b) =>
              Math.abs(b.x - x) < (w + b.w) / 2 &&
              Math.abs(b.y - y) < (h + b.h) / 2,
          )
        )
          continue;
        boxes.push({ x, y, w, h });
        return (
          <text
            key={term}
            x={x}
            y={y}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter") choose(term === word ? "" : term);
            }}
            onClick={() => choose(term === word ? "" : term)}
            opacity={word ? (word === term ? 1 : 0.43) : 0.62 + size / 145}
            fill={term === word ? "white" : "currentColor"}
            fontSize={size}
          >
            <title>
              {term} · {n} / {rows.length} 篇
            </title>
            {term}
          </text>
        );
      }
      return null;
    });
  const hits = rows.filter((r) => !word || tokens(r).includes(word)),
    i = page % Math.max(1, hits.length),
    r = hits[i];
  useEffect(() => {
    const el = quote.current;
    if (!el) return;
    const mark = el.querySelectorAll("mark")[matchIndex.current];
    matchIndex.current = 0;
    el.querySelector(".hitFocus")?.classList.remove("hitFocus");
    mark?.classList.add("hitFocus");
    el.scrollTop = mark ? Math.max(0, mark.offsetTop - el.clientHeight / 3) : 0;
  }, [r, word, contexts]);
  if (contexts && word)
    return (
      <ContextLines
        rows={hits}
        term={word}
        open={(n, occurrence) => {
          matchIndex.current = occurrence;
          set(n);
          close();
        }}
      />
    );
  return (
    <>
      <svg className="cloud" viewBox="0 0 480 278">
        {cloud}
      </svg>
      <div className="evid">
        <b>
          {word || "摘录"} · {hits.length} 篇
        </b>{" "}
        {r && (
          <>
            <button onClick={() => set(i + hits.length - 1)}>‹</button> {i + 1}{" "}
            / {hits.length} <button onClick={() => set(i + 1)}>›</button>　
            {r.source} · {r.date_utc}
            <a
              className="aquote"
              ref={quote}
              href={/^https?:\/\//i.test(r.url) ? r.url : undefined}
              target="_blank"
              rel="noreferrer"
            >
              {r.excerpt
                .split(/([a-z]+)/i)
                .map((s, k) =>
                  word && s.toLowerCase() === word ? (
                    <mark key={k}>{s}</mark>
                  ) : (
                    s
                  ),
                )}
            </a>
          </>
        )}
        {!r && " 暂无匹配摘录"}
      </div>
    </>
  );
}
function Orbit({
  ranked,
  active,
  pick,
  common,
  topics,
  select,
}: {
  ranked: Pair[];
  active: Pair;
  pick: (p: Pair) => void;
  common: Point[];
  topics: Topic[];
  select: (t: string) => void;
}) {
  const names = [...new Set(ranked.flatMap((p) => [p.a, p.b]))];
  function xy(n: string) {
    const t = (2 * Math.PI * names.indexOf(n)) / names.length + 0.15;
    return [360 + 315 * Math.cos(t), 179 + 133 * Math.sin(t)];
  }
  return (
    <>
      <strong>
        社区共同参与　{" "}
        <small>
          2024 补充语料 · 共同人数前 12 对及当前选择 · 线宽表示共同人数
        </small>
      </strong>
      <svg className="orbit" viewBox="-140 0 1000 352">
        <defs>
          <linearGradient
            id="pairBeam"
            gradientUnits="userSpaceOnUse"
            x1={xy(active.a)[0]}
            y1={xy(active.a)[1]}
            x2={xy(active.b)[0]}
            y2={xy(active.b)[1]}
          >
            <stop stopColor="#55dbff" />
            <stop offset=".5" stopColor="#e0edff" />
            <stop offset="1" stopColor="#b593ff" />
          </linearGradient>
        </defs>
        {[1, 0.72, 0.44].map((s) => (
          <ellipse
            key={s}
            cx="360"
            cy="179"
            rx={315 * s}
            ry={133 * s}
            stroke="#304564"
            strokeDasharray="3 5"
            fill="none"
          />
        ))}
        {[...ranked.filter((p) => p !== active), active].map((p) => {
          const [x, y] = xy(p.a),
            [u, v] = xy(p.b),
            on = p === active;
          return (
            <g
              key={p.a + p.b}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter") pick(p);
              }}
              onClick={() => pick(p)}
            >
              <title>
                {p.a} × {p.b} · {p.c_ab} 人
              </title>
              <path
                d={"M" + x + " " + y + " Q360 179 " + u + " " + v}
                fill="none"
                className={on ? "beam" : ""}
                stroke={on ? "url(#pairBeam)" : "#7688c8"}
                opacity={on ? 1 : 0.42}
                strokeWidth={2 + (7 * p.c_ab) / ranked[0].c_ab}
              />
            </g>
          );
        })}
        {names.map((n) => {
          const [x, y] = xy(n),
            on = n === active.a || n === active.b;
          return (
            <g
              key={n}
              onClick={() => pick(ranked.find((p) => p.a === n || p.b === n)!)}
            >
              <circle
                cx={x}
                cy={y}
                r={on ? 12 : 6}
                fill={on ? (n === active.a ? "#55dbff" : "#b593ff") : "#7895ca"}
                stroke="#071122"
                strokeWidth="2"
              />
              <text
                x={x + (x > 360 ? 19 : -19)}
                y={y + 4}
                fontSize={on ? 17 : 14}
                fontWeight={on ? 700 : 400}
                textAnchor={x > 360 ? "start" : "end"}
                fill={on ? "white" : "#b7cbea"}
              >
                {n}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="match">
        <span>
          r/{active.a}　↔　r/{active.b}
        </span>
        <span>
          共同活跃 <b>{active.c_ab} 人</b>
        </span>
        <span title="共同活跃人数除以两社区活跃用户并集人数">
          Jaccard {pct(active.jaccard)}
        </span>
      </div>
      <small>
        点连线切换社区对，点节点查看图中最强关联。左右栏显示各自的关联社区。
      </small>
      <details className="shared">
        <summary>
          A7 两组共同分享 · {common.length} 篇　/　随上方时间与主题筛选
        </summary>
        {common.map((p) => (
          <div key={p.bodyId}>
            {p.date}　
            <button onClick={() => select(p.primaryTopic)}>
              {topics.find((t) => t.topic === p.primaryTopic)?.label}
            </button>
            　
            <a
              href={/^https?:\/\//i.test(p.url) ? p.url : undefined}
              target="_blank"
              rel="noreferrer"
            >
              {p.source} ↗
            </a>
          </div>
        ))}
      </details>
    </>
  );
}
const stop = new Set(
  "that this said have from they their with been were would which about when what than into after more some these also will there only other could those them just like over most first where because even very then such does many should being through between years your make people".split(
    " ",
  ),
);
function tokens(r: Row) {
  return (r.excerpt.toLowerCase().match(/[a-z]{4,}/g) || []).filter(
    (w) => !stop.has(w),
  );
}
export default function Atlas() {
  const [data, set] = useState<Data>(),
    [error, fail] = useState(false);
  useEffect(() => {
    Promise.all(
      [
        "a7/umap/a7_news_points.json.gz",
        "a7/umap/a7_topic_river.json",
        "a6_evidence.json",
        "a4_event_stats.json",
        "community_interaction.json",
      ].map(get),
    )
      .then(([a, b, c, d, e]) =>
        set({
          points: a.points,
          topics: b.topics,
          quarters: b.quarters,
          records: c.records,
          windows: d.windows,
          topic_changes: d.topic_changes,
          pairs: e.pairs,
        }),
      )
      .catch(() => fail(true));
  }, []);
  return (
    <div id="atlas">
      <section className="acover">
        <small>REDDIT　 /　 POLITICAL DISCOURSE　 2008 — 2021</small>
        <h1>
          Reddit 政治社区
          <br />
          历史讨论分析
        </h1>
        <p>220,162 次分享　 /　 13 个主题　 /　 2 类社区</p>
        <a href="#desk">向下探索　↓</a>
      </section>
      <Constellation points={data?.points} />
      <div id="desk">
        {data ? (
          <Desk {...data} />
        ) : error ? (
          <button onClick={() => location.reload()}>
            数据加载失败，重新加载
          </button>
        ) : (
          "正在载入新闻投影…"
        )}
      </div>
    </div>
  );
}
function Desk({
  points,
  topics,
  quarters,
  records,
  windows,
  topic_changes,
  pairs,
}: Data) {
  const entry = new URLSearchParams(location.search).get("view") === "explorer";
  const [mode, m] = useState(entry ? 4 : 0),
    [ranking, showRanking] = useState(false),
    [event, E] = useState(""),
    [topic, T] = useState(""),
    [range, R] = useState([0, quarters.length - 1]),
    [phase, P] = useState(2),
    [word, W] = useState(""),
    [group, G] = useState(""),
    [pair, B] = useState<Pair>(),
    [share, S] = useState(false);
  const drag = useRef(-1);
  useEffect(() => {
    if (entry)
      document.getElementById("desk")?.scrollIntoView({ behavior: "instant" });
  }, [entry]);
  const wins = ["pre", "post"].map((p) =>
    windows.find(
      (w) => w.event_id === event && w.width_days === 28 && w.period === p,
    )!,
  );
  const date = (i: number) => {
    const [y, q] = quarters[i].split("Q");
    return new Date(Date.UTC(+y, (+q - 1) * 3, 1)).toISOString().slice(0, 10);
  };
  const low = event
      ? wins[phase === 1 ? 1 : 0].window_start_utc
      : date(range[0]),
    high = event
      ? wins[phase === 0 ? 0 : 1].window_end_utc
      : range[1] + 1 === quarters.length
        ? "2021-10-01"
        : date(range[1] + 1);
  const visible = useMemo(
    () =>
      points.filter(
        (p) =>
          p.date >= low &&
          p.date < high &&
          (!group ||
            p.shareByGroup[group === "L" ? "liberal" : "conservative"]),
      ),
    [low, high, group, points],
  );
  const [ids, change] = useState<Set<number> | null>(null);
  const [fold, F] = useState(0);
  const grips = [1, 2].map((bit) => {
    const hidden = !!(fold & bit),
      left = bit === 1;
    const hint = (hidden ? "展开" : "收起") + (left ? "左栏" : "右栏");
    return (
      <button
        key={bit}
        className={"railGrip " + (left ? "west" : "east")}
        title={hint}
        aria-label={hint}
        aria-expanded={!hidden}
        onClick={() => F(fold ^ bit)}
      >
        {left !== hidden ? "‹" : "›"}
      </button>
    );
  });
  const transition = useRef<ViewTransition | null>(null);
  const serial = useRef(0);
  function swap(update: () => void, target = "") {
    const turn = ++serial.current;
    transition.current?.skipTransition();
    const root = document.documentElement;
    root.style.removeProperty("--atlas-origin");
    root.classList.remove("atlasZoom", "atlasSwap");
    if (
      !document.startViewTransition ||
      matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      update();
      return;
    }
    const canvas = document.querySelector<HTMLCanvasElement>(
      ".floatMap .amap canvas",
    );
    const center =
      target && canvas && JSON.parse(canvas.dataset.centers || "{}")[target];
    if (center && canvas) {
      const a = canvas.getBoundingClientRect(),
        b = canvas.closest("main")!.getBoundingClientRect();
      root.style.setProperty(
        "--atlas-origin",
        a.left -
          b.left +
          center[0] / center[2] +
          "px " +
          (a.top - b.top + center[1] / center[2]) +
          "px",
      );
      root.classList.add("atlasZoom");
    }
    root.classList.add("atlasSwap");
    const t = document.startViewTransition(() => {
      if (turn === serial.current) flushSync(update);
    });
    transition.current = t;
    t.ready.catch(() => {});
    t.finished.finally(() => {
      if (turn !== serial.current) return;
      transition.current = null;
      root.classList.remove("atlasZoom", "atlasSwap");
      root.style.removeProperty("--atlas-origin");
    });
  }
  const [pca, storePca] = useState<Point[]>();
  const [method, setMethod] = useState("UMAP");
  const [loading, setLoading] = useState(false);
  const [problem, setProblem] = useState(false);
  const projected = method === "PCA" && pca ? pca : points;
  const shown = useMemo(() => {
    if (projected === points) return visible;
    const keep = new Set(visible.map((p) => p.bodyId));
    return projected.filter((p) => keep.has(p.bodyId));
  }, [projected, points, visible]);
  const request = useRef(0);
  async function project(next: string) {
    const ticket = ++request.current;
    setProblem(false);
    if (next === "UMAP") setLoading(false);
    let data = pca;
    if (next === "PCA" && !data) {
      setLoading(true);
      try {
        const result = await get("a7/pca/a7_news_points.json.gz");
        const byId = new Map<number, Point>(
          (result.points as Point[]).map((p) => [p.bodyId, p]),
        );
        if (byId.size !== points.length) throw Error();
        data = points.map((p) => {
          const q = byId.get(p.bodyId);
          if (!q || !Number.isFinite(q.x) || !Number.isFinite(q.y))
            throw Error();
          return { ...p, x: q.x, y: q.y };
        });
      } catch {
        if (ticket === request.current) {
          setLoading(false);
          setProblem(true);
        }
        return;
      }
    }
    if (ticket !== request.current) return;
    storePca(data);
    setMethod(next);
    setLoading(false);
  }
  const [resetView, resetCamera] = useState(0);
  useEffect(() => change(null), [low, high, group, topic, mode]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        e.ctrlKey ||
        e.metaKey ||
        e.altKey ||
        e.repeat ||
        (e.target as HTMLElement)?.closest(
          "input,textarea,select,[contenteditable=true]",
        )
      )
        return;
      if (e.key === "Home") {
        e.preventDefault();
        window.scrollTo({
          top: 0,
          behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "instant"
            : "smooth",
        });
      }
      if (scrollY < 4 || document.querySelector("dialog[open]")) return;
      if (mode === 0 && e.key === "Escape") change(null);
      if (e.key.toLowerCase() === "f" && (mode === 0 || innerWidth >= 1100))
        F((v) => (v === 3 ? 0 : 3));
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [mode]);
  const selected = visible.filter(
    (p) =>
      (!topic || p.primaryTopic === topic) &&
      (mode !== 0 || !ids || ids.has(p.bodyId)),
  );
  const common = selected.filter(
    (p) => p.shareByGroup.liberal && p.shareByGroup.conservative,
  );
  const label = topics.find((t) => t.topic === topic)?.label || "全部主题";
  function select(t: string) {
    T(t);
    W("");
  }
  const [contexts, setContexts] = useState(false);
  useEffect(() => setContexts(false), [word, topic, mode]);
  const tabs = useRef<HTMLElement>(null);

  useLayoutEffect(() => {
    const nav = tabs.current!;

    const buttons = Array.from(nav.querySelectorAll("button"));
    const current = buttons.findIndex((el) => el.classList.contains("on"));
    const button = buttons[current];
    if (!button) return;
    const setMarker = () => {
      nav.style.setProperty("--tab-x", button.offsetLeft + "px");
      nav.style.setProperty("--tab-y", button.offsetTop + "px");
      nav.style.setProperty("--tab-w", button.offsetWidth + "px");
      nav.style.setProperty("--tab-h", button.offsetHeight + "px");
    };
    setMarker();
    const resize = new ResizeObserver(setMarker);
    resize.observe(nav);
    buttons.forEach((b) => resize.observe(b));
    return () => resize.disconnect();
  }, [mode]);
  function focus(e: string) {
    swap(
      () => applyEvent(e),
      mode === 0 ? events.find((v) => v[0] === e)?.[2] : "",
    );
  }
  function applyEvent(e: string) {
    E(e);
    P(2);
    G("");
    select(events.find((v) => v[0] === e)?.[2] || "");
    m(e ? 1 : 0);
  }
  function page(i: number) {
    if (mode === i && !transition.current) return;
    swap(
      () => switchPage(i),
      mode === 0 && i === 1 ? (event ? topic : events[2][2]) : "",
    );
  }
  function switchPage(i: number) {
    if (i === mode) return;
    showDetail(false);
    if (i === 4) {
      m(i);
      return;
    }
    if (mode === 4 && i === 2 && topic) {
      m(2);
      G("");
      return;
    }
    if (i === 1) {
      if (event) {
        m(1);
        P(2);
        G("");
        W("");
      } else applyEvent(events[2][0]);
      return;
    }
    if (i === 2 && !topic) select("T06");

    G("");
    m(i);
    P(2);
    W("");
  }
  const q = (x: number) =>
    Math.max(0, Math.min(quarters.length - 1, Math.floor(x * quarters.length)));
  const x = (i: number) => ((i + 0.5) * 1000) / quarters.length;
  const weights = topics.map((t) =>
    t.series.map((s) => (share ? s.share : s.weight)),
  );
  const total = quarters.map((_, i) => weights.reduce((a, b) => a + b[i], 0)),
    scale = 86 / Math.max(...total);
  let y = total.map((v) => 48 - (scale * v) / 2);
  const [direct, toggle] = useState(false),
    [replies, save] = useState<Reply[]>([]);
  const [detail, showDetail] = useState(false);
  const ranked = [...pairs].sort((a, b) => b.c_ab - a.c_ab).slice(0, 12);
  const active = pair || ranked[0];
  function excerpts(g: string) {
    return [
      ...new Map(
        records
          .filter(
            (r) =>
              r.g === g &&
              r.date_utc >= low &&
              r.date_utc < high &&
              (!topic || r.topics?.split(" ").includes(topic)) &&
              r.excerpt,
          )
          .map((r) => [r.body_hash, r]),
      ).values(),
    ];
  }
  function side(g: string) {
    if (mode === 3 && !direct) {
      const left = g === "L",
        name = left ? active.a : active.b,
        size = left ? active.n_a : active.n_b;
      const partners = pairs
        .filter((p) => p.a === name || p.b === name)
        .sort((a, b) => b.c_ab - a.c_ab);
      return (
        <aside className="partners">
          <small>2024 · 共同参与 {left ? "A" : "B"}</small>
          <h3>r/{name}</h3>
          <h2>{pct(active.c_ab / size)}</h2>
          <small>
            {active.c_ab} / {size.toLocaleString()} 人同时参与 r/
            {left ? active.b : active.a}
          </small>
          <div className="coverage">
            <i style={{ width: (100 * active.c_ab) / size + "%" }} />
          </div>
          <h4>关联社区 · 共同人数前六</h4>
          {partners.slice(0, 6).map((p) => (
            <button
              className="arow"
              key={p.a + p.b}
              onClick={() => B(p)}
              aria-pressed={p === active}
            >
              {p.a === name ? p.b : p.a}
              <b>{p.c_ab}</b>
              <i style={{ width: (100 * p.c_ab) / partners[0].c_ab + "%" }} />
            </button>
          ))}
          <small>端点 A、B 不表示政治倾向。</small>
        </aside>
      );
    }
    if (mode === 3 && direct) {
      const totals = new Map<string, number>();
      for (const r of replies) {
        if (r.date < low || r.date >= high || (topic && r.topic !== topic))
          continue;
        const key = g === "L" ? r.liberal : r.conservative;
        totals.set(key, (totals.get(key) || 0) + r.count);
      }
      return (
        <aside style={{ color: g === "L" ? "#70b5ff" : "#ff8174" }}>
          <strong>{g === "L" ? "自由派" : "保守派"} · 跨倾向回复</strong>
          <h2>{totals.size ? totals.size + " 个社区" : "—"}</h2>
          <small>
            {!replies.length
              ? "等待导入回复数据"
              : totals.size
                ? "按参与回复次数排序"
                : "当前范围无记录"}
          </small>
          {[...totals]
            .sort((a, b) => b[1] - a[1])
            .map(([name, n]) => (
              <p className="arow" key={name}>
                {name}
                <b>{n} 次</b>
              </p>
            ))}
        </aside>
      );
    }
    const left = g === "L",
      key = left ? "nL" : "nC",
      neg = left ? "neg_rate_L" : "neg_rate_C";
    const delta = topic_changes.find(
      (c) =>
        c.event_id === event &&
        c.width_days === 28 &&
        c.g === g &&
        c.topic_id === topic,
    );
    const list = selected.filter((p) =>
      left ? p.shareByGroup.liberal : p.shareByGroup.conservative,
    );
    return (
      <aside style={{ color: left ? "#70b5ff" : "#ff8174" }}>
        <strong>● {left ? "自由派" : "保守派"}社区</strong>
        {mode === 2 ? (
          <>
            <h2>
              {
                excerpts(g).filter((r) => !word || tokens(r).includes(word))
                  .length
              }{" "}
              篇
            </h2>
            <small>A6 去重摘录 · {word || label}</small>
            {["positive", "neutral", "negative"].map((sent, i) => {
              const sample = excerpts(g).filter(
                (r) => !word || tokens(r).includes(word),
              );
              const n = sample.filter((r) => r.sentiment === sent).length;
              return (
                <div key={sent} className="ametric">
                  {["正向", "中性", "负向"][i]}　{n} 篇　
                  {pct(n / sample.length)}
                  <br />
                  <i style={{ width: pct(n / (sample.length || 1)) }} />
                </div>
              );
            })}
            <p>来源 · 前五</p>
            {[...new Set(excerpts(g).map((r) => r.source))]
              .map((src) => ({
                src,
                n: excerpts(g).filter(
                  (r) =>
                    r.source === src && (!word || tokens(r).includes(word)),
                ).length,
              }))
              .filter((r) => r.n)
              .sort((a, b) => b.n - a.n)
              .slice(0, 5)
              .map(({ src, n }) => (
                <p key={src}>
                  {src}　{n}
                </p>
              ))}
          </>
        ) : mode === 1 ? (
          <>
            {[
              ["全话题分享量", wins[0][key], wins[1][key]],
              ...(delta
                ? [
                    [
                      label + " · 权重占比",
                      delta.share_before,
                      delta.share_after,
                    ],
                  ]
                : []),
              ["全话题负向占比", wins[0][neg], wins[1][neg]],
            ].map(([title, a, b], i) => {
              const n = +a,
                v = +b,
                d = i ? (v - n) * 100 : (v / n - 1) * 100;
              return (
                <div className="ametric" key={title}>
                  <small>{title}</small>
                  <h2>
                    {d > 0 ? "+" : ""}
                    {d.toFixed(2)}
                    {i ? " 个百分点" : "%"}
                  </h2>
                  {[n, v].map((z, j) => (
                    <p key={j}>
                      {j ? "后" : "前"}{" "}
                      <i
                        style={{
                          width: (55 * z) / (i ? 1 : Math.max(n, v)) + "%",
                        }}
                      />{" "}
                      {i ? pct(z) : z}
                    </p>
                  ))}
                </div>
              );
            })}
            <small>A4 非测试分享 · 事件日计入后窗</small>
          </>
        ) : (
          <>
            <h2>{list.length.toLocaleString()} 篇</h2>
            <small>
              A7 抽样正文 · 按首次分享筛选
              <br />
              社区归属按全期分享，可重叠
            </small>
            <p>主主题分布</p>
            {topics
              .map((t) => ({
                t,
                n: list.filter((p) => p.primaryTopic === t.topic).length,
              }))
              .sort((a, b) => b.n - a.n)
              .map(({ t, n }) => (
                <button
                  className="arow"
                  key={t.topic}
                  onClick={() => select(t.topic)}
                >
                  {t.label}
                  <b>{n}</b>
                  <i
                    style={{
                      background: ink(t.topic),
                      width: (100 * n) / (list.length || 1) + "%",
                    }}
                  />
                </button>
              ))}
          </>
        )}
      </aside>
    );
  }
  return (
    <>
      <nav ref={tabs} className="atlasTabs" aria-label="分析视图">
        <b>
          <a href="#atlas">↑　政治社区观察</a>
        </b>
        {(
          [
            ["全局投影", 0],
            ["01　用词与情感", 2],
            ["02　事件演化", 1],
            ["03　跨倾向互动", 3],
            ["摘录探索", 4],
          ] as const
        ).map(([s, i]) => (
          <button
            aria-current={mode === i ? "page" : undefined}
            className={mode === i ? "on" : ""}
            key={s}
            onClick={() => page(i)}
          >
            {s}
          </button>
        ))}
      </nav>
      {mode === 4 ? (
        <EvidenceSpace
          rails={grips}
          folded={fold}
          scope={
            topic ||
            event ||
            word ||
            range[0] ||
            range[1] !== quarters.length - 1
              ? {
                  low,
                  high,
                  topic,
                  word,
                  group,
                  caption: [
                    low +
                      " 至 " +
                      new Date(Date.parse(high) - 86400000)
                        .toISOString()
                        .slice(0, 10),
                    label,
                    word,
                  ]
                    .filter(Boolean)
                    .join(" · "),
                }
              : undefined
          }
        />
      ) : (
        <>
          <header>
            <select value={event} onChange={(e) => focus(e.target.value)}>
              <option value="">选择重大事件</option>
              {events.map(([id, n]) => (
                <option key={id} value={id}>
                  {n}
                </option>
              ))}
            </select>
            <select value={topic} onChange={(e) => select(e.target.value)}>
              <option value="">全部主题</option>
              {topics.map((t) => (
                <option key={t.topic} value={t.topic}>
                  {t.label}
                </option>
              ))}
            </select>
            {!mode && (
              <select value={group} onChange={(e) => G(e.target.value)}>
                <option value="">全部社区</option>
                <option value="L">自由派</option>
                <option value="C">保守派</option>
              </select>
            )}
            <small>
              {low} 至{" "}
              {new Date(Date.parse(high) - 86400000).toISOString().slice(0, 10)}{" "}
              UTC
            </small>
            {mode === 2 &&
              event &&
              ["前 28 天", "后 28 天", "前后合计"].map((v, i) => (
                <button
                  key={i}
                  className={phase === i ? "on" : ""}
                  onClick={() => {
                    P(i);
                    W("");
                  }}
                >
                  {v}
                </button>
              ))}
            <button
              onClick={() => {
                change(null);
                F(0);
                request.current++;
                setLoading(false);
                setProblem(false);
                setMethod("UMAP");
                resetCamera((v) => v + 1);
                focus("");
                showRanking(false);
                R([0, quarters.length - 1]);
                B(undefined);
                S(false);
              }}
            >
              重置
            </button>
          </header>
          <main
            className={
              "atlasRails fold" + fold + (mode === 0 ? " floatMap" : "")
            }
          >
            {side("L")}
            {grips}
            <article key={mode} className={"study" + mode}>
              {mode !== 0 && (
                <div className="research">
                  <b>{mode === 2 ? "01" : mode === 1 ? "02" : "03"}</b>
                  <strong>
                    {mode === 2
                      ? "同一话题下，两组分享的新闻用词和情感有何差异？"
                      : mode === 1
                        ? "重大事件前后，两组的话题占比和分享活跃度如何变化？"
                        : "哪些社区跨倾向互动最多？互动时讨论了哪些话题？"}
                  </strong>
                  {mode === 2 && (
                    <button onClick={() => page(4)}>核对摘录 →</button>
                  )}
                  {mode === 1 && (
                    <button onClick={() => showRanking(!ranking)}>
                      {ranking ? "返回双投影" : "13 个主题变化"}
                    </button>
                  )}
                </div>
              )}
              {mode < 2 ? (
                <>
                  <div>
                    <strong>
                      {mode ? "事件前后 · 同坐标" : "新闻主题投影"}{" "}
                      <span className="axesChoice">
                        {["UMAP", "PCA"].map((name) => (
                          <button
                            key={name}
                            aria-pressed={method === name}
                            disabled={loading && name === "PCA"}
                            onClick={() => project(name)}
                          >
                            {loading && name === "PCA" ? "加载中…" : name}
                          </button>
                        ))}
                      </span>
                      {problem && (
                        <small role="alert"> PCA 加载失败，请重试</small>
                      )}
                      　 /　{label}
                    </strong>
                    　<button onClick={() => page(2)}>比较用词 →</button>
                  </div>
                  {mode === 1 && (
                    <div className="findings">
                      <b>28 天变化</b>
                      {["L", "C"].map((g) => {
                        const row = topic_changes.find(
                          (c) =>
                            c.event_id === event &&
                            c.g === g &&
                            c.topic_id === topic &&
                            c.width_days === 28,
                        );
                        const n = g === "L" ? "nL" : "nC";
                        const v = wins[1][n] - wins[0][n],
                          delta = row
                            ? 100 * (row.share_after - row.share_before)
                            : 0;
                        return (
                          <span
                            key={g}
                            style={{ color: g === "L" ? "#70b5ff" : "#ff8174" }}
                          >
                            {g === "L" ? "自由派" : "保守派"}分享{" "}
                            {v > 0 ? "+" : ""}
                            {v} 次{" "}
                            {row &&
                              " · 主题占比 " +
                                (delta > 0 ? "+" : "") +
                                delta.toFixed(2) +
                                " 个百分点"}
                            　
                          </span>
                        );
                      })}
                    </div>
                  )}
                  {mode === 1 && ranking ? (
                    <div className="changes">
                      <small>
                        按两组最大绝对变化排序 · 事件后减事件前（百分点） ·
                        点击主题查看双投影
                      </small>
                      <div>
                        <b>主题</b>
                        <b>自由派</b>
                        <b>保守派</b>
                      </div>
                      {topics
                        .map((t) => ({
                          t,
                          changes: ["L", "C"].map((g) => {
                            const row = topic_changes.find(
                              (r) =>
                                r.event_id === event &&
                                r.g === g &&
                                r.width_days === 28 &&
                                r.topic_id === t.topic,
                            );
                            return row
                              ? 100 * (row.share_after - row.share_before)
                              : null;
                          }),
                        }))
                        .sort(
                          (a, b) =>
                            Math.max(
                              ...b.changes.map((v) => Math.abs(v ?? 0)),
                            ) -
                            Math.max(...a.changes.map((v) => Math.abs(v ?? 0))),
                        )
                        .map(({ t, changes }) => (
                          <button
                            key={t.topic}
                            onClick={() => {
                              select(t.topic);
                              showRanking(false);
                            }}
                          >
                            <b>{t.label}</b>
                            {changes.map((v, i) => (
                              <span key={i}>
                                {v == null
                                  ? "—"
                                  : (v > 0 ? "+" : "") + v.toFixed(2)}
                                <i
                                  style={{
                                    width:
                                      Math.min(48, Math.abs(v ?? 0) * 1.5) +
                                      "%",
                                    [(v ?? 0) < 0 ? "right" : "left"]: "50%",
                                  }}
                                />
                              </span>
                            ))}
                          </button>
                        ))}
                    </div>
                  ) : (
                    <>
                      {" "}
                      {mode === 1 ? (
                        <Replay
                          key={event + topic}
                          all={projected}
                          wins={wins}
                          visible={shown}
                          topic={topic}
                          topics={topics}
                          pick={(id) => select(topic === id ? "" : id)}
                        />
                      ) : (
                        <>
                          <div className="asplit">
                            <section>
                              <div className="foldTools">
                                <button onClick={() => F(fold ^ 1)}>
                                  {fold & 1 ? "展开" : "收起"}左栏
                                </button>
                                <strong>
                                  {ids ? "选区" : "匹配"} {selected.length} /{" "}
                                  {visible.length} 篇
                                </strong>
                                <button onClick={() => F(fold === 3 ? 0 : 3)}>
                                  {fold === 3 ? "退出沉浸" : "沉浸"} · F
                                </button>
                                <button onClick={() => F(fold ^ 2)}>
                                  {fold & 2 ? "展开" : "收起"}右栏
                                </button>
                              </div>
                              <MapView
                                key={resetView}
                                method={method}
                                brush={{ ids, change }}
                                all={projected}
                                points={shown}
                                topic={topic}
                                topics={topics}
                                pick={(id) => select(topic === id ? "" : id)}
                              />
                            </section>
                          </div>
                          <small>
                            219,191 篇去重正文按主主题分层抽取 19,941 篇 ·
                            滚轮缩放 · 双击聚焦或复位 · Shift 框选 / Alt 套索 ·
                            Esc 清除 · Home 返回 · 距离不代表立场
                          </small>
                        </>
                      )}
                    </>
                  )}
                </>
              ) : mode === 2 ? (
                <>
                  <div className="switcher">
                    <b>{label}</b>{" "}
                    <button
                      className={!detail ? "on" : ""}
                      onClick={() => showDetail(false)}
                    >
                      平行词云
                    </button>{" "}
                    <button
                      className={detail ? "on" : ""}
                      onClick={() => showDetail(true)}
                    >
                      用词差异
                    </button>
                    {!detail && (
                      <button
                        disabled={!word}
                        title="先点击一个词语，再查看两组上下文"
                        className={contexts ? "on" : ""}
                        onClick={() => setContexts(!contexts)}
                      >
                        {contexts ? "返回词云" : "关键词上下文 · KWIC"}
                      </button>
                    )}
                    {word && <button onClick={() => W("")}>{word} ×</button>}
                  </div>
                  <small>
                    {Math.min(excerpts("L").length, excerpts("C").length) <
                      10 && (
                      <b className="sampleAlert">
                        至少一组不足 10 篇，仅供举例
                      </b>
                    )}
                    A6 摘录按组去重 · 情感仅指新闻文本 ·{" "}
                    {detail
                      ? "点击词语核对摘录"
                      : contexts
                        ? "点击任一行，返回对应摘录"
                        : "字号表示组内覆盖率，点击词语筛选"}
                  </small>
                  <Contrast
                    detail={detail}
                    a={excerpts("L")}
                    b={excerpts("C")}
                    word={word}
                    choose={(v) => {
                      W(v);
                      showDetail(false);
                    }}
                  />
                  {!detail && (
                    <div className="asplit clouds">
                      {["L", "C"].map((g) => (
                        <section
                          key={g}
                          style={{ color: g === "L" ? "#70b5ff" : "#ff8174" }}
                        >
                          <b>{g === "L" ? "自由派" : "保守派"} · 摘录样本</b>
                          <Words
                            key={word + low + high + topic}
                            contexts={contexts}
                            close={() => setContexts(false)}
                            rows={excerpts(g)}
                            word={word}
                            choose={W}
                          />
                        </section>
                      ))}
                    </div>
                  )}
                </>
              ) : (
                <>
                  <div>
                    <button
                      className={!direct ? "on" : ""}
                      onClick={() => toggle(false)}
                    >
                      共同参与 · 补充参考
                    </button>{" "}
                    <button
                      className={direct ? "on" : ""}
                      onClick={() => toggle(true)}
                    >
                      跨倾向回复 {replies.length ? "" : "· 待导入"}
                    </button>
                  </div>
                  {!direct && (
                    <small className="scopeNotice">
                      2024 共同参与 ≠ 跨倾向回复。时间与主题仅筛选下方 A7
                      共同分享。
                      {!replies.length
                        ? "直接互动排名与话题仍缺回复数据。"
                        : "切换至跨倾向回复查看排名和主题。"}
                    </small>
                  )}
                  {direct ? (
                    <Replies
                      {...{ topics, low, high, topic, rows: replies, save }}
                    />
                  ) : (
                    <>
                      <Orbit
                        ranked={
                          ranked.includes(active)
                            ? ranked
                            : [...ranked.slice(0, 11), active]
                        }
                        active={active}
                        pick={B}
                        common={common}
                        topics={topics}
                        select={select}
                      />
                      <AtlasCrossParticipation />
                    </>
                  )}
                </>
              )}
            </article>
            {side("C")}
          </main>
          <footer>
            <div>
              <strong>主题河流</strong>　
              <button onClick={() => S(!share)}>
                {share ? "季度占比" : "季度权重和"} ⇄
              </button>
              　
              {events.map(([id, n]) => (
                <button
                  key={id}
                  className={event === id ? "on" : ""}
                  onClick={() => focus(id)}
                >
                  {n}
                </button>
              ))}
              　<small>全局背景 · 拖选季度联动主图与摘录，点击色带筛主题</small>
            </div>
            <svg
              viewBox="0 0 1000 115"
              preserveAspectRatio="none"
              onPointerDown={(e) => {
                drag.current = q(
                  (e.clientX - e.currentTarget.getBoundingClientRect().left) /
                    e.currentTarget.clientWidth,
                );
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
              onPointerUp={(e) => {
                const a = drag.current,
                  b = q(
                    (e.clientX - e.currentTarget.getBoundingClientRect().left) /
                      e.currentTarget.clientWidth,
                  );
                if (a === b) {
                  const id = document
                    .elementFromPoint(e.clientX, e.clientY)
                    ?.getAttribute("data-id");
                  if (id) select(topic === id ? "" : id);
                  return;
                }
                R([Math.min(a, b), Math.max(a, b)]);
                E("");
                P(2);
                W("");
                if (mode === 1) m(0);
              }}
            >
              {topics.map((t, j) => {
                const before = y;
                y = y.map((v, i) => v + weights[j][i] * scale);
                return (
                  <polygon
                    key={t.topic}
                    data-id={t.topic}
                    fill={colors[j]}
                    opacity={!topic || topic === t.topic ? 0.93 : 0.23}
                    points={[
                      ...before.map((v, i) => x(i) + "," + v),
                      ...y.map((v, i) => x(i) + "," + v).reverse(),
                    ].join(" ")}
                  >
                    <title>{t.label}</title>
                  </polygon>
                );
              })}
              {quarters.map(
                (v, i) =>
                  i % 4 === 0 && (
                    <text key={v} x={x(i)} y="111" fill="#adc1d9" fontSize="11">
                      {v.slice(0, 4)}
                    </text>
                  ),
              )}
              {(() => {
                const pos = (s: string) =>
                  (1000 * (Date.parse(s) - Date.parse(date(0)))) /
                  (Date.parse("2021-10-01") - Date.parse(date(0)));
                return (
                  <rect
                    pointerEvents="none"
                    x={pos(low)}
                    width={Math.max(3, pos(high) - pos(low))}
                    height="96"
                    fill="#63f5de"
                    fillOpacity=".07"
                    stroke="#63f5de"
                  />
                );
              })()}
            </svg>
          </footer>
        </>
      )}
    </>
  );
}
