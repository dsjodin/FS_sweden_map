// Verktygen. 2D-kartan och 3D-vyn skickar mushändelser hit i kartans koordinater, med det som
// träffades (hittest.ts eller en modell i 3D). Verktygen vet inte vilken vy händelsen kom ifrån.
import {
  addVehicle, adoptGenTree, adoptSelected, finishBrush, finishCloneStroke, finishHeightStroke, finishCurrent, lassoFill, newFence, newPlanting, newRoad, newWater,
  placeDecoration, placeFree,
  removeGenTree, removePoint, snapPoint,
} from './actions';
import { fit, inside } from './geo';
import type { Hit } from './hittest';
import { editor } from './state.svelte';
import type { CatalogItem, Pt } from './types';
import { moveGroup, toggleLink } from './vehicles';
import { base, settingsFor } from './bridges';
import { TERRAIN_NEW } from './legend';
import { adoptMill, mergeFields, millBuildings, moveMillBuilding, placeMill } from './falt';
import { isHeightDrawing, joinNet, netKind, sameNet, selectedNet, type NetPart } from './actions';

export interface PointerEv { p: Pt; hit: Hit | null; shift: boolean; alt: boolean; button: number }

const FREEHAND = ['pensel', 'lasso', 'hojdpensel', 'hojdklon'];
let drag: { move(p: Pt): void; end(): void } | null = null;
let dragEnded = 0;

export const isFreehand = () => FREEHAND.includes(editor.tool);
/** Pågår en dragning (vyn ska varken panorera eller vridas)? */
export const dragging = () => drag !== null;

const round = (p: Pt): Pt => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10];

/** Moddnamnet i katalogens filter: spelets egna byggnader (mod null, mod_katalog.py) heter GAME. */
export const GAME = '(spelet)';
export const modKey = (c: CatalogItem) => c.mod || GAME;

/** Katalogen med samma filter som katalogfönstret, utan byggnader med gissade mått. */
export function catalogMatches(): CatalogItem[] {
  const o = editor.opts, words = o.catalogQuery.toLowerCase().split(/\s+/).filter(Boolean);
  return (editor.data?.catalog || []).filter(c => !c.guess && (!o.catalogMod || modKey(c) === o.catalogMod)
    && (!o.catalogCategory || (c.category || '?') === o.catalogCategory)
    && words.every(w => `${c.name} ${c.mod || 'spelet'} ${c.category} ${c.file}`.toLowerCase().includes(w)));
}

/** Musknappen ned. Returnerar true om verktyget tog händelsen (en dragning eller ett frihandsdrag börjar). */
export function down(ev: PointerEv): boolean {
  if (!editor.data || ev.button === 1) return false;
  const { p, hit } = ev;
  if (editor.tool === 'hojdklon' && ev.button === 0) {           // klonpenseln: Alt+klick väljer källan
    const cb = editor.opts.cloneBrush;
    if (ev.alt) { cb.source = round(p); cb.offset = null; editor.note('Källan är vald. Dra där höjden ska kopieras.'); return true; }
    if (!cb.source) { editor.note('Alt+klicka först för att välja varifrån höjden kopieras.', 'fel'); return true; }
  }
  if (isFreehand() && ev.button === 0) {
    editor.stroke = { pts: [round(p)], erase: ev.shift };
    drag = {
      move(q) {
        const s = editor.stroke!, last = s.pts[s.pts.length - 1];
        const step = editor.tool === 'pensel' ? Math.max(0.5, editor.opts.brushRadius / 3)
          : editor.tool === 'hojdpensel' ? Math.max(1, editor.opts.heightBrush.bredd / 6)
          : editor.tool === 'hojdklon' ? Math.max(1, editor.opts.cloneBrush.bredd / 6) : 1;
        if (Math.hypot(q[0] - last[0], q[1] - last[1]) >= step)
          s.pts.push(round(q));
      },
      end() {
        const s = editor.stroke!; editor.stroke = null;
        if (editor.tool === 'pensel') finishBrush(s.pts, s.erase);
        else if (editor.tool === 'hojdpensel') finishHeightStroke(s.pts, s.erase);
        else if (editor.tool === 'hojdklon') finishCloneStroke(s.pts);
        else if (s.pts.length >= 3) lassoFill(s.pts, catalogMatches());
      },
    };
    return true;
  }
  if (editor.tool === 'tabort' && hit?.kind === 'gentree') { removeGenTree(hit.x, hit.y); return true; }
  if (editor.tool === 'ihop' && ev.button === 0) {               // Fält-läget: första fältet, sedan grannen
    const s = editor.sel;
    if (hit?.kind !== 'field') return false;
    if (s?.kind === 'field' && s.f.nr !== hit.f.nr) { mergeFields(s.at, round(p)); editor.tool = 'valj'; }
    else editor.sel = { kind: 'field', f: hit.f, at: round(p) };
    return true;
  }
  if (editor.tool === 'ihopvag' && ev.button === 0) {            // Vägar och vatten: första delen, sedan den andra
    const part: NetPart | null = hit?.kind === 'drawing' ? { d: hit.d } : hit?.kind === 'gen' ? { what: hit.what, f: hit.f } : null;
    if (!part) return false;
    const first = selectedNet();
    if (first && !sameNet(first, part)) {
      const err = joinNet(first, part);
      if (err) editor.note(err, 'fel'); else editor.tool = 'valj';
    } else if (!netKind(part)) editor.note('Bara vägar och vattendrag (inte sjöar och dammar) kan slås ihop.', 'fel');
    else editor.sel = 'd' in part ? { kind: 'drawing', d: part.d, pt: -1 } : { kind: 'gen', what: part.what, f: part.f };
    return true;
  }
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
      const already = editor.sel?.kind === 'drawing' && editor.sel.d === hit.d;
      editor.sel = { kind: 'drawing', d: hit.d, pt: -1 };
      if ((hit.d.kind === 'träd' || hit.d.kind === 'dekoration') && hit.d.points) {
        const d = hit.d;
        drag = { move: q => { d.points![0] = round(q); }, end: () => editor.commit('drawings') };
      } else if (already && editor.mode === 'mala' && (hit.d.kind === 'yta' || isHeightDrawing(hit.d)) && hit.d.points) {
        // en vald yta flyttas hel när man drar i den (första klicket väljer bara)
        const d = hit.d, p0 = d.points!.map(q => [...q] as Pt), h0 = d.halen?.map(h => h.map(q => [...q] as Pt));
        const at = (q: Pt, [x, y]: Pt) => round([x + q[0] - start[0], y + q[1] - start[1]]);
        let moved = false;
        drag = { move: q => { moved = true; d.points = p0.map(v => at(q, v)); if (h0) d.halen = h0.map(h => h.map(v => at(q, v))); },
                 end: () => { if (moved) editor.commit('drawings'); } };
      }
      return true;
    }
    case 'gentree': {
      const d = adoptGenTree(hit.x, hit.y, hit.stage, hit.rot);            // dra direkt, eller klicka för att byta art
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
      editor.sel = { kind: 'farm' };
      const g0 = [...editor.start.gard!] as Pt;
      drag = { move: q => { editor.start.gard = [Math.round(g0[0] + q[0] - start[0]), Math.round(g0[1] + q[1] - start[1])]; },
               end: () => editor.commit('start') };
      return true;
    }
    case 'mill': {                                               // spannmålsmottagningen: blir en egen plats när den dras
      editor.sel = { kind: 'mill' };
      let m: { x: number; y: number } | null = null, x0 = 0, y0 = 0;
      drag = { move: q => { if (!m) { m = adoptMill(); x0 = m.x; y0 = m.y; }
                            m.x = Math.round(x0 + q[0] - start[0]); m.y = Math.round(y0 + q[1] - start[1]); },
               end: () => { if (m) editor.commit('start'); } };
      return true;
    }
    case 'millbuilding': {                                        // en byggnad vid mottagningen: dra för att flytta
      editor.sel = { kind: 'millbuilding', i: hit.i };
      const b0 = millBuildings().find(b => b.i === hit.i);
      if (!b0) return true;
      let moved = false;
      drag = { move: q => { moved = true; moveMillBuilding(hit.i, [b0.x + q[0] - start[0], b0.y + q[1] - start[1]]); },
               end: () => { if (moved) editor.commit('start'); } };
      return true;
    }
    case 'savegame': editor.sel = { kind: 'savegame', p: hit.p }; return true;
    case 'fieldedit': editor.sel = { kind: 'fieldedit', what: hit.what, i: hit.i }; return true;
    case 'field': {
      if (editor.mode === 'falt') { editor.sel = { kind: 'field', f: hit.f, at: round(p) }; return true; }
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
  if (t === 'dela') {                                            // Fält-läget: en delningslinje punkt för punkt
    if (!editor.current) editor.current = { kind: 'delning', points: [] };
    editor.current.points!.push(p);
    return;
  }
  if (t === 'mottagning') { placeMill(p); editor.tool = 'valj'; return; }
  if (t === 'dekoration') { placeDecoration(p); return; }       // en för varje klick, tills Esc
  if (t === 'staket' && !editor.current && !editor.opts.fenceModel) return;
  if (['yta', 'väg', 'vatten', 'trädrad', 'plantering', 'staket'].includes(t)) {
    if (!editor.current) editor.current = t === 'yta' ? { kind: 'yta', type: editor.opts.areaType, points: [],
                                                          ...(editor.opts.areaType === 'gräshöjd' ? { grashojd: editor.opts.grassKind } : {}),
                                                          ...(['höjd', 'åkerholme'].includes(editor.opts.areaType) ? { terrang: { ...TERRAIN_NEW } } : {}) }
      : t === 'väg' ? newRoad() : t === 'vatten' ? newWater() : t === 'staket' ? newFence() : newPlanting(t as 'trädrad' | 'plantering');
    editor.current.points!.push(t === 'väg' ? snapPoint(p, null) : p);
    return;
  }
  if (t === 'träd') {
    const tt = editor.data.treeTypes.find(x => x.stage === editor.opts.treeType);
    if (!tt) return;
    editor.drawings.push({ kind: 'träd', type: tt.stage, art: tt.art, points: [p], ...(editor.opts.treeFree ? { fri_hojd: editor.opts.treeFree } : {}) });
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
