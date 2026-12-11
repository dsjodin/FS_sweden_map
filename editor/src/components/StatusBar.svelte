<script lang="ts">
  // Statusraden: läget under muspekaren, skalan, förhandsvisningen, bygget och Claude.
  import CircleAlert from '@lucide/svelte/icons/circle-alert';
  import FileText from '@lucide/svelte/icons/file-text';
  import LoaderCircle from '@lucide/svelte/icons/loader-circle';
  import { claude } from '../lib/claude.svelte';
  import { files } from '../lib/filer.svelte';
  import { editor } from '../lib/state.svelte';
  import { ui } from '../lib/ui.svelte';

  const built = $derived(/Klart \(kod 0\)/.test(ui.buildLog));
  const scale = $derived(Math.pow(2, ui.zoom));
  const UNITLESS = /^(träd|modeller gjorda nu|ändrad ruta)/;     // antal och meter, inte ms
</script>

<footer class="status">
  <span class="hint">{editor.hover || ''}</span>
  <span class="grow"></span>
  {#if editor.cursor}<span class="mono">x {editor.cursor[0].toFixed(1)} · y {editor.cursor[1].toFixed(1)} m</span>{/if}
  {#if editor.view === '2d'}<span class="mono">{scale >= 1 ? `${scale.toFixed(scale < 4 ? 1 : 0)} px/m` : `${(1 / scale).toFixed(1)} m/px`}</span>{/if}
  <span title={'Förhandsvisningen räknas om en halv sekund efter varje ändring.' + (ui.preview?.tider ? '\n' +
      Object.entries(ui.preview.tider).map(([k, v]) => `${k}: ${v} ms`).join('\n') : '')
      + (ui.tider3d ? '\n\n3D-vyn:\n' + Object.entries(ui.tider3d).map(([k, v]) => `${k}: ${v}${UNITLESS.test(k) ? '' : ' ms'}`).join('\n') : '')}>
    {#if ui.previewBusy}<LoaderCircle size={12} class="spin" /> Förhandsvisning …
    {:else if ui.previewError}<span class="err"><CircleAlert size={12} /> Förhandsvisning: {ui.previewError}</span>
    {:else if ui.preview}Förhandsvisning {ui.preview.ms} ms{/if}
  </span>
  {#if ui.building || ui.buildLog}
    <button class="link" onclick={() => (ui.logOpen = !ui.logOpen)} title="Visa byggloggen">
      {#if ui.building}<LoaderCircle size={12} class="spin" /> Bygger …{:else if built}<FileText size={12} /> Byggd{:else}<span class="err"><CircleAlert size={12} /> Bygget misslyckades</span>{/if}
    </button>
  {/if}
  {#if files.busy}<button class="link" onclick={() => (files.open = true)}><LoaderCircle size={12} class="spin" /> Laddar upp {Math.round(100 * files.progress)} %</button>
  {:else if files.info?.arbetar}<button class="link" onclick={() => (files.open = true)}><LoaderCircle size={12} class="spin" /> Gör om katalogerna …</button>{/if}
  {#if claude.running}<span class="claude"><LoaderCircle size={12} class="spin" /> Claude arbetar</span>
  {:else if claude.proposals.length}<button class="link claude" onclick={() => (ui.claudeOpen = true)}>{claude.proposals.length} förslag från Claude</button>{/if}
</footer>

{#if ui.logOpen}
  <div class="logbox">
    <div class="row"><b class="grow">Byggloggen</b><button class="btn" onclick={() => (ui.logOpen = false)}>Stäng</button></div>
    <pre class="log">{ui.buildLog}</pre>
  </div>
{/if}

<style>
  .status { display: flex; align-items: center; gap: 16px; height: 28px; padding: 0 12px; background: var(--panel);
            border-top: 1px solid var(--line); color: var(--muted); font-size: 12px; white-space: nowrap; overflow: hidden; }
  .status > * { display: inline-flex; align-items: center; gap: 4px; }
  .hint { overflow: hidden; text-overflow: ellipsis; min-width: 0; display: block !important; }
  .grow { flex: 1; }
  .mono { font-variant-numeric: tabular-nums; }
  .err { color: var(--danger); display: inline-flex; align-items: center; gap: 4px; }
  .claude { color: var(--claude); }
  .link { border: 0; background: none; padding: 0; cursor: pointer; color: inherit; display: inline-flex; align-items: center; gap: 4px; font-size: 12px; }
  .link:hover { color: var(--text); }
  .logbox { position: fixed; right: 12px; bottom: 36px; width: min(640px, 90vw); z-index: 1400; padding: 10px 12px; background: var(--panel);
            border: 1px solid var(--line); border-radius: 10px; box-shadow: var(--shadow); }
  .logbox pre { max-height: 50vh; }
</style>
