// Geometrin i byggeditorn. Samma uträkningar som bygget gör i Python (scripts/drawings.py), så att
// det som ritas här blir likadant i spelet: curve() = drawings.spline(), treesOf() = drawings.planted().
// Testerna i test/geo.test.ts jämför med Python.
import type { Building, CatalogItem, Drawing, Placed, Pt, Start, TreeType } from './types';

export const CONIFERS = /^(spruce|pinus|lodgepole)/;

/** Kardinal-spline genom styrpunkterna, var 2:e meter (kurva 0 = raka linjer, 1 = Catmull-Rom). */
export function curve(points: Pt[], kurva = 0): Pt[] {
  const k = Math.max(0, Math.min(1, +kurva || 0)), P = points, n = P.length;
  if (!k || n < 3) return P.map(p => [p[0], p[1]]);
  const m = P.map((_, i) => {
    const a = P[Math.max(i - 1, 0)], b = P[Math.min(i + 1, n - 1)], f = i === 0 || i === n - 1 ? k : k / 2;
    return [f * (b[0] - a[0]), f * (b[1] - a[1])];
  });
  const out: Pt[] = [[P[0][0], P[0][1]]];
  for (let i = 0; i < n - 1; i++) {
    const steps = Math.max(2, Math.ceil(Math.hypot(P[i + 1][0] - P[i][0], P[i + 1][1] - P[i][1]) / 2));
    for (let j = 1; j <= steps; j++) {
      const t = j / steps, t2 = t * t, t3 = t2 * t;
      const h00 = 2 * t3 - 3 * t2 + 1, h10 = t3 - 2 * t2 + t, h01 = -2 * t3 + 3 * t2, h11 = t3 - t2;
      out.push([0, 1].map(c => h00 * P[i][c] + h10 * m[i][c] + h01 * P[i + 1][c] + h11 * m[i + 1][c]) as Pt);
    }
  }
  return out;
}

/** Parallell linje d meter till vänster (negativt: höger). */
export function offsetLine(pts: Pt[], d: number): Pt[] {
  return pts.map((p, i) => {
    const a = pts[Math.max(i - 1, 0)], b = pts[Math.min(i + 1, pts.length - 1)];
    const tx = b[0] - a[0], ty = b[1] - a[1], len = Math.hypot(tx, ty) || 1;
    return [p[0] - ty / len * d, p[1] + tx / len * d];
  });
}

/** Slumpgenerator som ger samma tal som drawings.mulberry32() i Python. */
export function mulberry32(seed: number): () => number {
  let a = seed;
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function lineLength(pts: Pt[]): number {
  let l = 0;
  for (let i = 0; i < pts.length - 1; i++) l += Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]);
  return l;
}

/** Punkten s meter längs linjen. */
export function pointAt(pts: Pt[], s: number): Pt {
  for (let i = 0; i < pts.length - 1; i++) {
    const l = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]);
    if (s <= l || i === pts.length - 2) {
      const t = l ? Math.max(0, Math.min(1, s / l)) : 0;
      return [pts[i][0] + t * (pts[i + 1][0] - pts[i][0]), pts[i][1] + t * (pts[i + 1][1] - pts[i][1])];
    }
    s -= l;
  }
  return pts[0];
}

/** Punkt i polygon (strålmetoden). */
export function inside(pt: Pt, poly: Pt[]): boolean {
  let c = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < ((xj - xi) * (pt[1] - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}

/** Närmaste punkt på sträckan a-b och avståndet dit. */
export function nearestOnSegment(p: Pt, a: Pt, b: Pt): { q: Pt; d: number } {
  const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2));
  const q: Pt = [a[0] + t * dx, a[1] + t * dy];
  return { q, d: Math.hypot(q[0] - p[0], q[1] - p[1]) };
}

/** Avståndet från en punkt till en linje (öppen) eller polygonens kant (closed). */
export function distToLine(p: Pt, pts: Pt[], closed = false): number {
  let best = Infinity;
  const n = pts.length;
  for (let i = 0; i < (closed ? n : n - 1); i++) best = Math.min(best, nearestOnSegment(p, pts[i], pts[(i + 1) % n]).d);
  return best;
}

export function bboxOf(pts: Pt[], pad = 0): [number, number, number, number] {
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  return [Math.min(...xs) - pad, Math.min(...ys) - pad, Math.max(...xs) + pad, Math.max(...ys) + pad];
}
export const overlaps = (a: number[], b: number[]) => a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3];

/** Träden i en trädrad eller plantering: [x, y, storlek]. Samma uträkning som drawings.planted(). */
export function treesOf(d: Drawing, treeTypes: TreeType[]): [number, number, string][] {
  const rnd = mulberry32(d.seed || 1), gap = Math.max(2, +(d.avstand ?? 0) || 8);
  const jit = Math.max(0, Math.min(1, +(d.jitter ?? 0) || 0)) * gap * 0.4;
  let stages = d.blandad ? treeTypes.filter(t => t.art === d.art).map(t => t.stage) : [d.type!];
  if (!stages.length) stages = [d.type!];
  const pick = stages.length > 1 ? () => stages[Math.min(Math.floor(rnd() * stages.length), stages.length - 1)] : () => stages[0];
  const out: [number, number, string][] = [], pts = d.points || [];
  if (d.kind === 'trädrad' && pts.length >= 2) {
    const len = lineLength(pts), off = +(d.forskjutning ?? 0) || 0, sides = +(d.sidor ?? 1) === 2 ? [off, -off] : [off];
    for (let s = gap / 2; s <= len; s += gap) {
      const p = pointAt(pts, Math.max(s - 0.5, 0)), q = pointAt(pts, Math.min(s + 0.5, len)), c = pointAt(pts, s);
      const tx = q[0] - p[0], ty = q[1] - p[1], ln = Math.hypot(tx, ty) || 1;
      for (const o of sides) {
        const jx = (rnd() * 2 - 1) * jit, jy = (rnd() * 2 - 1) * jit;
        out.push([c[0] - (ty / ln) * o + jx, c[1] + (tx / ln) * o + jy, pick()]);
      }
    }
  } else if (d.kind === 'plantering' && pts.length >= 3) {
    const [minx, miny, maxx, maxy] = bboxOf(pts), kant = +(d.kant ?? 0) || 0;
    for (let y = miny + gap / 2; y < maxy && out.length < 5000; y += gap)
      for (let x = minx + gap / 2; x < maxx && out.length < 5000; x += gap) {
        const jx = (rnd() * 2 - 1) * jit, jy = (rnd() * 2 - 1) * jit, st = pick(), p: Pt = [x + jx, y + jy];
        if (inside(p, pts) && (!kant || distToLine(p, pts, true) > kant)) out.push([p[0], p[1], st]);
      }
  }
  return out;
}

/** Trädets radie i meter efter storleken (stage01 … stage06). */
/** Ett träds vridning i grader (spelets y-vridning) ur läget i meter från kartans mitt, avrundat till 0,1 m.
 *  Samma formel som bygget (fs25_objects.tree_turn), så att träden står likadant i 3D-vyn och i spelet. */
export function treeTurn(x: number, y: number): number {
  const r = (v: number) => Math.round(v * 10) / 10;
  return ((Math.sin(r(x) * 12.9898 + r(y) * 78.233) * 43758.5453) % 1) * 360;
}

export function treeRadius(stage: string): number {
  const m = /stage0*(\d+)/.exec(stage || '');
  return 1.5 + (m ? +m[1] : 3) * 0.9;
}

/** Hörnen för en rektangel med spelets y-rotation: lokal x (bredd) pekar rot grader moturs från öster. */
export function corners(p: { x: number; y: number; w: number; l: number; rot: number }): Pt[] {
  const r = (p.rot * Math.PI) / 180, ux = [Math.cos(r), Math.sin(r)], uz = [Math.sin(r), -Math.cos(r)];
  return [[1, 1], [1, -1], [-1, -1], [-1, 1]].map(([a, b]) =>
    [p.x + (ux[0] * a * p.w) / 2 + (uz[0] * b * p.l) / 2, p.y + (ux[1] * a * p.w) / 2 + (uz[1] * b * p.l) / 2] as Pt);
}

/** Gårdsplanens hörn (bredden längs vridningen, som build_map.Site). */
export function farmCorners(s: Start, x: number, y: number): Pt[] {
  const r = (s.vridning * Math.PI) / 180, w = s.bredd / 2, l = s.langd / 2;
  return [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([a, b]) =>
    [x + a * w * Math.cos(r) - b * l * Math.sin(r), y + a * w * Math.sin(r) + b * l * Math.cos(r)] as Pt);
}

/** Avvikelse i meter mellan en kontur och en moddbyggnad (lägre = bättre). */
export function fit(b: Building, c: CatalogItem): number {
  const a1 = Math.max(c.width, c.length), a2 = Math.min(c.width, c.length);
  return Math.abs(a1 - b.length) + Math.abs(a2 - b.width);
}

/** Modellens längsta sida längs konturens långsida. */
export function startRot(b: Pick<Building, 'angle'>, c: Pick<CatalogItem, 'width' | 'length'>): number {
  return ((((c.length >= c.width ? b.angle + 90 : b.angle) + 540) % 360) - 180);
}

export function placeOnContour(b: Building, c: CatalogItem): Placed {
  return { ref: b.id, file: c.path, mod: c.mod, name: c.name, thumb: c.thumb, w: c.width, l: c.length,
           x: b.cx, y: b.cy, rot: startRot(b, c) };
}

export const wrap180 = (a: number) => ((((a + 540) % 360) + 360) % 360) - 180;

/** Två linjer som en: de ändar som ligger närmast varandra fogas ihop (linjerna vänds vid behov), och glappet
 *  mellan dem blir en rak bit. Ändar närmare än 0,5 m räknas som samma punkt. gap är glappet i meter. */
export function joinLines(a: Pt[], b: Pt[]): { pts: Pt[]; gap: number } {
  const d = (p: Pt, q: Pt) => Math.hypot(p[0] - q[0], p[1] - q[1]);
  const A = a.length - 1, B = b.length - 1;
  const ways: [number, () => Pt[]][] = [
    [d(a[A], b[0]), () => [...a, ...b]],                              // a, sedan b
    [d(a[A], b[B]), () => [...a, ...[...b].reverse()]],               // a, sedan b baklänges
    [d(a[0], b[B]), () => [...b, ...a]],                              // b, sedan a
    [d(a[0], b[0]), () => [...[...a].reverse(), ...b]],               // a baklänges, sedan b
  ];
  const [gap, make] = ways.reduce((best, w) => (w[0] < best[0] ? w : best));
  const pts = make().map(p => [p[0], p[1]] as Pt);
  const out = pts.filter((p, i) => i === 0 || d(p, pts[i - 1]) >= 0.5);
  return { pts: out, gap: Math.round(gap * 10) / 10 };
}
