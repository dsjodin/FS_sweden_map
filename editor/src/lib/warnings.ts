// Varningarna för byggnader, maskiner och träd med låg krona över en väg, med editorns data (warngeo.ts har geometrin). Vägarna och vattnet
// kommer från senaste bygget (vagar.json, vatten.json) minus det som tagits över av ritningar, plus de ritade
// vägarna och vattnet. Före första bygget används kartdatan (byggeditor.land_shapes).
import { isWaterLine, replacedIds } from './actions';
import { bboxOf, CONIFERS, treeRadius, treesOf } from './geo';
import { sgInfo, sgPose, isRemoved, placements } from './sparfil';
import { editor } from './state.svelte';
import type { Drawing, Placed, Pt } from './types';
import { ALLE, branchHeight, freeOf, measuredKey } from './tradkrona.svelte';
import { allVehicles, pose, vehInfo } from './vehicles';
import { area, problems, ring, segDist, segmentsOf, shrunk, type Area, type Other, type Rect, type Segment } from './warngeo';

export interface Warning {
  kind: 'bygg' | 'fordon' | 'trad'; name: string; why: string[]; ring: Pt[]; placed?: Placed; vehicle?: string; drawing?: Drawing;
}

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
  const out = [...buildingCache.list, ...treeWarnings(segs)];
  for (const v of allVehicles(d, editor.VE)) {
    const info = vehInfo(d, v.file), ps = pose(v, editor.VE), r: Rect = { x: ps.x, y: ps.y, w: info.w, l: info.l, rot: ps.rot };
    const why = problems(r, d.half, [], water);
    if (why.length) out.push({ kind: 'fordon', name: info.name, why, ring: ring(r), vehicle: v.id });
  }
  return out;
}

let treeCache: { key: string; list: Warning[] } | null = null;
const near = (p: Pt, s: Segment, r: number) =>
  p[0] >= s.box[0] - r && p[0] <= s.box[2] + r && p[1] >= s.box[1] - r && p[1] <= s.box[3] + r && segDist(p, s.a, s.b) < s.r + r;

/** Träd, trädrader och planteringar vars krona når in över en väg och vars fria höjd under kronan (inställd, annars
 *  den uppmätta höjden till lägsta gren, tradkrona.svelte.ts) är under ALLE: där fastnar maskinerna i grenarna.
 *  Barrträden och storlekar som inte går att mäta varnas inte för. */
function treeWarnings(segs: Segment[]): Warning[] {
  const d = editor.data!, list: Warning[] = [];
  const trees = editor.drawings.filter(x => (x.kind === 'träd' || x.kind === 'trädrad' || x.kind === 'plantering') && x.points?.length);
  if (!trees.length) return list;
  const key = JSON.stringify(trees) + obstacleCache!.key + measuredKey();
  if (treeCache?.key === key) return treeCache.list;
  const roads = segs.filter(s => s.what.startsWith('på väg') || s.what.startsWith('på ritad'));
  const label = (st: string) => d.treeTypes.find(t => t.stage === st)?.label || st;
  for (const x of trees) {
    const pts: [number, number, string][] = x.kind === 'träd' ? [[x.points![0][0], x.points![0][1], x.type!]] : treesOf(x, d.treeTypes);
    let n = 0, low = Infinity, first: Pt | null = null;
    for (const [tx, ty, st] of pts) {
      if (CONIFERS.test(st)) continue;
      const free = freeOf(x) ?? branchHeight(st);
      if (free === null || free === undefined || free >= ALLE) continue;
      const r = treeRadius(st);
      if (!roads.some(s => near([tx, ty], s, r))) continue;
      n++; low = Math.min(low, free); first ??= [tx, ty];
    }
    if (!n || !first) continue;
    const name = (x.kind === 'träd' ? '' : x.kind === 'trädrad' ? 'Trädrad: ' : 'Plantering: ') + label(x.type!);
    const r = 3, [cx, cy] = first;
    list.push({ kind: 'trad', name, drawing: x, ring: [[cx - r, cy - r], [cx + r, cy - r], [cx + r, cy + r], [cx - r, cy + r]],
                why: [`låg krona över väg, ${low.toFixed(1).replace('.', ',')} m fri höjd` + (n > 1 ? ` (${n} träd)` : '')] });
  }
  treeCache = { key, list };
  return list;
}
