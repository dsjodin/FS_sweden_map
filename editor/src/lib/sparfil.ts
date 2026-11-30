// Objekten från sparfilen (placeringar.json från import_savegame.py). De kan inte flyttas i editorn, bara
// tas bort vid nästa bygge: placeringar_bort.json, som build_map.load_placements läser. Ett borttaget objekt
// känns igen på filnamnet och läget (samma tolerans som i bygget).
import { editor } from './state.svelte';
import type { RemovedPlacement, SavegamePlacement } from './types';

const same = (r: RemovedPlacement, p: SavegamePlacement) =>
  r.filename === p.filename && Math.abs(r.x - p.position[0]) < 0.05 && Math.abs(r.z - p.position[2]) < 0.05;

export const placements = (): SavegamePlacement[] => editor.data?.placements || [];
export const isRemoved = (p: SavegamePlacement) => editor.plRemoved.some(r => same(r, p));

/** Namn och mått ur byggnadskatalogen, annars filnamnet och 8 × 8 m. */
export function sgInfo(p: SavegamePlacement): { name: string; w: number; l: number; guess: boolean } {
  const f = (p.filename || '').toLowerCase(), base = f.split('/').pop() || f;
  const cat = editor.data?.catalog || [];
  const c = cat.find(c => (c.path || '').toLowerCase() === f) || cat.find(c => (c.path || '').toLowerCase().split('/').pop() === base);
  return c ? { name: c.name, w: c.width, l: c.length, guess: !!c.guess } : { name: base.replace(/\.xml$/, ''), w: 8, l: 8, guess: true };
}
/** Läget i editorns koordinater (y norrut) och spelets vridning. */
export function sgPose(p: SavegamePlacement) {
  const i = sgInfo(p);
  return { x: p.position[0], y: -p.position[2], rot: (p.rotation || [0, 0, 0])[1], w: i.w, l: i.l };
}
export function toggleRemoved(p: SavegamePlacement) {
  if (isRemoved(p)) editor.plRemoved = editor.plRemoved.filter(r => !same(r, p));
  else editor.plRemoved.push({ filename: p.filename, x: p.position[0], z: p.position[2] });
  editor.commit('placeringar_bort');
}
