// Träffberäkning i kartans koordinater: vad ligger i punkten p i det aktuella läget? Används av både
// 2D-kartan och 3D-vyn (som först träffar modeller och annars punkten på marken). tol = hur nära
// (meter) en punkt eller linje ska vara, efter vyns skala.
import { genParts, insideArea, isArea, isNet, isWaterLine, openFields, openLand, replacedIds } from './actions';
import { corners, curve, distToLine, farmCorners, inside, nearestOnSegment, treeRadius, treesOf, treeTurn } from './geo';

/** Ytan av en polygon, m². */
const polyArea = (pts: Pt[]) => Math.abs(pts.reduce((s, [x, y], i) => { const [u, v] = pts[(i + 1) % pts.length]; return s + x * v - u * y; }, 0)) / 2;
import { noTreeTest } from './plain.svelte';
import { decorationCorners } from './detaljer';
import { editor } from './state.svelte';
import { freeOf, treeKey } from './tradkrona.svelte';
import type { BaseField, Bridge, Building, Drawing, Field, GenRoad, GenWater, LandArea, Placed, Pt, SavegamePlacement } from './types';
import { millBuildings, millCorners, shownMill } from './falt';
import { placements, sgPose } from './sparfil';
import { ui } from './ui.svelte';
import { allBridges, rect } from './bridges';
import { allVehicles, inRect, pose, vehInfo } from './vehicles';

export type Hit =
  | { kind: 'handle'; d: Drawing; i: number }
  | { kind: 'mid'; d: Drawing; i: number; at: Pt }
  | { kind: 'placed'; p: Placed }
  | { kind: 'foot'; b: Building }
  | { kind: 'drawing'; d: Drawing }
  | { kind: 'gentree'; x: number; y: number; stage: string; rot: number }
  | { kind: 'gen'; what: 'väg' | 'vatten'; f: GenRoad | GenWater }
  | { kind: 'genfield'; f: BaseField }
  | { kind: 'genhandle'; part: number; i: number }          // en punkt i det valda från datan
  | { kind: 'bridge'; b: Bridge }
  | { kind: 'genmid'; part: number; i: number; at: Pt }     // en ny punkt på en kant i det valda från datan
  | { kind: 'genland'; a: LandArea }
  | { kind: 'vehicle'; id: string }
  | { kind: 'farm' }
  | { kind: 'field'; f: Field }
  | { kind: 'mill' }
  | { kind: 'millbuilding'; i: number }
  | { kind: 'savegame'; p: SavegamePlacement }
  | { kind: 'fieldedit'; what: 'dela' | 'sla_ihop'; i: number };

const near = (p: Pt, q: Pt, r: number) => Math.hypot(p[0] - q[0], p[1] - q[1]) <= r;

/** Närmaste punkt inom tol, och annars närmaste ställe på en kant inom tol (där läggs en ny punkt). */
function onLine(p: Pt, P: Pt[], closed: boolean, tol: number): { i: number } | { edge: number; at: Pt } | null {
  let best = -1, bd = tol;                                  // närmaste styrpunkten, inte den sista inom räckhåll
  for (let i = 0; i < P.length; i++) { const dd = Math.hypot(p[0] - P[i][0], p[1] - P[i][1]); if (dd <= bd) { bd = dd; best = i; } }
  if (best >= 0) return { i: best };
  let edge = -1, at: Pt = [0, 0], ed = tol * 0.8;
  const n = P.length;
  for (let i = 0; i < (closed ? n : n - 1); i++) {
    const { q, d } = nearestOnSegment(p, P[i], P[(i + 1) % n]);
    if (d <= ed) { ed = d; edge = i; at = [Math.round(q[0] * 10) / 10, Math.round(q[1] * 10) / 10]; }
  }
  return edge >= 0 ? { edge, at } : null;
}

/** Handtagen för det valda: punkterna, och var som helst på en kant (en ny punkt läggs där). Gäller
 *  ritningar som läget redigerar och det valda från datan (som då tas över när man drar). */
export function handles(p: Pt, tol: number): Hit | null {
  const s = editor.sel;
  if (s?.kind === 'gen' || s?.kind === 'genfield' || s?.kind === 'genland') {
    const parts = genParts();
    for (let k = 0; k < parts.length; k++) {
      const h = onLine(p, parts[k].pts, parts[k].closed, tol);
      if (h) return 'i' in h ? { kind: 'genhandle', part: k, i: h.i } : { kind: 'genmid', part: k, i: h.edge, at: h.at };
    }
    return null;
  }
  if (s?.kind !== 'drawing' || !s.d.points) return null;
  const d = s.d, m = editor.mode, P = s.d.points;
  const editable = (m === 'mala' && d.kind === 'yta') || (m === 'vag' && isNet(d))
    || (m === 'trad' && (d.kind === 'trädrad' || d.kind === 'plantering')) || (m === 'detalj' && d.kind === 'staket');
  if (!editable) return null;
  const h = onLine(p, P, isArea(d), tol);
  if (!h) return null;
  if ('i' in h) return { kind: 'handle', d, i: h.i };
  return { kind: 'mid', d, i: h.edge, at: h.at };
}

export function hitTest(p: Pt, tol: number): Hit | null {
  const data = editor.data;
  if (!data) return null;
  const h = handles(p, tol);
  if (h) return h;
  switch (editor.mode) {
    case 'bygg': {
      for (let i = editor.placed.length - 1; i >= 0; i--) if (inside(p, corners(editor.placed[i]))) return { kind: 'placed', p: editor.placed[i] };
      if (ui.layers.sparfil) for (const sp of placements()) if (inside(p, corners(sgPose(sp)))) return { kind: 'savegame', p: sp };
      const done = new Set(editor.placed.map(x => x.ref));
      for (const b of data.buildings) {
        if ((editor.opts.hideSmall && b.area < 30) || (editor.opts.onlyOpen && done.has(b.id))) continue;
        if (inside(p, b.poly)) return { kind: 'foot', b };
      }
      return null;
    }
    case 'mala': {
      for (let i = editor.drawings.length - 1; i >= 0; i--) {        // höjdpenselns drag och klonerna ligger överst
        const d = editor.drawings[i];
        if ((d.kind !== 'höjddrag' && d.kind !== 'höjdklon') || !d.points?.length) continue;
        const dist = d.points.length === 1 ? Math.hypot(p[0] - d.points[0][0], p[1] - d.points[0][1]) : distToLine(p, d.points);
        if (dist <= Math.max((d.bredd || 0) / 2, tol)) return { kind: 'drawing', d };
      }
      // Den minsta ytan under muspekaren, så att en åkerholme eller en yta inne i ett fält går att välja även om
      // fältet ritades eller togs över efter den
      let best: Drawing | null = null, bestArea = Infinity;
      for (const d of editor.drawings) {
        if (d.kind !== 'yta' || !d.points || !insideArea(p, d.points, d.halen)) continue;
        const a = polyArea(d.points);
        if (a <= bestArea) { best = d; bestArea = a; }
      }
      if (best) return { kind: 'drawing', d: best };
      for (const f of openFields()) if (insideArea(p, f.poly, f.halen)) return { kind: 'genfield', f };
      for (const a of openLand()) if (insideArea(p, a.points, a.halen)) return { kind: 'genland', a };
      return null;
    }
    case 'vag': {
      for (const b of allBridges()) if (inside(p, rect(b))) return { kind: 'bridge', b };   // broarna först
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
      const gone = noTreeTest();
      for (const [x, y, stage, rot] of data.genTrees) {
        if (!near(p, [x, y], Math.max(treeRadius(stage), tol * 0.6))) continue;
        if (gone(x, y)) continue;
        return { kind: 'gentree', x, y, stage, rot: rot ?? treeTurn(x, y) };
      }
      return null;
    }
    case 'detalj': {                                          // dekorationerna ligger ovanpå staketen
      for (let i = editor.drawings.length - 1; i >= 0; i--) {
        const d = editor.drawings[i], c = decorationCorners(d);
        if (c && d.points && (inside(p, c) || near(p, d.points[0], tol))) return { kind: 'drawing', d };
      }
      for (let i = editor.drawings.length - 1; i >= 0; i--) {
        const d = editor.drawings[i];
        if (d.kind === 'staket' && d.points && d.points.length >= 2 && distToLine(p, d.points) <= Math.max(tol, 1)) return { kind: 'drawing', d };
      }
      return null;
    }
    case 'start': {
      const mb = millBuildings();                 // byggnaderna vid mottagningen ligger ovanpå dess yta
      for (let k = mb.length - 1; k >= 0; k--) if (inside(p, corners(mb[k]))) return { kind: 'millbuilding', i: mb[k].i };
      const m = shownMill();
      if (m && inside(p, millCorners(m))) return { kind: 'mill' };
      if (editor.start.gard && inside(p, farmCorners(editor.start, ...editor.start.gard))) return { kind: 'farm' };
      for (const f of data.fields) if (insideArea(p, f.poly, f.halen)) return { kind: 'field', f };
      return null;
    }
    case 'falt': {
      const fe = editor.FE;
      for (let i = fe.dela.length - 1; i >= 0; i--) if (distToLine(p, fe.dela[i]) <= Math.max(tol, 2)) return { kind: 'fieldedit', what: 'dela', i };
      for (let i = fe.sla_ihop.length - 1; i >= 0; i--) if (distToLine(p, fe.sla_ihop[i]) <= Math.max(tol, 2)) return { kind: 'fieldedit', what: 'sla_ihop', i };
      for (const f of data.fields) if (insideArea(p, f.poly, f.halen)) return { kind: 'field', f };
      return null;
    }
    case 'fordon': {
      const vs = allVehicles(data, editor.VE);
      for (let i = vs.length - 1; i >= 0; i--) if (inRect(p[0], p[1], pose(vs[i], editor.VE), vehInfo(data, vs[i].file))) return { kind: 'vehicle', id: vs[i].id };
      return null;
    }
  }
  return null;
}

/** Alla träd som syns (bygget utan bortplockade, utsatta, trädrader och planteringar): [x, y, storlek, vridning].
 *  Vridningen är den i spelet: från bygget för dess träd, annars den utsatta eller samma formel som bygget. */
export function allTrees(): [number, number, string, number][] {
  const data = editor.data;
  if (!data) return [];
  const gone = noTreeTest();
  const out: [number, number, string, number][] = data.genTrees.filter(([x, y]) => !gone(x, y))
    .map(([x, y, st, rot]) => [x, y, st, rot ?? treeTurn(x, y)]);
  for (const d of editor.drawings) {                  // med fri höjd under kronan: "@4.5" efter storleken (tradkrona.svelte.ts)
    if (d.kind === 'träd' && d.points) {
      const [x, y] = d.points[0];
      out.push([x, y, treeKey(d.type!, freeOf(d)), d.vridning ?? treeTurn(x, y)]);
    } else if (d.kind === 'trädrad' || d.kind === 'plantering') {
      const fri = freeOf(d);
      out.push(...treesOf(d, data.treeTypes).map(([x, y, st]): [number, number, string, number] => [x, y, treeKey(st, fri), treeTurn(x, y)]));
    }
  }
  return out;
}
