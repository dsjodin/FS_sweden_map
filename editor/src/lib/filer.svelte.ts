// Panelen Filer: moddar, exporterna av spelets filer och sparfiler från den här datorn till servern
// (byggeditor.py /api/filer, scripts/uppladdning.py). Filerna skickas en i taget med förlopp, och när alla är
// uppe gör servern om katalogerna. När den är klar läser editorn om datan, så att nya byggnader och maskiner
// syns direkt.
import type { FilesInfo, UploadSort } from './types';

export interface Upload {
  name: string; size: number; sent: number;
  state: 'väntar' | 'skickar' | 'klar' | 'fel';
  sort?: UploadSort; replaced?: boolean; error?: string;
  /** Var filen hamnade på servern (data/mods/FS25_Lada.zip). */
  saved?: string;
}
export interface SavegameChoice { byggnader: boolean; fordon: boolean }

export const SORT_LABEL: Record<UploadSort, string> = {
  modd: 'modd', byggnader: 'spelets byggnader', fordon: 'spelets maskiner', speltexturer: 'spelets texturer', sparfil: 'sparfil',
  topografi10: 'Topografi 10', fastigheter: 'fastighetsgränser',
};
const SAVEGAME = ['placeables.xml', 'vehicles.xml'];

/** Skicka en fil som den är, med förloppet (fetch visar inte hur mycket som skickats). */
function send(file: File, onProgress: (sent: number) => void): Promise<{ sort: UploadSort; ersatte: boolean; fil: string }> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open('POST', 'api/filer/ladda_upp?namn=' + encodeURIComponent(file.name));
    x.upload.onprogress = e => onProgress(e.loaded);
    x.onload = () => {
      let b: { error?: string; sort?: UploadSort; ersatte?: boolean; fil?: string } = {};
      try { b = JSON.parse(x.responseText); } catch { /* inget JSON-svar */ }
      if (x.status === 200 && b.sort) resolve({ sort: b.sort, ersatte: !!b.ersatte, fil: b.fil || '' });
      else reject(new Error(b.error || `servern svarade ${x.status}`));
    };
    x.onerror = () => reject(new Error('anslutningen bröts'));
    x.send(file);
  });
}

class Files {
  open = $state(false);
  info = $state<FilesInfo | null>(null);
  uploads = $state<Upload[]>([]);
  busy = $state(false);
  /** Vad som hämtas ur en sparfil. Maskinerna ersätter startgårdens, så de är inte förvalda. */
  savegame = $state<SavegameChoice>({ byggnader: true, fordon: false });
  /** Anropas när servern har gjort om katalogerna eller importerat sparfilen (App läser om datan). */
  onChanged: () => void = () => {};

  private round = -1;
  private queued: { f: File; row: Upload }[] = [];
  private timer: ReturnType<typeof setTimeout> | undefined;

  /** Uppladdningar och katalogskript som pågår, för statusraden. */
  get active() { return this.busy || !!this.info?.arbetar; }
  get progress() {
    const total = this.uploads.reduce((s, u) => s + u.size, 0);
    return total ? this.uploads.reduce((s, u) => s + (u.state === 'klar' ? u.size : u.sent), 0) / total : 0;
  }

  async refresh() {
    try {
      const r = await fetch('api/filer');
      if (!r.ok) return;
      const info = await r.json() as FilesInfo;
      const changed = this.round >= 0 && info.omgang !== this.round;
      this.round = info.omgang;
      this.info = info;
      if (changed) this.onChanged();
    } catch { /* servern utan /api/filer */ }
    clearTimeout(this.timer);
    if (this.info?.arbetar || this.busy) this.timer = setTimeout(() => this.refresh(), 1200);
  }

  /** Filerna ur en vald sparfilsmapp: bara placeables.xml och vehicles.xml skickas. */
  savegameFiles(list: FileList | File[]): File[] {
    const files = [...list].filter(f => SAVEGAME.includes(f.name.toLowerCase()));
    // Mappen kan ha undermappar med samma namn: ta de som ligger överst (savegameN/placeables.xml).
    const depth = (f: File) => ((f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name).split('/').length;
    return SAVEGAME.map(n => files.filter(f => f.name.toLowerCase() === n).sort((a, b) => depth(a) - depth(b))[0]).filter(Boolean);
  }

  /** Skicka filerna en i taget, och låt sedan servern göra om katalogerna en gång för alla. */
  async upload(list: FileList | File[]) {
    const files = [...list];
    if (!files.length) return;
    this.open = true;
    const mine: Upload[] = files.map(f => ({ name: f.name, size: f.size, sent: 0, state: 'väntar' }));
    if (!this.busy) this.uploads = this.uploads.filter(u => u.state === 'väntar' || u.state === 'skickar');
    this.uploads.push(...mine);
    const rows = this.uploads.slice(-mine.length);           // de reaktiva raderna
    if (this.busy) { this.queued.push(...files.map((f, i) => ({ f, row: rows[i] }))); return; }
    this.busy = true;
    this.queued = files.map((f, i) => ({ f, row: rows[i] }));
    const sorts = new Set<UploadSort>();
    while (this.queued.length) {
      const { f, row } = this.queued.shift()!;
      row.state = 'skickar';
      try {
        const r = await send(f, n => { row.sent = n; });
        Object.assign(row, { state: 'klar', sent: row.size, sort: r.sort, replaced: r.ersatte, saved: r.fil });
        sorts.add(r.sort);
      } catch (e) {
        Object.assign(row, { state: 'fel', error: (e as Error).message });
      }
    }
    this.busy = false;
    if (sorts.size) {
      try {
        const r = await fetch('api/filer/klart', { method: 'POST',
          body: JSON.stringify({ sorter: [...sorts], sparfil: $state.snapshot(this.savegame) }) });
        if (!r.ok) throw new Error(((await r.json().catch(() => ({}))) as { error?: string }).error || `servern svarade ${r.status}`);
      } catch (e) {
        this.uploads.push({ name: 'Katalogerna', size: 0, sent: 0, state: 'fel', error: (e as Error).message });
      }
    }
    await this.refresh();
  }
  /** Egen modell eller inte (byggeditor.py /api/filer/egen). Gäller vid nästa bygge. */
  async setOwn(namn: string, egen: boolean) {
    const r = await fetch('api/filer/egen', { method: 'POST', body: JSON.stringify({ namn, egen }) });
    const b = await r.json().catch(() => ({})) as FilesInfo & { error?: string };
    if (!r.ok) throw new Error(b.error || `servern svarade ${r.status}`);
    this.info = b;
  }
  async remove(fil: string) {
    const r = await fetch('api/filer/ta_bort', { method: 'POST', body: JSON.stringify({ fil }) });
    const b = await r.json().catch(() => ({})) as { error?: string };
    if (!r.ok) throw new Error(b.error || `servern svarade ${r.status}`);
    await this.refresh();
  }
}

export const files = new Files();
