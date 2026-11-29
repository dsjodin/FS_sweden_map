// Verktygen. 2D-kartan och 3D-vyn skickar mushändelser hit i kartans koordinater, med det som
// träffades (hittest.ts eller en modell i 3D). Verktygen vet inte vilken vy händelsen kom ifrån.
import {
  addVehicle, adoptGenTree, adoptSelected, finishBrush, finishCurrent, lassoFill, newPlanting, newRoad, newWater, placeFree,
  removeGenTree, removePoint, snapPoint,
} from './actions';
import { fit, inside } from './geo';
import type { Hit } from './hittest';
import { editor } from './state.svelte';
import type { CatalogItem, Pt } from './types';
import { moveGroup, toggleLink } from './vehicles';
import { base, settingsFor } from './bridges';
import { TERRAIN_NEW } from './legend';

export interface PointerEv { p: Pt; hit: Hit | null; shift: boolean; alt: boolean; button: number }

const FREEHAND = ['pensel', 'lasso'];
let drag: { move(p: Pt): void; end(): void } | null = null;
let dragEnded = 0;

export const isFreehand = () => FREEHAND.includes(editor.tool);
/** Pågår en dragning (vyn ska varken panorera eller vridas)? */
export const dragging = () => drag !== null;

const round = (p: Pt): Pt => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10];

/** Katalogen med samma filter som katalogfönstret, utan byggnader med gissade mått. */
export function catalogMatches(): CatalogItem[] {
  const o = editor.opts, words = o.catalogQuery.toLowerCase().split(/\s+/).filter(Boolean);
  return (editor.data?.catalog || []).filter(c => !c.guess && (!o.catalogMod || c.mod === o.catalogMod)
    && words.every(w => `${c.name} ${c.mod} ${c.category} ${c.file}`.toLowerCase().includes(w)));
}

/** Musknappen ned. Returnerar true om verktyget tog händelsen (en dragning eller ett frihandsdrag börjar). */
export function down(ev: PointerEv): boolean {
  if (!editor.data || ev.button === 1) return false;
  const { p, hit } = ev;
  if (isFreehand() && ev.button === 0) {
    editor.stroke = { pts: [round(p)], erase: ev.shift };
    drag = {
      move(q) {
        const s = editor.stroke!, last = s.pts[s.pts.length - 1];
        if (Math.hypot(q[0] - last[0], q[1] - last[1]) >= (editor.tool === 'pensel' ? Math.max(0.5, editor.opts.brushRadius / 3) : 1))
          s.pts.push(round(q));
      },
      end() {
        const s = editor.stroke!; editor.stroke = null;
        if (editor.tool === 'pensel') finishBrush(s.pts, s.erase);
        else if (s.pts.length >= 3) lassoFill(s.pts, catalogMatches());
      },
    };
    return true;
  }
  if (editor.tool === 'tabort' && hit?.kind === 'gentree') { removeGenTree(hit.x, hit.y); return true; }
  if (editor.tool !== 'valj' || !hit) return false;
  if (ev.button === 2) {                                         // högerklick: ta bort en styrpunkt
    if (hit.kind === 'handle') { removePoint(hit.d, hit.i); return true; }
    return false;
  }
  const start = p;
  switch (hit.kind) {
    case 'handle': {
      if (ev.alt) { removePoint(hit.d, hit.i); return true; }
      editor.sel = { kind: 'drawing', d: hit.d, pt: hit.i };
      const d = hit.d, i = hit.i;
      drag = { move: q => { d.points![i] = round(q); },
               end: () => { if (d.kind === 'väg' && (i === 0 || i === d.points!.length - 1)) d.points![i] = snapPoint(d.points![i], d);
                            editor.commit('drawings'); } };
      return true;
    }
    case 'genhandle': case 'genmid': {                           // det valda från datan: ta över och dra direkt
      const d = adoptSelected(hit.part);
      if (!d?.points) return true;
      let i = hit.i;
      if (hit.kind === 'genmid') { i = hit.i + 1; d.points.splice(i, 0, round(hit.at)); }
      editor.sel = { kind: 'drawing', d, pt: i };
      drag = { move: q => { d.points![i] = round(q); }, end: () => editor.commit('drawings') };
      return true;
    }
    case 'mid': {
      const d = hit.d, i = hit.i + 1;
      d.points!.splice(i, 0, round(hit.at));
      editor.sel = { kind: 'drawing', d, pt: i };
      drag = { move: q => { d.points![i] = round(q); }, end: () => editor.commit('drawings') };
      return true;
    }
    case 'placed': {
      const pl = hit.p, x0 = pl.x, y0 = pl.y;
      editor.sel = { kind: 'placed', p: pl };
      drag = { move: q => { pl.x = x0 + q[0] - start[0]; pl.y = y0 + q[1] - start[1]; }, end: () => editor.commit('placed') };
      return true;
    }
    case 'foot': editor.sel = { kind: 'foot', b: hit.b }; return true;
    case 'drawing': {
      editor.sel = { kind: 'drawing', d: hit.d, pt: -1 };
      if (hit.d.kind === 'träd' && hit.d.points) {
        const d = hit.d;
        drag = { move: q => { d.points![0] = round(q); }, end: () => editor.commit('drawings') };
      }
      return true;
    }
    case 'gentree': {
      const d = adoptGenTree(hit.x, hit.y, hit.stage);            // dra direkt, eller klicka för att byta art
      drag = { move: q => { d.points![0] = round(q); }, end: () => editor.commit('drawings') };
      return true;
    }
    case 'gen': editor.sel = { kind: 'gen', what: hit.what, f: hit.f }; return true;
    case 'genfield': editor.sel = { kind: 'genfield', id: hit.f.id }; return true;
    case 'bridge': {                                             // dra bron längs vägen
      const b = hit.b, s = settingsFor(b, true)!, { u } = base(b), s0 = s.skift ?? 0;
      editor.sel = { kind: 'bridge', id: b.id };
      drag = { move: q => { s.skift = Math.round((s0 + (q[0] - start[0]) * u[0] + (q[1] - start[1]) * u[1]) * 10) / 10; },
               end: () => editor.commit('broar') };
      return true;
    }
    case 'genland': editor.sel = { kind: 'genland', a: hit.a }; return true;
    case 'vehicle': {
      if (ev.shift && editor.sel?.kind === 'vehicle') {
        const err = toggleLink(editor.data, editor.VE, editor.sel.id, hit.id);
        if (err) editor.note(err, 'fel'); else editor.commit('vehicles');
        return true;
      }
      editor.sel = { kind: 'vehicle', id: hit.id };
      let last = p;
      drag = { move: q => { moveGroup(editor.data!, editor.VE, hit.id, q[0] - last[0], q[1] - last[1]); last = q; editor.onChanged(); },
               end: () => editor.commit('vehicles') };
      return true;
    }
    case 'farm': {
      const g0 = [...editor.start.gard!] as Pt;
      drag = { move: q => { editor.start.gard = [Math.round(g0[0] + q[0] - start[0]), Math.round(g0[1] + q[1] - start[1])]; },
               end: () => editor.commit('start') };
      return true;
    }
    case 'field': {
      const s = editor.start, own = s.falt.some(q => inside(q, hit.f.poly));
      s.falt = own ? s.falt.filter(q => !inside(q, hit.f.poly)) : [...s.falt, round(p)];
      editor.commit('start');
      return true;
    }
  }
  return false;
}

export function move(p: Pt) {
  editor.cursor = p;
  if (drag) drag.move(p);
}

export function up() {
  if (!drag) return;
  const d = drag; drag = null; dragEnded = Date.now(); d.end();
}

/** Klick utan dragning: punkter i en ritning, utsättning och val. */
export function click(ev: PointerEv) {
  if (!editor.data || Date.now() - dragEnded < 300 || ev.button !== 0) return;
  const t = editor.tool, p = round(ev.p);
  if (['yta', 'väg', 'vatten', 'trädrad', 'plantering'].includes(t)) {
    if (!editor.current) editor.current = t === 'yta' ? { kind: 'yta', type: editor.opts.areaType, points: [],
                                                          ...(editor.opts.areaType === 'gräshöjd' ? { grashojd: editor.opts.grassKind } : {}),
                                                          ...(editor.opts.areaType === 'höjd' ? { terrang: { ...TERRAIN_NEW } } : {}) }
      : t === 'väg' ? newRoad() : t === 'vatten' ? newWater() : newPlanting(t as 'trädrad' | 'plantering');
    editor.current.points!.push(t === 'väg' ? snapPoint(p, null) : p);
    return;
  }
  if (t === 'träd') {
    const tt = editor.data.treeTypes.find(x => x.stage === editor.opts.treeType);
    if (!tt) return;
    editor.drawings.push({ kind: 'träd', type: tt.stage, art: tt.art, points: [p] });
    editor.sel = { kind: 'drawing', d: editor.drawings[editor.drawings.length - 1], pt: -1 };
    editor.commit('drawings');
    return;
  }
  if (t === 'fri' && editor.opts.freeItem) { placeFree(editor.opts.freeItem, p); editor.opts.freeItem = null; editor.tool = 'valj'; return; }
  if (t === 'nyfordon') { addVehicle(p); return; }
  if (t === 'gard') { editor.start.gard = [Math.round(p[0]), Math.round(p[1])]; editor.tool = 'valj'; editor.commit('start'); return; }
  if (t === 'valj' && !ev.hit) editor.deselect();
}

export function dblclick() { if (editor.current) finishCurrent(); }

/** Konturens bästa moddbyggnader, för katalogens sortering. */
export function bestFor(b: { length: number; width: number } | null, c: CatalogItem): number {
  return b ? fit(b as any, c) + (c.guess ? 1000 : 0) : 0;
}
