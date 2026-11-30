// Varningarna för byggnader och maskiner, med editorns data (warngeo.ts har geometrin). Vägarna och vattnet
// kommer från senaste bygget (vagar.json, vatten.json) minus det som tagits över av ritningar, plus de ritade
// vägarna och vattnet. Före första bygget används kartdatan (byggeditor.land_shapes).
import { isWaterLine, replacedIds } from './actions';
import { bboxOf } from './geo';
import { sgInfo, sgPose, isRemoved, placements } from './sparfil';
import { editor } from './state.svelte';
import type { Placed, Pt } from './types';
import { allVehicles, pose, vehInfo } from './vehicles';
import { area, problems, ring, segmentsOf, shrunk, type Area, type Other, type Rect, type Segment } from './warngeo';

export interface Warning { kind: 'bygg' | 'fordon'; name: string; why: string[]; ring: Pt[]; placed?: Placed; vehicle?: string }

const CLEARS_ROADS = new Set(['gräs', 'åker', 'skog', 'sudda vägar']);   // som drawings.CLEARS_ROADS
const NO_BUILD_WATER = 2.5;     // m på var sida om diken och bäckar (build_map.NO_BUILD_WATER)

let obstacleCache: { key: string; segs: Segment[]; water: Area[] } | null = null;
function obstacles(): { segs: Segment[]; water: Area[] } {
  const d = editor.data!, drawings = editor.drawings.filter(x => x.kind !== 'träd');
  const key = JSON.stringify(drawings);
  if (obstacleCache?.key === key) return obstacleCache;
  const gone = replacedIds();
  const clear = drawings.filter(x => x.kind === 'yta' && CLEARS_ROADS.has(x.type || '') && x.points).map(x => x.points!);
  const segs: Segment[] = [], water: Area[] = [];
  const roads = d.roads.filter(r => !gone.has(r.id) && r.points.length >= 2);
  if (roads.length) for (const r of roads) segs.push(...segmentsOf(r.points, (d.roadStyle[r.klass] || ['', 4])[1] / 2, `på väg (${r.klass})`, clear));
  else for (const r of d.land?.roads || []) segs.push(...segmentsOf(r.pts, r.w / 2, `på väg (${r.cls})`, clear));
  const waters = d.waters.filter(w => !gone.has(w.id));
  if (waters.length) {
    for (const w of waters) {
      if (w.linje && w.points.length >= 2) segs.push(...segmentsOf(w.points, NO_BUILD_WATER, 'vid dike eller bäck'));
      else if (!w.linje && w.points.length >= 3) water.push(area(w.points));
    }
  } else {
    for (const s of d.land?.streams || []) segs.push(...segmentsOf(s, NO_BUILD_WATER, 'vid dike eller bäck'));
    for (const p of d.land?.water || []) water.push(area(p));
  }
  for (const x of drawings) {
    if (!x.points) continue;
    if (x.kind === 'väg') segs.push(...segmentsOf(x.points, (x.width || 4) / 2, `på ritad ${x.profil || x.type || 'väg'}`));
    else if (x.kind === 'vatten' && isWaterLine(x)) segs.push(...segmentsOf(x.points, Math.max((x.bredd || 2.4) / 2, NO_BUILD_WATER), 'vid ritat vatten'));
    else if (x.kind === 'vatten' && x.points.length >= 3) water.push(area(x.points));
  }
  obstacleCache = { key, segs, water };
  return obstacleCache;
}

let buildingCache: { key: string; list: Warning[] } | null = null;
/** Alla varningar just nu. Byggnadernas räknas bara om när byggnaderna, ritningarna eller sparfilens objekt ändrats. */
export function currentWarnings(): Warning[] {
  const d = editor.data;
  if (!d) return [];
  const { segs, water } = obstacles();
  const key = JSON.stringify([editor.placed, editor.plRemoved]) + obstacleCache!.key;
  if (buildingCache?.key !== key) {
    const other = (r: Rect, name: string, k: unknown): Other => { const poly = shrunk(r); return { name, poly, box: bboxOf(poly), key: k }; };
    const others = editor.placed.map(p => other(p, p.name, p))
      .concat(placements().filter(p => !isRemoved(p)).map(p => other(sgPose(p), sgInfo(p).name + ' (från sparfilen)', p)));
    const list: Warning[] = [];
    for (const p of editor.placed) {
      const why = problems(p, d.half, segs, water, others, p);
      if (why.length) list.push({ kind: 'bygg', name: p.name, why, ring: ring(p), placed: p });
    }
    buildingCache = { key, list };
  }
  const out = [...buildingCache.list];
  for (const v of allVehicles(d, editor.VE)) {
    const info = vehInfo(d, v.file), ps = pose(v, editor.VE), r: Rect = { x: ps.x, y: ps.y, w: info.w, l: info.l, rot: ps.rot };
    const why = problems(r, d.half, [], water);
    if (why.length) out.push({ kind: 'fordon', name: info.name, why, ring: ring(r), vehicle: v.id });
  }
  return out;
}
