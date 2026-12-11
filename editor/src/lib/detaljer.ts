// Staket och dekorationer (läget Detaljer): var modellerna står. Samma uträkning som scripts/detaljer.py, så att
// 2D-kartan, 3D-vyn och bygget lägger ut dem likadant (test/detaljer.test.ts jämför med Python).
import { api } from './api';
import { corners } from './geo';
import type { DetailModel, Drawing, Pt } from './types';

export const SECTION = 2.5;          // m, sektionens längd när modellens mått saknas
export const MIN_SECTION = 0.2;      // m, kortaste sektion och avstånd
export const PART_SEP = '#';
export const DECORATION: [number, number, number] = [1, 1, 1];   // m, en dekoration utan mått

/** En modell i kartan (detaljer._instance): x, y i meter från mitten, rot spelets y-vridning (grader), skala i
 *  modellens ram, mitt (x, z) i modellens ram som flyttas till punkten, alfa vrider en sektion som går längs z,
 *  ends: bitens ändar när sektionen lutar med marken. */
export interface DetailInstance {
  ref: string; x: number; y: number; rot: number; skala: [number, number, number]; mitt: [number, number];
  alfa: number; ends: [Pt, Pt] | null; lyft: number;
}

export const isDetail = (d: Drawing) => d.kind === 'staket' || d.kind === 'dekoration';
export const modelRef = (m: DetailModel) => m.fil + (m.nod ? PART_SEP + m.nod : '');

function size(m: DetailModel): { s: [number, number, number]; c: [number, number, number] } {
  const s = (m.matt || [SECTION, 1, 0.2]).map(v => Math.max(+v, 0)) as [number, number, number];
  const c = (m.mitt || [0, 0, 0]).map(v => +v) as [number, number, number];
  return { s, c };
}
export const alongZ = (m: DetailModel) => { const { s } = size(m); return s[2] > s[0]; };
export const sectionLength = (m: DetailModel) => { const { s } = size(m); return Math.max(alongZ(m) ? s[2] : s[0], MIN_SECTION); };
const num = (v: unknown, def: number) => (v === null || v === undefined || Number.isNaN(+v) ? def : +v);

function inst(ref: string, x: number, y: number, rot: number, skala: number[], mitt: [number, number] = [0, 0], alfa = 0,
              ends: [Pt, Pt] | null = null, lyft = 0): DetailInstance {
  return { ref, x, y, rot, skala: skala.slice(0, 3) as [number, number, number], mitt, alfa, ends, lyft };
}

/** Sektionerna och skarvarna (där stolparna står, med linjens riktning i grader) för ett staket. */
export function fencePlan(d: Drawing): { sections: DetailInstance[]; joints: [Pt, number][] } {
  const m = d.modell, pts = d.points || [];
  if (d.kind !== 'staket' || !m?.fil || pts.length < 2) return { sections: [], joints: [] };
  const scale = (d.skala || [1, 1, 1]).map(v => num(v, 1)), turn = num(d.vridning, 0), lyft = num(d.lyft, 0);
  const { c } = size(m), z = alongZ(m), k = z ? 2 : 0, own = sectionLength(m);
  const gap = Math.max(num(d.avstand, own * scale[k]), MIN_SECTION), stretch = d.strack !== false;
  const sections: DetailInstance[] = [], joints: [Pt, number][] = [], ref = modelRef(m);
  for (let j = 0; j + 1 < pts.length; j++) {
    const [ax, ay] = pts[j], [bx, by] = pts[j + 1], length = Math.hypot(bx - ax, by - ay);
    if (length < 1e-6) continue;
    const ux = (bx - ax) / length, uy = (by - ay) / length, theta = (Math.atan2(uy, ux) * 180) / Math.PI;
    const n = Math.max(1, Math.round(length / gap)), step = length / n, sc = [...scale];
    if (stretch) sc[k] = step / own;
    for (let i = 0; i < n; i++) {
      const a: Pt = [ax + ux * i * step, ay + uy * i * step], b: Pt = [ax + ux * (i + 1) * step, ay + uy * (i + 1) * step];
      sections.push(inst(ref, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, theta + turn, sc, [c[0], c[2]], z ? 90 : 0,
                         d.luta ? [a, b] : null, lyft));
      joints.push([a, theta]);
    }
    joints.push([[bx, by], theta]);
  }
  const seen = new Set<string>(), uniq: [Pt, number][] = [];
  for (const [p, t] of joints) {
    const key = `${Math.round(p[0] * 100)},${Math.round(p[1] * 100)}`;
    if (!seen.has(key)) { seen.add(key); uniq.push([p, t]); }
  }
  return { sections, joints: uniq };
}

/** Modellerna för en ritning (staket eller dekoration), som detaljer.layout. */
export function layout(d: Drawing): DetailInstance[] {
  const m = d.modell, pts = d.points || [];
  if (!m?.fil || !pts.length) return [];
  const scale = (d.skala || [1, 1, 1]).map(v => num(v, 1)), turn = num(d.vridning, 0), lyft = num(d.lyft, 0);
  if (d.kind === 'dekoration') return [inst(modelRef(m), pts[0][0], pts[0][1], turn, scale, [0, 0], 0, null, lyft)];
  const { sections, joints } = fencePlan(d), p = d.stolpe;
  if (!p?.fil) return sections;
  const { c } = size(p), turnP = turn;
  return sections.concat(joints.map(([[x, y], t]) => inst(modelRef(p), x, y, t + turnP, [1, 1, 1], [c[0], c[2]], 0, null, lyft)));
}

export function allDetails(drawings: Drawing[]): DetailInstance[] {
  return drawings.filter(isDetail).flatMap(layout);
}

/** En dekorations fotavtryck i kartan (modellens utbredning, vriden och skalad). */
export function decorationCorners(d: Drawing): Pt[] | null {
  if (d.kind !== 'dekoration' || !d.points?.length) return null;
  const { s, c } = d.modell?.matt ? size(d.modell) : { s: DECORATION, c: [0, 0, 0] };   // utan mått: 1 × 1 m
  const [sx, , sz] = (d.skala || [1, 1, 1]).map(v => num(v, 1));
  const rot = num(d.vridning, 0), r = (rot * Math.PI) / 180, ux: Pt = [Math.cos(r), Math.sin(r)], uz: Pt = [Math.sin(r), -Math.cos(r)];
  const [x, y] = d.points[0], cx = c[0] * sx, cz = c[2] * sz;
  return corners({ x: x + ux[0] * cx + uz[0] * cz, y: y + ux[1] * cx + uz[1] * cz, w: Math.max(s[0] * sx, 0.3), l: Math.max(s[2] * sz, 0.3), rot });
}

/** Modellens mått (bbox) ur servern, för att spara dem i ritningen när modellen väljs. */
export async function measure(m: DetailModel): Promise<DetailModel> {
  try {
    const r = await api.model(modelRef(m));
    if (r.ok && r.bbox) {
      const [lo, hi] = r.bbox, r3 = (v: number) => Math.round(v * 1000) / 1000;
      return { ...m, matt: [0, 1, 2].map(i => r3(hi[i] - lo[i])) as [number, number, number],
               mitt: [0, 1, 2].map(i => r3((hi[i] + lo[i]) / 2)) as [number, number, number] };
    }
  } catch { /* utan mått: standardvärden (SECTION) */ }
  return m;
}
