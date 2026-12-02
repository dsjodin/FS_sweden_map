// Fält-läget och spannmålsmottagningen. Fälten kommer från senaste bygget (build/<namn>/falt.json) och
// ändringarna sparas i faltandringar.json, som bygget gör (scripts/faltandringar.py): delningslinjer,
// sammanslagningar och grödor, med punkter inne i fälten så att valen håller när numren ändras.
import { corners, farmCorners, inside, wrap180 } from './geo';
import { editor } from './state.svelte';
import type { CatalogItem, Field, MillBuilding, Pt, Site } from './types';

export const FRUIT_SV: Record<string, string> = {
  wheat: 'vete', barley: 'korn', oat: 'havre', canola: 'raps', grass: 'gräs', plowed: 'plöjt', 'plöjt': 'plöjt',
};
export const FRUIT_COLOR: Record<string, string> = {
  wheat: '#e2b54a', barley: '#f0dc8c', oat: '#c9b98a', canola: '#f2df1c', grass: '#69b34c', plowed: '#8a5a35', 'plöjt': '#8a5a35',
};
export const fruitSv = (f: string | undefined) => FRUIT_SV[(f || '').toLowerCase()] || f || '';
export const money = (v: number) => Math.round(v).toLocaleString('sv-SE') + ' €';

/** Grödan som valts för fältet i editorn, om någon. */
export function cropOf(f: Field) { return editor.FE.groda.find(g => inField(g.punkt, f)); }
/** Punkten i fältet, inte i ett hål (en åkerholme). */
export const inField = (p: Pt, f: Field) => inside(p, f.poly) && !(f.halen || []).some(h => inside(p, h));
/** Grödan som fältet får: den valda, annars den från senaste bygget. Gemener, som falt.json. */
export function fruitOf(f: Field): string { const o = cropOf(f); return o ? o.groda.toLowerCase() : f.fruit; }

/** Välj gröda för fältet ('' = som i datan). at är en punkt inne i fältet. */
export function setCrop(f: Field, fruit: string, at: Pt) {
  editor.FE.groda = editor.FE.groda.filter(g => !inField(g.punkt, f));
  if (fruit) editor.FE.groda.push({ punkt: inField(at, f) ? at : f.poly[0], groda: fruit });
  editor.commit('falt');
}
export function removeFieldEdit(what: 'dela' | 'sla_ihop', i: number) {
  editor.FE[what] = editor.FE[what].filter((_, k) => k !== i);
  editor.sel = null;
  editor.commit('falt');
}
/** Slå ihop fältet (punkten a) med fältet där punkten b ligger. */
export function mergeFields(a: Pt, b: Pt) {
  editor.FE.sla_ihop.push([a, b]);
  editor.sel = { kind: 'fieldedit', what: 'sla_ihop', i: editor.FE.sla_ihop.length - 1 };
  editor.commit('falt');
}

// --- Spannmålsmottagningen ------------------------------------------------------------------------
/** Egen plats (start.json), eller null om bygget väljer eller den är bortvald. */
export const ownMill = () => (editor.start.mottagning ? editor.start.mottagning : null);
export const millState = (): 'bygget' | 'egen' | 'ingen' =>
  editor.start.mottagning === false ? 'ingen' : editor.start.mottagning ? 'egen' : 'bygget';
/** Ytans bredd och längd: vald i start.json, annars standarden från servern (fs25_objects.MILL_SIZE). */
export function millDims(): { bredd: number; langd: number } {
  const d = editor.data?.millSize || 110, s = editor.start;
  return { bredd: s.mottagning_bredd || d, langd: s.mottagning_langd || d };
}
export function setMillDims(bredd: number, langd: number) {
  const d = editor.data?.millSize || 110;
  if (bredd === d && langd === d) { delete editor.start.mottagning_bredd; delete editor.start.mottagning_langd; }
  else { editor.start.mottagning_bredd = bredd; editor.start.mottagning_langd = langd; }
  editor.commit('start');
}
/** Var bygget satte den senast (build/<namn>/platser.json). */
export const lastMill = (): Site | null => editor.data?.sites?.mottagning || null;
/** Rutan som visas: den egna, annars byggets så länge bygget väljer. */
export function shownMill(): { x: number; y: number; vridning: number; own: boolean } | null {
  const own = ownMill();
  if (own) return { ...own, own: true };
  const last = lastMill();
  return millState() === 'bygget' && last ? { x: last.x, y: last.y, vridning: last.vridning, own: false } : null;
}
export function millCorners(m: { x: number; y: number; vridning: number }): Pt[] {
  const { bredd, langd } = millDims();
  return farmCorners({ ...editor.start, bredd, langd, vridning: m.vridning }, m.x, m.y);
}
/** Gör byggets plats till en egen, så att den kan flyttas och vridas. */
export function adoptMill() {
  if (!ownMill()) {
    const m = shownMill() || { x: 0, y: 0, vridning: 0 };
    editor.start.mottagning = { x: m.x, y: m.y, vridning: m.vridning };
  }
  return editor.start.mottagning as { x: number; y: number; vridning: number };
}
export function placeMill(p: Pt) {
  const old = ownMill();
  editor.start.mottagning = { x: Math.round(p[0]), y: Math.round(p[1]), vridning: old?.vridning || 0 };
  editor.sel = { kind: 'mill' };
  editor.commit('start');
}
export function rotateMill(deg: number) {
  const m = adoptMill();
  m.vridning = wrap180((m.vridning || 0) + deg);
  editor.commit('start');
}
export function setMillState(s: 'bygget' | 'ingen') {
  if (s === 'ingen') editor.start.mottagning = false; else delete editor.start.mottagning;
  if (editor.sel?.kind === 'mill') editor.sel = null;
  editor.commit('start');
}

// --- Byggnaderna som bygget själv sätter ut, för 3D-vyn ------------------------------------------------
/** En byggnad i 3D-vyn: läge, spelets vridning och mått (lådan som visas tills modellen har laddats). */
export interface BuiltBuilding { x: number; y: number; rot: number; w: number; l: number; file: string }

/** Spelets filer i placeables.xml kan stå utan $ (data/placeables/…); modellerna hämtas som $data/…. */
const gameRef = (f: string) => (f.startsWith('data/') ? '$' + f : f);
function catalogSize(file: string, w: number, l: number): { w: number; l: number } {
  const f = gameRef(file).toLowerCase(), c = editor.data?.catalog.find(c => (c.path || '').toLowerCase() === f);
  return c && !c.guess && c.width && c.length ? { w: c.width, l: c.length } : { w, l };
}

/** Spannmålsmottagningen och spelets gårdsbyggnader där bygget sätter dem (fs25_objects.write_placeables). */
export function builtBuildings(): BuiltBuilding[] {
  const d = editor.data, s = editor.start, out: BuiltBuilding[] = [];
  if (!d) return out;
  for (const b of millBuildings()) out.push({ x: b.x, y: b.y, rot: b.rot, w: b.w, l: b.l, file: gameRef(b.file) });
  const farm = s.gard ? { x: s.gard[0], y: s.gard[1], vridning: s.vridning } : d.sites?.gard;
  if (farm && s.byggnader !== false) {
    const r = ((farm.vridning || 0) * Math.PI) / 180;
    for (const b of d.farmBuildings || []) {              // som obj.Site.at(dx, dz)
      const size = catalogSize(b.file, 12, 12);
      out.push({ x: farm.x + b.dx * Math.cos(r) - b.dz * Math.sin(r), y: farm.y + b.dx * Math.sin(r) + b.dz * Math.cos(r),
                 rot: wrap180(b.ry + (farm.vridning || 0)), w: size.w, l: size.l, file: gameRef(b.file) });
    }
  }
  return out;
}

// --- Byggnader vid spannmålsmottagningen ------------------------------------------------------------------
// Spelets grainMill.xml är bara säljfunktionen: en osynlig lossningsyta, en markör och en AI-väg, ingen byggnad.
// Byggnaderna väljs ur katalogen och står i mottagningens ram, så att de följer med när den flyttas eller vrids.
const at = (m: { x: number; y: number; vridning: number }, dx: number, dy: number): Pt => {
  const r = ((m.vridning || 0) * Math.PI) / 180;            // som obj.Site.at
  return [m.x + dx * Math.cos(r) - dy * Math.sin(r), m.y + dx * Math.sin(r) + dy * Math.cos(r)];
};
const list = (): MillBuilding[] => editor.start.mottagning_byggnader || [];
/** Byggnaderna i världen: läge, spelets vridning och mått, med sitt index i listan. */
export function millBuildings(): { i: number; x: number; y: number; rot: number; w: number; l: number; file: string; name: string }[] {
  const m = shownMill();
  if (!m) return [];
  return list().map((b, i) => { const [x, y] = at(m, b.dx, b.dy); return { i, x, y, rot: wrap180(b.rot + (m.vridning || 0)), w: b.w, l: b.l, file: b.file, name: b.name }; });
}
/** Byggnadens hörn i världen. */
export const millBuildingCorners = (b: { x: number; y: number; rot: number; w: number; l: number }) => corners(b);
/** Sticker byggnaden ut ur den planade ytan? */
export function outsideMill(b: { x: number; y: number; rot: number; w: number; l: number }): boolean {
  const m = shownMill();
  return !!m && corners(b).some(p => !inside(p, millCorners(m)));
}
export function addMillBuilding(c: CatalogItem) {
  const m = shownMill();
  if (!m) { editor.note('Placera mottagningen eller bygg kartan först, så att den har en plats.', 'fel'); return; }
  const prev = list()[list().length - 1];
  const dx = prev ? Math.round(prev.dx + (prev.w + c.width) / 2 + 3) : 0;
  editor.start.mottagning_byggnader = [...list(), { file: c.path, mod: c.mod, name: c.name, w: c.width, l: c.length, dx, dy: prev ? prev.dy : 0, rot: 0 }];
  editor.sel = { kind: 'millbuilding', i: list().length - 1 };
  editor.commit('start');
}
/** Flytta byggnaden till punkten p i världen (utan att spara: anroparen gör commit). */
export function moveMillBuilding(i: number, p: Pt) {
  const m = shownMill(), b = list()[i];
  if (!m || !b) return;
  const r = ((m.vridning || 0) * Math.PI) / 180, ex = p[0] - m.x, ey = p[1] - m.y;
  b.dx = Math.round((ex * Math.cos(r) + ey * Math.sin(r)) * 10) / 10;
  b.dy = Math.round((-ex * Math.sin(r) + ey * Math.cos(r)) * 10) / 10;
}
export function rotateMillBuilding(i: number, deg: number) {
  const b = list()[i];
  if (b) { b.rot = wrap180(b.rot + deg); editor.commit('start'); }
}
export function removeMillBuilding(i: number) {
  const rest = list().filter((_, k) => k !== i);
  if (rest.length) editor.start.mottagning_byggnader = rest; else delete editor.start.mottagning_byggnader;
  editor.sel = null;
  editor.commit('start');
}
/** Lossningsytans mitt i världen (där man lossar spannmålen), om spelets grainMill.i3d finns på servern.
 *  Modellen står vriden −90° plus ytans vridning (fs25_objects.write_placeables), i corners-ramen. */
export function millTriggerPoint(): Pt | null {
  const m = shownMill(), t = editor.data?.millTrigger;
  if (!m || !t) return null;
  const r = (wrap180(-90 + (m.vridning || 0)) * Math.PI) / 180;
  return [m.x + t[0] * Math.cos(r) + t[1] * Math.sin(r), m.y + t[0] * Math.sin(r) - t[1] * Math.cos(r)];
}
