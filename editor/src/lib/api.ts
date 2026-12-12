// Anropen till byggeditor.py. Servern är densamma som för den gamla editorn.
//
// Varje sparfil har en version (byggeditor.file_version). Den skickas med varje sparning (X-Version), och
// servern vägrar (409) om filen har ändrats någon annanstans sedan vi läste den, till exempel i en annan
// flik. Då sparas inget mer härifrån, och editorn ber om en omladdning (onConflict), så att inget skrivs över.
import type {
  BridgeSettings, ClaudeStatus, Data, Drawing, FieldEdits, Kanter, Klimat, KlimatInfo, MapFile, Placed, PreviewMeta, RemovedPlacement, Start, TextureInfo,
  VehicleEdits,
} from './types';

async function json<T>(r: Response): Promise<T> {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((body as { error?: string }).error || `${r.status} ${r.statusText}`);
  return body as T;
}
const post = (path: string, body: unknown) => fetch(path, { method: 'POST', body: JSON.stringify(body) });

/** Sparfilernas nycklar hos servern (byggeditor.py, stores). */
export type FileKey = 'byggnader' | 'ritningar' | 'start' | 'fordon' | 'doors' | 'kanter' | 'broar' | 'placeringar_bort' | 'falt' | 'klimat';
export const FILE_NAMES: Record<FileKey, string> = {
  byggnader: 'byggnader.json', ritningar: 'ritningar.json', start: 'start.json', fordon: 'fordon_andringar.json',
  doors: 'modellriktning.json', kanter: 'kanter.json', broar: 'broar.json', placeringar_bort: 'placeringar_bort.json',
  falt: 'faltandringar.json', klimat: 'klimat.json',
};
const versions: Partial<Record<FileKey, string>> = {};
const queues: Partial<Record<FileKey, Promise<unknown>>> = {};
let conflicted: FileKey | null = null;
let onConflict: (key: FileKey) => void = () => {};
let onError: (key: FileKey, message: string) => void = () => {};

/** Versionerna från /api/data (efter varje inläsning). */
export function setVersions(v: Record<string, string> | undefined) { Object.assign(versions, v || {}); }
export function onSaveProblems(conflict: (key: FileKey) => void, error: (key: FileKey, message: string) => void) {
  onConflict = conflict; onError = error;
}

/** Spara en fil, efter en eventuell pågående sparning av samma fil (annars krockar versionerna). */
function save(key: FileKey, path: string, body: unknown): Promise<boolean> {
  const run = async () => {
    if (conflicted) return false;
    const headers: Record<string, string> = {};
    if (key in versions) headers['X-Version'] = versions[key] || '';    // äldre servrar skickar inga versioner
    try {
      const r = await fetch(path, { method: 'POST', headers, body: JSON.stringify(body) });
      const b = await r.json().catch(() => ({})) as { conflict?: string; version?: string; error?: string };
      if (r.status === 409 && b.conflict) { conflicted = key; onConflict(key); return false; }
      if (!r.ok) throw new Error(b.error || `servern svarade ${r.status}`);
      if (b.version !== undefined) versions[key] = b.version;
      return true;
    } catch (e) {
      onError(key, (e as Error).message);
      return false;
    }
  };
  const p = (queues[key] || Promise.resolve()).then(run);
  queues[key] = p;
  return p;
}
/** Vänta tills alla sparningar är klara. false om någon inte gick att spara. */
export async function saved(): Promise<boolean> {
  const all = await Promise.all(Object.values(queues));
  return !conflicted && all.every(x => x !== false);
}

export const api = {
  data: () => fetch('api/data').then(r => json<Data>(r)),
  savePlaced: (p: Placed[]) => save('byggnader', 'api/save', p),
  saveDrawings: (d: Drawing[]) => save('ritningar', 'api/drawings', d),
  saveStart: (s: Start) => save('start', 'api/start', s),
  saveVehicles: (v: VehicleEdits) => save('fordon', 'api/vehicles', v),
  saveDoors: (d: Record<string, number>) => save('doors', 'api/doors', d),
  saveKanter: (k: Kanter) => save('kanter', 'api/kanter', k),
  saveBroar: (b: BridgeSettings[]) => save('broar', 'api/broar', b),
  saveFields: (f: FieldEdits) => save('falt', 'api/fields', f),
  savePlacementsRemoved: (r: RemovedPlacement[]) => save('placeringar_bort', 'api/placements_removed', r),
  saveKlimat: (k: Klimat) => save('klimat', 'api/klimat', k),
  /** SMHI:s och spelets värden för läget Klimat (klimat.smhi_info). Första gången för en station tar det några sekunder. */
  klimatInfo: (station?: number, bas?: string) =>
    fetch(`api/klimat/info?station=${station ?? ''}&bas=${bas ?? ''}`).then(r => json<KlimatInfo>(r)),
  geomStroke: (body: { points: number[][]; radius: number; erase: boolean; with: number[][][]; simplify: number }) =>
    post('api/geom', { op: 'stroke', ...body }).then(r => json<{ polygons: [number, number][][] }>(r)),
  preview: (drawings: Drawing[], kanter: Kanter, broar: BridgeSettings[]) =>
    post('api/preview', { drawings, kanter, broar }).then(r => json<PreviewMeta>(r)),
  textures: () => fetch('api/texturer').then(r => json<TextureInfo>(r)),
  buildStart: () => post('api/build', {}),
  materials: (ref: string) => fetch('api/material?ref=' + encodeURIComponent(ref))
    .then(r => json<{ ok: boolean; fel?: string; material?: { id: string; namn: string; textur: string | null; farg: string; andel?: number }[] }>(r)),
  /** En modell eller en del av den (scripts/modeller.py): GLB-filen och modellens utbredning (bbox) i dess egen ram. */
  model: (ref: string) => fetch('api/modell?ref=' + encodeURIComponent(ref))
    .then(r => json<{ ok: boolean; fel?: string; url?: string; bbox?: [[number, number, number], [number, number, number]] }>(r)),
  /** Noderna i en modells scen, för att välja en del av den (modeller.list_parts). */
  parts: (ref: string) => fetch('api/delar?ref=' + encodeURIComponent(ref))
    .then(r => json<{ ok: boolean; fel?: string; delar?: { nod: string; namn: string; djup: number; former: number }[] }>(r)),
  mapFile: () => fetch('api/karta').then(r => json<MapFile>(r)),
  buildStatus: () => fetch('api/build').then(r => json<{ running: boolean; log: string }>(r)),
  claudeStatus: () => fetch('api/claude').then(r => json<ClaudeStatus>(r)),
  claude: (path: string, body: unknown) => post(path, body).then(r => json<any>(r)),
};
