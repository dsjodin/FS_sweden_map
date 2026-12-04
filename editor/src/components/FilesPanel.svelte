<script lang="ts">
  // Panelen Filer: ladda upp moddar, exporterna av spelets filer och sparfiler till servern, och se vad som
  // finns där. Servern känner igen filerna, lägger dem rätt och gör om katalogerna (scripts/uppladdning.py).
  import CircleAlert from '@lucide/svelte/icons/circle-alert';
  import CircleCheck from '@lucide/svelte/icons/circle-check';
  import Copy from '@lucide/svelte/icons/copy';
  import FolderOpen from '@lucide/svelte/icons/folder-open';
  import LoaderCircle from '@lucide/svelte/icons/loader-circle';
  import Trash from '@lucide/svelte/icons/trash';
  import Upload from '@lucide/svelte/icons/upload';
  import X from '@lucide/svelte/icons/x';
  import { files, SORT_LABEL } from '../lib/filer.svelte';
  import { editor } from '../lib/state.svelte';
  import type { ServerFile } from '../lib/types';

  const info = $derived(files.info);
  let picker: HTMLInputElement | undefined = $state();
  let folder: HTMLInputElement | undefined = $state();
  let over = $state(false);
  let query = $state('');
  let showLog = $state(false);

  const mb = (b: number | null) => (b === null ? '' : b < 1048576 ? Math.max(1, Math.round(b / 1024)) + ' kB'
    : (b / 1048576).toLocaleString('sv-SE', { maximumFractionDigits: 1 }) + ' MB');
  /** Filnamnet på servern, om det inte är samma som här (webbläsarens (1) är borttaget). */
  const renamed = (u: { name: string; saved?: string }) => {
    const n = u.saved?.split('/').pop() || '';
    return n && n.endsWith('.zip') && n !== u.name ? n : '';
  };
  const when = (t: string | null) => (t ? new Date(t).toLocaleString('sv-SE', { dateStyle: 'short', timeStyle: 'short' }) : '');
  const pct = (a: number, b: number) => (b ? Math.round((100 * a) / b) : 100);
  const mods = $derived((info?.moddar || []).filter(m => !query || m.namn.toLowerCase().includes(query.toLowerCase())));
  const server = location.host;
  const exports: { key: 'byggnader' | 'fordon' | 'speltexturer'; label: string; script: string; what: string }[] = [
    { key: 'byggnader', label: 'Spelets byggnader', script: 'byggnader_export.ps1', what: 'försäljningsställen, produktioner och silor i katalogen' },
    { key: 'fordon', label: 'Spelets maskiner', script: 'fordon_export.ps1', what: 'maskinkatalogen i Maskiner-läget' },
    { key: 'speltexturer', label: 'Spelets texturer och modeller', script: 'spel_export.ps1', what: 'marken, träden och byggnaderna i 3D-vyn' },
  ];
  // Hämtar skriptet från byggeditorn och kör det, så att repot inte behöver finnas på Windows-datorn.
  const ps = (script: string) => `$f = "$env:TEMP\\${script}"; Invoke-WebRequest -UseBasicParsing http://${server}/verktyg/${script} -OutFile $f; `
    + `powershell -ExecutionPolicy Bypass -File $f -Server ${server}`;
  const latest = (list: ServerFile[]) => list.reduce<ServerFile | null>((a, f) => (!a || f.tid > a.tid ? f : a), null);

  $effect(() => { if (files.open) files.refresh(); });
  $effect(() => { if (info?.arbetar) showLog = true; });

  function drop(e: DragEvent) {
    e.preventDefault(); over = false;
    if (e.dataTransfer?.files.length) files.upload(e.dataTransfer.files);
  }
  function pickFolder() {
    const chosen = files.savegameFiles(folder?.files || []);
    if (folder) folder.value = '';
    if (!chosen.length) { editor.note('Mappen har varken placeables.xml eller vehicles.xml. Välj en savegame-mapp.', 'fel'); return; }
    files.upload(chosen);
  }
  async function remove(m: { namn: string; fil: string; anvands: boolean }) {
    const warn = m.anvands ? `\n\nKartan använder ${m.namn}. Utan den laddar spelet inte kartan.` : '';
    if (!confirm(`Ta bort ${m.fil} från servern?${warn}`)) return;
    try { await files.remove(m.fil); editor.note(`${m.namn} är borttagen. Katalogen görs om.`, 'info'); }
    catch (e) { editor.note('Kunde inte ta bort: ' + (e as Error).message, 'fel'); }
  }
  async function setOwn(m: { namn: string }, egen: boolean) {
    try {
      await files.setOwn(m.namn, egen);
      editor.note(egen ? `${m.namn} läggs in i kartan vid nästa bygge och blir inget beroende.`
        : `${m.namn} är en vanlig modd igen: den blir ett beroende om kartan använder den.`, 'info');
    } catch (e) { editor.note('Kunde inte ändra: ' + (e as Error).message, 'fel'); }
  }
  async function copy(text: string) {
    try { await navigator.clipboard.writeText(text); editor.note('Raden är kopierad.', 'info'); }
    catch { editor.note('Kunde inte kopiera. Markera raden och kopiera den själv.', 'fel'); }
  }
</script>

{#if files.open}
  <div class="backdrop" role="presentation" onclick={() => (files.open = false)}></div>
  <div class="dialog" role="dialog" aria-label="Filer på servern">
    <header>
      <h2>Filer på servern</h2>
      <button class="btn icon" onclick={() => (files.open = false)} title="Stäng (Esc)"><X size={16} /></button>
    </header>
    <div class="body">
      <div class="drop" class:over role="region" aria-label="Släpp filer här"
           ondragover={e => { e.preventDefault(); over = true; }} ondragleave={() => (over = false)} ondrop={drop}>
        <Upload size={22} />
        <div>
          <b>Släpp zip-filer här</b> eller <button class="link" onclick={() => picker?.click()}>välj filer</button>
          <div class="muted small">Moddar och exporterna från skripten i <code>tools/</code>. Servern känner igen filen, lägger den
            rätt och gör om katalogerna. En modd med samma namn ersätter den förra.</div>
        </div>
        <input bind:this={picker} type="file" accept=".zip,.xml" multiple hidden
               onchange={() => { if (picker?.files) files.upload(picker.files); if (picker) picker.value = ''; }} />
      </div>
      {#if info?.bygger}<p class="warn small"><CircleAlert size={13} /> Kartan byggs just nu. Uppladdningen går när bygget är klart.</p>{/if}

      {#if files.uploads.length}
        <ul class="ups">
          {#each files.uploads as u, i (i)}
            <li>
              <span class="name" title={u.name}>{u.name}</span>
              {#if u.state === 'skickar' || u.state === 'väntar'}
                <span class="bar"><span style="width: {pct(u.sent, u.size)}%"></span></span>
                <span class="muted small num">{u.state === 'väntar' ? 'väntar' : pct(u.sent, u.size) + ' %'}</span>
              {:else if u.state === 'klar'}
                <span class="ok small"><CircleCheck size={13} /> {u.sort ? SORT_LABEL[u.sort] : ''}{renamed(u) ? `, sparad som ${renamed(u)}` : ''}{u.replaced ? ', ersatte den förra' : ''}</span>
              {:else}
                <span class="err small" title={u.error}><CircleAlert size={13} /> {u.error}</span>
              {/if}
            </li>
          {/each}
        </ul>
      {/if}

      {#if info && (info.arbetar || info.logg)}
        <div class="job">
          {#if info.arbetar}<LoaderCircle size={14} class="spin" /> Gör om katalogerna …
          {:else if info.fel}<span class="err"><CircleAlert size={14} /> Något gick fel, se loggen.</span>
          {:else}<span class="ok"><CircleCheck size={14} /> Katalogerna är klara. Kartan får det nya vid nästa bygge.</span>{/if}
          <span class="grow"></span>
          <button class="link small" onclick={() => (showLog = !showLog)}>{showLog ? 'Dölj loggen' : 'Visa loggen'}</button>
        </div>
        {#if showLog}<pre class="log">{info.logg}</pre>{/if}
      {/if}

      {#if info?.saknas.length}
        <h3>Saknas på servern</h3>
        <p class="small">Kartan använder de här moddarna, men de finns inte i <code>data/mods</code>. Ladda upp dem, så kan de laddas ner
          tillsammans med kartan.</p>
        <ul class="plain">{#each info.saknas as n (n)}<li><code>{n}.zip</code></li>{/each}</ul>
      {/if}

      <h3>Sparfil från spelet</h3>
      <p class="small muted">Byggnader du placerat i spelets byggläge, och startgårdens maskiner. Välj mappen
        <code>Dokument\My Games\FarmingSimulator2025\savegameN</code>. Bara <code>placeables.xml</code> och
        <code>vehicles.xml</code> skickas.</p>
      <label class="check"><input type="checkbox" bind:checked={files.savegame.byggnader} /> Byggnader och objekt (läggs till)</label>
      <label class="check"><input type="checkbox" bind:checked={files.savegame.fordon} /> Maskiner (ersätter startgårdens maskiner)</label>
      <div class="row">
        <button class="btn" disabled={!files.savegame.byggnader && !files.savegame.fordon} onclick={() => folder?.click()}>
          <FolderOpen size={15} />Välj sparfilens mapp …</button>
        {#if info?.sparfil.length}<span class="muted small">Senast {when(latest(info.sparfil)?.tid || null)}</span>{/if}
      </div>
      <input bind:this={folder} type="file" hidden multiple {...{ webkitdirectory: true }} onchange={pickFolder} />

      <h3>Moddar på servern {#if info}<span class="count">{info.moddar.length}</span>{/if}</h3>
      <p class="small muted">Kryssa i <b>egen</b> för modeller du gör själv. Allt kartan placerar ur dem läggs in i kartan som
        miljöbyggnader, utan funktion i spelet, och modden blir inget beroende. Övriga moddar måste spelaren ha i mods-mappen.</p>
      {#if info && info.moddar.length > 8}<input type="search" class="search" placeholder="Sök modd …" bind:value={query} />{/if}
      {#if info && !info.moddar.length}<p class="muted small">Inga ännu. Släpp moddarnas zip-filer ovan.</p>{/if}
      <ul class="mods">
        {#each mods as m (m.fil)}
          <li>
            <span class="name" title={m.fil}>{m.namn}</span>
            {#if m.anvands}<span class="chip" title="Kartan använder modden">används</span>{/if}
            {#if m.prefab}<span class="chip" title="Prefab-paket: granarna i kartan">prefab</span>{/if}
            <span class="grow"></span>
            {#if !m.prefab}
              <label class="own small" title="Egen modell: läggs in i kartan och blir inget beroende">
                <input type="checkbox" checked={!!m.egen} disabled={info?.bygger}
                       onchange={e => setOwn(m, (e.target as HTMLInputElement).checked)} />egen</label>
            {/if}
            <span class="muted small num">{m.mapp ? 'mapp' : mb(m.storlek)}</span>
            <span class="muted small num when">{when(m.tid)}</span>
            {#if !m.mapp}
              <button class="btn icon danger" onclick={() => remove(m)} disabled={info?.arbetar || info?.bygger} title="Ta bort från servern"><Trash size={14} /></button>
            {/if}
          </li>
        {/each}
      </ul>

      <h3>Spelets filer</h3>
      <p class="small muted">Exporteras från spelet på Windows-datorn. Kör raden i PowerShell där: den hämtar skriptet härifrån,
        och skriptet laddar upp zip-filen hit själv. Ligger spelet någon annanstans än <code>D:\SteamLibrary</code>, lägg till
        <code>-Spel "&lt;spelets mapp&gt;"</code> sist.</p>
      <ul class="game">
        {#each exports as x (x.key)}
          {@const f = info ? latest(info.spel[x.key]) : null}
          <li>
            <div class="row1"><b>{x.label}</b><span class="muted small">, {x.what}</span><span class="grow"></span>
              {#if f}<span class="ok small"><CircleCheck size={13} /> {when(f.tid)}</span>{:else}<span class="muted small">saknas</span>{/if}</div>
            <div class="ps"><code>{ps(x.script)}</code><button class="btn icon" onclick={() => copy(ps(x.script))} title="Kopiera"><Copy size={14} /></button></div>
          </li>
        {/each}
      </ul>
    </div>
  </div>
{/if}

<style>
  .backdrop { position: fixed; inset: 0; background: rgba(10, 14, 20, .35); z-index: 1500; }
  .dialog { position: fixed; top: 6vh; left: 50%; transform: translateX(-50%); width: min(720px, calc(100vw - 32px));
            max-height: 88vh; z-index: 1501; display: flex; flex-direction: column; background: var(--panel);
            border-radius: 12px; box-shadow: var(--shadow); overflow: hidden; }
  header { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--line); }
  h2 { margin: 0; font-size: 16px; }
  h3 { margin: 18px 0 4px; display: flex; align-items: center; gap: 6px; }
  .body { padding: 12px 16px 16px; overflow-y: auto; }
  .drop { display: flex; gap: 14px; align-items: center; padding: 16px; border: 2px dashed var(--line); border-radius: 10px;
          background: var(--panel-2); color: var(--text); }
  .drop.over { border-color: var(--accent); background: var(--accent-soft); }
  .drop :global(svg) { flex: none; color: var(--muted); }
  .link { border: 0; background: none; padding: 0; color: var(--accent); cursor: pointer; text-decoration: underline; }
  code { font-size: 12px; background: var(--panel-2); padding: 1px 4px; border-radius: 4px; }
  ul { list-style: none; margin: 6px 0; padding: 0; }
  ul.plain { padding-left: 4px; }
  .ups li, .mods li { display: flex; align-items: center; gap: 8px; min-height: 30px; padding: 2px 0; border-bottom: 1px solid var(--line); }
  .ups li:last-child, .mods li:last-child { border-bottom: 0; }
  .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 550; }
  .ups .name { flex: 0 1 45%; }
  .bar { flex: 1; height: 6px; border-radius: 3px; background: var(--panel-2); overflow: hidden; }
  .bar span { display: block; height: 100%; background: var(--accent); transition: width .2s; }
  .num { font-variant-numeric: tabular-nums; white-space: nowrap; }
  .when { width: 110px; text-align: right; }
  .own { display: inline-flex; align-items: center; gap: 3px; white-space: nowrap; cursor: pointer; }
  .ok, .err, .warn { display: inline-flex; align-items: center; gap: 4px; }
  .ok { color: var(--ok); }
  .err { color: var(--danger); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .warn { color: var(--warn); }
  .job { display: flex; align-items: center; gap: 6px; margin: 10px 0 6px; }
  .count { font-weight: 400; letter-spacing: 0; text-transform: none; }
  .chip { font-size: 11px; padding: 0 6px; border-radius: 9px; background: var(--accent-soft); color: var(--accent); }
  .mods { max-height: 280px; overflow-y: auto; }
  .search { width: 100%; margin: 4px 0; }
  .game li { padding: 6px 0; border-bottom: 1px solid var(--line); }
  .game li:last-child { border-bottom: 0; }
  .row1 { display: flex; align-items: baseline; gap: 2px; }
  .ps { display: flex; gap: 6px; align-items: center; margin-top: 4px; }
  .ps code { flex: 1; display: block; padding: 6px 8px; word-break: break-all; user-select: all; }
  .btn.icon.danger { width: 26px; height: 26px; }
</style>
