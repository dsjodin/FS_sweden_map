// Geometrin bakom varningarna (warnings.ts): byggnader på vägar, vid diken, i vatten, utanför kartan
// eller ovanpå varandra, och maskiner i vatten eller utanför kartan. Bara rena funktioner, så att de går
// att testa utan editorn (test/warngeo.test.ts).
import { bboxOf, corners, inside, nearestOnSegment, overlaps } from './geo';
import type { Pt } from './types';

export type Box = [number, number, number, number];
export interface Rect { x: number; y: number; w: number; l: number; rot: number }
/** En kort sträcka av en väg eller ett dike med halva bredden (r) och vad den är. */
export interface Segment { a: Pt; b: Pt; r: number; what: string; box: Box }
export interface Area { p: Pt[]; box: Box }

export const segDist = (p: Pt, a: Pt, b: Pt) => nearestOnSegment(p, a, b).d;

/** Sträckorna ab och cd korsar varandra. */
export function crosses(a: Pt, b: Pt, c: Pt, d: Pt): boolean {
  const o = (p: Pt, q: Pt, r: Pt) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
  return o(a, b, c) !== o(a, b, d) && o(c, d, a) !== o(c, d, b);
}
const edges = (poly: Pt[]): [Pt, Pt][] => poly.map((p, i) => [p, poly[(i + 1) % poly.length]]);

/** Sträckan ab ligger inne i polygonen eller närmare än r meter. */
export function segNearPoly(a: Pt, b: Pt, poly: Pt[], r: number): boolean {
  if (inside(a, poly) || inside(b, poly)) return true;
  return edges(poly).some(([c, d]) => crosses(a, b, c, d)
    || Math.min(segDist(a, c, d), segDist(b, c, d), segDist(c, a, b), segDist(d, a, b)) < r);
}
export function polysMeet(p: Pt[], q: Pt[]): boolean {
  return p.some(v => inside(v, q)) || q.some(v => inside(v, p))
    || edges(p).some(([a, b]) => edges(q).some(([c, d]) => crosses(a, b, c, d)));
}

/** En linje som sträckor, utom de vars mitt ligger i någon av ytorna i skip (till exempel "sudda vägar"). */
export function segmentsOf(pts: Pt[], r: number, what: string, skip: Pt[][] = []): Segment[] {
  const out: Segment[] = [];
  for (let i = 0; i + 1 < pts.length; i++) {
    const a = pts[i], b = pts[i + 1];
    if (skip.some(s => inside([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], s))) continue;
    out.push({ a, b, r, what, box: bboxOf([a, b], r) });
  }
  return out;
}
export const area = (p: Pt[]): Area => ({ p, box: bboxOf(p) });

/** Rektangeln 0,3 m mindre åt alla håll, så att byggnader vägg i vägg inte räknas som ovanpå varandra. */
export const shrunk = (r: Rect): Pt[] => corners({ ...r, w: Math.max(r.w - 0.6, 0.2), l: Math.max(r.l - 0.6, 0.2) });
/** Ringen som visas runt ett objekt med en varning. */
export const ring = (r: Rect): Pt[] => corners({ ...r, w: r.w + 3, l: r.l + 3 });

export interface Other { name: string; poly: Pt[]; box: Box; key: unknown }

/** Vad som är fel med rektangeln: utanför kartan (half), på vägar och diken, i vatten, ovanpå något annat. */
export function problems(rect: Rect, half: number, segs: Segment[], water: Area[], others: Other[] = [], self?: unknown): string[] {
  const poly = corners(rect), box = bboxOf(poly) as Box, why: string[] = [];
  if (poly.some(([x, y]) => Math.abs(x) > half || Math.abs(y) > half)) why.push('utanför kartan');
  const hits = new Set<string>();
  for (const s of segs) if (!hits.has(s.what) && overlaps(box, s.box) && segNearPoly(s.a, s.b, poly, s.r)) hits.add(s.what);
  why.push(...hits);
  if (water.some(w => overlaps(box, w.box) && polysMeet(poly, w.p))) why.push('i vatten');
  const o = others.find(o => o.key !== self && overlaps(box, o.box) && polysMeet(poly, o.poly));
  if (o) why.push('ovanpå ' + o.name);
  return why;
}
