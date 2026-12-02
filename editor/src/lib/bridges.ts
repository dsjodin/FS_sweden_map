// Broarna där vägar korsar vatten. Förhandsvisningen (scripts/broar.py) räknar ut korsningarna och
// broarna; det du ändrar sparas i editor.broar (maps/<namn>/broar.json), som gäller korsningen närmast.
import { corners } from './geo';
import { editor } from './state.svelte';
import type { Bridge, BridgeSettings, Pt } from './types';
import { ui } from './ui.svelte';

const MATCH = 12;   // m, som broar.MATCH
const END = 2;      // m, som broar.END
const MOUTH = 0.3, PIPE_OUT = 0.6, GRID = 2, MOUTH_CLEAR = 0.5;   // m, som broar.MOUTH, PIPE_OUT, GRID och MOUTH_CLEAR

export const allBridges = (): Bridge[] => ui.preview?.broar || [];

/** Vägens riktning vid korsningen (utan vridningen) och korsningens läge (utan förskjutningen). */
export function base(b: Bridge): { at: Pt; u: Pt; angle: number } {
  const angle = b.angle - b.vridning, r = (angle * Math.PI) / 180, u: Pt = [Math.cos(r), Math.sin(r)];
  return { at: [b.x - u[0] * b.skift, b.y - u[1] * b.skift], u, angle };
}

/** Inställningarna för bron (närmast korsningen), eller en ny post om create. */
export function settingsFor(b: Bridge, create = false): BridgeSettings | null {
  const { at } = base(b);
  let best: BridgeSettings | null = null, bd = MATCH;
  for (const s of editor.broar) { const d = Math.hypot(s.x - at[0], s.y - at[1]); if (d < bd) { bd = d; best = s; } }
  if (!best && create) {
    editor.broar.push({ x: Math.round(at[0] * 10) / 10, y: Math.round(at[1] * 10) / 10 });
    best = editor.broar[editor.broar.length - 1];
  }
  return best;
}

/** Brons läge och mått som de är nu (inställningarna, även innan förhandsvisningen hunnit räkna om). */
export function shape(b: Bridge) {
  const s = settingsFor(b), { at, u, angle } = base(b);
  const skift = s?.skift ?? 0, vrid = s?.vridning ?? 0;
  return { x: at[0] + u[0] * skift, y: at[1] + u[1] * skift, angle: angle + vrid,
           langd: s?.langd ?? b.span + 2 * END, bredd: s?.bredd ?? b.road + 1, typ: s?.typ ?? b.typ };
}

/** Trummans rör: längd (längs vattnet) och diameter, som broar._pipe_axis. */
export function pipe(b: Bridge) {
  const s = settingsFor(b), vrid = s?.vridning ?? 0, flow = b.flow - b.vridning + vrid, road = b.angle - b.vridning + vrid;
  const sin = Math.max(Math.abs(Math.sin(((flow - road) * Math.PI) / 180)), 0.35);
  const diameter = s?.diameter ?? b.diameter ?? 1;
  // Mynningen två höjdkartsrutor (tvärs vägen) utanför vägkanten, så att varken vägbanan eller marken vid
  // mynningen vägs ihop med gropen respektive vägbanken. ror: vattnet följer vägen en bit (broar._pipe_axis).
  const r = (road * Math.PI) / 180, cell = GRID * (Math.abs(Math.cos(r)) + Math.abs(Math.sin(r)));
  const half = Math.max((b.road / 2 + 2 * cell + 0.1) / sin + MOUTH_CLEAR, (b.road / 2 + MOUTH) / sin + PIPE_OUT, b.ror || 0);
  return { length: 2 * half, diameter, flow };
}

export function rect(b: Bridge): Pt[] {
  const g = shape(b);
  if (g.typ === 'trumma') { const p = pipe(b); return corners({ x: g.x, y: g.y, w: p.length, l: Math.max(p.diameter, 1), rot: p.flow }); }
  return corners({ x: g.x, y: g.y, w: g.langd, l: g.bredd, rot: g.angle });
}

/** Ändra en inställning och spara (ett steg att ångra). */
export function setBridge<K extends keyof BridgeSettings>(b: Bridge, key: K, value: BridgeSettings[K]) {
  const s = settingsFor(b, true)!;
  if (value === null || value === undefined) delete s[key]; else s[key] = value;
  editor.commit('broar');
}

/** Tillbaka till standard: inställningarna för bron tas bort. */
export function resetBridge(b: Bridge) {
  const s = settingsFor(b);
  if (!s) return;
  editor.broar = editor.broar.filter(x => x !== s);
  editor.commit('broar');
}
