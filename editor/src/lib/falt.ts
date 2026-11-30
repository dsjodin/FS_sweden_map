// Fält-läget och spannmålsmottagningen. Fälten kommer från senaste bygget (build/<namn>/falt.json) och
// ändringarna sparas i faltandringar.json, som bygget gör (scripts/faltandringar.py): delningslinjer,
// sammanslagningar och grödor, med punkter inne i fälten så att valen håller när numren ändras.
import { farmCorners, inside, wrap180 } from './geo';
import { editor } from './state.svelte';
import type { Field, Pt, Site } from './types';

export const FRUIT_SV: Record<string, string> = {
  wheat: 'vete', barley: 'korn', oat: 'havre', canola: 'raps', grass: 'gräs', plowed: 'plöjt', 'plöjt': 'plöjt',
};
export const FRUIT_COLOR: Record<string, string> = {
  wheat: '#e2b54a', barley: '#f0dc8c', oat: '#c9b98a', canola: '#f2df1c', grass: '#69b34c', plowed: '#8a5a35', 'plöjt': '#8a5a35',
};
export const fruitSv = (f: string | undefined) => FRUIT_SV[(f || '').toLowerCase()] || f || '';
export const money = (v: number) => Math.round(v).toLocaleString('sv-SE') + ' €';

/** Grödan som valts för fältet i editorn, om någon. */
export function cropOf(f: Field) { return editor.FE.groda.find(g => inside(g.punkt, f.poly)); }
/** Grödan som fältet får: den valda, annars den från senaste bygget. Gemener, som falt.json. */
export function fruitOf(f: Field): string { const o = cropOf(f); return o ? o.groda.toLowerCase() : f.fruit; }

/** Välj gröda för fältet ('' = som i datan). at är en punkt inne i fältet. */
export function setCrop(f: Field, fruit: string, at: Pt) {
  editor.FE.groda = editor.FE.groda.filter(g => !inside(g.punkt, f.poly));
  if (fruit) editor.FE.groda.push({ punkt: inside(at, f.poly) ? at : f.poly[0], groda: fruit });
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
export const millSize = () => editor.data?.millSize || 110;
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
  const s = millSize();
  return farmCorners({ ...editor.start, bredd: s, langd: s, vridning: m.vridning }, m.x, m.y);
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
