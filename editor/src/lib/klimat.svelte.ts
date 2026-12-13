// Läget Klimat: SMHI:s och spelets värden från servern (klimat.smhi_info), och värdena som gäller
// (SMHI:s med ändringarna i klimat.json ovanpå), som panelen och diagrammet visar.
import { api } from './api';
import { editor } from './state.svelte';
import type { KlimatInfo, Season, SeasonKey, SeasonValues } from './types';

export const SEASON_KEYS: SeasonKey[] = ['var', 'sommar', 'host', 'vinter'];
export const SEASON_NAMES: Record<SeasonKey, string> = { var: 'Vår', sommar: 'Sommar', host: 'Höst', vinter: 'Vinter' };
export const SEASON_MONTHS: Record<SeasonKey, string> = { var: 'mars–maj', sommar: 'juni–aug', host: 'sep–nov', vinter: 'dec–feb' };
/** Vädertyperna: nyckel i klimat.json, namn, typeName i spelets fil och färg i diagrammet. */
export const WEATHER = [
  { key: 'sol', name: 'Sol', type: 'SUN', color: '#e8b931' },
  { key: 'moln', name: 'Moln', type: 'CLOUDY', color: '#9aa4ae' },
  { key: 'regn', name: 'Regn', type: 'RAIN', color: '#3f7fd0' },
  { key: 'sno', name: 'Snö', type: 'SNOW', color: '#b9d7f2' },
  { key: 'hagel', name: 'Hagel', type: 'HAIL', color: '#7b5ea7' },
  { key: 'tromb', name: 'Tromb', type: 'TWISTER', color: '#b5523b' },
] as const;
export type WeatherKey = typeof WEATHER[number]['key'];
export const BASE_NAMES = { mapEU: 'Europa (mapEU)', mapUS: 'USA (mapUS)', mapAS: 'Asien (mapAS)' } as const;
export type BaseKey = keyof typeof BASE_NAMES;

class KlimatState {
  info = $state<KlimatInfo | null>(null);
  loading = $state(false);
  error = $state<string | null>(null);
  private asked = '';

  /** Hämta SMHI:s och spelets värden för vald station och bas (bara om de ändrats). */
  async load(force = false) {
    const key = `${editor.klimat.station ?? ''}|${editor.klimat.bas ?? ''}`;
    if (!force && key === this.asked && (this.info || this.loading)) return;
    this.asked = key; this.loading = true; this.error = null;
    try {
      const info = await api.klimatInfo(editor.klimat.station, editor.klimat.bas);
      if (key === this.asked) this.info = info;
    } catch (e) {
      if (key === this.asked) this.error = (e as Error).message;
    } finally {
      if (key === this.asked) this.loading = false;
    }
  }

  /** Värdena som gäller för en årstid: SMHI:s med ändringarna ovanpå. */
  values(s: SeasonKey): SeasonValues | null {
    const d = this.info?.standard[s];
    return d ? { ...d, ...(editor.klimat.arstider?.[s] || {}) } as SeasonValues : null;
  }

  changed(s: SeasonKey): boolean { return Object.keys(editor.klimat.arstider?.[s] || {}).length > 0; }

  /** Sätt ett värde för en årstid. Samma värde som SMHI:s tar bort ändringen. */
  set(s: SeasonKey, k: keyof Season, v: number) {
    const all = editor.klimat.arstider ?? {};
    const own: Season = { ...(all[s] || {}) };
    const std = this.info?.standard[s]?.[k as keyof SeasonValues];
    if (std !== undefined && Math.abs(std - v) < 1e-9) delete own[k]; else own[k] = v;
    const next = { ...all, [s]: own };
    if (!Object.keys(own).length) delete next[s];
    if (Object.keys(next).length) editor.klimat.arstider = next; else delete editor.klimat.arstider;
    editor.commit('klimat');
  }

  /** Ta bort en ändring: SMHI:s värde gäller igen. */
  resetField(s: SeasonKey, k: keyof Season) {
    const std = this.info?.standard[s]?.[k as keyof SeasonValues];
    if (std !== undefined) this.set(s, k, std);
  }

  isChanged(s: SeasonKey, k: keyof Season): boolean { return editor.klimat.arstider?.[s]?.[k] !== undefined; }

  reset(s: SeasonKey) {
    const next = { ...(editor.klimat.arstider || {}) };
    delete next[s];
    if (Object.keys(next).length) editor.klimat.arstider = next; else delete editor.klimat.arstider;
    editor.commit('klimat');
  }

  /** Andelen (procent) för en vädertyp i en av spelets kartor, av alla vädertyper där. */
  gameShare(base: BaseKey, s: SeasonKey, type: string): number | null {
    const v = this.info?.spelkartor[base]?.arstider[s]?.vikter;
    if (!v) return null;
    const total = Object.values(v).reduce((a, b) => a + b, 0);
    return total ? Math.round(100 * (v[type] || 0) / total) : 0;
  }
}

export const klimat = new KlimatState();
