// Editorns gemensamma tillstånd: datan, ändringarna (byggnader, ritningar, start, maskiner),
// läge och verktyg, det valda objektet, ångra och gör om, och sparandet till byggeditor.py.
import { api } from './api';
import type { BridgeSettings, Building, Data, Drawing, GenRoad, GenWater, GrassKind, Kanter, LandArea, Placed, Pt, Start, VehicleEdits } from './types';

export type Mode = 'bygg' | 'mala' | 'vag' | 'trad' | 'start' | 'fordon';
export type View = '2d' | '3d';

/** Det valda objektet. */
export type Selection =
  | { kind: 'placed'; p: Placed }
  | { kind: 'foot'; b: Building }
  | { kind: 'drawing'; d: Drawing; pt: number }
  | { kind: 'gen'; what: 'väg' | 'vatten'; f: GenRoad | GenWater }
  | { kind: 'genfield'; id: string }                // ett fält (skifte) från bygget
  | { kind: 'genland'; a: LandArea }                // en tomt eller gårdsplan från datan
  | { kind: 'bridge'; id: string }                  // en bro (korsning mellan väg och vatten)
  | { kind: 'vehicle'; id: string }
  | { kind: 'farm' }
  | null;

export interface Note { id: number; text: string; kind: 'info' | 'fel' }

type Part = 'placed' | 'drawings' | 'start' | 'vehicles' | 'doors' | 'kanter' | 'broar';
export const KANTER: Kanter = { akerkant: 0, vagkant: 0, vagren: 4, gras_mark: 'kort', gras_tomt: 'klippt', slaget: 1.5, akerren: 2 };
const HISTORY_MAX = 200;

class Editor {
  /** Datan från servern. Den ändras aldrig i editorn och är stor (tiotusentals träd), så den är inte
   *  djupt reaktiv: bara bytet av hela datan (efter ett bygge) märks. */
  data = $state.raw<Data | null>(null);
  placed = $state<Placed[]>([]);
  drawings = $state<Drawing[]>([]);
  start = $state<Start>({ gard: null, falt: [], bredd: 100, langd: 100, vridning: 0, byggnader: true, plana: true });
  VE = $state<VehicleEdits>({ flytt: {}, bort: [], nya: [], lankar: [], lossa: [] });
  doors = $state<Record<string, number>>({});
  kanter = $state<Kanter>({ ...KANTER });
  broar = $state<BridgeSettings[]>([]);

  mode = $state<Mode>('bygg');
  tool = $state<string>('valj');
  view = $state<View>('2d');
  sel = $state<Selection>(null);
  /** Ritningen som pågår (punkt för punkt) och penseldraget eller lassot (frihand). */
  current = $state<Drawing | null>(null);
  stroke = $state<{ pts: Pt[]; erase: boolean } | null>(null);
  cursor = $state<Pt | null>(null);
  /** Kort text om det som ligger under muspekaren (statusraden). */
  hover = $state<string | null>(null);

  opts = $state({
    areaType: 'gräs', grassKind: 'högt' as GrassKind, brushRadius: 6, lassoMax: 6, roadProfile: 'grusväg', waterType: 'bäck', treeType: '',
    catalogMod: '', catalogQuery: '', vehicleQuery: '', vehicleCategory: '', hideSmall: true, onlyOpen: false,
    freeItem: null as null | { path: string; name: string; width: number; length: number; mod: string; thumb?: string | null },
    newVehicle: null as null | { file: string; name: string; mod?: string },
  });
  notes = $state<Note[]>([]);
  history = $state<{ undo: { before: string; after: string; label: string }[]; redo: { before: string; after: string; label: string }[] }>(
    { undo: [], redo: [] });

  private lastSnap: string | null = null;
  private lastTime = 0;
  private timers: Partial<Record<Part, ReturnType<typeof setTimeout>>> = {};
  /** Anropas när ritningarna har ändrats (förhandsvisningen räknas om). */
  onDrawingsChanged: () => void = () => {};
  /** Anropas efter varje ändring (3D-vyn ritar om). */
  onChanged: () => void = () => {};

  load(d: Data) {
    this.data = d;
    const copy = <T>(v: T): T => structuredClone(v);      // det som redigeras får egna kopior
    this.placed = copy(d.placed || []);
    this.drawings = copy(d.drawings || []);
    this.doors = copy(d.doors || {});
    this.kanter = { ...KANTER, ...(d.kanter || {}) };
    this.broar = structuredClone(d.broar || []);
    this.VE = Object.assign({ flytt: {}, bort: [], nya: [], lankar: [], lossa: [] }, copy(d.vehicleEdits || {}));
    const s0 = copy(d.start || {});
    this.start = { gard: s0.gard || null, falt: s0.falt || [], bredd: s0.bredd || d.farmSize || 100,
                   langd: s0.langd || d.farmSize || 100, vridning: s0.vridning || 0,
                   byggnader: s0.byggnader !== false, plana: s0.plana !== false };
    if (!this.opts.treeType && d.treeTypes.length) this.opts.treeType = d.treeTypes[0].stage;
    if (!d.profiles[this.opts.roadProfile]) this.opts.roadProfile = Object.keys(d.profiles)[0] || 'grusväg';
    this.lastSnap = this.snapshot();
  }

  // --- Ändringar, sparande och historik -------------------------------------------------------
  private snapshot(): string {
    return JSON.stringify({ placed: this.placed, drawings: this.drawings, start: this.start, VE: this.VE, doors: this.doors, kanter: this.kanter, broar: this.broar });
  }

  private describe(before: string, after: string): string {
    const a = JSON.parse(before), b = JSON.parse(after);
    for (const [key, one, many] of [['placed', 'byggnad', 'byggnader'], ['drawings', 'ritning', 'ritningar']] as const) {
      const n0 = a[key].length, n1 = b[key].length;
      const cap = one[0].toUpperCase() + one.slice(1);
      if (n1 > n0) return n1 - n0 === 1 ? `Ny ${one}` : `${n1 - n0} nya ${many}`;
      if (n1 < n0) return n0 - n1 === 1 ? `${cap} borttagen` : `${n0 - n1} ${many} borttagna`;
      if (JSON.stringify(a[key]) !== JSON.stringify(b[key])) return `${cap} ändrad`;
    }
    if (JSON.stringify(a.start) !== JSON.stringify(b.start)) return 'Startgård eller startfält ändrade';
    if (JSON.stringify(a.VE) !== JSON.stringify(b.VE)) return 'Maskiner ändrade';
    if (JSON.stringify(a.kanter) !== JSON.stringify(b.kanter)) return 'Kanter ändrade';
    if (JSON.stringify(a.broar) !== JSON.stringify(b.broar)) return 'Bro ändrad';
    return 'Dörrsida ändrad';
  }

  /** Efter varje avslutad ändring: spara de delar som ändrats och lägg ett steg i historiken.
   *  Flera små ändringar av samma sak inom en sekund (piltangenter, Q/E) blir ett steg. */
  commit(...parts: Part[]) {
    for (const p of parts) this.save(p);
    if (this.lastSnap === null) return;
    const s = this.snapshot();
    if (s === this.lastSnap) return;
    const label = this.describe(this.lastSnap, s), now = Date.now(), h = this.history, top = h.undo[h.undo.length - 1];
    if (top && top.label === label && label.endsWith('ändrad') && now - this.lastTime < 1000) top.after = s;
    else {
      h.undo.push({ before: this.lastSnap, after: s, label });
      if (h.undo.length > HISTORY_MAX) h.undo.shift();
    }
    h.redo = [];
    this.lastSnap = s; this.lastTime = now;
    if (parts.includes('drawings') || parts.includes('kanter') || parts.includes('broar')) this.onDrawingsChanged();
    this.onChanged();
  }

  private save(part: Part) {
    clearTimeout(this.timers[part]);
    this.timers[part] = setTimeout(() => {
      const snap = <T>(v: T): T => $state.snapshot(v) as T;
      if (part === 'placed') api.savePlaced(snap(this.placed));
      else if (part === 'drawings') api.saveDrawings(snap(this.drawings));
      else if (part === 'start') api.saveStart(snap(this.start));
      else if (part === 'vehicles') api.saveVehicles(snap(this.VE));
      else if (part === 'doors') api.saveDoors(snap(this.doors));
      else if (part === 'kanter') api.saveKanter(snap(this.kanter));
      else if (part === 'broar') api.saveBroar(snap(this.broar));
    }, 350);
  }

  private restore(s: string) {
    const o = JSON.parse(s);
    this.placed = o.placed; this.drawings = o.drawings; this.start = o.start; this.VE = o.VE; this.doors = o.doors;
    this.kanter = o.kanter || { ...KANTER };
    this.broar = o.broar || [];
    this.sel = null; this.current = null; this.lastSnap = s; this.lastTime = 0;
    for (const p of ['placed', 'drawings', 'start', 'vehicles', 'doors', 'kanter', 'broar'] as Part[]) this.save(p);
    this.onDrawingsChanged(); this.onChanged();
  }

  undo() { const e = this.history.undo.pop(); if (e) { this.history.redo.push(e); this.restore(e.before); } }
  redo() { const e = this.history.redo.pop(); if (e) { this.history.undo.push(e); this.restore(e.after); } }

  // --- Läge, verktyg och val --------------------------------------------------------------------
  setMode(m: Mode) {
    this.mode = m; this.tool = 'valj'; this.sel = null; this.current = null; this.stroke = null;
  }
  setTool(t: string) {
    this.tool = this.tool === t && t !== 'valj' ? 'valj' : t;
    this.current = null; this.stroke = null;
    if (this.tool !== 'valj') this.sel = null;
  }
  deselect() { this.sel = null; }

  note(text: string, kind: 'info' | 'fel' = 'info') {
    const id = Date.now() + Math.random();
    this.notes.push({ id, text, kind });
    setTimeout(() => { this.notes = this.notes.filter(n => n.id !== id); }, kind === 'fel' ? 7000 : 3500);
  }
}

export const editor = new Editor();
