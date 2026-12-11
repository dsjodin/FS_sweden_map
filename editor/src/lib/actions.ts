// Åtgärder som verktygen, egenskapspanelen, tangentbordet och Claude delar. Varje åtgärd ändrar
// tillståndet och avslutar med editor.commit(), så att det sparas och blir ett steg att ångra.
import { api } from './api';
import { bboxOf, curve, fit, inside, joinLines, nearestOnSegment, overlaps, placeOnContour, startRot, treeTurn, wrap180 } from './geo';
import { editor } from './state.svelte';
import type { BaseField, Building, CatalogItem, DetailModel, Drawing, GenRoad, GenWater, LandArea, Pt } from './types';
import { isDetail, measure } from './detaljer';
import { allVehicles, members, removeGroup, rotateGroup } from './vehicles';
import { TERRAIN_NEW } from './legend';
import { adoptMill, millBuildings, moveMillBuilding, removeFieldEdit, removeMillBuilding, rotateMill, rotateMillBuilding } from './falt';
import { isRemoved, toggleRemoved } from './sparfil';

export const isNet = (d: Drawing) => d.kind === 'väg' || d.kind === 'vatten';
export const isWaterLine = (d: Drawing) => d.kind === 'vatten' && !!editor.data?.waterLines[d.type || ''];
export const isArea = (d: Drawing) => d.kind === 'yta' || d.kind === 'plantering' || (d.kind === 'vatten' && !isWaterLine(d));
export const replacedIds = () => new Set(editor.drawings.flatMap(d => [d.ersatter, ...(d.ersatter_fler || [])].filter(Boolean) as string[]));
/** Punkten i en yta med hål. */
export const insideArea = (p: Pt, pts: Pt[], halen?: Pt[][]) => inside(p, pts) && !(halen || []).some(h => inside(p, h));
/** Fälten från bygget som inte tagits över eller tagits bort. */
export const openFields = (): BaseField[] => { const gone = replacedIds(); return (editor.data?.fieldsBase || []).filter(f => !gone.has(f.id)); };
/** Tomterna och gårdsplanerna från datan som inte tagits över eller tagits bort. */
export const openLand = (): LandArea[] => { const gone = replacedIds(); return (editor.data?.landAreas || []).filter(a => !gone.has(a.id)); };

// --- Byggnader ------------------------------------------------------------------------------------
export function placeOn(b: Building, c: CatalogItem) {
  editor.placed = editor.placed.filter(p => p.ref !== b.id);
  const p = placeOnContour(b, c);
  editor.placed.push(p);
  editor.sel = { kind: 'placed', p: editor.placed[editor.placed.length - 1] };
  editor.commit('placed');
}

export function placeFree(c: CatalogItem | NonNullable<typeof editor.opts.freeItem>, at: Pt) {
  const angle = editor.start.gard ? (editor.start.vridning + 180) % 180 : 0;   // vriden som gårdsplanen
  const p = { ref: 'fri-' + Date.now(), file: c.path, mod: c.mod, name: c.name, thumb: c.thumb, w: c.width, l: c.length,
              x: at[0], y: at[1], rot: startRot({ angle }, c) };
  editor.placed.push(p);
  editor.sel = { kind: 'placed', p: editor.placed[editor.placed.length - 1] };
  editor.commit('placed');
}

export function rotateSelected(deg: number) {
  const s = editor.sel;
  if (s?.kind === 'placed') { s.p.rot = wrap180(s.p.rot + deg); editor.commit('placed'); }
  else if (s?.kind === 'vehicle') { rotateGroup(editor.data!, editor.VE, s.id, deg); editor.commit('vehicles'); }
  else if (s?.kind === 'mill') rotateMill(deg);
  else if (s?.kind === 'millbuilding') rotateMillBuilding(s.i, deg);
  else if (s?.kind === 'drawing' && s.d.kind === 'träd' && s.d.points) rotateTree(s.d, deg);
  else if (s?.kind === 'drawing' && isDetail(s.d)) { s.d.vridning = Math.round(wrap180((s.d.vridning || 0) + deg) * 10) / 10; editor.commit('drawings'); }
  else if (editor.mode === 'start' && editor.start.gard) { editor.start.vridning = wrap180(editor.start.vridning + deg); editor.commit('start'); }
}

/** Vrid ett utsatt träd (spelets y-vridning, som byggnaderna), så att grenarna hamnar där de ska. */
export function rotateTree(d: Drawing, deg: number) {
  const [x, y] = d.points![0];
  d.vridning = Math.round(wrap180((d.vridning ?? treeTurn(x, y)) + deg) * 10) / 10;
  editor.commit('drawings');
}

export function nudge(dx: number, dy: number) {
  const s = editor.sel;
  if (s?.kind === 'placed') { s.p.x += dx; s.p.y += dy; editor.commit('placed'); }
  else if (s?.kind === 'vehicle') {
    for (const v of members(editor.data!, editor.VE, s.id)) {
      const e = editor.VE.flytt[v.id] || (editor.VE.flytt[v.id] = { a: 0, tx: 0, ty: 0 });
      e.tx += dx; e.ty += dy;
    }
    editor.commit('vehicles');
  } else if (s?.kind === 'drawing' && (s.d.kind === 'träd' || s.d.kind === 'dekoration') && s.d.points) {
    s.d.points[0] = [s.d.points[0][0] + dx, s.d.points[0][1] + dy]; editor.commit('drawings');
  } else if (s?.kind === 'drawing' && s.d.kind === 'staket' && s.d.points && editor.mode === 'detalj') {   // hela staketet
    s.d.points = s.d.points.map(([x, y]) => [Math.round((x + dx) * 10) / 10, Math.round((y + dy) * 10) / 10] as Pt);
    editor.commit('drawings');
  } else if (s?.kind === 'drawing' && (s.d.kind === 'yta' || isHeightDrawing(s.d)) && editor.mode === 'mala' && s.d.points) {   // hela ytan eller draget
    const mv = ([x, y]: Pt): Pt => [Math.round((x + dx) * 10) / 10, Math.round((y + dy) * 10) / 10];
    s.d.points = s.d.points.map(mv);
    if (s.d.halen) s.d.halen = s.d.halen.map(h => h.map(mv));
    editor.commit('drawings');
  } else if (s?.kind === 'mill') {
    const m = adoptMill(); m.x += dx; m.y += dy; editor.commit('start');
  } else if (s?.kind === 'millbuilding') {
    const b = millBuildings().find(x => x.i === s.i);
    if (b) { moveMillBuilding(s.i, [b.x + dx, b.y + dy]); editor.commit('start'); }
  }
}

/** Dörren sitter delta grader moturs från pilen: vrid alla av modellen, pilen står kvar. */
export function fixDoor(delta: number) {
  const s = editor.sel;
  if (s?.kind !== 'placed') return;
  const file = s.p.file;
  editor.doors[file] = (((editor.doors[file] || 0) + delta) % 360 + 360) % 360;
  for (const p of editor.placed) if (p.file === file) p.rot = wrap180(p.rot - delta);
  editor.commit('placed', 'doors');
}

export function deleteSelected() {
  const s = editor.sel;
  if (s?.kind === 'placed') { editor.placed = editor.placed.filter(p => p !== s.p); editor.sel = null; editor.commit('placed'); }
  else if (s?.kind === 'drawing') { editor.drawings = editor.drawings.filter(d => d !== s.d); editor.sel = null; editor.commit('drawings'); }
  else if (s?.kind === 'vehicle') { removeGroup(editor.data!, editor.VE, s.id); editor.sel = null; editor.commit('vehicles'); }
  else if (s?.kind === 'fieldedit') removeFieldEdit(s.what, s.i);
  else if (s?.kind === 'millbuilding') removeMillBuilding(s.i);
  else if (s?.kind === 'savegame' && !isRemoved(s.p)) toggleRemoved(s.p);   // tas bort vid nästa bygge
}

/** Lasso: bästa moddbyggnaden på varje kontur utan byggnad inne i slingan. */
export function lassoFill(poly: Pt[], cands: CatalogItem[]) {
  const d = editor.data!, done = new Set(editor.placed.map(p => p.ref));
  if (!cands.length) { editor.note('Inga byggnader i katalogen matchar filtret.', 'fel'); return; }
  let n = 0, skip = 0;
  for (const b of d.buildings) {
    if (done.has(b.id) || (editor.opts.hideSmall && b.area < 30) || !inside([b.cx, b.cy], poly)) continue;
    let best: CatalogItem | null = null, bs = Infinity;
    for (const c of cands) { const s = fit(b, c); if (s < bs) { bs = s; best = c; } }
    if (!best || bs > editor.opts.lassoMax) { skip++; continue; }
    editor.placed.push(placeOnContour(b, best)); n++;
  }
  editor.sel = null; editor.commit('placed');
  editor.note(`${n} byggnader placerade` + (skip ? `, ${skip} konturer utan byggnad inom ${editor.opts.lassoMax} m avvikelse` : '') + '.');
}

// --- Ritningar ------------------------------------------------------------------------------------
/** Penseldraget slås ihop med (eller dras bort från) ytor av samma typ som det rör (servern räknar). */
export async function finishBrush(pts: Pt[], erase: boolean) {
  const r = editor.opts.brushRadius, type = editor.opts.areaType, bb = bboxOf(pts, r);
  const grashojd = type === 'gräshöjd' ? editor.opts.grassKind : undefined;    // olika höjder slås inte ihop
  const targets = editor.drawings.filter(d => d.kind === 'yta' && d.type === type && d.grashojd === grashojd
    && overlaps(bboxOf(d.points!), bb));
  if (erase && !targets.length) return;
  try {
    const res = await api.geomStroke({ points: pts, radius: r, erase, simplify: 0.5, with: targets.map(d => d.points!) });
    const at = targets.length ? editor.drawings.indexOf(targets[0]) : editor.drawings.length;
    const rest = editor.drawings.filter(d => !targets.includes(d));
    rest.splice(Math.min(at, rest.length), 0, ...res.polygons.map(p => ({ kind: 'yta' as const, type, points: p,
                                                                         ...(grashojd ? { grashojd } : {}),
                                                                         ...(type === 'höjd' || type === 'åkerholme' ? { terrang: { ...(targets[0]?.terrang || TERRAIN_NEW) } } : {}) })));
    editor.drawings = rest; editor.sel = null; editor.commit('drawings');
  } catch (e) { editor.note('Penseln: ' + (e as Error).message, 'fel'); }
}

/** Höjdpenselns drag och klonpenselns kloner: ändrar bara höjden, ritas som breda drag. */
export const isHeightDrawing = (d: Drawing) => d.kind === 'höjddrag' || d.kind === 'höjdklon';

/** Klonpenselns drag: höjden kopieras från källan, på samma avstånd som när första draget gjordes. */
export function finishCloneStroke(pts: Pt[]) {
  const cb = editor.opts.cloneBrush;
  if (!pts.length || !cb.source) return;
  cb.offset ||= [Math.round((cb.source[0] - pts[0][0]) * 10) / 10, Math.round((cb.source[1] - pts[0][1]) * 10) / 10];
  editor.drawings.push({ kind: 'höjdklon', points: pts, bredd: cb.bredd, kalla: [...cb.offset] as Pt, styrka: cb.styrka,
                         ...(cb.forma ? { forma: true } : {}) });
  editor.commit('drawings');
}

/** Höjdpenselns drag: höjer marken längs draget (sänker med Shift), med penselns bredd och höjd. */
export function finishHeightStroke(pts: Pt[], lower: boolean) {
  const { bredd, meter } = editor.opts.heightBrush;
  if (!pts.length || !meter || bredd <= 0) return;
  editor.drawings.push({ kind: 'höjddrag', points: pts, bredd, meter: lower ? -Math.abs(meter) : Math.abs(meter) });
  editor.commit('drawings');
}

export function finishCurrent() {
  const c = editor.current;
  if (!c) return;
  const pts = (c.points || []).filter((p, i, a) => i === 0 || Math.hypot(p[0] - a[i - 1][0], p[1] - a[i - 1][1]) > 0.5);
  if (c.kind === 'delning') {                                    // Fält-läget: delningslinjen till faltandringar.json
    if (pts.length >= 2) {
      editor.FE.dela.push(pts);
      editor.sel = { kind: 'fieldedit', what: 'dela', i: editor.FE.dela.length - 1 };
      editor.commit('falt');
    }
  } else if (pts.length >= (isArea(c) ? 3 : 2)) {
    c.points = pts;
    editor.drawings.push(c);
    editor.sel = { kind: 'drawing', d: editor.drawings[editor.drawings.length - 1], pt: -1 };
    editor.commit('drawings');
  }
  editor.current = null; editor.tool = 'valj';
}

export function removePoint(d: Drawing, i: number) {
  if (!d.points || d.points.length <= (isArea(d) ? 3 : 2)) return;
  d.points.splice(i, 1);
  if (editor.sel?.kind === 'drawing') editor.sel.pt = -1;
  editor.commit('drawings');
}

/** Dela en ritad väg eller ett vattendrag vid styrpunkt i. */
export function splitAt(d: Drawing, i: number) {
  if (!d.points || i <= 0 || i >= d.points.length - 1) return;
  const rest: Drawing = JSON.parse(JSON.stringify(d));
  delete rest.ersatter;
  rest.points = d.points.slice(i); d.points = d.points.slice(0, i + 1);
  editor.drawings.splice(editor.drawings.indexOf(d) + 1, 0, rest);
  editor.commit('drawings');
}

/** Väglinjer som en ny väg kan fästa mot. */
function netLines(exclude: Drawing | null): Pt[][] {
  const gone = replacedIds(), d = editor.data!;
  return d.roads.filter(f => !gone.has(f.id)).map(f => f.points)
    .concat(editor.drawings.filter(x => x.kind === 'väg' && x !== exclude && x.points).map(x => curve(x.points!, x.kurva)));
}

/** Närmaste punkt på en annan väg inom reach meter (korsningar). */
export function snapPoint(p: Pt, exclude: Drawing | null, reach = 3): Pt {
  let best: Pt | null = null, bd = reach;
  for (const line of netLines(exclude)) for (let i = 0; i < line.length - 1; i++) {
    const { q, d } = nearestOnSegment(p, line[i], line[i + 1]);
    if (d < bd) { bd = d; best = [Math.round(q[0] * 10) / 10, Math.round(q[1] * 10) / 10]; }
  }
  return best || p;
}

/** Ta över en väg eller ett vatten från datan som en ritad kopia. */
export function adoptGen(what: 'väg' | 'vatten', f: GenRoad | GenWater): Drawing {
  editor.drawings.push(genToDrawing(what, f));
  const made = editor.drawings[editor.drawings.length - 1];
  editor.sel = { kind: 'drawing', d: made, pt: -1 };
  editor.commit('drawings');
  return made;
}
/** En väg eller ett vatten från datan som en ritning (en kopia som ersätter originalet), utan att spara. */
function genToDrawing(what: 'väg' | 'vatten', f: GenRoad | GenWater): Drawing {
  const d = editor.data!;
  let n: Drawing;
  if (what === 'väg') {
    const [layer, width] = d.roadStyle[f.klass] || ['gravel01', 4];
    n = { kind: 'väg', profil: '', type: layer === 'asphalt01' ? 'asfaltväg' : 'grusväg', width, kurva: 0,
          vagren: { bredd: 0, typ: 'gräs' }, points: f.points.map(p => [...p] as Pt), ersatter: f.id };
  } else if ((f as GenWater).linje) {
    n = { kind: 'vatten', type: 'bäck', bredd: d.waterLines['bäck']?.[0] ?? 2.4, djup: d.waterLines['bäck']?.[1] ?? 0.7, kurva: 0,
          points: f.points.map(p => [...p] as Pt), ersatter: f.id };
  } else {
    n = { kind: 'vatten', type: 'sjö', djup: d.waterAreas['sjö'] ?? 2, points: f.points.map(p => [...p] as Pt), ersatter: f.id };
  }
  return n;
}

// --- Slå ihop vägar och vattendrag ---------------------------------------------------------------------
/** En väg eller ett vattendrag, ritad eller från datan, som kan slås ihop. */
export type NetPart = { d: Drawing } | { what: 'väg' | 'vatten'; f: GenRoad | GenWater };
const LINE_MAX_GAP = 200;      // m: längre glapp är troligen ett misstag

/** Vad delen är för ihopslagning: väg, vattendrag, eller null (en vattenyta eller annat). */
export function netKind(p: NetPart): 'väg' | 'vatten' | null {
  if ('d' in p) return p.d.kind === 'väg' ? 'väg' : isWaterLine(p.d) ? 'vatten' : null;
  return p.what === 'väg' ? 'väg' : (p.f as GenWater).linje ? 'vatten' : null;
}
/** Det valda som en del att slå ihop, eller null. */
export function selectedNet(): NetPart | null {
  const s = editor.sel;
  if (s?.kind === 'drawing') return { d: s.d };
  if (s?.kind === 'gen') return { what: s.what, f: s.f };
  return null;
}
export const sameNet = (a: NetPart, b: NetPart) => ('d' in a && 'd' in b ? a.d === b.d : 'f' in a && 'f' in b && a.f.id === b.f.id);

/** Slå ihop b med a till en ritad väg eller ett ritat vattendrag med a:s inställningar. Ändarna som ligger
 *  närmast varandra fogas ihop, och ett glapp blir en rak bit. Det ihopslagna ersätter allt från datan som
 *  delarna bestod av ("ersatter" och "ersatter_fler"). Returnerar ett felmeddelande, eller null. */
export function joinNet(a: NetPart, b: NetPart): string | null {
  const ka = netKind(a), kb = netKind(b);
  if (!ka || !kb) return 'Bara vägar och vattendrag (inte sjöar och dammar) kan slås ihop.';
  if (ka !== kb) return 'En väg och ett vattendrag kan inte slås ihop.';
  if (sameNet(a, b)) return 'Välj en annan väg eller ett annat vattendrag.';
  const da = 'd' in a ? a.d : genToDrawing(a.what, a.f), db = 'd' in b ? b.d : genToDrawing(b.what, b.f);
  if (!da.points?.length || !db.points?.length) return 'Någon av dem saknar punkter.';
  const { pts, gap } = joinLines(da.points, db.points);
  if (gap > LINE_MAX_GAP) return `Ändarna ligger ${Math.round(gap)} m från varandra. Rita hellre en ny ${ka === 'väg' ? 'väg' : 'bit'} mellan dem.`;
  const ids = [da.ersatter, ...(da.ersatter_fler || []), db.ersatter, ...(db.ersatter_fler || [])].filter(Boolean) as string[];
  da.points = pts;
  if (ids.length) { da.ersatter = ids[0]; if (ids.length > 1) da.ersatter_fler = ids.slice(1); else delete da.ersatter_fler; }
  if ('d' in b) editor.drawings = editor.drawings.filter(x => x !== b.d);
  if (!('d' in a)) editor.drawings.push(da);
  const made = 'd' in a ? a.d : editor.drawings[editor.drawings.length - 1];
  editor.sel = { kind: 'drawing', d: made, pt: -1 };
  editor.commit('drawings');
  editor.note(gap >= 0.5 ? `Ihopslagna. Glappet på ${gap.toLocaleString('sv-SE')} m fylls med en rak bit.` : 'Ihopslagna.');
  return null;
}

export function removeGen(what: 'väg' | 'vatten', f: GenRoad | GenWater) {
  editor.drawings.push({ kind: 'bort', ersatter: f.id, vad: what === 'väg' ? f.klass : (f as GenWater).linje ? 'vattendrag' : 'vattenyta' });
  editor.sel = null; editor.commit('drawings');
}

// --- Fält och markytor från bygget -----------------------------------------------------------------
/** Ta över ett fält (alla delar av skiftet) som ritade åkrar med flyttbara hörn. */
export function adoptField(id: string): Drawing[] {
  const parts = (editor.data?.fieldsBase || []).filter(f => f.id === id);
  if (!parts.length) return [];
  for (const f of parts)
    editor.drawings.push({ kind: 'yta', type: 'åker', points: f.poly.map(p => [...p] as Pt), ersatter: id, grodkod: f.kod, block: f.block,
                           ...(f.halen?.length ? { halen: f.halen.map(h => h.map(p => [...p] as Pt)) } : {}) });
  editor.sel = { kind: 'drawing', d: editor.drawings[editor.drawings.length - parts.length], pt: -1 };
  editor.commit('drawings');
  if (parts.length > 1) editor.note(`Skiftet har ${parts.length} delar (vägar eller vatten delar det). Alla togs över.`);
  return editor.drawings.slice(editor.drawings.length - parts.length);
}

export function removeField(id: string) {
  editor.drawings.push({ kind: 'bort', ersatter: id, vad: 'fält' });
  editor.sel = null; editor.commit('drawings');
}

/** Ta över en tomt eller gårdsplan som en ritad yta (med sina hål). */
export function adoptLand(a: LandArea): Drawing {
  editor.drawings.push({ kind: 'yta', type: a.klass, points: a.points.map(p => [...p] as Pt),
                         halen: a.halen.map(h => h.map(p => [...p] as Pt)), ersatter: a.id });
  const made = editor.drawings[editor.drawings.length - 1];
  editor.sel = { kind: 'drawing', d: made, pt: -1 };
  editor.commit('drawings');
  return made;
}

/** Punkterna i det valda från datan (fält, tomt, väg, vatten), en lista per del, och om de är slutna. */
export function genParts(): { pts: Pt[]; closed: boolean }[] {
  const s = editor.sel;
  if (s?.kind === 'gen') return [{ pts: s.f.points, closed: s.what === 'vatten' && !(s.f as GenWater).linje }];
  if (s?.kind === 'genland') return [{ pts: s.a.points, closed: true }];
  if (s?.kind === 'genfield') return (editor.data?.fieldsBase || []).filter(f => f.id === s.id).map(f => ({ pts: f.poly, closed: true }));
  return [];
}

/** Ta över det valda från datan och ge tillbaka ritningen för del nummer part (samma punkter). */
export function adoptSelected(part: number): Drawing | null {
  const s = editor.sel;
  if (s?.kind === 'gen') return adoptGen(s.what, s.f);
  if (s?.kind === 'genland') return adoptLand(s.a);
  if (s?.kind === 'genfield') return adoptField(s.id)[part] || null;
  return null;
}

export function removeLand(a: LandArea) {
  editor.drawings.push({ kind: 'bort', ersatter: a.id, vad: a.klass });
  editor.sel = null; editor.commit('drawings');
}

// --- Träd -----------------------------------------------------------------------------------------
const square = (x: number, y: number, h = 1.5): Pt[] => [[x - h, y - h], [x + h, y - h], [x + h, y + h], [x - h, y + h]];

/** Ett träd från bygget bort: ett litet "inga träd"-område tar bort det vid nästa bygge. */
export function removeGenTree(x: number, y: number) {
  editor.drawings.push({ kind: 'yta', type: 'inga träd', points: square(x, y) });
  editor.commit('drawings');
}

/** Ett träd från bygget blir ett utsatt träd som går att flytta och byta art på. */
export function adoptGenTree(x: number, y: number, stage: string, rot?: number): Drawing {
  editor.drawings.push({ kind: 'yta', type: 'inga träd', points: square(x, y) });
  editor.drawings.push({ kind: 'träd', type: stage, art: stage.split('_')[0], points: [[x, y]],    // samma vridning som i spelet
                         vridning: Math.round(wrap180(rot ?? treeTurn(x, y)) * 10) / 10 });
  const d = editor.drawings[editor.drawings.length - 1];
  editor.sel = { kind: 'drawing', d, pt: -1 };
  return d;
}

export function newPlanting(kind: 'trädrad' | 'plantering'): Drawing {
  const t = editor.data!.treeTypes.find(t => t.stage === editor.opts.treeType) || editor.data!.treeTypes[0];
  const seed = Math.floor(Math.random() * 1e9), fri = editor.opts.treeFree ? { fri_hojd: editor.opts.treeFree } : {};
  return kind === 'trädrad'
    ? { kind, type: t.stage, art: t.art, avstand: 8, sidor: 2, forskjutning: 4, jitter: 0.15, blandad: false, seed, points: [], ...fri }
    : { kind, type: t.stage, art: t.art, avstand: 6, kant: 1, jitter: 0.5, blandad: true, seed, points: [], ...fri };
}

export function newRoad(): Drawing {
  const [type, width] = editor.data!.profiles[editor.opts.roadProfile] || ['grusväg', 3.5];
  return { kind: 'väg', profil: editor.opts.roadProfile, type, width, kurva: 0.5, vagren: { bredd: 0, typ: 'gräs' }, points: [] };
}

export function newWater(): Drawing {
  const d = editor.data!, t = editor.opts.waterType, line = d.waterLines[t];
  return line ? { kind: 'vatten', type: t, bredd: line[0], djup: line[1], kurva: 0.5, points: [],
                  ...(t === 'dike' && editor.opts.dryDitch ? { torrt: true } : {}) }
              : { kind: 'vatten', type: t, djup: d.waterAreas[t], points: [] };
}

// --- Staket och dekorationer (läget Detaljer, detaljer.ts) ----------------------------------------
export type DetailPick = 'staket' | 'dekoration' | 'stolpe' | 'modell';

/** Modellen ur katalogen: till nya staket eller dekorationer, eller till det valda staketets stolpe eller sektion
 *  (dekorationens modell). Måtten hämtas från servern först, så att den läggs ut rätt direkt. */
export async function pickDetailModel(what: DetailPick, c: CatalogItem) {
  const d = editor.sel?.kind === 'drawing' && isDetail(editor.sel.d) ? editor.sel.d : null;
  const m0: DetailModel = { fil: c.path, namn: c.name, mod: c.mod };
  // Verktyget går att använda direkt; måtten kommer när servern har läst modellen (första gången kan det ta en stund)
  if (what === 'staket' || what === 'dekoration') {
    if (what === 'staket') editor.opts.fenceModel = m0; else editor.opts.decoModel = m0;
    if (editor.tool !== what) editor.setTool(what);             // setTool växlar av ett verktyg som redan är valt
  }
  const m = await measure(m0);
  if (!m.matt) { editor.note(`Kunde inte läsa måtten för ${c.name}. Den läggs ut med standardmått, och 3D-vyn visar en låda.`, 'fel'); return; }
  if (what === 'staket' && editor.opts.fenceModel?.fil === m.fil) editor.opts.fenceModel = m;
  else if (what === 'dekoration' && editor.opts.decoModel?.fil === m.fil) editor.opts.decoModel = m;
  else if (d && (what === 'stolpe' || what === 'modell')) { setDetailModel(d, what, m); return; }
  // det som hann ritas innan måtten kom får dem nu
  let changed = false;
  for (const x of editor.drawings) for (const k of ['modell', 'stolpe'] as const) {
    const xm = x[k];
    if (isDetail(x) && xm && xm.fil === m.fil && !xm.nod && !xm.matt) { xm.matt = m.matt; xm.mitt = m.mitt; changed = true; }
  }
  if (changed) editor.commit('drawings');
}

/** Byt det valda staketets sektion eller stolpe, eller dekorationens modell. */
export function setDetailModel(d: Drawing, what: 'stolpe' | 'modell', m: DetailModel | null) {
  if (what === 'stolpe') { if (m) d.stolpe = m; else delete d.stolpe; }
  else if (m) {
    d.modell = m;
    if (d.kind === 'staket') { delete d.avstand; editor.opts.fenceModel = m; } else editor.opts.decoModel = m;
  }
  editor.commit('drawings');
}

export function newFence(): Drawing {
  return { kind: 'staket', modell: { ...editor.opts.fenceModel! }, luta: true, points: [] };
}

export function placeDecoration(at: Pt) {
  const m = editor.opts.decoModel;
  if (!m) return;
  editor.drawings.push({ kind: 'dekoration', modell: { ...m }, points: [at], vridning: 0 });
  editor.sel = { kind: 'drawing', d: editor.drawings[editor.drawings.length - 1], pt: -1 };
  editor.commit('drawings');
}

// --- Maskiner -------------------------------------------------------------------------------------
export function addVehicle(at: Pt) {
  const v = editor.opts.newVehicle;
  if (!v) return;
  const id = 'ny' + Date.now();
  editor.VE.nya.push({ id, file: v.file, mod: v.mod || null, name: v.name, x: at[0], y: at[1], rot: 0 });
  editor.sel = { kind: 'vehicle', id }; editor.opts.newVehicle = null; editor.tool = 'valj';
  editor.commit('vehicles');
}

export const vehicleCount = () => (editor.data ? allVehicles(editor.data, editor.VE).length : 0);
