<script lang="ts">
  // Ladda ner kartan från senaste bygget (byggeditor.py /karta/<namn>.zip) och moddarna den beror på, med var
  // filerna ska ligga för FS25 och en PowerShell-rad som hämtar kartan direkt till spelets mods-mapp.
  import Copy from '@lucide/svelte/icons/copy';
  import Download from '@lucide/svelte/icons/download';
  import X from '@lucide/svelte/icons/x';
  import { editor } from '../lib/state.svelte';
  import { files } from '../lib/filer.svelte';
  import { ui } from '../lib/ui.svelte';

  const m = $derived(ui.mapFile);
  const MODS = '$env:USERPROFILE\\Documents\\My Games\\FarmingSimulator2025\\mods';
  const base = $derived(location.origin + location.pathname.replace(/[^/]*$/, ''));
  const ps = $derived(m ? `Invoke-WebRequest "${base}karta/${m.namn}.zip" -OutFile "${MODS}\\${m.namn}.zip"` : '');
  const mb = (b: number) => (b / 1048576).toLocaleString('sv-SE', { maximumFractionDigits: 1 }) + ' MB';
  const when = (t: string | null) => (t ? new Date(t).toLocaleString('sv-SE', { dateStyle: 'short', timeStyle: 'short' }) : '');
  const missing = $derived((m?.beroenden || []).filter(d => !d.finns));

  $effect(() => { if (ui.downloadOpen) ui.refreshMapFile(); });
  async function copy() {
    try { await navigator.clipboard.writeText(ps); editor.note('PowerShell-raden är kopierad.', 'info'); }
    catch { editor.note('Kunde inte kopiera. Markera raden och kopiera den själv.', 'fel'); }
  }
</script>

{#if ui.downloadOpen}
  <div class="backdrop" role="presentation" onclick={() => (ui.downloadOpen = false)}></div>
  <div class="dialog" role="dialog" aria-label="Ladda ner kartan">
    <header>
      <h2>Ladda ner kartan</h2>
      <button class="btn icon" onclick={() => (ui.downloadOpen = false)} title="Stäng (Esc)"><X size={16} /></button>
    </header>
    <div class="body">
      {#if !m || !m.finns}
        <p>Ingen karta är byggd än. Klicka på <b>Bygg kartan</b> först.</p>
      {:else if m.bygger || ui.building}
        <p>Kartan byggs just nu. Nedladdningen går när bygget är klart.</p>
      {:else}
        <p><a class="btn primary dl" href="karta/{m.namn}.zip" download><Download size={16} />{m.namn}.zip</a>
          <span class="muted">{mb(m.storlek)}, byggd {when(m.tid)}</span></p>
        <p>Lägg filen i spelets mods-mapp, <code>Dokument\My Games\FarmingSimulator2025\mods</code>, och skriv över den
          gamla. Filnamnet ska vara <code>{m.namn}.zip</code>, annars ser spelet den som en annan modd.</p>
        <h3>Direkt till mods-mappen</h3>
        <p class="muted small">Kör i PowerShell på speldatorn. Raden skriver över den gamla kartan.</p>
        <div class="ps"><code>{ps}</code><button class="btn icon" onclick={copy} title="Kopiera"><Copy size={15} /></button></div>
      {/if}
      {#if m?.beroenden.length}
        <h3>Moddar som kartan använder</h3>
        <p class="muted small">De ska också ligga i mods-mappen, annars laddar spelet inte kartan.</p>
        <ul>
          {#each m.beroenden as d (d.namn)}
            <li>{#if d.finns}<a href="karta/moddar/{d.namn}.zip" download>{d.namn}.zip</a>{:else}<span>{d.namn}</span>
              <span class="err small">finns inte i data/mods på servern</span>{/if}</li>
          {/each}
        </ul>
        {#if missing.length}<p class="muted small">De som saknas på servern har du troligen redan i spelets mods-mapp. De kan
          <button class="link" onclick={() => { ui.downloadOpen = false; files.open = true; }}>laddas upp under Filer</button>.</p>{/if}
      {/if}
    </div>
  </div>
{/if}

<style>
  .backdrop { position: fixed; inset: 0; background: rgba(10, 14, 20, .35); z-index: 1500; }
  .dialog { position: fixed; top: 10vh; left: 50%; transform: translateX(-50%); width: min(640px, calc(100vw - 32px));
            max-height: 80vh; z-index: 1501; display: flex; flex-direction: column; background: var(--panel);
            border-radius: 12px; box-shadow: var(--shadow); overflow: hidden; }
  header { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--line); }
  h2 { margin: 0; font-size: 16px; }
  h3 { margin: 16px 0 4px; font-size: 13px; }
  .body { padding: 8px 16px 16px; overflow-y: auto; }
  .dl { display: inline-flex; align-items: center; gap: 6px; text-decoration: none; margin-right: 8px; }
  code { font-size: 12px; background: var(--panel-2); padding: 1px 4px; border-radius: 4px; }
  .ps { display: flex; gap: 6px; align-items: flex-start; }
  .ps code { flex: 1; display: block; padding: 8px; word-break: break-all; user-select: all; }
  ul { margin: 4px 0; padding-left: 18px; }
  .err { color: var(--danger); margin-left: 6px; }
  .small { font-size: 12px; }
  .link { border: 0; background: none; padding: 0; color: var(--accent); cursor: pointer; text-decoration: underline; font: inherit; }
</style>
