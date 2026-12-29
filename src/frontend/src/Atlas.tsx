import { EvidenceSpace } from "./components/explorer/Explorer";
import AtlasCrossParticipation from "./components/AtlasCrossParticipation";
import SubRegionLens, { type LensTerm } from "./components/SubRegionLens";
import ObservatoryInspector, {
  type ColorEncoding,
  type LayerFlags,
} from "./components/ObservatoryInspector";
import ObservatoryTimelineDock from "./components/ObservatoryTimelineDock";
import {
  useEffect,
  useState,
  useRef,
  useMemo,
  type ReactNode,
  type RefObject,
  type MutableRefObject,
} from "react";
import "./atlas.css";
import { useLayoutEffect } from "react";
import { flushSync } from "react-dom";
type Point = {
  bodyId: number;
  bodyHash?: string;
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
export type ThemeMode = "obsidian" | "alabaster";

const colors =
  "5adcc0 f8b967 78b6ff fa8278 b39afb 43d3ef ff96bc bed972 f39262 929ffc d5af91 88edaa de91f6"
    .split(" ")
    .map((x) => "#" + x);
const dayColors =
  "0d9488 d97706 2563eb e11d48 7c3aed 0284c7 db2777 65a30d ea580c 4f46e5 b45309 059669 9333ea"
    .split(" ")
    .map((x) => "#" + x);

const events = [
  ["2016-11-08", "2016 大选", "T06"],
  ["2020-05-25", "George Floyd 事件", "T05"],
  ["2020-11-03", "2020 大选", "T06"],
] as const;
const pct = (n: number) =>
  Number.isFinite(n) ? (100 * n).toFixed(1) + "%" : "—";
const ink = (id: string, isDark = true) => {
  const idx = Number(id.slice(1)) - 1;
  return (isDark ? colors : dayColors)[idx] || (isDark ? "#38bdf8" : "#2563eb");
};

function hexToRgb(hex: string): [number, number, number] {
  const s = hex.startsWith("#") ? hex.slice(1) : hex;
  const n = parseInt(s, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

// Shared exact Observatory projection framing used by BOTH MapView and Constellation
// so cover-to-observatory particle convergence lands pixel-for-pixel with zero jump!
function computeObservatoryMetrics(
  w: number,
  h: number,
  x0: number,
  x1: number,
  y0: number,
  y1: number,
  fold: number,
  isObs: boolean,
) {
  if (!isObs) {
    const baseScale =
      0.9 *
      Math.min(
        w / Math.max(1e-5, x1 - x0),
        h / Math.max(1e-5, y1 - y0),
      );
    return { cx0: w / 2, cy0: h / 2, baseScale };
  }
  const leftOpen = w >= 1120 && !(fold & 1);
  const rightOpen = w >= 980 && !(fold & 2);
  const availW = Math.max(
    380,
    w - (rightOpen ? 336 : 72) - (leftOpen ? 236 : 64),
  );
  const availH = Math.max(300, h - 144);
  const baseScale =
    1.01 *
    Math.min(
      availW / Math.max(1e-5, x1 - x0),
      availH / Math.max(1e-5, y1 - y0),
    );
  const cx0 = w / 2 + (leftOpen ? 76 : 16) - (rightOpen ? 122 : 0);
  const cy0 = h * 0.495;
  return { cx0, cy0, baseScale };
}

// Real strongly co-occurring E7 cross-topic pairs for animated glowing filaments
const E7_FLOW_PAIRS: readonly (readonly [string, string, number])[] = [
  ["T07", "T10", 1.0],
  ["T05", "T09", 0.74],
  ["T05", "T02", 0.6],
  ["T01", "T04", 0.54],
  ["T03", "T07", 0.52],
  ["T10", "T11", 0.46],
  ["T07", "T12", 0.48],
  ["T06", "T12", 0.42],
  ["T08", "T01", 0.38],
];

// Pre-baked 16x16 radial luminescent sprites (Obsidian additive glow vs Alabaster crisp jewel dot)
const SPRITE_CACHE = new Map<string, HTMLCanvasElement>();
function getParticleSprite(hex: string, isDark = true): HTMLCanvasElement {
  const key = (isDark ? "D:" : "L:") + hex;
  const hit = SPRITE_CACHE.get(key);
  if (hit) return hit;
  const sz = 16;
  const cv = document.createElement("canvas");
  cv.width = sz;
  cv.height = sz;
  const c = cv.getContext("2d")!;
  const cx = sz / 2;
  const grad = c.createRadialGradient(cx, cx, 0.4, cx, cx, cx);
  if (isDark) {
    grad.addColorStop(0, "#ffffff");
    grad.addColorStop(0.24, hex);
    grad.addColorStop(0.56, hex + "66");
    grad.addColorStop(1, hex + "00");
  } else {
    grad.addColorStop(0, hex);
    grad.addColorStop(0.46, hex + "dd");
    grad.addColorStop(0.76, hex + "38");
    grad.addColorStop(1, hex + "00");
  }
  c.fillStyle = grad;
  c.beginPath();
  c.arc(cx, cx, cx, 0, Math.PI * 2);
  c.fill();
  SPRITE_CACHE.set(key, cv);
  return cv;
}

type ObservatoryField = {
  x0: number;
  x1: number;
  y0: number;
  y1: number;
  mistCanvas: HTMLCanvasElement | null;
  isoLevels: { li: number; segs: [number, number, number, number][] }[];
};

function buildObservatoryField(
  pts: Point[],
  colorMode: ColorEncoding,
  isDark = true,
): ObservatoryField {
  if (!pts.length || typeof document === "undefined") {
    return { x0: -1, x1: 1, y0: -1, y1: 1, mistCanvas: null, isoLevels: [] };
  }
  let x0 = Infinity,
    x1 = -Infinity,
    y0 = Infinity,
    y1 = -Infinity;
  for (const p of pts) {
    if (p.x < x0) x0 = p.x;
    if (p.x > x1) x1 = p.x;
    if (p.y < y0) y0 = p.y;
    if (p.y > y1) y1 = p.y;
  }
  const padX = Math.max(0.5, (x1 - x0) * 0.08);
  const padY = Math.max(0.5, (y1 - y0) * 0.08);
  x0 -= padX;
  x1 += padX;
  y0 -= padY;
  y1 += padY;

  const W = 96,
    H = 72;
  const rawD = new Float32Array(W * H);
  const rawA = new Float32Array(W * H);
  const rawB = new Float32Array(W * H);
  const isTopicMode = colorMode === "topic";
  const rawR = isTopicMode ? new Float32Array(W * H) : null;
  const rawG = isTopicMode ? new Float32Array(W * H) : null;
  const rawBl = isTopicMode ? new Float32Array(W * H) : null;
  const topicRgb = (isDark ? colors : dayColors).map(hexToRgb);
  const invX = (W - 1) / Math.max(1e-5, x1 - x0);
  const invY = (H - 1) / Math.max(1e-5, y1 - y0);

  for (let i = 0; i < pts.length; i++) {
    const p = pts[i];
    const gx = Math.max(0, Math.min(W - 1, Math.round((p.x - x0) * invX)));
    const gy = Math.max(0, Math.min(H - 1, Math.round((y1 - p.y) * invY)));
    const idx = gy * W + gx;
    rawD[idx] += 1;
    if (isTopicMode && rawR && rawG && rawBl) {
      const ti = Math.max(0, Math.min(topicRgb.length - 1, Number(p.primaryTopic.slice(1)) - 1));
      const rgb = topicRgb[ti] || [56, 189, 248];
      rawR[idx] += rgb[0];
      rawG[idx] += rgb[1];
      rawBl[idx] += rgb[2];
    } else if (colorMode === "sentiment") {
      if (p.sentiment === "positive") rawA[idx] += 1;
      else if (p.sentiment === "negative") rawB[idx] += 1;
    } else {
      // Weight Liberal shares higher so both camps illuminate the ideological gradient visibly
      if (p.shareByGroup.liberal > 0) rawA[idx] += 4.2;
      if (p.shareByGroup.conservative > 0) rawB[idx] += 1.0;
    }
  }

  // Fast separable 1D Gaussian blur (sigma = 2.0, radius = 6)
  const rad = 6;
  const k1d = Array.from({ length: rad * 2 + 1 }, (_, i) =>
    Math.exp(-((i - rad) ** 2) / 8),
  );
  const blur2d = (src: Float32Array) => {
    const tmp = new Float32Array(W * H);
    const dst = new Float32Array(W * H);
    for (let y = 0; y < H; y++) {
      const row = y * W;
      for (let x = 0; x < W; x++) {
        let sum = 0;
        const lo = Math.max(0, x - rad),
          hi = Math.min(W - 1, x + rad);
        for (let k = lo; k <= hi; k++) sum += src[row + k] * k1d[k - x + rad];
        tmp[row + x] = sum;
      }
    }
    for (let y = 0; y < H; y++) {
      const lo = Math.max(0, y - rad),
        hi = Math.min(H - 1, y + rad);
      for (let x = 0; x < W; x++) {
        let sum = 0;
        for (let k = lo; k <= hi; k++) sum += tmp[k * W + x] * k1d[k - y + rad];
        dst[y * W + x] = sum;
      }
    }
    return dst;
  };

  const dens = blur2d(rawD);
  const fldA = isTopicMode ? null : blur2d(rawA);
  const fldB = isTopicMode ? null : blur2d(rawB);
  const fldR = rawR ? blur2d(rawR) : null;
  const fldG = rawG ? blur2d(rawG) : null;
  const fldBl = rawBl ? blur2d(rawBl) : null;
  let maxD = 1e-6;
  for (let i = 0; i < dens.length; i++) if (dens[i] > maxD) maxD = dens[i];

  // Build bilinear continuous atmospheric KDE nebula / watercolor texture (384x288)
  const loCv = document.createElement("canvas");
  loCv.width = W;
  loCv.height = H;
  const loCtx = loCv.getContext("2d")!;
  const img = loCtx.createImageData(W, H);
  const d = img.data;
  for (let i = 0; i < W * H; i++) {
    const dn = dens[i] / maxD;
    if (dn < 0.028) continue;
    let r: number, g: number, b: number;
    if (isTopicMode && fldR && fldG && fldBl) {
      const norm = dens[i] + 1e-6;
      r = Math.min(255, fldR[i] / norm);
      g = Math.min(255, fldG[i] / norm);
      b = Math.min(255, fldBl[i] / norm);
    } else if (colorMode === "sentiment" && fldA && fldB) {
      const bal = fldA[i] / (fldA[i] + fldB[i] + 1e-6);
      if (bal >= 0.5) {
        const t = Math.min(1, (bal - 0.5) * 2.4);
        r = isDark ? 36 + 16 * t : 16 + 0 * t;
        g = isDark ? 172 + 39 * t : 168 + 16 * t;
        b = isDark ? 166 - 13 * t : 138 - 10 * t;
      } else {
        const t = Math.min(1, (0.5 - bal) * 2.4);
        r = isDark ? 36 + 208 * t : 20 + 205 * t;
        g = isDark ? 172 - 109 * t : 164 - 135 * t;
        b = isDark ? 166 - 72 * t : 136 - 64 * t;
      }
    } else if (fldA && fldB) {
      const bal = fldA[i] / (fldA[i] + fldB[i] + 1e-6);
      if (bal >= 0.5) {
        const t = Math.min(1, (bal - 0.5) * 2.3);
        r = isDark ? 22 + 34 * t : 37 + 12 * t;
        g = isDark ? 182 + 10 * t : 148 - 32 * t;
        b = isDark ? 180 + 70 * t : 196 + 44 * t;
      } else {
        const t = Math.min(1, (0.5 - bal) * 2.3);
        r = isDark ? 22 + 222 * t : 37 + 190 * t;
        g = isDark ? 182 - 119 * t : 148 - 114 * t;
        b = isDark ? 180 - 82 * t : 196 - 122 * t;
      }
    } else {
      r = 56;
      g = 189;
      b = 248;
    }
    const alpha = isDark
      ? Math.pow(dn, 1.2) * (isTopicMode ? 0.52 : 0.48)
      : Math.pow(dn, 1.32) * (isTopicMode ? 0.30 : 0.25);
    const o = i * 4;
    d[o] = r;
    d[o + 1] = g;
    d[o + 2] = b;
    d[o + 3] = Math.round(alpha * 255);
  }
  loCtx.putImageData(img, 0, 0);
  const hiCv = document.createElement("canvas");
  hiCv.width = W * 4;
  hiCv.height = H * 4;
  const hiCtx = hiCv.getContext("2d")!;
  hiCtx.imageSmoothingEnabled = true;
  hiCtx.imageSmoothingQuality = "high";
  hiCtx.filter = "blur(4px)";
  hiCtx.drawImage(loCv, 0, 0, hiCv.width, hiCv.height);

  // Extract 11 crisp marching-squares isoline contour levels in world coordinates
  const thresholds = [0.05, 0.1, 0.16, 0.23, 0.31, 0.4, 0.5, 0.6, 0.71, 0.82, 0.91];
  const wx = (gx: number) => x0 + (gx / (W - 1)) * (x1 - x0);
  const wy = (gy: number) => y1 - (gy / (H - 1)) * (y1 - y0);
  const isoLevels = thresholds.map((f, li) => {
    const thr = maxD * f;
    const segs: [number, number, number, number][] = [];
    for (let y = 0; y < H - 1; y++) {
      for (let x = 0; x < W - 1; x++) {
        const idx = y * W + x;
        const tl = dens[idx],
          tr = dens[idx + 1],
          br = dens[idx + W + 1],
          bl = dens[idx + W];
        const mask =
          (tl >= thr ? 8 : 0) |
          (tr >= thr ? 4 : 0) |
          (br >= thr ? 2 : 0) |
          (bl >= thr ? 1 : 0);
        if (mask === 0 || mask === 15) continue;
        const ip = (a: number, b: number) => (thr - a) / (b - a || 1e-6);
        const T: [number, number] = [wx(x + ip(tl, tr)), wy(y)];
        const R: [number, number] = [wx(x + 1), wy(y + ip(tr, br))];
        const B: [number, number] = [wx(x + ip(bl, br)), wy(y + 1)];
        const L: [number, number] = [wx(x), wy(y + ip(tl, bl))];
        const pushSeg = (a: [number, number], b: [number, number]) =>
          segs.push([a[0], a[1], b[0], b[1]]);
        switch (mask) {
          case 1:
          case 14:
            pushSeg(L, B);
            break;
          case 2:
          case 13:
            pushSeg(B, R);
            break;
          case 3:
          case 12:
            pushSeg(L, R);
            break;
          case 4:
          case 11:
            pushSeg(T, R);
            break;
          case 5:
            pushSeg(L, T);
            pushSeg(B, R);
            break;
          case 6:
          case 9:
            pushSeg(T, B);
            break;
          case 7:
          case 8:
            pushSeg(L, T);
            break;
          case 10:
            pushSeg(L, B);
            pushSeg(T, R);
            break;
        }
      }
    }
    return { li, segs };
  });

  return { x0, x1, y0, y1, mistCanvas: hiCv, isoLevels };
}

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
type FocusTarget = {
  seq: number;
  x?: number;
  y?: number;
  topic?: string;
  bodyId?: number;
  k?: number;
};
type RippleBadge = {
  topic: string;
  text: string;
  color: string;
};
type CameraCommand = (factor: number, x: number, y: number) => void;
type Probe = (x:number,y:number,topic:string)=>void;
type MapSync = Set<CameraCommand> & { probes:Set<Probe> };
function MapView({
  method,
  sync,
  brush,
  today,
  topics,
  all,
  points,
  topic,
  pick,
  fold = 0,
  focusTarget,
  focusedPoint,
  onPointFocus,
  rippleBadges,
  lensNode,
  lensRef,
  subLensOn,
  onToggleSubLens,
  colorMode = "group",
  layers,
  onToggleLayer,
  onZoomPct,
  zoomControlRef,
  theme = "obsidian",
}: {
  method?: string;
  sync?: MapSync;
  brush?: Brush;
  today?: string;
  all: Point[];
  points: Point[];
  topic: string;
  topics: Topic[];
  pick: (id: string) => void;
  fold?: number;
  focusTarget?: FocusTarget | null;
  focusedPoint?: Point | null;
  onPointFocus?: (p: Point | null) => void;
  rippleBadges?: RippleBadge[];
  lensNode?: ReactNode;
  lensRef?: RefObject<HTMLDivElement>;
  subLensOn?: boolean;
  onToggleSubLens?: () => void;
  colorMode?: ColorEncoding;
  layers?: LayerFlags;
  onToggleLayer?: (key: keyof LayerFlags) => void;
  onZoomPct?: (pct: number) => void;
  zoomControlRef?: MutableRefObject<(factor: number) => void>;
  theme?: ThemeMode;
}) {
  const isDark = theme !== "alabaster";
  const [tool, setTool] = useState("平移");
  const lastMethod = useRef(method);
  const positions = useRef(new Map<number, { x: number; y: number }>());
  const camera = useRef({ k: 1, x: 0, y: 0 });
  const targetCamera = useRef({ k: 1, x: 0, y: 0 });
  const percent = useRef<HTMLOutputElement>(null);
  const dragged = useRef(false);
  const zoom = useRef((_factor: number) => {});
  const flyRef = useRef((_wx: number, _wy: number, _k: number) => {});
  const [lens, L] = useState(false),
    [terrainLocal, D] = useState(true),
    [labelsLocal, N] = useState(true);
  const showPts = layers ? layers.pts : true;
  const terrain = layers ? layers.iso : terrainLocal;
  const showMist = layers ? layers.mist : Boolean(brush);
  const showArcs = layers ? layers.arc : Boolean(brush);
  const labels = layers ? layers.labels : labelsLocal;
  const effectiveColor: ColorEncoding = brush ? colorMode : "topic";
  const obsField = useMemo(
    () => (brush ? buildObservatoryField(all, effectiveColor, isDark) : null),
    [brush ? all : null, brush ? method : "", brush ? effectiveColor : "", isDark],
  );
  const [zoomed, setZoomed] = useState(false);
  const halo = useRef<HTMLDivElement>(null),
    ref = useRef<HTMLCanvasElement>(null),
    fxRef = useRef<HTMLCanvasElement>(null),
    eagleRef = useRef<HTMLCanvasElement>(null),
    tip = useRef<HTMLDivElement>(null);
  const brushWorldRef = useRef<[number, number, number, number] | null>(null);
  const ripplesRef = useRef<{ wx: number; wy: number; color: string; born: number }[]>([]);
  const pointerRef = useRef<{ sx: number; sy: number; wx: number; wy: number } | null>(null);
  const tagsRef = useRef<{ id: string; x: number; y: number; w: number }[]>([]);
  const projRef = useRef<{
    w: number;
    h: number;
    cx0: number;
    cy0: number;
    baseScale: number;
    midX: number;
    midY: number;
    x0: number;
    x1: number;
    y0: number;
    y1: number;
    anchors: { id: string; wx: number; wy: number; count: number; name: string }[];
    baseCanvas: HTMLCanvasElement | null;
    initialCam: { k: number; x: number; y: number };
  }>({
    w: 0,
    h: 0,
    cx0: 0,
    cy0: 0,
    baseScale: 1,
    midX: 0,
    midY: 0,
    x0: -1,
    x1: 1,
    y0: -1,
    y1: 1,
    anchors: [],
    baseCanvas: null,
    initialCam: { k: 1, x: 0, y: 0 },
  });

  const cbRef = useRef({ pick, onPointFocus, onZoomPct, brushChange: brush?.change });
  cbRef.current = { pick, onPointFocus, onZoomPct, brushChange: brush?.change };
  const hasBrush = Boolean(brush);
  const brushIds = brush?.ids ?? null;

  useEffect(() => {
    if (!brushIds) brushWorldRef.current = null;
  }, [brushIds]);

  useEffect(() => {
    if (!focusTarget) return;
    const pr = projRef.current;
    let wx = focusTarget.x;
    let wy = focusTarget.y;
    let color = focusTarget.topic ? ink(focusTarget.topic) : "#38bdf8";
    if ((wx == null || wy == null) && focusTarget.bodyId != null) {
      const found =
        points.find((p) => p.bodyId === focusTarget.bodyId) ||
        all.find((p) => p.bodyId === focusTarget.bodyId);
      if (found) {
        wx = found.x;
        wy = found.y;
        color = ink(found.primaryTopic);
      }
    }
    if ((wx == null || wy == null) && focusTarget.topic) {
      const anc = pr.anchors.find((a) => a.id === focusTarget.topic);
      if (anc) {
        wx = anc.wx;
        wy = anc.wy;
      } else {
        const grp = all.filter((p) => p.primaryTopic === focusTarget.topic);
        if (grp.length) {
          wx = grp.reduce((s, p) => s + p.x, 0) / grp.length;
          wy = grp.reduce((s, p) => s + p.y, 0) / grp.length;
        }
      }
    }
    if (wx != null && wy != null) {
      ripplesRef.current.push({ wx, wy, color, born: performance.now() });
      if (ripplesRef.current.length > 12) ripplesRef.current.shift();
      flyRef.current(wx, wy, focusTarget.k ?? 1.75);
    }
  }, [focusTarget]);

  useLayoutEffect(() => {
    const el = ref.current!,
      fxEl = fxRef.current,
      info = tip.current!,
      c = el.getContext("2d")!;
    const xs = all.map((p) => p.x),
      ys = all.map((p) => p.y),
      x0 = Math.min(...xs),
      x1 = Math.max(...xs),
      y0 = Math.min(...ys),
      y1 = Math.max(...ys);
    const midX = (x1 + x0) / 2,
      midY = (y1 + y0) / 2;
    let raf = 0,
      spring = 0,
      single = 0,
      flight = 0,
      fxLoop = 0;
    const cam = camera.current;
    const target = targetCamera.current;
    let path: number[][] = [],
      action = "",
      moved = false;
    let base: HTMLCanvasElement | null = null;
    let initial = { ...cam };

    function metrics(w: number, h: number) {
      return computeObservatoryMetrics(w, h, x0, x1, y0, y1, fold, Boolean(brush));
    }

    function worldToScreen(wx: number, wy: number, w: number, h: number, cObj = cam) {
      const { cx0, cy0, baseScale } = metrics(w, h);
      const scale = cObj.k * baseScale;
      return [
        cx0 + cObj.x * w + scale * (wx - midX),
        cy0 + cObj.y * h - scale * (wy - midY),
      ] as const;
    }

    function screenToWorld(sx: number, sy: number, w: number, h: number, cObj = cam) {
      const { cx0, cy0, baseScale } = metrics(w, h);
      const scale = cObj.k * baseScale;
      return [
        midX + (sx - cx0 - cObj.x * w) / scale,
        midY - (sy - cy0 - cObj.y * h) / scale,
      ] as const;
    }

    function paintEagle(w: number, h: number) {
      const ec = eagleRef.current;
      if (!ec || !brush || cam.k <= 1.2 || !base) return;
      const ew = 148,
        eh = 100;
      if (ec.width !== ew * 2) {
        ec.width = ew * 2;
        ec.height = eh * 2;
      }
      const g = ec.getContext("2d")!;
      g.setTransform(2, 0, 0, 2, 0, 0);
      g.clearRect(0, 0, ew, eh);
      g.fillStyle = isDark ? "rgba(5, 10, 20, 0.90)" : "rgba(248, 250, 252, 0.95)";
      g.fillRect(0, 0, ew, eh);
      const fx0 = obsField?.x0 ?? x0,
        fx1 = obsField?.x1 ?? x1,
        fy0 = obsField?.y0 ?? y0,
        fy1 = obsField?.y1 ?? y1;
      if (obsField?.mistCanvas) {
        g.globalAlpha = isDark ? 0.88 : 0.92;
        g.drawImage(obsField.mistCanvas, 4, 4, ew - 8, eh - 8);
        g.globalAlpha = 1;
      }
      const mx = (wx: number) => 4 + ((wx - fx0) / Math.max(1e-5, fx1 - fx0)) * (ew - 8);
      const my = (wy: number) => 4 + ((fy1 - wy) / Math.max(1e-5, fy1 - fy0)) * (eh - 8);
      const [wxL, wyT] = screenToWorld(0, 0, w, h, cam);
      const [wxR, wyB] = screenToWorld(w, h, w, h, cam);
      const rx = Math.max(2, mx(wxL));
      const ry = Math.max(2, my(wyT));
      const rw = Math.min(ew - 4 - rx, mx(wxR) - rx);
      const rh = Math.min(eh - 4 - ry, my(wyB) - ry);
      g.fillStyle = isDark ? "rgba(56, 189, 248, 0.16)" : "rgba(37, 99, 235, 0.14)";
      g.strokeStyle = isDark ? "#38bdf8" : "#2563eb";
      g.lineWidth = 1.4;
      g.fillRect(rx, ry, Math.max(6, rw), Math.max(6, rh));
      g.strokeRect(rx, ry, Math.max(6, rw), Math.max(6, rh));
      const badgeTxt = `鹰眼 · ${cam.k.toFixed(1)}×`;
      g.font = "700 8.5px ui-monospace, monospace";
      const bw = g.measureText(badgeTxt).width + 10;
      g.fillStyle = isDark ? "rgba(5, 10, 20, 0.86)" : "rgba(255, 255, 255, 0.94)";
      g.beginPath();
      g.roundRect(4, 4, bw, 14, 4);
      g.fill();
      g.fillStyle = isDark ? "#7dd3fc" : "#1d4ed8";
      g.fillText(badgeTxt, 9, 13.5);
    }

    function paintFx(now: number) {
      if (!fxEl) return;
      const w = el.clientWidth,
        h = el.clientHeight;
      if (!w || !h) return;
      if (fxEl.width !== 2 * w || fxEl.height !== 2 * h) {
        fxEl.width = 2 * w;
        fxEl.height = 2 * h;
      }
      const g = fxEl.getContext("2d")!;
      g.setTransform(2, 0, 0, 2, 0, 0);
      g.clearRect(0, 0, w, h);
      if (flight) { fxLoop = 0; return; }

      const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const pr = projRef.current;
      let keepAlive = false;
      const animT = now * 0.001;
      const accentCyan = isDark ? "#38bdf8" : "#2563eb";

      // 0. Animated E7 Cross-Topic Co-Occurrence Luminous Flow Arcs + Traveling Photons
      if (brush && showArcs && pr.anchors.length > 2) {
        const byTopic = new Map(pr.anchors.map((a) => [a.id, a]));
        const hasFilter = Boolean(topic || brush.ids || focusedPoint);
        g.save();
        for (let li = 0; li < E7_FLOW_PAIRS.length; li++) {
          const [idA, idB, weight] = E7_FLOW_PAIRS[li];
          const a = byTopic.get(idA),
            b = byTopic.get(idB);
          if (!a || !b) continue;
          const [ax, ay] = worldToScreen(a.wx, a.wy, w, h, cam);
          const [bx, by] = worldToScreen(b.wx, b.wy, w, h, cam);
          const mx = (ax + bx) / 2,
            my = (ay + by) / 2;
          const dx = bx - ax,
            dy = by - ay;
          const cpx = mx - dy * 0.22,
            cpy = my + dx * 0.22;
          const isFocus =
            Boolean(topic) && (topic === idA || topic === idB);

          const grad = g.createLinearGradient(ax, ay, bx, by);
          if (effectiveColor === "topic") {
            grad.addColorStop(0, ink(idA, isDark));
            grad.addColorStop(1, ink(idB, isDark));
          } else if (isDark) {
            grad.addColorStop(0, "rgba(56, 189, 248, 0.90)");
            grad.addColorStop(0.5, "rgba(45, 212, 191, 0.92)");
            grad.addColorStop(1, "rgba(251, 113, 133, 0.90)");
          } else {
            grad.addColorStop(0, "rgba(37, 99, 235, 0.78)");
            grad.addColorStop(0.5, "rgba(13, 148, 136, 0.80)");
            grad.addColorStop(1, "rgba(225, 29, 72, 0.78)");
          }

          g.beginPath();
          g.moveTo(ax, ay);
          g.quadraticCurveTo(cpx, cpy, bx, by);
          g.strokeStyle = grad;
          g.globalAlpha = isFocus
            ? isDark ? 0.9 : 0.85
            : hasFilter
              ? 0.12
              : isDark ? 0.34 : 0.28;
          g.lineWidth = isFocus ? 2.4 : 0.9 + weight * 1.2;
          g.stroke();

          if (!reduced && (isFocus || !hasFilter)) {
            keepAlive = true;
            const t = (animT * (0.18 + li * 0.022) + li * 0.27) % 1;
            const u = 1 - t;
            const px = u * u * ax + 2 * u * t * cpx + t * t * bx;
            const py = u * u * ay + 2 * u * t * cpy + t * t * by;
            g.globalAlpha = isFocus ? 1.0 : 0.82;
            const prR = isFocus ? 8.5 : 5.5;
            const pg = g.createRadialGradient(px, py, 0.5, px, py, prR);
            pg.addColorStop(0, "#ffffff");
            pg.addColorStop(0.45, accentCyan);
            pg.addColorStop(1, isDark ? "rgba(56, 189, 248, 0)" : "rgba(37, 99, 235, 0)");
            g.fillStyle = pg;
            g.beginPath();
            g.arc(px, py, prR, 0, Math.PI * 2);
            g.fill();
          }
        }
        g.restore();
      }

      // 1. Subtle brushed box outline (persists while spatial brush is active!)
      const bb = brushWorldRef.current;
      let anchorScreen: [number, number] | null = null;
      if (brush?.ids && bb) {
        const [sx0, sy0] = worldToScreen(bb[0], bb[3], w, h, cam);
        const [sx1, sy1] = worldToScreen(bb[2], bb[1], w, h, cam);
        g.save();
        g.fillStyle = isDark ? "rgba(56, 189, 248, 0.08)" : "rgba(37, 99, 235, 0.08)";
        g.fillRect(sx0, sy0, sx1 - sx0, sy1 - sy0);
        g.strokeStyle = accentCyan;
        g.lineWidth = 1.8;
        g.setLineDash([6, 4]);
        g.strokeRect(sx0, sy0, sx1 - sx0, sy1 - sy0);
        g.setLineDash([]);
        for (const [cx, cy] of [
          [sx0, sy0],
          [sx1, sy0],
          [sx0, sy1],
          [sx1, sy1],
        ]) {
          g.fillStyle = accentCyan;
          g.fillRect(cx - 3.5, cy - 3.5, 7, 7);
        }
        g.restore();
        anchorScreen = [sx1, sy0 + (sy1 - sy0) * 0.24];
      }

      // 2. Continuous water-ripple sonar waves on active topic / focused point / event peaks
      const drawSonar = (
        sx: number,
        sy: number,
        color: string,
        maxR: number,
        speed = 0.00062,
        rings = 3,
      ) => {
        if (sx < -maxR || sx > w + maxR || sy < -maxR || sy > h + maxR) return;
        for (let k = 0; k < rings; k++) {
          const ph = reduced ? 0.35 + k * 0.22 : (now * speed + k / rings) % 1;
          const ease = 1 - Math.pow(1 - ph, 2.2);
          const rad = 7 + ease * maxR;
          g.beginPath();
          g.arc(sx, sy, rad, 0, Math.PI * 2);
          g.strokeStyle = color;
          g.globalAlpha = (1 - ph) * (isDark ? 0.78 : 0.82);
          g.lineWidth = 2.2 - ph * 1.35;
          g.stroke();
        }
        g.globalAlpha = 1;
        g.beginPath();
        g.arc(sx, sy, 4.5, 0, Math.PI * 2);
        g.fillStyle = "#ffffff";
        g.fill();
        g.lineWidth = 2.1;
        g.strokeStyle = color;
        g.stroke();
      };

      // Transient click/fly water-ripple bursts
      const aliveRipples: typeof ripplesRef.current = [];
      for (const rp of ripplesRef.current) {
        const age = now - rp.born;
        if (age > 2400) continue;
        aliveRipples.push(rp);
        keepAlive = true;
        const [sx, sy] = worldToScreen(rp.wx, rp.wy, w, h, cam);
        for (let k = 0; k < 3; k++) {
          const local = (age - k * 280) / 1550;
          if (local <= 0 || local >= 1) continue;
          const ease = 1 - Math.pow(1 - local, 2.4);
          g.beginPath();
          g.arc(sx, sy, 6 + ease * 68, 0, Math.PI * 2);
          g.strokeStyle = rp.color;
          g.globalAlpha = (1 - local) * 0.88;
          g.lineWidth = 2.4 - local * 1.5;
          g.stroke();
        }
        g.globalAlpha = 1;
      }
      ripplesRef.current = aliveRipples;

      // Persistent focused point beacon & ripple
      if (focusedPoint) {
        const [sx, sy] = worldToScreen(focusedPoint.x, focusedPoint.y, w, h, cam);
        drawSonar(sx, sy, accentCyan, 48, 0.00072, 3);
        keepAlive = !reduced;
        if (!anchorScreen) anchorScreen = [sx, sy];
      }

      // Event surging/retreating peak sonar waves & floating delta pills
      if (rippleBadges && rippleBadges.length > 0) {
        keepAlive = !reduced;
        rippleBadges.forEach((rb, idx) => {
          const anc = pr.anchors.find((a) => a.id === rb.topic);
          if (!anc) return;
          const [sx, sy] = worldToScreen(anc.wx, anc.wy, w, h, cam);
          drawSonar(sx, sy, rb.color, 68, 0.00056 + idx * 0.00006, 3);
          if (idx === 0 && !anchorScreen) anchorScreen = [sx, sy];
          g.font = "700 11px system-ui, sans-serif";
          const tw = g.measureText(rb.text).width + 18;
          const bx = Math.max(76, Math.min(w - tw - 20, sx - tw / 2));
          const by = Math.max(72, sy - 46);
          g.fillStyle = rb.color;
          g.beginPath();
          g.roundRect(bx, by, tw, 23, 999);
          g.fill();
          g.fillStyle = "#ffffff";
          g.textAlign = "center";
          g.fillText(rb.text, bx + tw / 2, by + 15.5);
        });
      } else if (topic) {
        const anc = pr.anchors.find((a) => a.id === topic);
        if (anc) {
          const [sx, sy] = worldToScreen(anc.wx, anc.wy, w, h, cam);
          drawSonar(
            sx,
            sy,
            effectiveColor === "topic" ? ink(topic, isDark) : accentCyan,
            56,
            0.00052,
            3,
          );
          keepAlive = !reduced;
          if (!anchorScreen) anchorScreen = [sx, sy];
        }
      }

      // 2.5 Crisp 1:1 Cartographic Semantic Territory Pills on fxLayer
      // Includes fast 14-iteration 2D bounding-box repulsion so PCA & UMAP labels NEVER collide!
      if (brush && labels && w > 520 && h > 220) {
        const leftOpen = w >= 1120 && !(fold & 1);
        const rightOpen = w >= 980 && !(fold & 2);
        const minX = leftOpen ? 290 : 82;
        const maxX = rightOpen ? w - 374 : w - 26;
        const minY = 78;
        const maxY = h - 92;
        const showDot = effectiveColor === "topic";

        const items: {
          id: string;
          sx: number;
          sy: number;
          lx: number;
          ly: number;
          bw: number;
          bh: number;
          isAct: boolean;
          col: string;
          labelTitle: string;
        }[] = [];

        for (const a of pr.anchors) {
          const [sx, sy] = worldToScreen(a.wx, a.wy, w, h, cam);
          if (sx < 54 || sx > w - 18 || sy < 56 || sy > h - 76) continue;
          const isAct = topic === a.id;
          const col = showDot ? ink(a.id, isDark) : accentCyan;
          const labelTitle = `${a.id} ${a.name}`;
          g.font = (isAct ? "700 12px" : "600 11px") + " system-ui, sans-serif";
          const tw = g.measureText(labelTitle).width;
          const bw = tw + (showDot ? 30 : 22);
          const bh = isAct ? 26 : 23;
          items.push({
            id: a.id,
            sx,
            sy,
            lx: Math.max(minX + bw / 2, Math.min(maxX - bw / 2, sx)),
            ly: Math.max(minY + bh / 2, Math.min(maxY - bh / 2, sy)),
            bw,
            bh,
            isAct,
            col,
            labelTitle,
          });
        }

        // Phase 1: 10 soft positioning passes (stay near true centroids while spreading)
        // Phase 2: 28 strict zero-spring separation passes so PCA clusters have ZERO overlap!
        const padX = 8;
        const padY = 6;
        for (let iter = 0; iter < 38; iter++) {
          const pull = iter < 10 ? 0.05 : 0;
          for (let i = 0; i < items.length; i++) {
            const A = items[i];
            if (pull > 0) {
              A.lx += (A.sx - A.lx) * pull;
              A.ly += (A.sy - A.ly) * pull;
            }
            for (let j = i + 1; j < items.length; j++) {
              const B = items[j];
              const ox = (A.bw + B.bw) / 2 + padX - Math.abs(A.lx - B.lx);
              const oy = (A.bh + B.bh) / 2 + padY - Math.abs(A.ly - B.ly);
              if (ox > 0 && oy > 0) {
                const wA = A.isAct ? 0.25 : 0.5;
                const wB = B.isAct ? 0.25 : 0.5;
                const wSum = wA + wB;
                if (oy <= ox * 0.72) {
                  let dir = A.ly === B.ly ? (i % 2 ? -1 : 1) : A.ly < B.ly ? -1 : 1;
                  A.ly += dir * (oy + 0.5) * (wA / wSum);
                  B.ly -= dir * (oy + 0.5) * (wB / wSum);
                } else {
                  let dir = A.lx === B.lx ? (j % 2 ? -1 : 1) : A.lx < B.lx ? -1 : 1;
                  A.lx += dir * (ox + 0.5) * (wA / wSum);
                  B.lx -= dir * (ox + 0.5) * (wB / wSum);
                }
              }
            }
            A.lx = Math.max(minX + A.bw / 2, Math.min(maxX - A.bw / 2, A.lx));
            A.ly = Math.max(minY + A.bh / 2, Math.min(maxY - A.bh / 2, A.ly));
          }
        }

        const fxTags: { id: string; x: number; y: number; w: number }[] = [];
        for (const it of items) {
          const dist = Math.hypot(it.lx - it.sx, it.ly - it.sy);
          if (dist > 12) {
            g.save();
            g.beginPath();
            g.moveTo(it.sx, it.sy);
            g.lineTo(it.lx, it.ly);
            g.strokeStyle = showDot
              ? it.col + (isDark ? "88" : "99")
              : isDark
                ? "rgba(148, 163, 184, 0.38)"
                : "rgba(51, 65, 85, 0.34)";
            g.lineWidth = 1;
            g.stroke();
            g.beginPath();
            g.arc(it.sx, it.sy, 2.6, 0, Math.PI * 2);
            g.fillStyle = it.col;
            g.fill();
            g.restore();
          }

          const bx = it.lx - it.bw / 2;
          const by = it.ly - it.bh / 2;
          g.save();
          if (!isDark) {
            g.shadowColor = "rgba(15, 23, 42, 0.12)";
            g.shadowBlur = 8;
            g.shadowOffsetY = 2;
          }
          g.fillStyle = it.isAct
            ? isDark
              ? "rgba(12, 23, 44, 0.94)"
              : "#0f172a"
            : isDark
              ? "rgba(8, 14, 27, 0.82)"
              : "rgba(255, 255, 255, 0.90)";
          g.strokeStyle = it.isAct
            ? it.col
            : showDot
              ? it.col + (isDark ? "66" : "88")
              : isDark
                ? "rgba(148, 163, 184, 0.24)"
                : "rgba(15, 23, 42, 0.16)";
          g.lineWidth = it.isAct ? 1.6 : 1;
          g.beginPath();
          g.roundRect(bx, by, it.bw, it.bh, 999);
          g.fill();
          g.shadowColor = "transparent";
          g.stroke();

          if (showDot) {
            g.beginPath();
            g.arc(bx + 11.5, it.ly, 3.4, 0, Math.PI * 2);
            g.fillStyle = it.col;
            g.fill();
          }

          g.font = (it.isAct ? "700 12px" : "600 11px") + " system-ui, sans-serif";
          g.textAlign = "center";
          g.fillStyle = it.isAct
            ? "#ffffff"
            : isDark
              ? "#e2eefc"
              : "#0f172a";
          g.fillText(it.labelTitle, it.lx + (showDot ? 5 : 0), it.ly + 4);
          g.restore();
          fxTags.push({ x: bx, y: it.ly, w: it.bw, id: it.id });
        }
        tagsRef.current = fxTags;
      }

      // 3. Precision 45-degree elbow leader line connecting anchor to floating SubRegionLens
      if (brush && subLensOn && anchorScreen && lensRef?.current) {
        const containerRect = fxEl.getBoundingClientRect();
        const lr = lensRef.current.getBoundingClientRect();
        if (lr.width > 0 && lr.height > 0) {
          const lxLeft = lr.left - containerRect.left;
          const lxRight = lr.right - containerRect.left;
          const lx = anchorScreen[0] < lxLeft ? lxLeft : lxRight;
          const ly = lr.top - containerRect.top + 32;
          const dx = lx - anchorScreen[0];
          const midX = anchorScreen[0] + dx * 0.44;
          g.save();
          g.beginPath();
          g.moveTo(anchorScreen[0], anchorScreen[1]);
          g.lineTo(midX, ly);
          g.lineTo(lx, ly);
          g.strokeStyle = isDark
            ? "rgba(125, 211, 252, 0.86)"
            : "rgba(37, 99, 235, 0.82)";
          g.lineWidth = 1.45;
          g.stroke();
          g.beginPath();
          g.arc(anchorScreen[0], anchorScreen[1], 4.2, 0, Math.PI * 2);
          g.fillStyle = accentCyan;
          g.fill();
          g.beginPath();
          g.arc(anchorScreen[0], anchorScreen[1], 8.2, 0, Math.PI * 2);
          g.strokeStyle = isDark
            ? "rgba(56, 189, 248, 0.48)"
            : "rgba(37, 99, 235, 0.42)";
          g.lineWidth = 1.2;
          g.stroke();
          g.beginPath();
          g.arc(lx, ly, 3.2, 0, Math.PI * 2);
          g.fillStyle = accentCyan;
          g.fill();
          g.restore();
        }
      }

      // 4. Precision Live Crosshair Reticle + Monospace Coordinate Readout (Pan mode, optical lens off)
      const ptr = pointerRef.current;
      if (brush && ptr && !action && tool === "平移" && !lens) {
        const rightBound = !(fold & 2) && w >= 980 ? w - 368 : w - 24;
        if (ptr.sx > 68 && ptr.sx < rightBound && ptr.sy > 68 && ptr.sy < h - 86) {
          g.save();
          g.strokeStyle = isDark
            ? "rgba(125, 211, 252, 0.20)"
            : "rgba(37, 99, 235, 0.22)";
          g.lineWidth = 1;
          g.setLineDash([3, 4]);
          g.beginPath();
          g.moveTo(ptr.sx, 68);
          g.lineTo(ptr.sx, h - 84);
          g.moveTo(68, ptr.sy);
          g.lineTo(rightBound, ptr.sy);
          g.stroke();
          g.setLineDash([]);
          g.beginPath();
          g.arc(ptr.sx, ptr.sy, 4, 0, Math.PI * 2);
          g.strokeStyle = isDark
            ? "rgba(56, 189, 248, 0.75)"
            : "rgba(37, 99, 235, 0.80)";
          g.lineWidth = 1.2;
          g.stroke();
          const coordTxt = `u₁ ${ptr.wx >= 0 ? "+" : ""}${ptr.wx.toFixed(2)}  u₂ ${ptr.wy >= 0 ? "+" : ""}${ptr.wy.toFixed(2)}`;
          g.font = "600 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
          const cw = g.measureText(coordTxt).width + 12;
          g.fillStyle = isDark
            ? "rgba(10, 17, 30, 0.84)"
            : "rgba(255, 255, 255, 0.92)";
          g.beginPath();
          g.roundRect(ptr.sx + 10, ptr.sy - 22, cw, 17, 6);
          g.fill();
          if (!isDark) {
            g.strokeStyle = "rgba(15, 23, 42, 0.14)";
            g.stroke();
          }
          g.fillStyle = isDark ? "#7dd3fc" : "#1d4ed8";
          g.textAlign = "left";
          g.fillText(coordTxt, ptr.sx + 16, ptr.sy - 10);
          g.restore();
        }
      }

      if (keepAlive) {
        fxLoop = requestAnimationFrame(paintFx);
      } else {
        fxLoop = 0;
      }
    }

    function wakeFx() {
      if (!fxLoop) fxLoop = requestAnimationFrame(paintFx);
    }

    let receive: CameraCommand = () => {};
    let probe: Probe = () => {};
    const sendProbe: Probe = (x,y,t) => sync?.probes.forEach(fn=>fn(x,y,t));
    function draw() {
      cancelAnimationFrame(raf);
      const w = el.clientWidth,
        h = el.clientHeight;
      if (!w || !h) return;
      cancelAnimationFrame(flight);
      flight = 0;
      const switching = method !== lastMethod.current;
      lastMethod.current = method;
      if (switching) {
        Object.assign(cam, { k: 1, x: 0, y: 0 });
        Object.assign(target, { k: 1, x: 0, y: 0 });
        setZoomed(false);
        onZoomPct?.(100);
      }
      const animate =
        showPts && switching &&
        positions.current.size &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches;
      el.style.transform = "";
      if (percent.current)
        percent.current.textContent = Math.round(cam.k * 100) + "%";
      const { cx0, cy0, baseScale } = metrics(w, h);
      const scale = cam.k * baseScale;
      const oldLayer = animate ? document.createElement("canvas") : null;
      if (oldLayer) {
        oldLayer.width = w; oldLayer.height = h;
        oldLayer.getContext("2d")!.drawImage(el,0,0,w,h);
      }
      el.width = 2 * w;
      el.height = 2 * h;
      c.scale(2, 2);

      // LAYER 0: Precision Phase-Space Coordinate Grid & Edge Axis Ticks
      if (brush) {
        c.save();
        c.strokeStyle = isDark
          ? "rgba(148, 163, 184, 0.055)"
          : "rgba(15, 23, 42, 0.055)";
        c.lineWidth = 1;
        const gStep = cam.k > 2.1 ? 1 : 2;
        const [minWx, maxWy] = screenToWorld(0, 0, w, h, cam);
        const [maxWx, minWy] = screenToWorld(w, h, w, h, cam);
        c.beginPath();
        for (let gx = Math.floor(minWx / gStep) * gStep; gx <= maxWx; gx += gStep) {
          const [sx] = worldToScreen(gx, 0, w, h, cam);
          c.moveTo(sx, 0);
          c.lineTo(sx, h);
        }
        for (let gy = Math.floor(minWy / gStep) * gStep; gy <= maxWy; gy += gStep) {
          const [, sy] = worldToScreen(0, gy, w, h, cam);
          c.moveTo(0, sy);
          c.lineTo(w, sy);
        }
        c.stroke();

        // Subtle architectural monospace axis tick labels along bottom & left edges
        c.font = "500 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
        c.fillStyle = isDark
          ? "rgba(126, 146, 173, 0.42)"
          : "rgba(71, 85, 105, 0.56)";
        c.textAlign = "center";
        const rightTickMax = !(fold & 2) && w >= 980 ? w - 376 : w - 40;
        for (let gx = Math.ceil(minWx / gStep) * gStep; gx <= maxWx; gx += gStep) {
          const [sx] = worldToScreen(gx, 0, w, h, cam);
          if (sx > 82 && sx < rightTickMax) {
            c.fillText((gx >= 0 ? "+" : "") + gx.toFixed(0), sx, h - 88);
          }
        }
        c.textAlign = "left";
        for (let gy = Math.ceil(minWy / gStep) * gStep; gy <= maxWy; gy += gStep) {
          const [, sy] = worldToScreen(0, gy, w, h, cam);
          if (sy > 120 && sy < h - 104) {
            c.fillText((gy >= 0 ? "+" : "") + gy.toFixed(0), 74, sy + 3);
          }
        }
        c.restore();
      }

      const dots = points.map((p) => ({
        p,
        x: cx0 + cam.x * w + scale * (p.x - midX),
        y: cy0 + cam.y * h - scale * (p.y - midY),
        on:
          (!topic || topic === p.primaryTopic) &&
          (!brush?.ids || brush.ids.has(p.bodyId)),
      }));
      if (brush) {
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
      const hasSubFilter = Boolean(topic || brush?.ids || points.length < all.length * 0.96);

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

      // Compute semantic topic centroids (use full topic group so anchors stay stable during pan/zoom)
      const anchors: {
        id: string;
        x: number;
        y: number;
        wx: number;
        wy: number;
        count: number;
        name: string;
      }[] = [];
      for (const t of topics) {
        const group = chosen.filter((d) => d.p.primaryTopic === t.topic);
        if (!group.length) continue;
        const x = group.reduce((s, d) => s + d.x, 0) / group.length,
          y = group.reduce((s, d) => s + d.y, 0) / group.length;
        const wx = group.reduce((s, d) => s + d.p.x, 0) / group.length,
          wy = group.reduce((s, d) => s + d.p.y, 0) / group.length;
        anchors.push({
          id: t.topic,
          x,
          y,
          wx,
          wy,
          count: group.length,
          name: t.label,
        });
        // Subtle topic radial glow in Replay mode (or topic colorMode)
        if (!brush || effectiveColor === "topic") {
          const radius = Math.max(
            28,
            Math.min(h * 0.28, Math.sqrt(group.length) * 3.8),
          );
          const col = ink(t.topic, isDark);
          const g = c.createRadialGradient(x, y, 0, x, y, radius);
          g.addColorStop(0, col + (isDark ? "36" : "22"));
          g.addColorStop(1, col + "00");
          c.fillStyle = g;
          c.fillRect(x - radius, y - radius, 2 * radius, 2 * radius);
        }
      }

      // LAYER 1: Continuous Atmospheric KDE Density Nebula / Watercolor Mist (Observatory mode)
      if (brush && showMist && obsField?.mistCanvas) {
        const [sx0, sy0] = worldToScreen(obsField.x0, obsField.y1, w, h, cam);
        const [sx1, sy1] = worldToScreen(obsField.x1, obsField.y0, w, h, cam);
        c.save();
        c.globalAlpha = hasSubFilter ? 0.54 : isDark ? 0.94 : 0.88;
        c.drawImage(obsField.mistCanvas, sx0, sy0, sx1 - sx0, sy1 - sy0);
        c.restore();
      }

      // LAYER 2: 11-Level Precision KDE Topographic Isolines
      if (terrain && chosen.length) {
        if (brush && obsField?.isoLevels.length) {
          c.save();
          const totalLv = obsField.isoLevels.length;
          for (const lv of obsField.isoLevels) {
            const ratio = lv.li / Math.max(1, totalLv - 1);
            const isMajor = lv.li % 3 === 1 || lv.li === totalLv - 1;
            c.beginPath();
            for (let i = 0; i < lv.segs.length; i++) {
              const s = lv.segs[i];
              const [ax, ay] = worldToScreen(s[0], s[1], w, h, cam);
              const [bx, by] = worldToScreen(s[2], s[3], w, h, cam);
              c.moveTo(ax, ay);
              c.lineTo(bx, by);
            }
            const a = (0.09 + ratio * 0.44) * (hasSubFilter ? 0.62 : 1.0);
            if (isDark) {
              c.strokeStyle = isMajor
                ? `rgba(125, 211, 252, ${a.toFixed(3)})`
                : `rgba(56, 189, 248, ${(a * 0.74).toFixed(3)})`;
            } else {
              c.strokeStyle = isMajor
                ? `rgba(30, 64, 175, ${(a * 0.62).toFixed(3)})`
                : `rgba(71, 85, 105, ${(a * 0.42).toFixed(3)})`;
            }
            c.lineWidth = isMajor ? 1.15 : 0.72;
            c.stroke();
          }
          c.restore();
        } else {
          // Dynamic screen-space contours for small Replay dual views
          const step = 4,
            n = Math.ceil(w / step) + 1,
            m = Math.ceil(h / step) + 1;
          const field = new Float32Array(n * m),
            kernel = Array.from({ length: 15 }, (_, i) =>
              Math.exp(-((i - 7) ** 2) / 12),
            );
          for (const d of chosen) {
            if (d.x < -30 || d.x > w + 30 || d.y < -30 || d.y > h + 30) continue;
            const a = Math.round(d.x / step),
              b = Math.round(d.y / step);
            for (let j = Math.max(0, b - 7); j <= Math.min(m - 1, b + 7); j++)
              for (let i = Math.max(0, a - 7); i <= Math.min(n - 1, a + 7); i++)
                field[j * n + i] += kernel[i - a + 7] * kernel[j - b + 7];
          }
          const peak = field.reduce((a, b) => Math.max(a, b), 0);
          for (const f of [0.015, 0.045, 0.1, 0.2, 0.35, 0.56, 0.78]) {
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
            c.strokeStyle = isDark
              ? "rgba(135, 208, 255, " + (0.16 + f * 0.46) + ")"
              : "rgba(30, 64, 175, " + (0.12 + f * 0.32) + ")";
            c.lineWidth = f > 0.3 ? 1.0 : 0.75;
            c.stroke();
          }
        }
      }

      // LAYER 3: Luminous Additive Starfield (Obsidian) vs High-Contrast Jewel Scatter (Alabaster)
      const pickColor = (p: Point) => {
        if (effectiveColor === "sentiment") {
          return p.sentiment === "positive"
            ? isDark ? "#34d399" : "#059669"
            : p.sentiment === "negative"
              ? isDark ? "#fb7185" : "#e11d48"
              : isDark ? "#94a3b8" : "#64748b";
        }
        if (effectiveColor === "topic") return ink(p.primaryTopic, isDark);
        const hasL = p.shareByGroup.liberal > 0;
        const hasC = p.shareByGroup.conservative > 0;
        if (hasL && hasC) return isDark ? "#fbbf24" : "#d97706";
        return hasL
          ? isDark ? "#38bdf8" : "#2563eb"
          : isDark ? "#f43f5e" : "#e11d48";
      };

      if (showPts) {
        if (brush) {
          const zBoost = Math.min(1.6, 0.85 + cam.k * 0.24);
          const stride = !hasSubFilter && cam.k < 1.35 && dots.length > 9000 ? 2 : 1;
          c.save();
          if (isDark) c.globalCompositeOperation = "screen";

          // Pass 1: dimmed background stars when a subset is active
          if (hasSubFilter) {
            c.globalAlpha = isDark ? 0.14 : 0.12;
            for (let i = 0; i < dots.length; i += 2) {
              const d = dots[i];
              if (d.on) continue;
              if (d.x < -8 || d.x > w + 8 || d.y < -8 || d.y > h + 8) continue;
              const r = (isDark ? 2.0 : 1.7) * zBoost;
              c.drawImage(getParticleSprite(pickColor(d.p), isDark), d.x - r, d.y - r, r * 2, r * 2);
            }
          }

          // Pass 2: active particles (richer jewel dots in topic mode & daylight!)
          c.globalAlpha = hasSubFilter
            ? isDark ? 0.90 : 0.86
            : effectiveColor === "topic"
              ? isDark ? 0.82 : 0.78
              : isDark ? 0.74 : 0.70;
          for (let i = 0; i < dots.length; i++) {
            const d = dots[i];
            if (!d.on) continue;
            const hasL = d.p.shareByGroup.liberal > 0;
            const hasC = d.p.shareByGroup.conservative > 0;
            const isShared = hasL && hasC;
            if (stride > 1 && effectiveColor === "group" && !hasL && i % stride !== 0) continue;
            if (stride > 1 && effectiveColor !== "group" && i % stride !== 0) continue;
            if (d.x < -10 || d.x > w + 10 || d.y < -10 || d.y > h + 10) continue;
            const baseR =
              effectiveColor === "topic"
                ? isDark ? 2.95 : 2.55
                : isShared
                  ? isDark ? 4.4 : 3.4
                  : hasL
                    ? isDark ? 3.1 : 2.5
                    : isDark ? 2.45 : 2.1;
            const r = baseR * zBoost * (hasSubFilter ? 1.12 : 1.0);
            c.drawImage(
              getParticleSprite(pickColor(d.p), isDark),
              d.x - r,
              d.y - r,
              r * 2,
              r * 2,
            );
          }
          c.restore();
        } else {
          for (const d of dots) {
            if (d.x < -6 || d.x > w + 6 || d.y < -6 || d.y > h + 6) continue;
            c.fillStyle = ink(d.p.primaryTopic, isDark);
            c.globalAlpha = d.on ? (points.length > 5000 ? 0.72 : 0.92) : 0.08;
            c.beginPath();
            c.arc(d.x, d.y, points.length > 5000 ? 1.15 : 2.1, 0, Math.PI * 2);
            c.fill();
          }
          c.globalAlpha = 1;
        }
      }

      // Side-pinned compact callout labels for Event Replay small dual maps (brush mode labels live crisp 1:1 on fxLayer!)
      const tags: { id: string; x: number; y: number; w: number }[] = [];
      if (!brush && labels && w > 520 && h > 220) {
        anchors.sort((a, b) => a.x - b.x);
        const split =
          anchors.length < 4
            ? anchors.filter((a) => a.x < w / 2).length
            : Math.ceil(anchors.length / 2);
        for (const left of [true, false]) {
          const side = anchors
            .filter((_, i) => i < split === left)
            .sort((a, b) => a.y - b.y);
          const gap = Math.min(28, (h - 36) / Math.max(1, side.length));
          let prev = 10;
          side.forEach((a, i) => {
            const y = Math.min(
                h - 16 - (side.length - i - 1) * gap,
                Math.max(prev + gap, a.y),
              ),
              x = left ? 10 : w - 10;
            prev = y;
            const col = ink(a.id, isDark),
              end = left ? 148 : w - 148;
            c.strokeStyle = col + "88";
            c.beginPath();
            c.moveTo(a.x, a.y);
            c.lineTo(end, y);
            c.lineTo(x, y);
            c.stroke();
            c.fillStyle = isDark ? "rgba(8, 20, 38, 0.9)" : "rgba(255, 255, 255, 0.92)";
            c.fillRect(left ? x : x - 138, y - 11, 138, 22);
            c.fillStyle = col;
            c.beginPath();
            c.arc(a.x, a.y, 3.2, 0, Math.PI * 2);
            c.fill();
            c.font = "600 11px system-ui";
            c.textAlign = left ? "left" : "right";
            c.fillText(a.name, x + (left ? 4 : -4), y + 4, 92);
            c.textAlign = left ? "right" : "left";
            c.fillText(a.count.toLocaleString(), x + (left ? 134 : -134), y + 4);
            tags.push({ x: left ? x : x - 138, y, w: 138, id: a.id });
          });
        }
      }

      base = document.createElement("canvas");
      base.width = el.width;
      base.height = el.height;
      base.getContext("2d")!.drawImage(el, 0, 0);
      initial = { ...cam };
      projRef.current = {
        w,
        h,
        cx0,
        cy0,
        baseScale,
        midX,
        midY,
        x0,
        x1,
        y0,
        y1,
        anchors: anchors.map((a) => ({
          id: a.id,
          wx: a.wx,
          wy: a.wy,
          count: a.count,
          name: a.name,
        })),
        baseCanvas: base,
        initialCam: { ...cam },
      };

      function clear() {
        info.hidden = true;
        c.clearRect(0, 0, w, h);
        if (base) c.drawImage(base, 0, 0, w, h);
      }

      if (sync) {
        sync.probes.delete(probe);
        probe = (nx,ny,id)=>{
          if (flight || spring) return;
          if (nx<0 || !pointerRef.current) clear();
          if (nx<0) return;
          const x=nx*w, y=ny*h;
          c.save();
          c.strokeStyle=isDark?"#9cdfff88":"#135c9199";
          c.setLineDash([3,5]);
          c.beginPath();c.moveTo(x,0);c.lineTo(x,h);c.moveTo(0,y);c.lineTo(w,y);c.stroke();
          c.setLineDash([]);
          if (id) {
            c.strokeStyle=ink(id,isDark);
            c.beginPath();
            for (const d of dots) if(d.p.primaryTopic===id){
              c.moveTo(d.x+3,d.y);c.arc(d.x,d.y,3,0,2*Math.PI);
            }
            c.stroke();
          }
          c.restore();
        };
        sync.probes.add(probe);
      }
      function inspect(x: number, y: number, click = false) {
        clear();
        const activeTags = brush ? tagsRef.current : tags;
        const tag = activeTags.find(
          (t) => x >= t.x && x <= t.x + t.w && Math.abs(y - t.y) < 13,
        );
        // Hovering a label must not interrupt the lens. Clicks still select the label.
        if (tag && (click || !lens)) {
          if (!click) sendProbe(x/w,y/h,tag.id);
          if (click) {
            const anc = anchors.find((a) => a.id === tag.id);
            if (anc) {
              ripplesRef.current.push({
                wx: anc.wx,
                wy: anc.wy,
                color: ink(tag.id, isDark),
                born: performance.now(),
              });
              wakeFx();
            }
            cbRef.current.onPointFocus?.(null);
            cbRef.current.pick(tag.id);
          }
          return;
        }
        let near: Point | undefined,
          best = 144,
          count = 0,
          blue = 0,
          red = 0;

        if (lens) {
          c.save();
          c.beginPath();
          c.arc(x, y, 78, 0, Math.PI * 2);
          c.clip();
          c.fillStyle = isDark ? "#061123" : "#f8fafc";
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
            c.fillStyle = ink(d.p.primaryTopic, isDark) + (d.on ? "ff" : "33");
            c.beginPath();
            c.arc(x + dx * 3, y + dy * 3, 2.1, 0, Math.PI * 2);
            c.fill();
          }
        }
        if (sync && !click) sendProbe(x/w,y/h,tag?.id ?? near?.primaryTopic ?? "");
        if (lens) {
          c.restore();
          c.strokeStyle = isDark ? "#95d9ff" : "#2563eb";
          c.lineWidth = 1.6;
          c.beginPath();
          c.arc(x, y, 78, 0, Math.PI * 2);
          c.stroke();
        }
        if (click) {
          if (near) {
            ripplesRef.current.push({
              wx: near.x,
              wy: near.y,
              color: ink(near.primaryTopic, isDark),
              born: performance.now(),
            });
            wakeFx();
            cbRef.current.onPointFocus?.(near);
            if (!topic || topic !== near.primaryTopic)
              cbRef.current.pick(near.primaryTopic);
          }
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
        info.style.borderColor = isDark ? "#6196cb" : "#2563eb";
        if (near && !lens) {
          const color = ink(near.primaryTopic, isDark);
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
            c.arc(hit.x, hit.y, 5.5, 0, 2 * Math.PI);
            c.strokeStyle = isDark ? "#ffffff" : "#0f172a";
            c.lineWidth = 1.6;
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

      function preview() {
        info.hidden = true;
        const ratio = cam.k / initial.k;
        const tx = (cam.x - initial.x * ratio) * w + (cx0 - w / 2) * (1 - ratio);
        const ty = (cam.y - initial.y * ratio) * h + (cy0 - h / 2) * (1 - ratio);
        el.style.transform = `translate3d(${tx}px, ${ty}px, 0) scale(${ratio})`;
        if (percent.current)
          percent.current.textContent = Math.round(cam.k * 100) + "%";
        paintEagle(w, h);
        wakeFx();
      }

      let lastSpringMs = 0;
      function runSpring(now: number) {
        spring = 0;
        const dt = lastSpringMs ? Math.min(64, Math.max(8, now - lastSpringMs)) : 16;
        lastSpringMs = now;
        const dk = target.k - cam.k;
        const dx = target.x - cam.x;
        const dy = target.y - cam.y;
        const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (
          reduced ||
          (Math.abs(dk) < 0.015 && Math.abs(dx) < 0.0025 && Math.abs(dy) < 0.0025)
        ) {
          cam.k = target.k;
          cam.x = target.x;
          cam.y = target.y;
          lastSpringMs = 0;
          setZoomed(cam.k > 1.2);
          cbRef.current.onZoomPct?.(Math.round(cam.k * 100));
          draw();
          return;
        }
        const alpha = 1 - Math.exp(-dt * 0.014);
        cam.k += dk * alpha;
        cam.x += dx * alpha;
        cam.y += dy * alpha;
        preview();
        spring = requestAnimationFrame(runSpring);
      }

      function scheduleSpring() {
        if (!spring) {
          lastSpringMs = 0;
          spring = requestAnimationFrame(runSpring);
        }
      }

      function adjust(f: number, x = cx0, y = cy0) {
        if (action) return;
        window.clearTimeout(single);
        cancelAnimationFrame(raf);
        if (f === 0) {
          target.k = 1;
          target.x = 0;
          target.y = 0;
          scheduleSpring();
          return;
        }
        const k = Math.min(14, Math.max(1, target.k * f));
        const ratio = k / target.k;
        target.x = k === 1 ? 0 : target.x * ratio + ((x - cx0) / w) * (1 - ratio);
        target.y = k === 1 ? 0 : target.y * ratio + ((y - cy0) / h) * (1 - ratio);
        target.k = k;
        scheduleSpring();
      }

      function flyTo(wx: number, wy: number, kVal: number) {
        if (action) return;
        const k = Math.min(12, Math.max(1, kVal));
        const s = k * baseScale;
        // Aim focused peak cleanly in the open viewing corridor left of SubRegionLens
        const lensOffsetX = hasBrush && subLensOn && w >= 1120 ? -108 : 0;
        const lensOffsetY = hasBrush && subLensOn ? 24 : 0;
        target.k = k;
        target.x = (lensOffsetX - s * (wx - midX)) / w;
        target.y = (lensOffsetY + s * (wy - midY)) / h;
        scheduleSpring();
      }

      zoom.current = adjust;
      if (zoomControlRef) zoomControlRef.current = adjust;
      flyRef.current = flyTo;

      if (sync) {
        // Both panels have identical bounds. Send normalized coordinates, not pixels.
        const broadcast: CameraCommand = (k,x,y) => sync.forEach(fn => fn(k,x,y));
        sync.delete(receive);
        receive = (k,x,y) => {
          if (k >= 0) adjust(k,x*w,y*h);
          else {
            target.x = Math.min(target.k/2,Math.max(-target.k/2,target.x+x));
            target.y = Math.min(target.k/2,Math.max(-target.k/2,target.y+y));
            scheduleSpring();
          }
        };
        sync.add(receive);
        el.onwheel = e => {
          if (e.ctrlKey || e.metaKey) return;
          e.preventDefault();
          e.stopPropagation();
          const r = el.parentElement!.getBoundingClientRect();
          broadcast(Math.exp(-Math.max(-150,Math.min(150,e.deltaY*(e.deltaMode?16:1)))*.0025),
            (e.clientX-r.left)/w,(e.clientY-r.top)/h);
        };
        el.onpointerdown = e => {
          if (e.button || !e.isPrimary) return;
          el.setPointerCapture(e.pointerId);
          dragged.current = false;
          let x = e.clientX, y = e.clientY;
          el.onpointermove = ev => {
            if (!el.hasPointerCapture(ev.pointerId)) return;
            const dx = ev.clientX-x, dy = ev.clientY-y;
            if (!dragged.current && Math.hypot(dx,dy)<4) return;
            dragged.current = true;
            x = ev.clientX; y = ev.clientY;
            broadcast(-1,dx/w,dy/h);
          };
        };
        el.ondblclick = () => broadcast(0,0,0);
      }
      if (hasBrush) {
        el.onwheel = (e) => {
          if (e.ctrlKey || e.metaKey) return;
          e.preventDefault();
          e.stopPropagation();
          const r = el.parentElement!.getBoundingClientRect();
          adjust(
            Math.exp(
              -Math.max(
                -140,
                Math.min(140, e.deltaY * (e.deltaMode ? 16 : 1)),
              ) * 0.0022,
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
          if (spring || el.style.transform) {
            cancelAnimationFrame(spring);
            spring = 0;
            target.k = cam.k;
            target.x = cam.x;
            target.y = cam.y;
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
            cam.x = target.x = initial.x + (x - a) / w;
            cam.y = target.y = initial.y + (y - b) / h;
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
          c.fillStyle = "rgba(56, 189, 248, 0.14)";
          c.strokeStyle = "#38bdf8";
          c.lineWidth = 1.7;
          c.setLineDash([6, 4]);
          c.fill();
          c.stroke();
          c.setLineDash([]);
        };
        el.onpointerup = (e) => {
          if (!action) return;
          const act = action;
          action = "";
          el.releasePointerCapture(e.pointerId);
          if (!moved) return;
          if (act === "平移") {
            draw();
            return;
          }
          const ids = new Set<number>();
          let bMinX = Infinity,
            bMaxX = -Infinity,
            bMinY = Infinity,
            bMaxY = -Infinity;
          for (const d of dots)
            if (
              d.x >= 0 &&
              d.x <= w &&
              d.y >= 0 &&
              d.y <= h &&
              (!topic || topic === d.p.primaryTopic) &&
              c.isPointInPath(d.x * 2, d.y * 2)
            ) {
              ids.add(d.p.bodyId);
              if (d.p.x < bMinX) bMinX = d.p.x;
              if (d.p.x > bMaxX) bMaxX = d.p.x;
              if (d.p.y < bMinY) bMinY = d.p.y;
              if (d.p.y > bMaxY) bMaxY = d.p.y;
            }
          if (ids.size > 0 && Number.isFinite(bMinX)) {
            brushWorldRef.current = [bMinX, bMinY, bMaxX, bMaxY];
            ripplesRef.current.push({
              wx: (bMinX + bMaxX) / 2,
              wy: (bMinY + bMaxY) / 2,
              color: "#38bdf8",
              born: performance.now(),
            });
          } else {
            brushWorldRef.current = null;
          }
          clear();
          cbRef.current.brushChange?.(ids.size > 0 ? ids : null);
          wakeFx();
        };
        el.onpointercancel = () => {
          action = "";
          draw();
        };
        el.ondblclick = (e) => {
          window.clearTimeout(single);
          const hit = dots.some(
            (d) => d.on && Math.hypot(d.x - e.offsetX, d.y - e.offsetY) < 18,
          );
          if (!hit) {
            adjust(0);
            return;
          }
          adjust(2.2, e.offsetX, e.offsetY);
        };
      }
      el.onmousemove = (e) => {
        if (flight || action || spring) return;
        const [wx, wy] = screenToWorld(e.offsetX, e.offsetY, w, h, cam);
        pointerRef.current = { sx: e.offsetX, sy: e.offsetY, wx, wy };
        cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => {
          inspect(e.offsetX, e.offsetY);
          wakeFx();
        });
      };
      el.onmouseleave = () => {
        sendProbe(-1,0,"");
        pointerRef.current = null;
        cancelAnimationFrame(raf);
        if (!flight && !action) {
          clear();
          wakeFx();
        }
      };
      el.onclick = (e) => {
        if (flight || (sync && dragged.current)) return;
        if (!hasBrush) {
          inspect(e.offsetX, e.offsetY, true);
          return;
        }
        if (moved || dragged.current) return;
        window.clearTimeout(single);
        const x = e.offsetX,
          y = e.offsetY;
        if (e.detail < 2)
          single = window.setTimeout(() => inspect(x, y, true), 230);
      };
      clear();
      paintEagle(w, h);
      wakeFx();
      if (
        Math.abs(target.k - cam.k) > 0.02 ||
        Math.abs(target.x - cam.x) > 0.003 ||
        Math.abs(target.y - cam.y) > 0.003
      ) {
        scheduleSpring();
      }
      if (!method) return;
      const previous = positions.current;
      const targetPos = new Map(dots.map((d) => [d.p.bodyId, { x: d.x, y: d.y }]));
      positions.current = targetPos;
      if (!animate || !dots.length) return;
      const tracks = dots.map((d) => {
        const start = previous.get(d.p.bodyId) ?? d;
        return {
          start,
          end: d,
          current: targetPos.get(d.p.bodyId)!,
          sprite: getParticleSprite(pickColor(d.p), isDark),
        };
      });
      const radius = brush ? 3 : 4;
      let elapsed = 0, previousFrame = performance.now();
      function frame(now: number) {
        elapsed += Math.min(80, Math.max(0, now - previousFrame));
        previousFrame = now;
        const t = Math.min(1, elapsed / 740);
        const k = t*t*t*(10+t*(-15+6*t));
        c.clearRect(0,0,w,h);
        if (oldLayer && t < .32) {
          c.globalAlpha = 1-t/.32;
          c.drawImage(oldLayer,0,0,w,h);
        }
        const fadeIn = Math.max(0,(t-.66)/.34);
        if (base && fadeIn) {
          c.globalAlpha = fadeIn;
          c.drawImage(base,0,0,w,h);
        }
        const opacity = Math.min(1,t/.26)*(1-fadeIn);
        for (let i=0;i<tracks.length;i++) {
          const {start,end,current,sprite} = tracks[i];
          current.x = start.x+(end.x-start.x)*k;
          current.y = start.y+(end.y-start.y)*k;
          if (!opacity || (brush && tracks.length>9000 && i%2 && !hasSubFilter)) continue;
          c.globalAlpha = opacity*(end.on ? .86 : .13);
          c.drawImage(sprite,current.x-radius,current.y-radius,2*radius,2*radius);
        }
        c.globalAlpha = 1;
        if (t === 1) {
          flight = 0;
          clear();
          wakeFx();
          return;
        }
        flight = requestAnimationFrame(frame);
      }
      frame(performance.now());
    }
    draw();
    const obs = new ResizeObserver(() => {
      if (el.width !== 2 * el.clientWidth || el.height !== 2 * el.clientHeight)
        draw();
    });
    obs.observe(el);
    return () => {
      sync?.delete(receive);
      sync?.probes.delete(probe);
      cancelAnimationFrame(spring);
      cancelAnimationFrame(fxLoop);
      window.clearTimeout(single);
      obs.disconnect();
      cancelAnimationFrame(flight);
      cancelAnimationFrame(raf);
    };
  }, [
    method,
    tool,
    hasBrush,
    brushIds,
    today,
    all,
    points,
    topics,
    topic,
    labels,
    lens,
    terrain,
    showPts,
    showMist,
    showArcs,
    effectiveColor,
    obsField,
    fold,
    focusedPoint,
    rippleBadges,
    subLensOn,
    lensRef,
    isDark,
  ]);

  return (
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
      <canvas className="fxLayer" ref={fxRef} aria-hidden="true" />
      {today && <div className="dayGlow" ref={halo} />}
      <div className="lensInfo" ref={tip} hidden />
      {!points.length && <small className="emptyHint">该窗口无抽样正文</small>}

      {/* Slim 48px Floating Vertical Left Observatory Tool & Layer Dock */}
      {brush && (
        <div className="obsLeftDock" role="toolbar" aria-label="图面交互与相空间图层工具坞">
          {(
            [
              ["平移", "✥", "平移漫游 · 滚轮平滑缩放"],
              ["框选", "⬚", "矩形框选子集 (Shift)"],
              ["套索", "◯", "自由套索圈选 (Alt)"],
            ] as const
          ).map(([t, icon, tipText]) => (
            <button
              key={t}
              type="button"
              className={"obsDockBtn" + (tool === t ? " active" : "")}
              data-tip={tipText}
              aria-label={tipText}
              onClick={() => setTool(t)}
            >
              {icon}
            </button>
          ))}
          {brush.ids && (
            <button
              type="button"
              className="obsDockBtn isWarn"
              data-tip="清除空间框选 (Esc)"
              aria-label="清除空间框选"
              onClick={() => {
                brushWorldRef.current = null;
                brush.change(null);
              }}
            >
              ✕
            </button>
          )}
          <span className="obsDockSep" aria-hidden="true" />
          <button
            type="button"
            className={"obsDockBtn" + (showPts ? " active" : "")}
            data-tip="粒子星云层"
            aria-label="切换粒子星云"
            onClick={() => onToggleLayer?.("pts")}
          >
            ✦
          </button>
          <button
            type="button"
            className={"obsDockBtn" + (terrain ? " active" : "")}
            data-tip="KDE 等高线 (11级)"
            aria-label="切换 KDE 等高线"
            onClick={() => (onToggleLayer ? onToggleLayer("iso") : D(!terrainLocal))}
          >
            ≈
          </button>
          <button
            type="button"
            className={"obsDockBtn" + (showMist ? " active" : "")}
            data-tip="连续密度光雾"
            aria-label="切换连续密度光雾"
            onClick={() => onToggleLayer?.("mist")}
          >
            ◐
          </button>
          <button
            type="button"
            className={"obsDockBtn" + (showArcs ? " active" : "")}
            data-tip="E7 主题共现光流线"
            aria-label="切换共现光流线"
            onClick={() => onToggleLayer?.("arc")}
          >
            ∿
          </button>
          {onToggleSubLens && (
            <button
              type="button"
              className={"obsDockBtn" + (subLensOn ? " active" : "")}
              data-tip="原位子区域透镜"
              aria-label="切换原位子区域透镜"
              onClick={onToggleSubLens}
            >
              ◎
            </button>
          )}
          <button
            type="button"
            className={"obsDockBtn" + (lens ? " active" : "")}
            data-tip="3× 光学放大镜"
            aria-label="切换 3× 光学放大镜"
            onClick={() => L(!lens)}
          >
            ⌖
          </button>
          <button
            type="button"
            className={"obsDockBtn" + (labels ? " active" : "")}
            data-tip="语义峰标签"
            aria-label="切换语义峰标签"
            onClick={() => (onToggleLayer ? onToggleLayer("labels") : N(!labelsLocal))}
          >
            T
          </button>
          <span className="obsDockSep" aria-hidden="true" />
          <button
            type="button"
            className="obsDockBtn"
            data-tip="复位全景视角"
            aria-label="复位全景视角"
            onClick={() => zoom.current(0)}
          >
            ↺
          </button>
          <output ref={percent} hidden>
            100%
          </output>
        </div>
      )}

      {/* Compact Layer Controls for Event Replay small dual maps */}
      {!brush && (
        <div className="layers">
          <button
            type="button"
            aria-pressed={terrain}
            title="相对密度按当前视图峰值归一化"
            onClick={() => D(!terrainLocal)}
          >
            等高线
          </button>
          <button
            type="button"
            aria-pressed={lens}
            onClick={() => L(!lens)}
          >
            放大镜
          </button>
          <button
            type="button"
            aria-pressed={labels}
            onClick={() => N(!labelsLocal)}
          >
            标注
          </button>
        </div>
      )}

      {/* Floating Sub-Region Lens (anchored by 45° leader line on fxLayer!) */}
      {lensNode}

      {/* Floating Eagle-Eye Minimap (visible smoothly when zoomed in) */}
      {brush && (
        <div
          className={
            "eagleEye" +
            (zoomed ? " visible" : "") +
            (!(fold & 1) ? " shiftRight" : "")
          }
          aria-hidden={!zoomed}
        >
          <canvas ref={eagleRef} />
        </div>
      )}
    </div>
  );
}
function Constellation({
  points,
  theme = "obsidian",
  colorMode = "group",
  fold = 0,
}: {
  points?: Point[];
  theme?: ThemeMode;
  colorMode?: ColorEncoding;
  fold?: number;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current!,
      ctx = el.getContext("2d")!,
      cover = el.previousElementSibling as HTMLElement,
      desk = document.getElementById("desk")!;
    const isDark = theme !== "alabaster";
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const pts = points || [];
    const step = Math.max(1, Math.floor(pts.length / 2600));
    const sample = pts.filter((_, i) => i % step === 0);
    let x0 = Infinity,
      x1 = -Infinity,
      y0 = Infinity,
      y1 = -Infinity;
    for (const p of pts) {
      if (p.x < x0) x0 = p.x;
      if (p.x > x1) x1 = p.x;
      if (p.y < y0) y0 = p.y;
      if (p.y > y1) y1 = p.y;
    }
    const midX = (x0 + x1) / 2,
      midY = (y0 + y1) / 2;

    // Precompute deterministic per-particle orbital parameters so frames do minimal math
    const particles = sample.map((p, i) => {
      const a = i * 2.3999632;
      const rad = Math.sqrt(((i * 733 + 131) % 4999) / 4999);
      const hasL = p.shareByGroup.liberal > 0;
      const hasC = p.shareByGroup.conservative > 0;
      const isShared = hasL && hasC;
      // Balanced 50/50 cyan-vs-crimson twin spiral on the Hero Cover, morphing smoothly into real data encoding
      const side = i % 2 ? 1 : -1;
      const startColor =
        side < 0
          ? isDark ? "#38bdf8" : "#2563eb"
          : isDark ? "#fb7185" : "#e11d48";
      const groupColor = isShared
        ? isDark ? "#fbbf24" : "#d97706"
        : hasL
          ? isDark ? "#38bdf8" : "#2563eb"
          : isDark ? "#f43f5e" : "#e11d48";
      const endColor =
        colorMode === "topic"
          ? ink(p.primaryTopic, isDark)
          : colorMode === "sentiment"
            ? p.sentiment === "positive"
              ? isDark ? "#34d399" : "#059669"
              : p.sentiment === "negative"
                ? isDark ? "#fb7185" : "#e11d48"
                : isDark ? "#94a3b8" : "#64748b"
            : groupColor;
      const delay = 0.08 * ((i * 37) % 100) / 100;
      return { p, a, rad, side, isShared, hasL, startColor, endColor, delay };
    });

    const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
    const smootherstep = (v: number) => v * v * v * (v * (v * 6 - 15) + 10);

    let frame = 0;
    function paint(ms: number) {
      frame = 0;
      const w = innerWidth,
        h = innerHeight,
        d = Math.min(devicePixelRatio || 1, 1.5);
      const coverH = cover.offsetHeight;
      const naturalTop = Math.max(0, coverH - window.scrollY);
      const k = coverH > 0 ? clamp01(window.scrollY / coverH) : 1;

      // 1. Silky overlapping opacity + subtle upward parallax on Hero Cover text
      const coverFade = 1 - smootherstep(clamp01(k / 0.46));
      cover.style.opacity = coverFade.toFixed(4);
      cover.style.pointerEvents = k > 0.5 ? "none" : "";
      cover.style.transform =
        reduced.matches || k <= 0.001
          ? ""
          : `translate3d(0, ${(-32 * smootherstep(clamp01(k / 0.52))).toFixed(1)}px, 0) scale(${(1 - 0.024 * k).toFixed(4)})`;

      // 2. Zero-seam fixed-viewport crossfade for #desk + staggered floating HUD glide-in
      const deskReveal = reduced.matches ? 1 : smootherstep(clamp01((k - 0.34) / 0.52));
      const hudEnter = reduced.matches ? 1 : smootherstep(clamp01((k - 0.62) / 0.36));
      desk.style.opacity = (k >= 0.995 ? 1 : deskReveal).toFixed(4);
      desk.style.pointerEvents = k < 0.5 ? "none" : "";
      desk.style.transform =
        reduced.matches || k >= 0.995 || naturalTop <= 0.5
          ? ""
          : `translate3d(0, ${(-naturalTop).toFixed(1)}px, 0)`;
      desk.style.setProperty("--obs-enter", (k >= 0.995 ? 1 : hudEnter).toFixed(4));

      // 3. Soft overlapping dissolve of particle bridge as MapView takes over seamlessly
      const dustAlpha = 1 - smootherstep(clamp01((k - 0.78) / 0.2));
      el.style.opacity = (k >= 0.99 ? 0 : dustAlpha).toFixed(4);

      if (k >= 0.99 || !pts.length) return;

      const cw = Math.round(w * d),
        ch = Math.round(h * d);
      if (el.width !== cw || el.height !== ch) {
        el.width = cw;
        el.height = ch;
      }
      ctx.setTransform(d, 0, 0, d, 0, 0);
      ctx.clearRect(0, 0, w, h);

      // Register destination coordinates pixel-for-pixel with stationary viewport-locked MapView!
      const isObs = Boolean(desk.querySelector(".obsStage"));
      const mapEl = desk.querySelector(".obsStage .amap") || desk.querySelector(".amap");
      const rect = mapEl?.getBoundingClientRect();
      const mapW = isObs ? w : rect?.width || w;
      const mapH = isObs ? h : rect?.height || h;
      const mapLeft = isObs ? 0 : rect?.left ?? 0;
      const mapTop = isObs ? 0 : rect?.top ?? 0;
      const { cx0, cy0, baseScale } = computeObservatoryMetrics(
        mapW,
        mapH,
        x0,
        x1,
        y0,
        y1,
        fold,
        isObs,
      );

      const clock = reduced.matches ? 0 : ms * 0.00024;
      const orbitR = Math.min(w * 0.21, h * 0.34);
      const centerX = w * (w < 820 ? 0.54 : 0.725);
      const centerY = h * (w < 820 ? 0.78 : 0.5);

      ctx.save();
      if (isDark) ctx.globalCompositeOperation = "screen";

      for (let i = 0; i < particles.length; i++) {
        const it = particles[i];
        const localK = clamp01((k - it.delay) / (1 - it.delay));
        const u = smootherstep(localK);

        // Gentle twin ideological spiral helix on cover
        const angle = it.a + clock * it.side * 0.42 + it.rad * 0.85;
        const px = it.rad * Math.cos(angle);
        const py = it.rad * Math.sin(angle);
        const cx = centerX + orbitR * (px + it.side * 0.36);
        const cy =
          centerY +
          orbitR * (py + it.side * 0.12 + 0.065 * Math.sin(clock * 2.6 + it.a));

        // Exact pixel-registered target inside MapView (stationary at top: 0!)
        const tx = mapLeft + cx0 + baseScale * (it.p.x - midX);
        const ty = mapTop + cy0 - baseScale * (it.p.y - midY);

        // Graceful curved Keplerian arc (perpendicular orbital sweep — zero harsh scatter!)
        const arc = reduced.matches ? 0 : Math.sin(Math.PI * u) * 0.20 * it.side;
        const dx = tx - cx;
        const dy = ty - cy;
        const X = cx + dx * u - dy * arc;
        const Y = cy + dy * u + dx * arc;

        // Smooth color cross-transition from balanced Cover twin-helix into active Observatory encoding
        const col = u > 0.48 ? it.endColor : it.startColor;
        const radius =
          (it.isShared ? 3.8 : it.hasL ? 2.9 : 2.35) *
          (1.12 - 0.16 * u) *
          (0.85 + 0.28 * (1 - it.rad));

        ctx.globalAlpha = (isDark ? 0.58 : 0.54) + 0.30 * (1 - it.rad);
        ctx.drawImage(
          getParticleSprite(col, isDark),
          X - radius,
          Y - radius,
          radius * 2,
          radius * 2,
        );

        // Delicate comet wake along flight tangent during mid-glide
        if (!reduced.matches && i % 5 === 0 && u > 0.08 && u < 0.88) {
          const wake = Math.sin(Math.PI * u) * 0.042;
          ctx.beginPath();
          ctx.moveTo(X, Y);
          ctx.lineTo(X - dx * wake + dy * arc * 0.14, Y - dy * wake - dx * arc * 0.14);
          ctx.strokeStyle = col;
          ctx.globalAlpha = Math.sin(Math.PI * u) * (isDark ? 0.30 : 0.20);
          ctx.lineWidth = 1.05;
          ctx.stroke();
        }
      }
      ctx.restore();

      if (!reduced.matches) frame = requestAnimationFrame(paint);
    }

    function wake() {
      if (!frame) frame = requestAnimationFrame(paint);
    }

    let travel = 0;
    function glideTo(targetTop: number, duration = 860) {
      cancelAnimationFrame(travel);
      const start = scrollY;
      const delta = targetTop - start;
      if (Math.abs(delta) < 2) {
        travel = 0;
        wake();
        return;
      }
      const at = performance.now();
      function advance(now: number) {
        const q = clamp01((now - at) / duration);
        // Ultra-silky quintic ease-in-out
        const ease =
          q < 0.5
            ? 16 * q * q * q * q * q
            : 1 - Math.pow(-2 * q + 2, 5) / 2;
        window.scrollTo({
          top: start + delta * ease,
          behavior: "instant",
        });
        wake();
        travel = q < 1 ? requestAnimationFrame(advance) : 0;
      }
      travel = requestAnimationFrame(advance);
    }

    function wheel(e: WheelEvent) {
      // Once inside the desk, only explicit navigation should reveal the cover.
      // Keep native scrolling in nested panels and leave chart handlers intact.
      if (e.deltaY < 0 && !e.ctrlKey && !e.defaultPrevented &&
          scrollY >= (cover.offsetHeight || innerHeight) - 1 &&
          e.target instanceof Element && desk.contains(e.target)) {
        for (let node: Element | null = e.target; node; node = node.parentElement) {
          if (node.scrollTop > 0 && /^(auto|scroll|overlay)$/.test(getComputedStyle(node).overflowY))
            return;
          if (node === desk) break;
        }
        if (e.cancelable) e.preventDefault();
        return;
      }
      if (
        e.ctrlKey ||
        reduced.matches ||
        Math.abs(e.deltaX) > Math.abs(e.deltaY)
      )
        return;
      const coverH = cover.offsetHeight || innerHeight;
      if (e.deltaY < 0) {
        if (travel) {
          cancelAnimationFrame(travel);
          travel = 0;
        }
        return;
      }
      // Smoothly launch from cover into Observatory on downward scroll
      if (e.deltaY > 0 && (travel || scrollY < coverH * 0.42)) {
        e.preventDefault();
        glideTo(coverH, 880);
      }
    }

    function onLinkClick(e: MouseEvent) {
      if (reduced.matches || e.ctrlKey || e.metaKey || e.shiftKey) return;
      const anchor = (e.target as HTMLElement | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!anchor) return;
      const href = anchor.getAttribute("href");
      const coverH = cover.offsetHeight || innerHeight;
      if (href === "#desk") {
        e.preventDefault();
        glideTo(coverH, 880);
      } else if (href === "#atlas") {
        e.preventDefault();
        glideTo(0, 820);
      }
    }

    document.addEventListener("click", onLinkClick);
    window.addEventListener("wheel", wheel, { passive: false });
    wake();
    window.addEventListener("scroll", wake, { passive: true });
    window.addEventListener("resize", wake);
    return () => {
      cancelAnimationFrame(frame);
      cancelAnimationFrame(travel);
      document.removeEventListener("click", onLinkClick);
      window.removeEventListener("wheel", wheel);
      window.removeEventListener("scroll", wake);
      window.removeEventListener("resize", wake);
    };
  }, [points, theme, colorMode, fold]);
  return <canvas className="dust" ref={ref} aria-hidden="true" />;
}
function Replay({
  method,
  all,
  wins,
  visible,
  topic,
  topics,
  pick,
  theme = "obsidian",
}: {
  wins: Stat[];
  visible: Point[];
  topic: string;
  topics: Topic[];
  pick: (id: string) => void;
  theme?: ThemeMode;
} & { all: Point[]; method: string }) {
  const sync = useMemo<MapSync>(()=>Object.assign(new Set<CameraCommand>(),{probes:new Set<Probe>()}),[]);
  const [speed, setSpeed] = useState(1);
  const [zoom, Z] = useState(true);
  const [day, set] = useState(28),
    [playing, run] = useState(false);
  useEffect(() => run(false), [method]);
  useEffect(() => {
    if (!playing) return;
    if (day >= 28) {
      run(false);
      return;
    }
    const id = setTimeout(() => set(day + 1), 520 / speed);
    return () => clearTimeout(id);
  }, [day, playing, speed]);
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
        <select aria-label="回放倍速" value={speed} onChange={e => setSpeed(+e.target.value)}>
          {[.5,1,2].map(v => <option key={v} value={v}>{v}×</option>)}
        </select>
        <button title="两图同步滚轮缩放、拖动平移" onClick={() => sync.forEach(fn => fn(0,0,0))}>同步复位</button>
        <button aria-label="上一天" disabled={day===1} onClick={()=>{run(false);set(day-1)}}>‹</button>
        <b>第 {day} / 28 天</b>
        <button aria-label="下一天" disabled={day===28} onClick={()=>{run(false);set(day+1)}}>›</button>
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
                key={String(canZoom && zoom)}
                sync={sync}
                method={method}
                all={bounds}
                today={upto(day - 1)}
                points={current}
                topic={topic}
                topics={topics}
                pick={pick}
                theme={theme}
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
        两图同步缩放、拖动。光圈与柱高为当日新增。A7 累计匹配 / 总篇数，两侧为 A4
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
    return <small>当前筛选下有社区缺少摘录，词云仅展示已有文本。</small>;
  const l = coverage(a), r = coverage(b);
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
      　{word?"主题负向文本":"负向文本"}　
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
// Highlight rendered matches without recomputing the spiral layout on pointer moves.
function linkTerm(el: SVGTextElement, active: boolean) {
  const root = el.closest(".clouds");
  if (!root) return;
  root.querySelectorAll<SVGTextElement>(".cloud text").forEach(node => {
    node.classList.toggle("pairedWord", active && node.dataset.term === el.dataset.term);
  });
}

type WordSpot = { x:number; y:number; size:number; width:number };

function coverage(rows: Row[]) {
  const counts = new Map<string,number>();
  for (const row of rows)
    for (const term of new Set(tokens(row))) counts.set(term,(counts.get(term) ?? 0)+1);
  return counts;
}

// One shared coordinate system keeps every glyph anchored when the groups separate.
function arrange(counts: Map<string,number>, total:number, cx:number, width:number) {
  const ctx = document.createElement("canvas").getContext("2d")!;
  const placed = new Map<string,WordSpot>();
  const ranked = [...counts].sort((a,b)=>b[1]-a[1]).slice(0,cx===500?64:40);
  for (const [term,n] of ranked) {
    const size = Math.min(cx===500?66:48, 18+102*n/total, width*1.15/term.length);
    ctx.font = "600 "+size+"px Arial";
    const w = ctx.measureText(term).width+10;
    for (let i=0;i<2400;i++) {
      const r = 2.9*Math.sqrt(i), theta = i*.31;
      const x = cx + width/266*r*Math.cos(theta), y = 137+r*Math.sin(theta);
      if (Math.abs(x-cx)+w/2>width/2 || Math.abs(y-137)+size*.58>134) continue;
      let blocked = false;
      for (const b of placed.values()) {
        if (Math.abs(x-b.x)<(w+b.width)/2 && Math.abs(y-b.y)<(size+b.size)*.54+4) {
          blocked = true;
          break;
        }
      }
      if (!blocked) {
        placed.set(term,{x,y,size,width:w});
        break;
      }
    }
  }
  return placed;
}

// Stable word-specific variation, independent of rank and render order.
function wordTint(term: string, side: number) {
  let hash = 17 + side;
  for (const letter of term) hash = Math.imul(hash ^ letter.charCodeAt(0), 16777619);
  return hash >>> 0;
}

const cloudPalette = {
  obsidian: [
    ["#68dbff", "#83b6ff", "#61e3cc", "#94aaff", "#9fe9fc"],
    ["#ff8986", "#ffaf72", "#ff8fb8", "#ffd080", "#fca799"],
    ["#d0a0ff", "#efb9fa", "#b8b3ff", "#e1d5ff", "#da94ee"],
  ],
  alabaster: [
    ["#036994", "#2351ab", "#087665", "#4158b8", "#116480"],
    ["#bb373d", "#a04b13", "#ad255f", "#915409", "#ae412c"],
    ["#7737ac", "#95348d", "#5944ae", "#69518e", "#8438a3"],
  ],
};

function CloudStage({a,b,word,choose,theme,split,setSplit}:{
  split:boolean; setSplit:(value:boolean)=>void;
  theme: ThemeMode;
  a:Row[]; b:Row[]; word:string; choose:(term:string)=>void;
}) {

  const layout = useMemo(()=>{
    const counts = [coverage(a),coverage(b)];
    const all = coverage([...a,...b]);
    const center = arrange(all,a.length+b.length,500,804);
    const sides = [arrange(counts[0],a.length,245,474),arrange(counts[1],b.length,755,474)];
    return {counts,center,sides};
  },[a,b]);
  const {counts,center,sides} = layout;
  const tooltip = useRef<HTMLDivElement>(null);
  function showTerm(el: SVGTextElement, active: boolean) {
    linkTerm(el,active);
    const tip = tooltip.current;
    if (!tip) return;
    tip.hidden = !active;
    if (!active) return;
    const term = el.dataset.term!;
    const l = counts[0].get(term) ?? 0, c = counts[1].get(term) ?? 0;
    const delta = a.length && b.length ? Math.abs(l/a.length-c/b.length) * 100 : null;
    tip.textContent = term + "\n自由派　"+l+"/"+a.length+"　"+pct(l/a.length)
      +"\n保守派　"+c+"/"+b.length+"　"+pct(c/b.length)
      +"\n"+(delta===null?"单侧无样本": "覆盖率相差 "+delta.toFixed(1)+" 个百分点");
    const r = el.getBoundingClientRect(), host = tip.parentElement!.getBoundingClientRect();
    tip.style.left = Math.max(0,Math.min(host.width-tip.offsetWidth,r.left-host.left+r.width/2-tip.offsetWidth/2))+"px";
    tip.style.top = (r.top-host.top>tip.offsetHeight+5 ? r.top-host.top-tip.offsetHeight-5 : r.bottom-host.top+5)+"px";
  }
  useLayoutEffect(()=>{
    if (tooltip.current) tooltip.current.hidden = true;
    tooltip.current?.parentElement?.querySelectorAll(".pairedWord").forEach(n=>n.classList.remove("pairedWord"));
  },[a,b,split,word]);
  const toggle = () => { if (split) choose(""); setSplit(!split); };
  const colors = ["var(--camp-l)","var(--camp-c)"];
  return <div className="cloudStage" data-overview={!split && !word}>
    <div className="termFloat" ref={tooltip} role="tooltip" hidden />
    <div className="cloudTools">
      <span>{split?"组内覆盖率 · 点击词语筛选":"紫色为共有词 · 合并覆盖率按两组篇数之和计算"}</span>
      <button type="button" aria-pressed={split} onClick={toggle}>
        {split?"⇥ 合并词云 ⇤":"← 分开对比 →"}
      </button>
    </div>
    <svg className="cloud" viewBox="0 0 1000 274" aria-label="双社区词云"
      style={{userSelect:"none",WebkitUserSelect:"none"}}
      onMouseDown={e=>{
        if (e.button !== 0) return;
        // A mouse click moves glyphs. Only keyboard navigation needs a persistent focus ring.
        e.preventDefault();
        const active = document.activeElement;
        if (active instanceof SVGElement && e.currentTarget.contains(active)) active.blur();
      }}
      tabIndex={0} onClick={toggle} onKeyDown={e=>{
        if (e.key==="Enter" || e.key===" ") {e.preventDefault();if(!e.repeat) toggle();}
      }}>
      {split && <path d="M500 16V258" stroke="currentColor" opacity=".14" />}
      {sides.map((side,i)=>{
        const terms = new Set(side.keys());
        for (const term of center.keys()) {
          if (counts[i].has(term) && (!i || !counts[0].has(term))) terms.add(term);
        }
        return [...terms].map(term=>{
          const merged = center.get(term), target = side.get(term);
          const visible = split ? !!target : !!merged && (!i || !counts[0].has(term));
          const pos = (split ? target : merged) ?? merged ?? target!;
          const l = counts[0].get(term) ?? 0, c = counts[1].get(term) ?? 0;
          const shared = l>0 && c>0;
          const tint = wordTint(term, i);
          const palette = cloudPalette[theme][shared ? 2 : i];
          const color = split ? colors[i] : palette[tint % palette.length];
          const shade = (tint % 101) / 100;
          const alpha = split
            ? (theme === "alabaster" ? .76 + .24 * shade : .62 + .38 * shade)
            : .94;
          const activate = () => split ? choose(word===term?"":term) : setSplit(true);
          return <text key={i+term} data-term={term} aria-label={term+" 自由派 "+l+"/"+a.length+" 保守派 "+c+"/"+b.length} role="button" aria-hidden={!visible}
            tabIndex={visible?0:-1} fontSize="40"
            style={{transform:"translate("+pos.x+"px,"+pos.y+"px) scale("+(pos.size/40)+")",
              pointerEvents:visible?"auto":"none",fill:word===term?"var(--cloud-active)":color,
              opacity:visible ? word ? (word===term ? 1 : .38) : alpha : 0}}
            onPointerEnter={e=>showTerm(e.currentTarget,true)}
            onPointerLeave={e=>showTerm(e.currentTarget,false)}
            onFocus={e=>showTerm(e.currentTarget,true)} onBlur={e=>showTerm(e.currentTarget,false)}
            onClick={e=>{
              e.stopPropagation();
              if (e.detail > 0) e.currentTarget.blur();
              activate();
            }}
            onKeyDown={e=>{if(e.key==="Enter" || e.key===" "){
              e.stopPropagation();e.preventDefault();if(!e.repeat) activate();
            }}}>
            {term}
          </text>;
        });
      })}
      {(split ? sides : [center]).map((s,i)=>!s.size &&
        <text key={i} x={split?245+510*i:500} y="137" fill="var(--obs-ink-muted)" fontSize="18">
          {(split?(i?b:a).length:a.length+b.length)?"暂无可展示词语":"该时段暂无匹配摘录"}
        </text>)}
    </svg>
  </div>;
}

function Words({
  group,
  contexts,
  close,
  rows,
  word,
  choose,
  autoHighlight,
  accentTerms,
  topics,
  onLocatePeak,
}: {
  group: "L" | "C";
  contexts: boolean;
  close: () => void;
  rows: Row[];
  word: string;
  choose: (w: string) => void;
  autoHighlight: boolean;
  accentTerms: Set<string>;
  topics: Topic[];
  onLocatePeak: (r: Row) => void;
}) {
  const [page, set] = useState(0);
  const matchIndex = useRef(0);
  const quote = useRef<HTMLDivElement>(null);
  const hits = rows.filter((r) => !word || tokens(r).includes(word)),
    i = page % Math.max(1, hits.length),
    r = hits[i];
  useEffect(() => {
    const el = quote.current;
    if (!el) return;
    const selector = word ? "mark.hlFocus" : "mark";
    const mark = el.querySelectorAll(selector)[matchIndex.current];
    matchIndex.current = 0;
    el.querySelector(".hitFocus")?.classList.remove("hitFocus");
    mark?.classList.add("hitFocus");
    el.scrollTop = mark ? Math.max(0, (mark as HTMLElement).offsetTop - el.clientHeight / 3) : 0;
  }, [r, word, contexts, autoHighlight]);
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
  const sentimentLabel =
    r?.sentiment === "positive"
      ? "正面"
      : r?.sentiment === "negative"
        ? "负面"
        : "中性";
  const sentimentCls =
    r?.sentiment === "positive"
      ? "pos"
      : r?.sentiment === "negative"
        ? "neg"
        : "neu";
  const rowTopics = r?.topics ? r.topics.split(" ").filter(Boolean).slice(0, 2) : [];
  return (
    <>
      <div className="evid evidCard">
        <div className="evidTop">
          <span className={"evidCamp " + (group === "L" ? "isL" : "isC")}>
            {group === "L" ? "自由派 L" : "保守派 C"}
          </span>
          {r ? (
            <span className="evidMeta">
              {r.source} · {r.date_utc}
            </span>
          ) : (
            <span className="evidMeta">{word || "摘录"} · 0 篇</span>
          )}
          {r && <span className={"evidSent " + sentimentCls}>{sentimentLabel}</span>}
          {r && (
            <span className="evidPager">
              <button
                type="button"
                aria-label="上一条摘录"
                onClick={() => set(i + hits.length - 1)}
              >
                ‹
              </button>
              <small>
                {i + 1}/{hits.length}
              </small>
              <button
                type="button"
                aria-label="下一条摘录"
                onClick={() => set(i + 1)}
              >
                ›
              </button>
            </span>
          )}
        </div>
        {r ? (
          <>
            <div className="aquote" ref={quote}>
              {r.excerpt.split(/([a-z]+)/i).map((s, k) => {
                const low = s.toLowerCase();
                if (word && low === word) {
                  return (
                    <mark
                      key={k}
                      className="hlFocus"
                      title={`当前聚焦词：${word}（点击取消筛选）`}
                      onClick={() => choose("")}
                    >
                      {s}
                    </mark>
                  );
                }
                if (autoHighlight && low.length >= 4 && accentTerms.has(low)) {
                  return (
                    <mark
                      key={k}
                      className="hlKey"
                      title={`高区分度关键词：${low}（点击在词云与上下文中聚焦）`}
                      onClick={() => choose(low)}
                    >
                      {s}
                    </mark>
                  );
                }
                return s;
              })}
            </div>
            <div className="evidFoot">
              {rowTopics.map((tid) => (
                <span key={tid} className="evidTopic" title={topics.find((t) => t.topic === tid)?.label}>
                  {tid}
                </span>
              ))}
              <span className="evidHash">#{r.body_hash.slice(0, 7)}</span>
              {/^https?:\/\//i.test(r.url) && (
                <a className="evidExt" href={r.url} target="_blank" rel="noreferrer">
                  原文 ↗
                </a>
              )}
              <button
                type="button"
                className="evidLocate"
                onClick={() => onLocatePeak(r)}
                title="飞跃回全局投影定位该语义峰并触发水波扩散"
              >
                定位语义峰 ↗
              </button>
            </div>
          </>
        ) : (
          <div className="aquote">暂无匹配摘录</div>
        )}
      </div>
    </>
  );
}
// Render only the active figure, independent of browser chrome and floating HUDs.
function FigureDownload({title, dark}:{title:string;dark:boolean}) {
  const [status,setStatus]=useState("PNG");
  async function save(button:HTMLButtonElement) {
    const panel=button.closest("article");
    if (!panel) return;
    setStatus("生成中");
    try {
      const svg=panel.querySelector<SVGSVGElement>("svg.cloud,svg.orbit");
      const canvas=document.createElement("canvas");
      canvas.width=2400;
      canvas.height=svg ? 1260 : 1120;
      const ctx=canvas.getContext("2d")!;
      ctx.fillStyle=dark?"#09172c":"#f4f8ff";
      ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.fillStyle=dark?"#dbeafe":"#142941";
      ctx.font="600 39px sans-serif";
      ctx.fillText(title,65,74,2270);
      if(svg){
        const copy=svg.cloneNode(true) as SVGSVGElement;
        const dest=copy.querySelectorAll("*");
        svg.querySelectorAll("*").forEach((el,i)=>{
          const css=getComputedStyle(el);
          for(const name of ["fill","stroke","stroke-width","opacity","font-family","font-weight","font-size","text-anchor","dominant-baseline","transform","stop-color","stop-opacity","visibility","stroke-dasharray","paint-order"]){
            const value=css.getPropertyValue(name).replace(/url\(["']?[^#)]*#/g,"url(#").replace(/["']\)/g,")");
            if(value) dest[i].setAttribute(name,value);
          }
          if(el instanceof SVGTextElement && el.hasAttribute("data-term")) {
            dest[i].setAttribute("transform",css.transform);
          }
        });
        copy.querySelectorAll('[aria-hidden=true],.pulseLink,.orbitHalo').forEach(n=>n.remove());
        copy.setAttribute("width","2280");copy.setAttribute("height","1000");
        const url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(copy)],{type:"image/svg+xml;charset=utf-8"}));
        try {
          const image=new Image();
          image.src=url;
          await image.decode();
          ctx.drawImage(image,60,118,2280,1000);
        } finally { URL.revokeObjectURL(url); }
        ctx.font="30px sans-serif";
        ctx.fillText(panel.querySelector(".match")?.textContent || (panel.querySelector(".cloudTools button")?.getAttribute("aria-pressed")==="true"?"左 · 自由派     右 · 保守派     字号为组内覆盖率":"蓝绿 · 自由派独有     红橙 · 保守派独有     紫 · 共有词"),65,1190,2270);
      } else {
        const sections=panel.querySelectorAll(".replay section");
        if(sections.length!==2) throw Error();
        sections.forEach((section,i)=>{
          const el=section.querySelector("canvas")!;
          const scale=Math.min(1110/el.width,850/el.height);
          const x=60+i*1170;
          ctx.font="30px sans-serif";
          ctx.fillText(Array.from(section.querySelector(".period")!.children,n=>n.textContent).join("   ·   "),x,165,1100);
          ctx.drawImage(el,x+(1110-el.width*scale)/2,200+(850-el.height*scale)/2,el.width*scale,el.height*scale);
        });
      }
      const link=document.createElement("a");
      link.download="Atlas-"+(svg?.classList.contains("orbit")?"network":svg?"words":"event")+".png";
      link.href=canvas.toDataURL("image/png");
      link.click();
      setStatus("PNG");
    } catch {setStatus("重试");}
  }
  return <button title="导出当前主图 PNG" disabled={status==="生成中"} onClick={e=>save(e.currentTarget)}>{status}</button>;
}

function AnimatedRate({value}:{value:number}) {
  const ref = useRef<HTMLSpanElement>(null);
  const current = useRef(value);
  useLayoutEffect(()=>{
    const start=current.current, now=performance.now();
    let raf=0;
    function frame(time:number) {
      const t=Math.max(0,Math.min(1,(time-now)/420));
      current.current=start+(value-start)*(1-(1-t)**3);
      if(ref.current) ref.current.textContent=pct(current.current);
      if(t<1) raf=requestAnimationFrame(frame);
    }
    frame(matchMedia("(prefers-reduced-motion: reduce)").matches ? now+500 : now);
    return ()=>cancelAnimationFrame(raf);
  },[value]);
  return <span ref={ref}/>;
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
  const [hover, highlight] = useState("");
  const sizes = new Map<string, number>();
  for (const p of ranked) {
    sizes.set(p.a, p.n_a);
    sizes.set(p.b, p.n_b);
  }
  const maxSize = Math.max(1,...sizes.values());
  const order = [active.a,active.b,...names.filter(n=>n!==active.a && n!==active.b)];
  order.splice(Math.floor(order.length / 2), 0, order.splice(1, 1)[0]);
  function xy(n: string) {
    const t = (2 * Math.PI * order.indexOf(n)) / order.length + Math.PI + 0.12;
    return [360 + 315 * Math.cos(t), 179 + 133 * Math.sin(t)];
  }
  return (
    <>
      <div className="orbitLegend">
        <strong>2024 · 共同参与</strong>
        <span>活跃人数</span><span>共同人数</span>
        <small>前 12 对及当前选择</small>
      </div>
      <svg className="orbit" viewBox="-158 0 1036 352" aria-label="社区共同参与网络">
        <defs>
          <radialGradient id="orbitPearl" cx=".33" cy=".27" r=".75">
            <stop stopColor="var(--cloud-active)" stopOpacity=".9" />
            <stop offset="1" stopColor="var(--orbit-node)" stopOpacity=".15" />
          </radialGradient>
          <linearGradient
            id="pairBeam"
            gradientUnits="userSpaceOnUse"
            x1={xy(active.a)[0]}
            y1={xy(active.a)[1]}
            x2={xy(active.b)[0]}
            y2={xy(active.b)[1]}
          >
            <stop stopColor="var(--obs-lib, #55dbff)" />
            <stop offset=".5" stopColor="var(--orbit-mid, #e0edff)" />
            <stop offset="1" stopColor="var(--orbit-b, #b593ff)" />
          </linearGradient>
        </defs>
        <ellipse cx="360" cy="179" rx="341" ry="150" pathLength="180"
          stroke="var(--orbit-node)" strokeOpacity=".32" strokeWidth="3" strokeDasharray=".22 .78" fill="none" />
        {[1, 0.72, 0.44].map((s) => (
          <ellipse
            key={s}
            cx="360"
            cy="179"
            rx={315 * s}
            ry={133 * s}
            stroke="var(--orbit-ring, #304564)"
            strokeDasharray="3 5"
            fill="none"
          />
        ))}
        {[...ranked.filter((p) => p !== active), active].map((p) => {
          const [x, y] = xy(p.a),
            [u, v] = xy(p.b),
            curve = "M" + x + " " + y + " Q360 " + (179 + (u-x)*.14) + " " + u + " " + v,
            related = hover === p.a || hover === p.b,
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
                d={curve} stroke="transparent" strokeWidth="18" fill="none" />
              <path
                d={curve}
                fill="none"
                className={on ? "beam" : ""}
                stroke={on ? "url(#pairBeam)" : "var(--orbit-edge, #7688c8)"}
                opacity={hover ? related ? 1 : .055 : on ? 1 : .38}
                strokeLinecap="round" strokeWidth={1 + (6 * p.c_ab) / ranked[0].c_ab}
              />
              {on && (!hover || related) && <path className="pulseLink" d={curve} fill="none" pathLength="100" />}
            </g>
          );
        })}
        {names.map((n) => {
          const [x, y] = xy(n),
            radius = 5 + 10 * Math.sqrt((sizes.get(n) || 0) / maxSize),
            choose = () => pick(ranked.find(p => p.a === n || p.b === n)!),
            on = n === active.a || n === active.b;
          return (
            <g
              key={n}
              transform={"translate("+x+" "+y+")"}
              opacity={!hover || n===hover || ranked.some(p=>(p.a===n && p.b===hover)||(p.b===n && p.a===hover)) ? 1 : .24}
              role="button" tabIndex={0} aria-label={n + " 活跃人数 " + sizes.get(n)}
              onMouseEnter={() => highlight(n)} onMouseLeave={() => highlight("")}
              onFocus={() => highlight(n)} onBlur={() => highlight("")}
              onKeyDown={e => {
                if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(); }
              }}
              onClick={choose}
            >
              <title>r/{n} · {sizes.get(n)?.toLocaleString()} 人活跃</title>
              {on && <circle className="orbitHalo" cx={0} cy={0} r={radius+8}
                stroke={n === active.a ? "var(--obs-lib)" : "var(--orbit-b)"} fill="none" />}
              <circle cx={0} cy={0} r={radius+5} fill="none" opacity={on || n === hover ? .8 : .25}
                stroke={n === active.b ? "var(--orbit-b)" : "var(--orbit-node)"} />
              <circle
                cx={0}
                cy={0}
                r={radius}
                fill={
                  on
                    ? n === active.a
                      ? "var(--obs-lib, #55dbff)"
                      : "var(--orbit-b, #b593ff)"
                    : "var(--orbit-node, #7895ca)"
                }
                stroke="var(--orbit-node-stroke, #071122)"
                strokeWidth="2"
              />
              <circle cx={0} cy={0} r={radius-1} fill="url(#orbitPearl)" pointerEvents="none" />
              <text
                x={(x > 360 ? 1 : -1) * (radius + 11)}
                y={4}
                fontSize={on ? 17 : 14}
                fontWeight={on ? 700 : 400}
                textAnchor={x > 360 ? "start" : "end"}
                fill={on ? (n === active.a ? "var(--obs-lib)" : "var(--orbit-b)") : "var(--orbit-ink)"}
              >
                {n}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="match">
        <span>
          <strong>r/{active.a}</strong>　↔　<strong>r/{active.b}</strong>
        </span>
        <span>
          共同活跃 <b>{active.c_ab} 人</b>
        </span>
        <span title="共同活跃人数除以两社区活跃用户并集人数">
          Jaccard {pct(active.jaccard)}
        </span>
      </div>
      <small>
        点节点查看最强关联，点连线切换社区对。共同参与不代表直接回复。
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
// Derived display text only. Keep the original A6 record and its source link intact.
function excerptText(raw: string) {
  return raw
    .replace(/(?:submit\s+)?thanks for contacting us[.!]?\s+we['’]ve received your submission[.!]?/gi," ")
    .replace(/(?:you |you are |are )?invited to create a new profile with the new commenting system[^.]*\.[^.]*inconvenience[^.]*\./gi," ")
    .replace(/(?:news app\s*)?©\s*Autonomous Nonprofit Organization\s+[“"]TV-Novosti[”"],\s*\d{4}[–-]\d{4}\.\s*All rights reserved\./gi," ")
    .replace(/(?:this |our )?website uses cookies[^.]*\.(?:\s*read (?:our |the )?privacy policy[^.]*\.)?/gi," ")
    .trim();
}

// Clean before body-hash deduplication so a template cannot displace a valid excerpt.
function usableExcerpts(rows: Row[]): Row[] {
  return rows.flatMap(row => {
    const excerpt = excerptText(row.excerpt ?? "");
    if (!/[\p{L}\p{N}]/u.test(excerpt)) return [];
    return [excerpt === row.excerpt ? row : { ...row, excerpt }];
  });
}

function tokens(r: Row) {
  const clean = r.excerpt.toLowerCase();
  return (clean.match(/[a-z]{4,}/g) || []).filter(
    (w) => !stop.has(w),
  );
}
export default function Atlas() {
  const [data, set] = useState<Data>(),
    [error, fail] = useState(false);
  const [theme, setTheme] = useState<ThemeMode>("obsidian");
  const [colorMode, setColorMode] = useState<ColorEncoding>("topic");
  const [fold, setFold] = useState(1);
  const toggleTheme = () =>
    setTheme((t) => (t === "obsidian" ? "alabaster" : "obsidian"));

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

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
    <div id="atlas" data-theme={theme}>
      <section className="acover">
        <button
          type="button"
          className="acoverThemeBtn"
          onClick={toggleTheme}
          title={theme === "obsidian" ? "切换浅雾日间观测主题" : "切换深空暗夜观测主题"}
          aria-label="切换日间/夜间主题"
        >
          {theme === "obsidian" ? "☀ 浅雾日间" : "☾ 深空夜览"}
        </button>
        <small>REDDIT　 /　 POLITICAL DISCOURSE　 2008 — 2021</small>
        <h1>
          Reddit 政治社区
          <br />
          历史讨论分析
        </h1>
        <p>220,162 次分享　 /　 13 个主题　 /　 2 类社区</p>
        <a href="#desk">向下探索　↓</a>
      </section>
      <Constellation
        points={data?.points}
        theme={theme}
        colorMode={colorMode}
        fold={fold}
      />
      <div id="desk">
        {data ? (
          <Desk
            {...data}
            theme={theme}
            onToggleTheme={toggleTheme}
            colorMode={colorMode}
            onColorMode={setColorMode}
            fold={fold}
            setFold={setFold}
          />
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
  records: rawRecords,
  windows,
  topic_changes,
  pairs,
  theme,
  onToggleTheme,
  colorMode,
  onColorMode: setColorMode,
  fold: mapFold,
  setFold: setMapFold,
}: Data & {
  theme: ThemeMode;
  onToggleTheme: () => void;
  colorMode: ColorEncoding;
  onColorMode: (m: ColorEncoding) => void;
  fold: number;
  setFold: (v: number | ((prev: number) => number)) => void;
}) {
  const isDark = theme !== "alabaster";
  const records = useMemo(() => usableExcerpts(rawRecords), [rawRecords]);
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
  const [explorerVisit, setExplorerVisit] = useState({from: -1, linked: false});
  // A visit to the explorer leaves the source module's filters intact.
  const analysisMode = mode === 4 ? explorerVisit.from : mode;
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
  const [analysisFold, setAnalysisFold] = useState(0);
  const [networkFold, setNetworkFold] = useState(0);
  const fold = mode === 0 ? mapFold : mode === 3 ? networkFold : analysisFold;
  const F = mode === 0 ? setMapFold : mode === 3 ? setNetworkFold : setAnalysisFold;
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
    transition.current = null;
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
      ".obsStage .amap canvas, .floatMap .amap canvas",
    );
    const center =
      target && canvas && JSON.parse(canvas.dataset.centers || "{}")[target];
    if (center && canvas) {
      const a = canvas.getBoundingClientRect(),
        host = canvas.closest("#desk") || canvas.parentElement!,
        b = host.getBoundingClientRect();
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
    const finish = () => {
      if (turn !== serial.current) return;
      transition.current = null;
      root.classList.remove("atlasZoom", "atlasSwap");
      root.style.removeProperty("--atlas-origin");
    };
    void t.finished.then(finish, finish);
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
  const [subLensOn, setSubLensOn] = useState(true);
  const [autoHighlight, setAutoHighlight] = useState(true);
  const [focusedPoint, setFocusedPoint] = useState<Point | null>(null);
  const [focusTarget, setFocusTarget] = useState<FocusTarget | null>(null);
  const [obsLayers, setObsLayers] = useState<LayerFlags>({
    pts: true,
    iso: true,
    mist: true,
    arc: true,
    lens: true,
    labels: true,
  });
  const [inspTab, setInspTab] = useState<"stats" | "evidence" | "events">("stats");
  const [searchQ, setSearchQ] = useState("");
  const [zoomPct, setZoomPct] = useState(100);
  const zoomControlRef = useRef((_factor: number) => {});
  const lensRef = useRef<HTMLDivElement>(null);
  const focusSeq = useRef(0);
  function triggerFocus(opts: Omit<FocusTarget, "seq">) {
    setFocusTarget({ seq: ++focusSeq.current, ...opts });
  }
  function toggleObsLayer(k: keyof LayerFlags) {
    setObsLayers((prev) => ({ ...prev, [k]: !prev[k] }));
  }
  useEffect(() => {
    change(null);
  }, [low, high, group, topic, analysisMode]);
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
      if (mode !== 4 && e.key.toLowerCase() === "r") {
        e.preventDefault();
        document.querySelector<HTMLButtonElement>("#desk .atlasReset")?.click();
        return;
      }
      if (mode === 0 && e.key === "Escape") {
        change(null);
        setFocusedPoint(null);
        setSearchQ("");
      }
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
  const [automatic, setAutomatic] = useState("");
  // Undo is local to the current analysis. Never restore a missing event into Replay.
  const filters = useMemo(()=>({mode,event,topic,range,phase,word,group,pair,automatic}),
    [mode,event,topic,range,phase,word,group,pair,automatic]);
  const prior = useRef(filters);
  const history = useRef<(typeof filters)[]>([]);
  const restoring = useRef(false);
  const [canUndo,enableUndo] = useState(false);
  useLayoutEffect(()=>{
    const last=prior.current;
    if (last.mode!==mode || mode===0 || mode===4) history.current=[];
    else if (!restoring.current && (last.event!==event || last.topic!==topic ||
        last.phase!==phase || last.word!==word || last.pair!==pair ||
        last.range[0]!==range[0] || last.range[1]!==range[1])) {
      history.current.push(last);
      if(history.current.length>20) history.current.shift();
    }
    prior.current=filters;
    restoring.current=false;
    enableUndo(history.current.length>0);
  },[filters]);
  function undoFilters() {
    const last=history.current.pop();
    if (!last || last.mode!==mode) return;
    restoring.current=true;
    E(last.event); T(last.topic); R(last.range); P(last.phase); W(last.word);
    G(last.group); B(last.pair); setAutomatic(last.automatic); noteRiver("");
    setContexts(false);
  }
  function select(t: string) {
    setAutomatic("");
    T(t);
    W("");
    if (t) setSubLensOn(true);
  }
  const [split,setSplit] = useState(false);
  const [pickContext,setPickContext] = useState(false);
  useEffect(()=>{ setPickContext(false); setSplit(false); },[analysisMode,topic,event]);
  const [contexts, setContexts] = useState(false);
  useEffect(() => setContexts(false), [topic, analysisMode,event]);
  useEffect(()=>{ if (!word) setContexts(false); },[word]);
  const navigation = (
        <nav className="obsNavCapsule" aria-label="分析视图">
          {(
            [
              ["✦ 全局投影", 0],
              ["01 用词与情感", 2],
              ["02 事件演化", 1],
              ["03 跨倾向互动", 3],
              ["摘录探索", 4],
            ] as const
          ).map(([s, i]) => (
            <button
              key={s}
              type="button"
              aria-current={mode === i ? "page" : undefined}
              className={mode === i ? "active" : ""}
              onClick={() => page(i)}
            >
              {s}
            </button>
          ))}
        </nav>
  );

  // Two-stage Focus+Context Event Transition:
  // When on Global Projection (mode === 0), focus the event right on the map with spring fly + sonar ripples + Event Focus Lens first;
  // clicking "进入事件双投影对比 →" (or 02 事件演化 tab) morphs smoothly into side-by-side Pre/Post replay!
  // Only resolve a default on event selection. Manual topic changes always win.
  function selectEventTopic(id: string, primary: string) {
    const edges = windows.filter(w=>w.event_id===id && w.width_days===28);
    const from = edges.find(w=>w.period==="pre")?.window_start_utc;
    const until = edges.find(w=>w.period==="post")?.window_end_utc;
    if (!from || !until) return select(primary);
    const rows = records.filter(r=>r.date_utc>=from && r.date_utc<until && r.excerpt);
    const minimum = (key:string) => Math.min(...["L","C"].map(g=>
      new Set(rows.filter(r=>r.g===g && r.topics?.split(" ").includes(key)).map(r=>r.body_hash)).size
    ));
    if (minimum(primary)>0) return select(primary);
    const related = id==="2016-11-08" ? ["T10","T12","T07","T03"]
      : id==="2020-11-03" ? ["T07","T03"] : ["T11","T02","T09"];
    const best = related.map(key=>({key,n:minimum(key)}))
      .filter(t=>t.n>=5).sort((a,b)=>b.n-a.n)[0];
    select(best?.key ?? primary);
    if (best) setAutomatic(id+":"+best.key);
  }
  const [riverNote,noteRiver] = useState("");
  function focus(e: string) {
    noteRiver("");
    const coreTopic = events.find((v) => v[0] === e)?.[2] || "";
    if (!e) {
      // Event comparison always needs a valid pair of windows.
      if (mode === 1) return;
      E("");
      P(2);
      G("");
      setFocusedPoint(null);
      return;
    }
    if (mode === 0) {
      E(e);
      P(2);
      G("");
      setFocusedPoint(null);
      select(coreTopic);
      setSubLensOn(true);
      triggerFocus({ topic: coreTopic, k: 1.55 });
      return;
    }
    if (mode === 2 || mode === 3) {
      E(e);
      if (mode === 2) selectEventTopic(e,coreTopic);
      else select(coreTopic);
      P(2);
      W("");
      G("");
      return;
    }
    swap(() => applyEvent(e), "");
  }
  function enterEventCompare(evId?: string) {
    const targetEv = evId || event || events[2][0];
    const coreTopic =
      (evId ? events.find((v) => v[0] === evId)?.[2] : topic) ||
      events.find((v) => v[0] === targetEv)?.[2] ||
      "T06";
    swap(
      () => {
        E(targetEv);
        P(2);
        G("");
        select(coreTopic);
        m(1);
      },
      mode === 0 ? coreTopic : "",
    );
  }
  function applyEvent(e: string) {
    noteRiver("");
    E(e);
    P(2);
    G("");
    select(events.find((v) => v[0] === e)?.[2] || "");
    m(e ? 1 : 0);
  }
  function openExplorer(linked: boolean) {
    swap(() => {
      setExplorerVisit({from: mode, linked});
      m(4);
    });
  }
  function page(i: number) {
    if (mode === i && !transition.current) return;
    if (i === 4) return openExplorer(false);
    swap(
      () => switchPage(i),
      mode === 0 && i === 1 ? (event ? topic : events[2][2]) : "",
    );
  }
  function switchPage(i: number) {
    if (i === mode) return;
    if (mode === 4 && explorerVisit.from === i) {
      m(i);
      return;
    }
    showDetail(false);
    if (i === 3) setPanel("network");
    if (i === 1) {
      if (event) {
        m(1);
        P(2);
        G("");
        W("");
      } else applyEvent(events[2][0]);
      return;
    }
    if (i === 2) {
      const primary = events.find(v=>v[0]===event)?.[2];
      if (primary && (!topic || topic===primary)) selectEventTopic(event,primary);
      else if (!topic) select("T06");
    }

    G("");
    m(i);
    P(2);
    W("");
  }

  // Locate an excerpt's exact article or primary semantic peak back on Global Projection with spring fly + water-ripple wave!
  function locateFromExcerpt(r: Row) {
    const hit = points.find((p) => p.bodyHash && p.bodyHash === r.body_hash) || null;
    const tId = hit?.primaryTopic || r.topics?.split(" ").find(Boolean) || topic || "T06";
    swap(() => {
      G("");
      E("");
      T(tId);
      setFocusedPoint(hit);
      setSubLensOn(true);
      m(0);
    }, "");
    window.setTimeout(() => {
      if (hit) {
        triggerFocus({ bodyId: hit.bodyId, x: hit.x, y: hit.y, topic: tId, k: 2.2 });
      } else {
        triggerFocus({ topic: tId, k: 1.75 });
      }
    }, 80);
  }

  // Live differential terms for SubRegionLens + automatic keyword highlighting in Words view
  const lexicalInsights = useMemo(() => {
    const dedup = (g: string, tFilter: string) => [
      ...new Map(
        records
          .filter(
            (r) =>
              r.g === g &&
              r.date_utc >= low &&
              r.date_utc < high &&
              (!tFilter || r.topics?.split(" ").includes(tFilter)) &&
              r.excerpt,
          )
          .map((r) => [r.body_hash, r]),
      ).values(),
    ];
    let tKey = topic;
    if (!tKey && ids && selected.length) {
      const tc = new Map<string, number>();
      for (const p of selected) tc.set(p.primaryTopic, (tc.get(p.primaryTopic) || 0) + 1);
      tKey = [...tc.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || "";
    }
    const a = dedup("L", tKey);
    const b = dedup("C", tKey);
    const cnt = (rows: Row[]) => {
      const f = new Map<string, number>();
      for (const row of rows)
        for (const w of new Set(tokens(row))) f.set(w, (f.get(w) || 0) + 1);
      return f;
    };
    const lMap = cnt(a);
    const rMap = cnt(b);
    const la = Math.max(1, a.length);
    const lb = Math.max(1, b.length);
    const diffs = [...new Set([...lMap.keys(), ...rMap.keys()])]
      .map((w) => {
        const lx = (lMap.get(w) || 0) / la;
        const rx = (rMap.get(w) || 0) / lb;
        return { w, diff: lx - rx, tot: (lMap.get(w) || 0) + (rMap.get(w) || 0) };
      })
      .filter((d) => d.tot >= 2);
    const libTop: LensTerm[] = diffs
      .filter((d) => d.diff > 0)
      .sort((p, q) => q.diff - p.diff)
      .slice(0, 14)
      .map((d) => ({ w: d.w, score: d.diff }));
    const conTop: LensTerm[] = diffs
      .filter((d) => d.diff < 0)
      .sort((p, q) => p.diff - q.diff)
      .slice(0, 14)
      .map((d) => ({ w: d.w, score: -d.diff }));
    return {
      libTerms: libTop.slice(0, 3),
      conTerms: conTop.slice(0, 3),
      libAll: libTop.slice(0, 8),
      conAll: conTop.slice(0, 8),
      libSet: new Set(libTop.map((x) => x.w)),
      conSet: new Set(conTop.map((x) => x.w)),
      allSet: new Set([...libTop.map((x) => x.w), ...conTop.map((x) => x.w)]),
    };
  }, [records, low, high, topic, ids, selected]);

  // Event sonar badges on Global Projection when an event is focused!
  const eventRippleBadges = useMemo<RippleBadge[] | undefined>(() => {
    if (mode !== 0 || !event) return undefined;
    const rows = topic_changes
      .filter((c) => c.event_id === event && c.width_days === 28)
      .map((c) => ({ ...c, delta: 100 * (c.share_after - c.share_before) }));
    const topUp = rows.filter((r) => r.delta > 2).sort((a, b) => b.delta - a.delta)[0];
    const topDn = rows
      .filter((r) => r.delta < -2 && r.topic_id !== topUp?.topic_id)
      .sort((a, b) => a.delta - b.delta)[0];
    const out: RippleBadge[] = [];
    if (topUp) {
      const name = topics.find((t) => t.topic === topUp.topic_id)?.label ?? topUp.topic_id;
      out.push({
        topic: topUp.topic_id,
        text: `▲ ${name} ${topUp.g} +${topUp.delta.toFixed(1)}pp`,
        color: "#f43f5e",
      });
    }
    if (topDn) {
      const name = topics.find((t) => t.topic === topDn.topic_id)?.label ?? topDn.topic_id;
      out.push({
        topic: topDn.topic_id,
        text: `▼ ${name} ${topDn.g} ${topDn.delta.toFixed(1)}pp`,
        color: "#38bdf8",
      });
    }
    return out.length ? out : undefined;
  }, [mode, event, topic_changes, topics]);

  const q = (x: number) =>
    Math.max(0, Math.min(quarters.length - 1, Math.floor(x * quarters.length)));
  const x = (i: number) => ((i + 0.5) * 1000) / quarters.length;
  const weights = topics.map((t) =>
    t.series.map((s) => (share ? s.share : s.weight)),
  );
  const total = quarters.map((_, i) => weights.reduce((a, b) => a + b[i], 0)),
    scale = 86 / Math.max(...total);
  let y = total.map((v) => 48 - (scale * v) / 2);
  const [panel, setPanel] = useState<"network" | "topics">("network");
  const [detail, showDetail] = useState(false);
  const ranked = [...pairs].sort((a, b) => b.c_ab - a.c_ab).slice(0, 12);
  const active = pair || ranked[0];
  const samplesByTopic = useMemo(()=>{
    const index = new Map<string,Row[]>();
    if (mode !== 2 && mode !== 0) return index;
    const keys = mode === 2 ? ["", ...topics.map(t=>t.topic)] : [topic];
    for (const key of keys) for (const g of ["L","C"]) {
      const distinct = new Map<string,Row>();
      for (const r of records) {
        if (r.g===g && r.date_utc>=low && r.date_utc<high && r.excerpt &&
            (!key || r.topics?.split(" ").includes(key))) distinct.set(r.body_hash,r);
      }
      index.set(g+key,[...distinct.values()]);
    }
    return index;
  },[records,topics,low,high,mode,topic]);
  function excerpts(g:string,key=topic) { return samplesByTopic.get(g+key) ?? []; }
  const sizes = (key:string) => [excerpts("L",key).length,excerpts("C",key).length];
  const suffix = (key:string) => mode===2 ? "（"+sizes(key).join(" / ")+"）" : "";
  const matched = (g:string) => excerpts(g).filter(r=>!word || tokens(r).includes(word));
  const hits = mode===2 ? [matched("L").length,matched("C").length] : [0,0];
  const weakest = Math.min(...hits);
  const phaseCounts = useMemo(()=>{
    if (mode!==2 || !event) return [];
    return [[wins[0],wins[0]],[wins[1],wins[1]],wins].map(([start,end])=>
      ["L","C"].map(g=>new Set(records.filter(r=>r.g===g && r.date_utc>=start.window_start_utc &&
        r.date_utc<end.window_end_utc && (!topic || r.topics?.split(" ").includes(topic))).map(r=>r.body_hash)).size).join("/"));
  },[mode,event,topic,records,windows]);
  const core = events.find(e=>e[0]===event)?.[2];
  const suggestion = mode===2 && !word && weakest<10 && topics
    .map(t=>({...t,min:Math.min(...sizes(t.topic))}))
    .filter(t=>t.topic!==topic && t.min>weakest)
    .sort((a,b)=>Number(b.topic===core)-Number(a.topic===core) || b.min-a.min)[0];
  function side(g: string) {
    if (mode === 3 && panel === "topics") return null;
    if (mode === 3) {
      const left = g === "L",
        name = left ? active.a : active.b,
        size = left ? active.n_a : active.n_b;
      const partners = pairs
        .filter((p) => p.a === name || p.b === name)
        .sort((a, b) => b.c_ab - a.c_ab);
      return (
        <aside className="partners">
          <small className="orbitEnd">社区 {left ? "A" : "B"} · 2024</small>
          <h3>r/{name}</h3>
          <div className="pairRate">
            <svg viewBox="0 0 80 80" aria-hidden="true">
              <circle cx="40" cy="40" r="32" opacity=".13" />
              <circle cx="40" cy="40" r="32" pathLength="100" strokeLinecap="round"
                strokeDasharray={100 * active.c_ab / size + " 100"} transform="rotate(-90 40 40)" />
            </svg>
            <div><small>共同参与占比</small><h2><AnimatedRate value={active.c_ab / size}/></h2></div>
          </div>
          <small>本社区 {size.toLocaleString()} 名活跃用户中，{active.c_ab.toLocaleString()} 人也参与了 r/{left ? active.b : active.a}</small>
          <h4>关联社区 <small>共同人数 · 前六</small></h4>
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
          <small>A、B 不表示政治倾向。</small>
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
    const sample = mode === 2 ? matched(g) : [];
    const sentiments = ["positive", "neutral", "negative"].map(sent =>
      sample.filter(r => r.sentiment === sent).length);
    return (
      <aside className={mode === 2 ? "glassRail toneRail" : "glassRail changeRail"} style={{ color: left ? "var(--camp-l, #70b5ff)" : "var(--camp-c, #ff8174)" }}>
        <strong>● {left ? "自由派" : "保守派"}社区</strong>
        {mode === 2 ? (
          <>
            <div className="toneSummary">
              <svg viewBox="0 0 80 80" aria-hidden="true">
                <circle cx="40" cy="40" r="32" opacity=".1" />
                {sample.length > 0 && sentiments.map((n,i) =>
                  <circle key={i} cx="40" cy="40" r="32" pathLength={sample.length}
                    strokeDasharray={n + " " + sample.length}
                    strokeDashoffset={-sentiments.slice(0,i).reduce((a,b) => a+b,0)}
                    transform="rotate(-90 40 40)" opacity={[1,.52,.24][i]} />)}
              </svg>
              <div><h2>{sample.length} 篇</h2><small>A6 有效摘录 · {word || label}</small></div>
            </div>
            {sentiments.map((n,i) => (
              <div key={i} className="toneRow">
                <span><i style={{opacity:[1,.52,.24][i]}} />{["正向","中性","负向"][i]}</span>
                <span>{n} 篇</span><b>{sample.length ? pct(n/sample.length) : "—"}</b>
              </div>
            ))}
            <p>来源 · 前五</p>
            {[...new Set(sample.map(r => r.source))]
              .map(src => ({src,n: sample.filter(r => r.source === src).length}))
              .sort((a, b) => b.n - a.n)
              .slice(0, 5)
              .map(({ src, n }) => (
                <p className="sourceRow" key={src}>
                  {src}<b>{n}</b>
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
                  className={"arow" + (topic === t.topic ? " isAct" : "")}
                  key={t.topic}
                  aria-pressed={topic === t.topic}
                  onClick={() => {
                    const next = topic === t.topic ? "" : t.topic;
                    select(next);
                    if (next && mode === 0) {
                      setSubLensOn(true);
                      triggerFocus({ topic: next, k: 1.6 });
                    } else {
                      setFocusedPoint(null);
                    }
                  }}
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
  function restoreScale() {
    setFocusedPoint(null);
    setFocusTarget(null);
    zoomControlRef.current(0);
  }
  function fullProjection() {
    change(null);
    select("");
    E(""); P(2); G(""); R([0,quarters.length-1]);
    setInspTab("stats"); setSearchQ(""); noteRiver("");
    restoreScale();
    if (mode !== 0) m(0);
  }
  const resetAll = () => {
    W(""); setContexts(false); setPickContext(false); setSplit(false); showDetail(false);
    change(null);
    F(mode === 0 ? 1 : 0);
    if (mode === 0) setColorMode("topic");
    if (mode === 3) setPanel("network");
    request.current++;
    setLoading(false);
    setProblem(false);
    setMethod("UMAP");
    setFocusedPoint(null);
    setFocusTarget(null);
    setSearchQ("");
    setInspTab("stats");
    setZoomPct(100);
    resetCamera((v) => v + 1);
    if (mode === 1) {
      applyEvent(events[2][0]);
    } else {
      focus("");
      T("");
    }
    showRanking(false);
    R([0, quarters.length - 1]);
    B(undefined);
    S(false);
  };

  if (mode === 0) {
    const libPts = selected.filter((p) => p.shareByGroup.liberal > 0);
    const conPts = selected.filter((p) => p.shareByGroup.conservative > 0);
    const topicRows = topics
      .map((t) => {
        let l = 0,
          c = 0,
          tot = 0;
        for (const p of visible) {
          if (ids && !ids.has(p.bodyId)) continue;
          if (p.primaryTopic !== t.topic) continue;
          tot++;
          if (p.shareByGroup.liberal > 0) l++;
          if (p.shareByGroup.conservative > 0) c++;
        }
        return { t, l, c, tot };
      })
      .sort((a, b) => b.tot - a.tot);

    const qNorm = searchQ.trim().toLowerCase();
    const searchTopicHits = qNorm
      ? topics
          .filter(
            (t) =>
              t.label.toLowerCase().includes(qNorm) ||
              t.topic.toLowerCase().includes(qNorm),
          )
          .slice(0, 5)
      : [];
    const searchEventHits = qNorm
      ? events.filter(
          ([id, n]) =>
            n.toLowerCase().includes(qNorm) || id.toLowerCase().includes(qNorm),
        )
      : [];
    const searchWordHits = qNorm
      ? [...lexicalInsights.libAll, ...lexicalInsights.conAll]
          .filter((x) => x.w.toLowerCase().includes(qNorm))
          .slice(0, 5)
      : [];
    const combinedExcerpts = [...excerpts("L"), ...excerpts("C")].sort((a, b) =>
      b.date_utc.localeCompare(a.date_utc),
    );
    const scopeTitle = ids
      ? "图面自选区域"
      : event
        ? events.find((v) => v[0] === event)?.[1] ?? "重大事件"
        : topic
          ? `${topic} ${label}`
          : "全域 13 语义峰";
    const leftOpen = !(fold & 1);
    const rightOpen = !(fold & 2);

    return (
      <div className="obsStage">
        {/* 100vw × 100svh Full-Bleed Luminous Phase-Space Canvas */}
        <MapView
          key={resetView}
          method={method}
          brush={{ ids, change }}
          all={projected}
          points={shown}
          topic={topic}
          topics={topics}
          fold={fold}
          colorMode={colorMode}
          theme={theme}
          layers={obsLayers}
          onToggleLayer={toggleObsLayer}
          onZoomPct={setZoomPct}
          zoomControlRef={zoomControlRef}
          focusTarget={focusTarget}
          focusedPoint={focusedPoint}
          onPointFocus={(pt) => {
            setFocusedPoint(pt);
            if (pt) setSubLensOn(true);
          }}
          rippleBadges={eventRippleBadges}
          subLensOn={subLensOn}
          onToggleSubLens={() => setSubLensOn((v) => !v)}
          lensRef={lensRef}
          lensNode={
            subLensOn &&
            (ids || topic || event || focusedPoint) &&
            selected.length > 0 ? (
              <SubRegionLens
                lensRef={lensRef}
                title={
                  ids
                    ? "图面自选区域"
                    : event
                      ? (events.find((v) => v[0] === event)?.[1] ?? "重大事件") +
                        " · " +
                        label
                      : focusedPoint
                        ? label + " · #" + focusedPoint.bodyId
                        : label
                }
                subtitle={`匹配 ${selected.length.toLocaleString()} 篇抽样正文 · 占当前时段 ${pct(selected.length / Math.max(1, visible.length))}`}
                badgeText={
                  event && eventRippleBadges?.[0]
                    ? eventRippleBadges[0].text
                    : topic
                      ? `${topic} 局部`
                      : "局部选区"
                }
                points={selected}
                topics={topics}
                libTerms={lexicalInsights.libTerms}
                conTerms={lexicalInsights.conTerms}
                eventCTA={
                  event
                    ? {
                        label: "⚡ 进入事件前后双投影对比 →",
                        summary: `已聚焦 ${events.find((v) => v[0] === event)?.[1]} 窗口（±28 天）核心波动峰`,
                        onEnter: () => enterEventCompare(),
                      }
                    : undefined
                }
                onSelectTerm={(term) => {
                  if (!topic) {
                    const dom = selected[0]?.primaryTopic || "T06";
                    T(dom);
                  }
                  W(term);
                  swap(() => {
                    G("");
                    m(2);
                    P(2);
                  }, topic);
                }}
                onCompareWords={() => page(2)}
                onViewExcerpts={() => openExplorer(true)}
                onClose={() => {
                  setSubLensOn(false);
                  setFocusedPoint(null);
                  if (ids) change(null);
                }}
              />
            ) : null
          }
          pick={(id) => {
            const next = topic === id ? "" : id;
            select(next);
            if (next) {
              setSubLensOn(true);
              triggerFocus({ topic: next, k: 1.55 });
            } else {
              setFocusedPoint(null);
            }
          }}
        />

        {/* 1. Floating Top-Left Brand & Quick Space Switcher Capsule */}
        <div className="obsBrandIsland">
          <div className="obsBrandRow">
            <a
              href="#atlas"
              className="obsBrandOrb"
              title="返回双螺旋粒子封面页"
              aria-label="返回封面页"
            >
              RV
            </a>
            <div className="obsBrandText">
              <div className="obsBrandKicker">
                <span>OBSERVATORY</span>
                <span className="obsLiveDot" />
                <span>REAL A1–A7 DATA</span>
                <a href="#atlas" className="obsBackCover">
                  ↑ 封面
                </a>
              </div>
              <div className="obsBrandName">Reddit 政治舆情精密相空间观测台</div>
            </div>
          </div>
          <div className="obsQuickControls">
            <div className="obsSegPill" role="group" aria-label="投影算法">
              {["UMAP", "PCA"].map((name) => (
                <button
                  key={name}
                  type="button"
                  className={method === name ? "active" : ""}
                  disabled={loading && name === "PCA"}
                  onClick={() => project(name)}
                >
                  {loading && name === "PCA" ? "加载…" : name}
                </button>
              ))}
            </div>
            <div className="obsSegPill" role="group" aria-label="社区筛选">
              {(
                [
                  ["", "全阵营"],
                  ["L", "自由派"],
                  ["C", "保守派"],
                ] as const
              ).map(([gVal, txt]) => (
                <button
                  key={txt}
                  type="button"
                  data-camp={gVal} className={group === gVal ? "active" : ""}
                  onClick={() => G(gVal)}
                >
                  {txt}
                </button>
              ))}
            </div>
            {problem && <span className="obsErrTag">PCA 失败</span>}
          </div>
          <div className="obsQuickControls obsColorRow">
            <span className="obsColorLbl">色彩模式</span>
            <div className="obsSegPill obsColorSeg" role="group" aria-label="主视图色彩编码">
              {(
                [
                  ["group", "阵营蓝红"],
                  ["topic", "13主题彩图"],
                  ["sentiment", "情感"],
                ] as const
              ).map(([cKey, txt]) => (
                <button
                  key={cKey}
                  type="button"
                  className={
                    (colorMode === cKey ? "active " : "") +
                    (cKey === "topic" ? "isRainbow" : "")
                  }
                  onClick={() => setColorMode(cKey)}
                >
                  {cKey === "topic" && <span className="obsSpecDot" aria-hidden="true" />}
                  {txt}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* 2. Floating Top-Center Mode Navigation Capsule */}
        {navigation}

        {/* 3. Floating Top-Right Search, Day/Night & Immersive Actions */}
        <div className="obsTopRight">
          <div className="obsSearchBox">
            <span className="obsSearchIcon" aria-hidden="true">
              ⌕
            </span>
            <input
              type="search"
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              placeholder="检索主题 / 事件 / 差异词…"
              aria-label="检索主题、事件或差异词"
            />
            {qNorm && (
              <div className="obsSearchDrop" role="listbox">
                {searchTopicHits.map((t) => (
                  <button
                    key={t.topic}
                    type="button"
                    onClick={() => {
                      select(t.topic);
                      setSubLensOn(true);
                      triggerFocus({ topic: t.topic, k: 1.65 });
                      setSearchQ("");
                    }}
                  >
                    <span className="obsDropTag isTopic">{t.topic}</span>
                    <b>{t.label}</b>
                  </button>
                ))}
                {searchEventHits.map(([id, n]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => {
                      focus(id);
                      setInspTab("events");
                      setSearchQ("");
                    }}
                  >
                    <span className="obsDropTag isEv">⚡ 事件</span>
                    <b>{n}</b>
                  </button>
                ))}
                {searchWordHits.map((x) => (
                  <button
                    key={x.w}
                    type="button"
                    onClick={() => {
                      if (!topic) T("T06");
                      W(x.w);
                      setSearchQ("");
                      swap(() => {
                        G("");
                        m(2);
                        P(2);
                      }, topic);
                    }}
                  >
                    <span className="obsDropTag isWord">词项</span>
                    <b>{x.w}</b>
                  </button>
                ))}
                {!searchTopicHits.length &&
                  !searchEventHits.length &&
                  !searchWordHits.length && (
                    <div className="obsDropEmpty">无匹配主题、事件或词项</div>
                  )}
              </div>
            )}
          </div>
          <button
            type="button"
            className={"obsPillBtn obsThemeBtn" + (!isDark ? " isDay" : "")}
            title={isDark ? "切换至浅雾日间观测模式" : "切换至深空暗夜观测模式"}
            aria-label="切换日间/夜间观测主题"
            onClick={onToggleTheme}
          >
            {isDark ? "☀ 日间" : "☾ 夜间"}
          </button>
          {!rightOpen && (
            <button
              type="button"
              className="obsPillBtn isGlow"
              onClick={() => F(fold & ~2)}
              title="展开右侧观测面板"
            >
              观测面板
            </button>
          )}
          <button
            type="button"
            className={"obsPillBtn atlasImmersive" + (fold === 3 ? " active" : "")}
            title="一键收起/展开两侧悬浮面板 (快捷键 F)"
            onClick={() => F(fold === 3 ? 0 : 3)}
          >
            {fold === 3 ? "展开 HUD" : "沉浸 · F"}
          </button>
          <button
            type="button"
            className="obsPillBtn atlasReset" aria-keyshortcuts="R"
            title="重置全部筛选与全景视角 (R)"
            onClick={resetAll}
          >
            重置 · R
          </button>
        </div>

        {/* 4. Floating Left Translucent Camp & Topic Telemetry Island (Hovers over glowing nebula!) */}
        <aside
          className={"obsLeftTelemetry" + (leftOpen ? "" : " collapsed")}
          aria-label="阵营与主题悬浮总览"
        >
          <div className="obsLeftHead">
            <span className="obsLeftKicker">阵营与主题分布</span>
            <button
              type="button"
              className="obsCloseBtn"
              title="收起左侧悬浮卡"
              aria-label="收起左侧悬浮卡"
              onClick={() => F(fold | 1)}
            >
              ‹
            </button>
          </div>
          <div className="obsCampStrip">
            <div className="obsCampCol">
              <span className="obsCampLbl isLib">● 自由派</span>
              <strong className="isLib">{libPts.length.toLocaleString()}</strong>
            </div>
            <div className="obsCampCol isRight">
              <span className="obsCampLbl isCon">● 保守派</span>
              <strong className="isCon">{conPts.length.toLocaleString()}</strong>
            </div>
          </div>
          <div className="obsCampBar" aria-hidden="true">
            <span
              className="obsCampFillL"
              style={{
                width: `${(100 * libPts.length) / Math.max(1, libPts.length + conPts.length)}%`,
              }}
            />
            <span
              className="obsCampFillC"
              style={{
                width: `${(100 * conPts.length) / Math.max(1, libPts.length + conPts.length)}%`,
              }}
            />
          </div>
          <div className="obsSharedLine">
            <span>跨阵营共享正文</span>
            <strong className="isGold">{common.length.toLocaleString()} 篇</strong>
          </div>
          <div className="obsTopicList">
            {topicRows.map(({ t, l, c, tot }) => {
              const isAct = topic === t.topic;
              return (
                <button
                  key={t.topic}
                  type="button"
                  className={"obsTopicRow" + (isAct ? " isAct" : "")}
                  style={{"--row-tone":ink(t.topic,isDark)} as React.CSSProperties}
                  title={t.label+" · 自由派 "+l+" / 保守派 "+c+"（共享计入两侧）"}
                  aria-pressed={isAct}
                  onClick={() => {
                    const next = isAct ? "" : t.topic;
                    select(next);
                    if (next) {
                      setSubLensOn(true);
                      triggerFocus({ topic: next, k: 1.6 });
                    } else {
                      restoreScale();
                    }
                  }}
                >
                  <div className="obsTopicTop">
                    <span className="obsTopicName">
                      <em
                        className="obsTopicDot"
                        style={{ background: ink(t.topic, isDark) }}
                      />
                      {t.label}
                    </span>
                    <b>{tot.toLocaleString()}</b>
                  </div>
                  <div className="obsTopicDualBar" aria-hidden="true">
                    <span
                      className="isLib"
                      style={{ width: `${(100 * l) / Math.max(1,l+c)}%` }}
                    />
                    <span
                      className="isCon"
                      style={{ width: `${(100 * c) / Math.max(1,l+c)}%` }}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </aside>

        {!leftOpen && (
          <button
            type="button"
            className="obsLeftPeek"
            title="展开左侧阵营与主题分布悬浮卡"
            onClick={() => F(fold & ~1)}
          >
            阵营 ›
          </button>
        )}

        {/* 5. Floating Right Observatory Inspector Glass Island */}
        <ObservatoryInspector
          open={rightOpen}
          onClose={() => F(fold | 2)}
          scopeTitle={scopeTitle}
          selectedPoints={selected}
          totalVisible={visible.length}
          topic={topic}
          topics={topics}
          event={event}
          events={events}
          windows={windows}
          topicChanges={topic_changes}
          libTerms={lexicalInsights.libAll}
          conTerms={lexicalInsights.conAll}
          excerpts={combinedExcerpts}
          highlightSet={lexicalInsights.allSet}
          colorMode={colorMode}
          onColorMode={setColorMode}
          layers={obsLayers}
          onToggleLayer={toggleObsLayer}
          activeTab={inspTab}
          onTab={setInspTab}
          onSelectTerm={(term) => {
            if (!topic) {
              const dom = selected[0]?.primaryTopic || "T06";
              T(dom);
            }
            W(term);
            swap(() => {
              G("");
              m(2);
              P(2);
            }, topic);
          }}
          onSelectEvent={(evId) => focus(evId)}
          onEnterEventCompare={(evId) => enterEventCompare(evId)}
          onLocateExcerpt={(row) => {
            const hit =
              points.find((p) => p.bodyHash && p.bodyHash === row.body_hash) || null;
            const tId =
              hit?.primaryTopic || row.topics?.split(" ").find(Boolean) || topic || "T06";
            T(tId);
            setFocusedPoint(hit);
            setSubLensOn(true);
            if (hit) {
              triggerFocus({ bodyId: hit.bodyId, x: hit.x, y: hit.y, topic: tId, k: 2.15 });
            } else {
              triggerFocus({ topic: tId, k: 1.75 });
            }
          }}
          onOpenWords={() => page(2)}
          onOpenExplorer={() => openExplorer(true)}
        />

        {/* 6. Floating Bottom Capsule Timeline Dock + Expandable Floating ThemeRiver Drawer */}
        <ObservatoryTimelineDock
          quarters={quarters}
          topics={topics}
          range={[range[0], range[1]]}
          onRange={(nextR) => R(nextR)}
          share={share}
          onToggleShare={() => S((v) => !v)}
          topic={topic}
          onSelectTopic={(tId) => {
            select(tId);
            if (tId) {
              setSubLensOn(true);
              triggerFocus({ topic: tId, k: 1.55 });
            } else {
              restoreScale();
            }
          }}
          event={event}
          events={events}
          onToggleEventOff={fullProjection}
          onFocusEvent={(evId) => {
            focus(evId);
            if (evId) setInspTab("events");
          }}
          zoomPct={zoomPct}
          onZoom={(factor) => zoomControlRef.current(factor)}
          colors={isDark ? colors : dayColors}
          inspectorOpen={rightOpen}
        />
      </div>
    );
  }

  return (
    <>
      <div className="fusionHeader">
        <a href="#atlas" className="fusionHome"><span className="obsBrandOrb">RV</span>政治社区观察 ↑</a>
        {navigation}
        <div className="figureActions">
          {mode!==4 && <>
            <button disabled={!canUndo} onClick={undoFilters} title="撤销本板块上一次筛选">↶ 撤销</button>
            {!(mode===3 && panel==="topics") && <button className="atlasImmersive" onClick={()=>F(fold===3?0:3)}>{fold===3?"展开":"沉浸"} · F</button>}
          </>}
        <button
          type="button"
          className="obsPillBtn obsThemeBtn"
          onClick={onToggleTheme}
          title={isDark ? "切换至浅雾日间模式" : "切换至深空暗夜模式"}
          aria-label="切换日间/夜间主题"
        >
          {isDark ? "☀ 日间" : "☾ 夜间"}
        </button>
        </div>
      </div>
      {mode === 4 ? (
        <EvidenceSpace
          rails={grips}
          folded={fold}
          scope={explorerVisit.linked ? {
            low, high, topic, word, group,
            source: explorerVisit.from === 2 ? "用词与情感" : "全局投影",
            limited: !!event || range[0] !== 0 || range[1] !== quarters.length - 1,
          } : undefined}
        />
      ) : (
        <>
          <header>
            <select aria-label="重大事件" value={event} onChange={(e) => focus(e.target.value)}>
              {!event && (
                <option value="" hidden disabled>
                  {range[0] === 0 && range[1] === quarters.length - 1 ? "全部时段" : "自选时段"}
                </option>
              )}
              {events.map(([id, n]) => (
                <option key={id} value={id}>
                  {n}
                </option>
              ))}
            </select>
            {mode !== 1 && event && (
              <button type="button" title="清除事件筛选，恢复原时间范围"
                aria-label="清除事件筛选" onClick={() => focus("")}>×</button>
            )}
            <select title={mode===2?"A6 有效摘录 · 自由派 / 保守派":undefined} value={topic} onChange={(e) => select(e.target.value)}>
              <option value="">全部主题{suffix("")}</option>
              {topics.map((t) => (
                <option key={t.topic} value={t.topic}>
                  {t.label}{suffix(t.topic)}
                </option>
              ))}
            </select>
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
                  {v} <small title="主题有效篇数 · 自由派 / 保守派">{phaseCounts[i]}</small>
                </button>
              ))}
            <button className="atlasReset" aria-keyshortcuts="R" onClick={resetAll}>重置 · R</button>
          </header>
          <main className={"atlasRails fold" + fold}>
            {side("L")}
            {(mode !== 3 || panel === "network") && grips}
            <article key={mode} className={"study" + mode}>
              <div className="research">
                <b>{mode === 2 ? "01" : mode === 1 ? "02" : "03"}</b>
                <strong>
                  {mode === 2
                    ? "同一话题下，两组分享的新闻用词和情感有何差异？"
                    : mode === 1
                      ? "重大事件前后，两组的话题占比和分享活跃度如何变化？"
                      : "社区关系与跨倾向讨论"}
                </strong>
                {((mode===2 && !detail && !(contexts && word)) || (mode===1 && !ranking) || (mode===3 && panel==="network")) &&
                  <FigureDownload dark={isDark} title={mode===3?"2024 · 社区共同参与（非直接回复）":label+" · "+low+" 至 "+new Date(Date.parse(high)-86400000).toISOString().slice(0,10)+(mode===1?" · "+method:" · A6 自由派 / 保守派 "+suffix(topic))}/>}
                {mode === 2 && (
                  <button onClick={() => openExplorer(true)}>核对摘录 →</button>
                )}
                {mode === 1 && (
                  <div className="researchBtns">
                    <button
                      onClick={() => {
                        swap(() => m(0), "");
                        if (topic) {
                          window.setTimeout(
                            () => triggerFocus({ topic, k: 1.55 }),
                            80,
                          );
                        }
                      }}
                    >
                      ← 返回全域聚焦
                    </button>
                    <button onClick={() => showRanking(!ranking)}>
                      {ranking ? "返回双投影" : "13 个主题变化"}
                    </button>
                  </div>
                )}
              </div>
              {mode === 1 ? (
                <>
                  <div>
                    <strong>
                      事件前后 · 同坐标{" "}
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
                          style={{ color: g === "L" ? "var(--camp-l, #70b5ff)" : "var(--camp-c, #ff8174)" }}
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
                  {ranking ? (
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
                    <Replay
                      key={event + topic + ":" + resetView}
                      method={method}
                      all={projected}
                      wins={wins}
                      visible={shown}
                      topic={topic}
                      topics={topics}
                      pick={(id) => select(topic === id ? "" : id)}
                      theme={theme}
                    />
                  )}
                </>
              ) : mode === 2 ? (
                <>
                  <div className="switcher">
                    <b>{label}</b>{" "}
                    <button
                      className={!detail ? "on" : ""}
                      onClick={() => {setContexts(false);setPickContext(false);showDetail(false)}}
                    >
                      平行词云
                    </button>{" "}
                    <button
                      className={detail ? "on" : ""}
                      onClick={() => {setPickContext(false); setContexts(false); showDetail(true)}}
                    >
                      用词差异
                    </button>
                    {!detail && (
                      <button
                        aria-pressed={contexts || pickContext}
                        title="KWIC · 查看关键词在两组摘录中的前后文"
                        className={contexts || pickContext ? "on" : ""}
                        onClick={() => {
                          if (word) setContexts(!contexts);
                          else { setSplit(true); setPickContext(!pickContext); }
                        }}
                      >
                        {contexts ? "返回词云" : pickContext ? "取消选词" : "查看关键词语境"}
                      </button>
                    )}
                    {!detail && !contexts && (split || word) && (
                      <button
                        role="switch" aria-checked={autoHighlight} aria-label="摘录自动高亮"
                        className={autoHighlight ? "hlToggle on" : "hlToggle"}
                        title="在下方新闻摘录中自动高亮各阵营高区分度特征词（点击高亮词可联动词云）"
                        onClick={() => setAutoHighlight((v) => !v)}
                      >
                        摘录高亮 {autoHighlight ? "开" : "关"}
                      </button>
                    )}
                    {word && <button onClick={() => W("")}>{word} ×</button>}
                  </div>
                  <small>
                    {pickContext && <b className="pickHint" role="status">点击词云中的词查看上下文</b>}
                    {weakest<10 && <b className="sampleAlert">{weakest?"不足 10 篇 · 仅供举例":"缺少样本 · 无法对比"}</b>}
                    {word && <span> 关键词命中 {hits.join(" / ")} 篇 · 主题共 {sizes(topic).join(" / ")} 篇 </span>}
                    {!word && core && phase===2 && automatic===event+":"+topic ?
                      <span role="status">原主题一侧无摘录，已切换至{label}{suffix(topic)}
                        <button className="sampleAction" onClick={()=>select(core)}>恢复{topics.find(t=>t.topic===core)?.label}{suffix(core)}</button>
                      </span> : suggestion && <button className="sampleAction" onClick={()=>select(suggestion.topic)}>
                      推荐 · {suggestion.label}{suffix(suggestion.topic)}
                    </button>}
                    {weakest<10 && (event || range[0] || range[1]!==quarters.length-1) ?
                      <button className="sampleAction" onClick={()=>{focus("");R([0,quarters.length-1]);W("");}}>查看全期</button> : null}
                    A6 有效摘录 · 组内去重 · 自由派 / 保守派 · 情感仅指新闻文本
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
                    <div className={"asplit clouds"+(contexts && word?"":" withStage")}>
                      {!(contexts && word) && <CloudStage split={split} setSplit={v=>{setSplit(v);setPickContext(false)}} theme={theme} a={excerpts("L")} b={excerpts("C")} word={word} choose={term=>{
                        W(term);
                        if (pickContext && term) { setPickContext(false); setContexts(true); }
                      }} />}
                      {(["L", "C"] as const).map((g) => (
                        <section
                          key={g}
                          style={{ color: g === "L" ? "var(--camp-l, #70b5ff)" : "var(--camp-c, #ff8174)" }}
                        >
                          {contexts && word && <b>{g === "L" ? "自由派" : "保守派"} · 摘录样本</b>}
                          <Words
                            key={word + low + high + topic}
                            group={g}
                            contexts={contexts}
                            close={() => setContexts(false)}
                            rows={excerpts(g)}
                            word={word}
                            choose={W}
                            autoHighlight={autoHighlight}
                            accentTerms={
                              g === "L"
                                ? lexicalInsights.libSet
                                : lexicalInsights.conSet
                            }
                            topics={topics}
                            onLocatePeak={locateFromExcerpt}
                          />
                        </section>
                      ))}
                    </div>
                  )}
                </>
              ) : (
                <>
                  <div className="networkModes">
                    {(["network","topics"] as const).map((id,i) =>
                      <button key={id} aria-pressed={panel === id}
                        className={panel === id ? "on" : ""}
                        onClick={() => setPanel(id)}>
                        {["社区网络","跨阵营话题"][i]}
                      </button>)}
                  </div>
                  {panel === "topics" ? <AtlasCrossParticipation /> : (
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
                  onClick={() => {
                    if (event !== id) focus(id);
                    else if (mode===1) swap(fullProjection);
                    else {focus("");select("");R([0,quarters.length-1]);setSplit(false);setContexts(false);showDetail(false);}
                  }}
                >
                  {n}
                </button>
              ))}
              　<small>{mode===1 ? riverNote || "拖选季度定位事件 · 前后各 28 天 · 点击色带筛主题" : "全局背景 · 拖选季度联动主图与摘录，点击色带筛主题"}</small>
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
                if (mode===1) {
                  const lo=date(Math.min(a,b)), hi=date(Math.max(a,b)+1);
                  const mid=(Date.parse(lo)+Date.parse(hi))/2;
                  const candidates=events.filter(([id])=>id>=lo && id<hi)
                    .sort(([a],[b])=>Math.abs(Date.parse(a)-mid)-Math.abs(Date.parse(b)-mid));
                  if (!candidates.length) noteRiver("所选季度没有重大事件，保留当前对比");
                  else {
                    const [id,name]=candidates[0];
                    if(id!==event) applyEvent(id);
                    noteRiver((candidates.length>1?"已选区间中心最近事件 · ":"已定位 · ")+name+" · 前后各 28 天");
                  }
                  return;
                }
                R([Math.min(a, b), Math.max(a, b)]);
                E("");
                P(2);
                W("");

              }}
            >
              {topics.map((t, j) => {
                const before = y;
                y = y.map((v, i) => v + weights[j][i] * scale);
                return (
                  <polygon
                    key={t.topic}
                    data-id={t.topic}
                    fill={(isDark ? colors : dayColors)[j]}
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
                    <text
                      key={v}
                      x={x(i)}
                      y="111"
                      fill="var(--river-tick, #adc1d9)"
                      fontSize="11"
                    >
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
                    fill="var(--river-brush, #63f5de)"
                    fillOpacity=".09"
                    stroke="var(--river-brush, #63f5de)"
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
