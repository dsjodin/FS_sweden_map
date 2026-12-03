// Startsidan, guiden för en ny karta och kartväljaren (byggeditor.py /api/kartor och /k/<namn>/api/forbered).
//
// Varje karta har sin adress, /k/<namn>/, och editorns anrop är relativa (api/data), så de hamnar på rätt
// karta. Startsidan ligger på /, guiden på /k/<namn>/forbered. De globala anropen (api/kartor, api/plats,
// api/lm) svarar servern på under alla adresser, så de är också relativa.
import type { JobsStatus, LmStatus, MapStatus, MapsOverview, Place } from './types';

export type Route = { view: 'start' } | { view: 'editor'; map: string } | { view: 'forbered'; map: string };

/** Vilken vy adressen visar. */
export function route(path = location.pathname): Route {
  const m = /\/k\/([a-z0-9_]+)(\/.*)?$/.exec(path);
  if (!m) return { view: 'start' };
  return (m[2] || '/').replace(/\/+$/, '') === '/forbered' ? { view: 'forbered', map: m[1] } : { view: 'editor', map: m[1] };
}

/** Serverns rot, också när byggeditorn ligger under en annan adress (en omvänd proxy). */
export function rootUrl(path = location.pathname): string {
  const i = path.indexOf('/k/');
  return i >= 0 ? path.slice(0, i + 1) : path.replace(/[^/]*$/, '');
}
export const mapUrl = (name: string, guide = false) => `${rootUrl()}k/${name}/${guide ? 'forbered' : ''}`;

async function json<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((body as { error?: string }).error || `servern svarade ${r.status}`);
  return body as T;
}
const post = (path: string, body: unknown) => fetch(path, { method: 'POST', body: JSON.stringify(body) });

/** Kartnamn ur en titel, som kartor.suggest_name: 'Vreta kloster' -> 'vreta_kloster'. */
export function suggestName(title: string): string {
  return title.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '_').replace(/_+/g, '_').replace(/^_|_$/g, '').slice(0, 40);
}

export const PHASE_LABEL: Record<MapStatus['fas'], string> = {
  ny: 'Ny', omrade: 'Område valt', data: 'Data hämtad', byggd: 'Byggd',
};
/** Kartstorleken som i områdesväljaren: 4096 m -> '4×4 km'. */
export const km = (m: number) => `${Math.round(m / 1000)}×${Math.round(m / 1000)} km`;
export const when = (t: string | null | undefined) => (t ? new Date(t).toLocaleString('sv-SE', { dateStyle: 'short', timeStyle: 'short' }) : '');

class Maps {
  info = $state<MapsOverview | null>(null);
  error = $state<string | null>(null);

  async load() {
    try { this.info = await json<MapsOverview>(await fetch('api/kartor')); this.error = null; }
    catch (e) { this.error = (e as Error).message; }
  }
  async search(q: string): Promise<Place[]> {
    return json<Place[]>(await fetch('api/plats?q=' + encodeURIComponent(q)));
  }
  async create(req: { namn: string; titel: string; lat: number; lon: number; storlek: number; beskrivning?: string }) {
    return json<MapStatus>(await post('api/kartor/ny', req));
  }
  async remove(namn: string, bekrafta: string) {
    await json(await post('api/kartor/ta_bort', { namn, bekrafta }));
    await this.load();
  }
}
export const maps = new Maps();

/** Guiden för en karta: status, stegen och loggen. Läser om medan stegen körs. */
class Guide {
  status = $state<MapStatus | null>(null);
  error = $state<string | null>(null);
  private timer: ReturnType<typeof setTimeout> | undefined;
  private round = -1;
  /** Anropas när stegen har körts klart (guiden visar det nya). */
  onDone: () => void = () => {};

  get jobs(): JobsStatus | null { return this.status?.steg || null; }
  get lm(): LmStatus | null { return this.status?.lm || null; }

  async refresh() {
    try {
      const s = await json<MapStatus>(await fetch('api/forbered'));
      const done = this.round >= 0 && !!s.steg && s.steg.omgang !== this.round;
      this.round = s.steg?.omgang ?? 0;
      this.status = s; this.error = null;
      if (done) this.onDone();
    } catch (e) { this.error = (e as Error).message; }
    clearTimeout(this.timer);
    if (this.status?.arbetar || this.status?.bygger) this.timer = setTimeout(() => this.refresh(), 1500);
  }
  private async run(path: string, body: unknown) {
    this.status = await json<MapStatus>(await post(path, body));
    this.round = this.status.steg?.omgang ?? this.round;
    await this.refresh();
  }
  /** Spara området från områdesväljaren och gör om statistiken och väljaren (och OSM om rutan växte). */
  setArea(lat: number, lon: number, size: number) { return this.run('api/omrade', { lat, lon, size }); }
  /** Hämta datan och bygg kartan och kontrollkartan. */
  fetchData(ortofoto: boolean) { return this.run('api/forbered/hamta', { ortofoto }); }
  /** Packa upp Topografi 10-filerna som ligger som zip i data/topografi10/ på servern. */
  unpackTopo() { return this.run('api/forbered/topografi', {}); }
  /** Hämta fastighetsgränserna ur kommunernas webbkartor (fetch_fastigheter.py). */
  fetchParcels() { return this.run('api/forbered/fastigheter', {}); }
  async setLm(anvandare: string, losenord: string) {
    await json<LmStatus>(await post('api/lm', { anvandare, losenord }));
    await this.refresh();
  }
  stop() { clearTimeout(this.timer); }
}
export const guide = new Guide();
