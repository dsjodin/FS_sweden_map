<script lang="ts">
  // Statusraden: läget under muspekaren, skalan, förhandsvisningen, bygget och Claude.
  import CircleAlert from '@lucide/svelte/icons/circle-alert';
  import Clock from '@lucide/svelte/icons/clock';
  import Copy from '@lucide/svelte/icons/copy';
  import FileText from '@lucide/svelte/icons/file-text';
  import Hammer from '@lucide/svelte/icons/hammer';
  import LoaderCircle from '@lucide/svelte/icons/loader-circle';
  import { claude } from '../lib/claude.svelte';
  import { files } from '../lib/filer.svelte';
  import { editor } from '../lib/state.svelte';
  import { ui } from '../lib/ui.svelte';

  const built = $derived(/Klart \(kod 0\)/.test(ui.buildLog));
  const scale = $derived(Math.pow(2, ui.zoom));
  const UNITLESS = /^(träd|modeller gjorda nu|ändrad ruta)/;     // antal och meter, inte ms
  const LOAD = ['texturer', 'hämta', 'marklager', 'terräng', 'objekt'];   // 3D-vyns senaste uppdatering
  // Marklagrens upplösning i förhandsvisningens underlag (senaste bygget) och den som ett nytt bygge ger.
  const lab = $derived(ui.preview?.marklager);
  const perM = (res: number) => { const v = res / (ui.preview?.size || res); return Number.isInteger(v) ? String(v) : v.toFixed(1); };
  const hojd = $derived(ui.preview?.hojd);
  const oldLab = $derived(!!lab && lab[0] < lab[1]);
  const oldHojd = $derived(!!hojd && hojd[0] !== hojd[1]);
  const oldBuild = $derived(oldLab || oldHojd);
  const labText = $derived((lab ? `marklager: ${lab[0]} punkter (${perM(lab[0])} per meter)`
    + (oldLab ? `\nMarklagren är från ett äldre bygge. Bygg om kartan för ${perM(lab[1])} punkter per meter och finare kanter.` : '') : '')
    + (hojd ? `\nhöjdkartan: ${hojd[0]} m mellan punkterna`
      + (oldHojd ? `\nKartan är inställd på ${hojd[1]} m mellan höjdpunkterna. Bygg om kartan för att se det.` : '') : ''));
  const tiderText = $derived(
    (ui.preview?.tider ? 'Förhandsvisningen (servern):\n' + Object.entries(ui.preview.tider).map(([k, v]) => `${k}: ${v} ms`).join('\n')
      + (labText ? '\n' + labText : '') : '')
    + (ui.tider3d ? '\n\n3D-vyn:\n' + Object.entries(ui.tider3d).map(([k, v]) => `${k}: ${v}${UNITLESS.test(k) ? '' : ' ms'}`).join('\n') : ''));
  const sum3d = $derived(ui.tider3d ? LOAD.reduce((a, k) => a + (ui.tider3d![k] ?? 0), 0) : null);
  let pre: HTMLPreElement | undefined = $state();
  let copied = $state('');
  async function copy() {
    try { await navigator.clipboard.writeText(tiderText.trim()); copied = 'Kopierat'; }
    catch {                                  // urklipp kräver https eller localhost: markera texten i stället
      const r = document.createRange(); r.selectNodeContents(pre!);
      const sel = getSelection(); sel?.removeAllRanges(); sel?.addRange(r);
      copied = 'Markerat, tryck Ctrl+C';
    }
    setTimeout(() => (copied = ''), 2500);
  }
</script>


<footer class="status">
  <span class="hint">{editor.hover || ''}</span>
  <span class="grow"></span>
  {#if editor.cursor}<span class="mono">x {editor.cursor[0].toFixed(1)} · y {editor.cursor[1].toFixed(1)} m</span>{/if}
  {#if editor.view === '2d'}<span class="mono">{scale >= 1 ? `${scale.toFixed(scale < 4 ? 1 : 0)} px/m` : `${(1 / scale).toFixed(1)} m/px`}</span>{/if}
  <button class="link tider" onclick={() => { ui.tiderOpen = !ui.tiderOpen; ui.logOpen = false; }}
      title={'Förhandsvisningen räknas om en halv sekund efter varje ändring. Klicka för att se och kopiera tiderna.'}>
    {#if ui.previewBusy}<LoaderCircle size={12} class="spin" /> Förhandsvisning …
    {:else if ui.previewError}<span class="err"><CircleAlert size={12} /> Förhandsvisning: {ui.previewError}</span>
    {:else if ui.preview}<Clock size={12} /> Förhandsvisning {ui.preview.ms} ms{/if}
    {#if sum3d !== null}<span class="mono">· 3D {sum3d} ms</span>{/if}
  </button>
  {#if oldBuild}<button class="link old" disabled={ui.building} onclick={() => ui.build()}
      title="Underlaget är från ett äldre bygge eller en annan inställning. Klicka för att bygga om kartan (Ctrl+B)."><Hammer size={12} /> Bygg om</button>{/if}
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

{#if ui.tiderOpen}
  <div class="logbox tiderbox">
    <div class="row"><b class="grow">Tider</b>
      {#if copied}<span class="muted">{copied}</span>{/if}
      <button class="btn" onclick={copy} disabled={!tiderText}><Copy size={12} /> Kopiera</button>
      <button class="btn" onclick={() => (ui.tiderOpen = false)}>Stäng</button></div>
    <pre class="log" bind:this={pre}>{tiderText.trim() || 'Inga tider än. Gör en ändring, eller öppna 3D-vyn med Tab.'}</pre>
    {#if oldBuild}<div class="row"><button class="btn primary" disabled={ui.building} onclick={() => ui.build()}>
      <Hammer size={12} /> Bygg kartan</button></div>{/if}
  </div>
{/if}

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
  .tider { padding: 2px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--panel-2); }
  .tider:hover { border-color: var(--accent); }
  .old { color: var(--warn); }
  .tiderbox { width: min(420px, 90vw); }
  .tiderbox .row { gap: 8px; align-items: center; }
  .muted { color: var(--muted); font-size: 12px; }
</style>
