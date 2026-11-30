// Vanliga (icke-reaktiva) kopior av tillståndet, för loopar över mycket data. Att läsa ritningarnas
// punkter genom Svelte-proxyn tiotusentals gånger är det som gör editorn seg.
import { bboxOf, inside } from './geo';
import { editor } from './state.svelte';
import type { Pt } from './types';

export const plain = <T>(v: T): T => $state.snapshot(v) as T;

const CELL = 25;   // m, rutnätet för "inga träd"-ytorna

/** Ett test för om en punkt ligger i en "inga träd"-yta (träd från bygget som tagits bort). Ytorna
 *  kopieras en gång och läggs i ett rutnät, så att testet blir snabbt även för tiotusentals träd. */
export function noTreeTest(): (x: number, y: number) => boolean {
  const polys = editor.drawings.filter(d => d.kind === 'yta' && d.type === 'inga träd' && d.points)
    .map(d => { const pts = plain(d.points!) as Pt[]; return { pts, bb: bboxOf(pts) }; });
  if (!polys.length) return () => false;
  const grid = new Map<string, typeof polys>();
  for (const p of polys)
    for (let i = Math.floor(p.bb[0] / CELL); i <= Math.floor(p.bb[2] / CELL); i++)
      for (let j = Math.floor(p.bb[1] / CELL); j <= Math.floor(p.bb[3] / CELL); j++) {
        const k = i + ',' + j;
        (grid.get(k) || grid.set(k, []).get(k)!).push(p);
      }
  return (x, y) => {
    const list = grid.get(Math.floor(x / CELL) + ',' + Math.floor(y / CELL));
    return !!list && list.some(p => x >= p.bb[0] && x <= p.bb[2] && y >= p.bb[1] && y <= p.bb[3] && inside([x, y], p.pts));
  };
}
