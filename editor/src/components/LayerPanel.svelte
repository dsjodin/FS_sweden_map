<script lang="ts">
  // Lagerpanelen: bakgrund, lagren med ögon och ortofotots genomskinlighet.
  import Eye from '@lucide/svelte/icons/eye';
  import EyeOff from '@lucide/svelte/icons/eye-off';
  import { editor } from '../lib/state.svelte';
  import { ui, type Base, type Layer } from '../lib/ui.svelte';
  import Section from './Section.svelte';
  import { currentWarnings } from '../lib/warnings';

  const has = (part: string) => !!editor.data?.backgrounds.some(b => b.file.includes(part));
  const bases = $derived(([
    ['preview', 'Förhandsvisning', true], ['marklager', 'Marklagren (senaste bygget)', has('marklager')],
    ['overview', 'Spelets karta', has('overview')], ['ortofoto', 'Ortofoto', has('ortofoto')],
    ['markomraden', 'Markområden (senaste bygget)', has('markomraden')], ['none', 'Ingen', true],
  ] as [Base, string, boolean][]).filter(b => b[2]));
  const LAYERS: [Layer, string][] = [
    ['foot', 'Verkliga byggnader'], ['placed', 'Placerade byggnader'], ['areas', 'Ritade ytor'], ['land', 'Fält och tomter från bygget'], ['net', 'Vägar och vatten'],
    ['trees', 'Utsatta träd och rader'], ['genTrees', 'Träd från bygget'], ['detaljer', 'Staket och dekorationer'], ['start', 'Startgård och fält'], ['vehicles', 'Maskiner'],
    ['sparfil', 'Objekt från sparfilen'], ['falt', 'Fältens grödor (Fält)'], ['warn', 'Varningar'],
    ['hojdandring', 'Höjdändringar (Mark)'],
  ];
  const n = $derived({
    foot: editor.data?.buildings.length ?? 0, placed: editor.placed.length,
    areas: editor.drawings.filter(d => d.kind === 'yta').length,
    land: new Set((editor.data?.fieldsBase || []).map(f => f.id)).size + (editor.data?.landAreas?.length ?? 0),
    net: (editor.data?.roads.length ?? 0) + editor.drawings.filter(d => d.kind === 'väg' || d.kind === 'vatten').length,
    trees: editor.drawings.filter(d => d.kind === 'träd' || d.kind === 'trädrad' || d.kind === 'plantering').length,
    detaljer: editor.drawings.filter(d => d.kind === 'staket' || d.kind === 'dekoration').length,
    genTrees: editor.data?.genTrees.length ?? 0, start: editor.data?.fields.length ?? 0, vehicles: editor.data?.vehicles.length ?? 0,
    sparfil: editor.data?.placements?.length ?? 0, falt: editor.FE.groda.length + editor.FE.dela.length + editor.FE.sla_ihop.length,
    warn: currentWarnings().length,
    hojdandring: editor.drawings.filter(d => d.kind === 'höjddrag' || d.kind === 'höjdklon' || (d.kind === 'yta' && d.terrang)).length,
  } as Record<string, number>);
  function toggle(l: Layer) { ui.layers[l] = !ui.layers[l]; ui.persist(); }
</script>

<aside class="panel">
  <Section title="Bakgrund">
    {#each bases as [id, label] (id)}
      <label class="radio"><input type="radio" name="base" checked={ui.base === id}
        onchange={() => { ui.base = id; ui.persist(); if (id === 'preview') ui.schedulePreview(); }} />{label}</label>
    {/each}
    {#if ui.base === 'preview' && ui.previewError}<p class="small err">{ui.previewError}</p>{/if}
  </Section>
  <Section title="Lager">
    {#each LAYERS as [id, label] (id)}
      <button class="layer" class:off={!ui.layers[id]} onclick={() => toggle(id)}>
        {#if ui.layers[id]}<Eye size={15} />{:else}<EyeOff size={15} />{/if}
        <span class="grow">{label}</span><span class="cnt">{n[id] || ''}</span>
      </button>
    {/each}
    {#if has('ortofoto') && ui.base !== 'ortofoto'}
      <button class="layer" class:off={!ui.layers.ortho} onclick={() => toggle('ortho')}>
        {#if ui.layers.ortho}<Eye size={15} />{:else}<EyeOff size={15} />{/if}<span class="grow">Ortofoto ovanpå</span>
      </button>
      {#if ui.layers.ortho}
        <label class="opacity">
          <input type="range" min="0.05" max="1" step="0.05" value={ui.orthoOpacity}
                 oninput={e => (ui.orthoOpacity = +(e.target as HTMLInputElement).value)} onchange={() => ui.persist()} />
          <span>{Math.round(ui.orthoOpacity * 100)} %</span>
        </label>
      {/if}
    {/if}
  </Section>
  {#if editor.mode === 'bygg'}
    <Section title="Visa">
      <label class="check"><input type="checkbox" bind:checked={editor.opts.hideSmall} />Dölj under 30 m²</label>
      <label class="check"><input type="checkbox" bind:checked={editor.opts.onlyOpen} />Bara konturer utan byggnad</label>
    </Section>
  {/if}
</aside>

<style>
  .panel { width: 236px; flex: none; overflow-y: auto; background: var(--panel); border-right: 1px solid var(--line); }
  .radio { display: flex; gap: 8px; align-items: center; padding: 4px 0; cursor: pointer; }
  .radio input { accent-color: var(--accent); margin: 0; }
  .layer { display: flex; width: 100%; gap: 8px; align-items: center; padding: 5px 6px; margin: 0 -6px; width: calc(100% + 12px);
           border: 0; border-radius: 6px; background: transparent; cursor: pointer; text-align: left; }
  .layer:hover { background: var(--panel-2); }
  .layer.off { color: var(--muted); }
  .cnt { color: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }
  .opacity { display: flex; gap: 8px; align-items: center; padding: 2px 0 0 23px; }
  .opacity input { flex: 1; }
  .err { color: var(--danger); }
</style>
