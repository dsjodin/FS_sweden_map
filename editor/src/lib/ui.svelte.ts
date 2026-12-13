// Gränssnittets tillstånd: bakgrund och lager, tema, fönster, förhandsvisningen och bygget.
import { api, saved } from './api';
import { editor } from './state.svelte';
import type { MapFile, PreviewMeta } from './types';

export type Base = 'marklager' | 'overview' | 'ortofoto' | 'markomraden' | 'preview' | 'none';
export type Layer = 'foot' | 'areas' | 'land' | 'net' | 'placed' | 'trees' | 'genTrees' | 'vehicles' | 'start' | 'ortho'
  | 'sparfil' | 'falt' | 'warn' | 'hojdandring' | 'detaljer';

function stored<T>(key: string, fallback: T): T {
  try { const v = localStorage.getItem('byggeditor2.' + key); return v === null ? fallback : JSON.parse(v); } catch { return fallback; }
}
function store(key: string, v: unknown) { try { localStorage.setItem('byggeditor2.' + key, JSON.stringify(v)); } catch { /* privat läge */ } }

class UI {
  base = $state<Base>(stored('base', 'preview'));
  layers = $state<Record<Layer, boolean>>({ foot: true, areas: true, land: true, net: true, placed: true, trees: true, genTrees: true,
                                            vehicles: true, start: true, ortho: false, sparfil: true, falt: true, warn: true, hojdandring: true, detaljer: true,
                                            ...stored('layers', {}) });
  orthoOpacity = $state<number>(stored('orthoOpacity', 0.4));
  theme = $state<'ljust' | 'mörkt' | 'system'>(stored('theme', 'system'));
  zoom = $state(0);

  catalogOpen = $state(false);
  /** Katalogen öppnad för att lägga till en byggnad vid spannmålsmottagningen (Start-läget), eller för att välja
   *  modellen till ett staket, en stolpe eller en dekoration (läget Detaljer, actions.pickDetailModel). */
  catalogFor = $state<'mottagning' | 'staket' | 'dekoration' | 'stolpe' | 'modell' | null>(null);
  shortcutsOpen = $state(false);
  logOpen = $state(false);
  tiderOpen = $state(false);
  claudeOpen = $state(false);

  preview = $state<PreviewMeta | null>(null);
  previewError = $state<string | null>(null);
  previewBusy = $state(false);
  /** 3D-vyns tider i ms för den senaste öppningen eller uppdateringen (scene3d.timings). */
  tider3d = $state<Record<string, number> | null>(null);
  building = $state(false);
  buildLog = $state('');
  /** Kartans zip-fil från senaste bygget, att ladda ner (Toolbar). */
  mapFile = $state<MapFile | null>(null);
  downloadOpen = $state(false);
  /** Ökas när förhandsvisningen eller bygget ger nya bilder (bakgrunderna laddas om). */
  version = $state(0);
  onPreview: (m: PreviewMeta) => void = () => {};
  onBuilt: () => void = () => {};

  private timer: ReturnType<typeof setTimeout> | undefined;
  private again = false;

  async refreshMapFile() {
    try { this.mapFile = await api.mapFile(); } catch { /* servern utan /api/karta: ingen knapp */ }
  }

  /** Ett verktyg ur verktygsfältet eller tangentbordet: de som behöver en modell öppnar katalogen. */
  pickTool(id: string) {
    if (id === 'fri' || id === 'nyfordon') { this.catalogOpen = true; return; }
    editor.setTool(id);
    const need = id === 'staket' ? !editor.opts.fenceModel : id === 'dekoration' ? !editor.opts.decoModel : false;
    if (need && editor.tool === id) { this.catalogFor = id as 'staket' | 'dekoration'; this.catalogOpen = true; }
  }
  /** Katalogen för läget Detaljer: modellen till nya staket eller dekorationer, eller till det valda. */
  chooseModel(what: 'staket' | 'dekoration' | 'stolpe' | 'modell') { this.catalogFor = what; this.catalogOpen = true; }

  persist() {
    store('base', this.base); store('layers', this.layers); store('orthoOpacity', this.orthoOpacity); store('theme', this.theme);
  }

  /** Räkna om förhandsvisningen en halv sekund efter senaste ändringen. */
  schedulePreview() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.runPreview(), 500);
  }

  async runPreview() {
    if (this.previewBusy) { this.again = true; return; }
    this.previewBusy = true;
    try {
      const m = await api.preview($state.snapshot(editor.drawings), $state.snapshot(editor.kanter), $state.snapshot(editor.broar));
      this.preview = m; this.previewError = null; this.version++;
      this.onPreview(m);
    } catch (e) {
      this.previewError = (e as Error).message;
    } finally {
      this.previewBusy = false;
      if (this.again) { this.again = false; this.schedulePreview(); }
    }
  }

  async build() {
    if (this.building) return;
    this.building = true; this.buildLog = 'Sparar och startar bygget. Det tar en till två minuter …\n';
    try {
      const snap = <T>(v: T): T => $state.snapshot(v) as T;
      const ok = await Promise.all([api.savePlaced(snap(editor.placed)), api.saveDrawings(snap(editor.drawings)),
                         api.saveStart(snap(editor.start)), api.saveVehicles(snap(editor.VE)), api.saveKanter(snap(editor.kanter)),
                         api.saveBroar(snap(editor.broar)), api.saveFields(snap(editor.FE)),
                         api.savePlacementsRemoved(snap(editor.plRemoved)), api.saveKlimat(snap(editor.klimat))]);
      if (!ok.every(Boolean) || !(await saved())) {
        this.building = false; this.buildLog += 'Allt kunde inte sparas, så bygget startade inte. Se meddelandet överst.\n';
        this.logOpen = true; return;
      }
      const r = await api.buildStart();
      if (!r.ok) this.buildLog += 'Ett bygge pågår redan, visar dess logg.\n';
    } catch (e) {
      this.building = false; this.buildLog += 'Kunde inte nå servern: ' + e + '\n'; return;
    }
    const poll = async () => {
      try {
        const s = await api.buildStatus();
        this.building = s.running; this.buildLog = s.log || this.buildLog;
      } catch { this.buildLog += '.'; }
      if (this.building) { setTimeout(poll, 1500); return; }
      const ok = /Klart \(kod 0\)/.test(this.buildLog);
      editor.note(ok ? 'Kartan är byggd.' : 'Bygget misslyckades, se loggen.', ok ? 'info' : 'fel');
      if (!ok) this.logOpen = true;
      this.onBuilt();
      this.refreshMapFile();
    };
    setTimeout(poll, 800);
  }
}

export const ui = new UI();
