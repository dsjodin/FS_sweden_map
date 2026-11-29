// Träffberäkning i kartans koordinater: vad ligger i punkten p i det aktuella läget? Används av både
// 2D-kartan och 3D-vyn (som först träffar modeller och annars punkten på marken). tol = hur nära
// (meter) en punkt eller linje ska vara, efter vyns skala.
import { insideArea, isArea, isNet, isWaterLine, openFields, openLand, replacedIds } from './actions';
import { corners, curve, distToLine, farmCorners, inside, treeRadius, treesOf } from './geo';
import { editor } from './state.svelte';
import type { BaseField, Building, Drawing, Field, GenRoad, GenWater, LandArea, Placed, Pt } from './types';
import { allVehicles, inRect, pose, vehInfo } from './vehicles';

export type Hit =
  | { kind: 'handle'; d: Drawing; i: number }
  | { kind: 'mid'; d: Drawing; i: number; at: Pt }
  | { kind: 'placed'; p: Placed }
  | { kind: 'foot'; b: Building }
  | { kind: 'drawing'; d: Drawing }
  | { kind: 'gentree'; x: number; y: number; stage: string }
  | { kind: 'gen'; what: 'väg' | 'vatten'; f: GenRoad | GenWater }
  | { kind: 'genfield'; f: BaseField }
  | { kind: 'genland'; a: LandArea }
  | { kind: 'vehicle'; id: string }
  | { kind: 'farm' }
  | { kind: 'field'; f: Field };

const near = (p: Pt, q: Pt, r: number) => Math.hypot(p[0] - q[0], p[1] - q[1]) <= r;

/** Handtagen (styrpunkter och mittpunkter) för den valda ritningen, om läget redigerar den. */
function handles(p: Pt, tol: number): Hit | null {
  const s = editor.sel;
  if (s?.kind !== 'drawing' || !s.d.points) return null;
  const d = s.d, m = editor.mode, P = s.d.points;
  const editable = (m === 'mala' && d.kind === 'yta') || (m === 'vag' && isNet(d))
    || (m === 'trad' && (d.kind === 'trädrad' || d.kind === 'plantering'));
  if (!editable) return null;
  for (let i = P.length - 1; i >= 0; i--) if (near(p, P[i], tol)) return { kind: 'handle', d, i };
  const closed = isArea(d), n = P.length;
  if (m === 'vag' || m === 'mala') for (let i = 0; i < (closed ? n : n - 1); i++) {
    const a = P[i], b = P[(i + 1) % n], at: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    if (near(p, at, tol * 0.8)) return { kind: 'mid', d, i, at };
  }
  return null;
}

export function hitTest(p: Pt, tol: number): Hit | null {
  const data = editor.data;
  if (!data) return null;
  const h = handles(p, tol);
  if (h) return h;
  switch (editor.mode) {
    case 'bygg': {
      for (let i = editor.placed.length - 1; i >= 0; i--) if (inside(p, corners(editor.placed[i]))) return { kind: 'placed', p: editor.placed[i] };
      const done = new Set(editor.placed.map(x => x.ref));
      for (const b of data.buildings) {
        if ((editor.opts.hideSmall && b.area < 30) || (editor.opts.onlyOpen && done.has(b.id))) continue;
        if (inside(p, b.poly)) return { kind: 'foot', b };
      }
      return null;
    }
    case 'mala': {
      for (let i = editor.drawings.length - 1; i >= 0; i--) {
        const d = editor.drawings[i];
        if (d.kind === 'yta' && d.points && insideArea(p, d.points, d.halen)) return { kind: 'drawing', d };
      }
      for (const f of openFields()) if (inside(p, f.poly)) return { kind: 'genfield', f };
      for (const a of openLand()) if (insideArea(p, a.points, a.halen)) return { kind: 'genland', a };
      return null;
    }
    case 'vag': {
      for (let i = editor.drawings.length - 1; i >= 0; i--) {
        const d = editor.drawings[i];
        if (!isNet(d) || !d.points) continue;
        if (d.kind === 'väg') {
          const half = (d.width || 4) / 2 + (d.vagren?.bredd || 0);
          if (distToLine(p, curve(d.points, d.kurva)) <= Math.max(half, tol)) return { kind: 'drawing', d };
        } else if (isWaterLine(d)) {
          if (distToLine(p, curve(d.points, d.kurva)) <= Math.max((d.bredd || 2.4) / 2, tol)) return { kind: 'drawing', d };
        } else if (inside(p, d.points)) return { kind: 'drawing', d };
      }
      const gone = replacedIds();
      for (const f of data.roads) {
        if (gone.has(f.id) || f.points.length < 2) continue;
        const w = (data.roadStyle[f.klass] || ['', 4])[1];
        if (distToLine(p, f.points) <= Math.max(w / 2, tol)) return { kind: 'gen', what: 'väg', f };
      }
      for (const f of data.waters) {
        if (gone.has(f.id)) continue;
        if (f.linje ? f.points.length >= 2 && distToLine(p, f.points) <= Math.max(1.5, tol)
                    : f.points.length >= 3 && inside(p, f.points)) return { kind: 'gen', what: 'vatten', f };
      }
      return null;
    }
    case 'trad': {
      for (let i = editor.drawings.length - 1; i >= 0; i--) {
        const d = editor.drawings[i];
        if (d.kind === 'träd' && d.points && near(p, d.points[0], Math.max(treeRadius(d.type || ''), tol))) return { kind: 'drawing', d };
      }
      for (let i = editor.drawings.length - 1; i >= 0; i--) {
        const d = editor.drawings[i];
        if (!d.points) continue;
        if (d.kind === 'trädrad' && distToLine(p, d.points) <= Math.max(tol, (d.forskjutning || 0) + 2)) return { kind: 'drawing', d };
        if (d.kind === 'plantering' && inside(p, d.points)) return { kind: 'drawing', d };
      }
      const gone = editor.drawings.filter(d => d.kind === 'yta' && d.type === 'inga träd' && d.points);
      for (const [x, y, stage] of data.genTrees) {
        if (!near(p, [x, y], Math.max(treeRadius(stage), tol * 0.6))) continue;
        if (gone.some(a => inside([x, y], a.points!))) continue;
        return { kind: 'gentree', x, y, stage };
      }
      return null;
    }
    case 'start':
      if (editor.start.gard && inside(p, farmCorners(editor.start, ...editor.start.gard))) return { kind: 'farm' };
      for (const f of data.fields) if (inside(p, f.poly)) return { kind: 'field', f };
      return null;
    case 'fordon': {
      const vs = allVehicles(data, editor.VE);
      for (let i = vs.length - 1; i >= 0; i--) if (inRect(p[0], p[1], pose(vs[i], editor.VE), vehInfo(data, vs[i].file))) return { kind: 'vehicle', id: vs[i].id };
      return null;
    }
  }
  return null;
}

/** Alla träd som syns (bygget utan bortplockade, utsatta, trädrader och planteringar): [x, y, storlek]. */
export function allTrees(): [number, number, string][] {
  const data = editor.data;
  if (!data) return [];
  const gone = editor.drawings.filter(d => d.kind === 'yta' && d.type === 'inga träd' && d.points);
  const out = data.genTrees.filter(([x, y]) => !gone.some(a => inside([x, y], a.points!)));
  for (const d of editor.drawings) {
    if (d.kind === 'träd' && d.points) out.push([d.points[0][0], d.points[0][1], d.type!]);
    else if (d.kind === 'trädrad' || d.kind === 'plantering') out.push(...treesOf(d, data.treeTypes));
  }
  return out;
}
