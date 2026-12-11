<script lang="ts">
  import Dices from '@lucide/svelte/icons/dices';
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import RotateCw from '@lucide/svelte/icons/rotate-cw';
  import { deleteSelected, rotateTree } from '../../lib/actions';
  import { treesOf, treeTurn } from '../../lib/geo';
  import { editor } from '../../lib/state.svelte';
  import type { Drawing } from '../../lib/types';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';
  import Slider from '../Slider.svelte';
  import WarningList from '../WarningList.svelte';
  import { ALLE, MAX_FRI, MIN_FRI, STEG, branchHeight, freeOf, roundFree } from '../../lib/tradkrona.svelte';

  const D = $derived(editor.data!);
  const d = $derived(editor.sel?.kind === 'drawing' && ['träd', 'trädrad', 'plantering'].includes(editor.sel.d.kind) ? editor.sel.d : null);
  const n = $derived(d && d.kind !== 'träd' ? treesOf(d, D.treeTypes).length : 0);
  const artOf = (stage: string) => D.treeTypes.find(t => t.stage === stage)?.art || stage.split('_')[0];
  function set(fn: (d: Drawing) => void) { if (d) { fn(d); editor.commit('drawings'); } }

  // Fri höjd under kronan: för den valda ritningen, annars förvalet för nya träd.
  const stage = $derived(d ? d.type ?? '' : editor.opts.treeType);
  const fri = $derived(d ? freeOf(d) : roundFree(editor.opts.treeFree));
  const gren = $derived(stage ? branchHeight(stage) : undefined);
  function setFree(v: number | null) {
    const r = roundFree(v);
    if (d) set(x => { if (r) x.fri_hojd = r; else delete x.fri_hojd; });
    else editor.opts.treeFree = r ?? 0;
  }
  const m = (v: number) => v.toFixed(1).replace('.', ',');
</script>

<Section title="Art och storlek">
  <select class="wide" value={editor.opts.treeType} onchange={e => (editor.opts.treeType = (e.target as HTMLSelectElement).value)}>
    {#each D.treeTypes as t (t.stage)}<option value={t.stage}>{t.label}</option>{/each}
  </select>
  <p class="muted small">
    {#if editor.tool === 'träd'}Klicka i kartan för att sätta ett träd.
    {:else if editor.tool === 'trädrad'}Klicka punkt för punkt längs linjen, dubbelklicka eller <kbd>Enter</kbd> avslutar.
    {:else if editor.tool === 'plantering'}Klicka runt ytan som ska fyllas, dubbelklicka eller <kbd>Enter</kbd> avslutar.
    {:else if editor.tool === 'tabort'}Klicka på träden från bygget som ska bort. De försvinner vid nästa bygge.
    {:else}Används av nya träd, trädrader och planteringar. Högre storlek ger större träd.{/if}
  </p>
</Section>

{#if d?.kind === 'träd'}
  <Section title="Valt träd">
    <div class="row">
      <select class="grow" value={d.type} onchange={e => set(x => { x.type = (e.target as HTMLSelectElement).value; x.art = artOf(x.type); })}>
        {#each D.treeTypes as t (t.stage)}<option value={t.stage}>{t.label}</option>{/each}
      </select>
      <button class="btn danger icon" onclick={deleteSelected} title="Ta bort (Delete)"><Trash2 size={14} /></button>
    </div>
    <p class="muted small">Dra trädet för att flytta det. Piltangenterna flyttar 0,5 m.</p>
  </Section>
  {@const rot = d.vridning ?? treeTurn(d.points![0][0], d.points![0][1])}
  <Section title="Vridning {rot.toFixed(0)}°">
    <div class="row">
      {#each [-90, -15] as v (v)}<button class="btn" onclick={() => rotateTree(d, v)}><RotateCcw size={14} />{-v}°</button>{/each}
      {#each [15, 90] as v (v)}<button class="btn" onclick={() => rotateTree(d, v)}><RotateCw size={14} />{v}°</button>{/each}
    </div>
    <div class="row"><Num label="Vridning" value={Math.round(rot)} min={-180} max={180} step={5} unit="°"
      onchange={v => rotateTree(d, v - rot)} /></div>
    <p class="muted small">Vrid trädet så att grenarna hamnar där de ska. <kbd>Q</kbd>/<kbd>E</kbd> vrider 1° (med <kbd>Shift</kbd> 15°).
      Trädet står likadant i spelet som i 3D-vyn. Enskilda grenar går inte att ta bort, eftersom alla träd av samma art och
      storlek delar spelets modell, men en annan variant eller storlek ger andra grenar.</p>
  </Section>
{:else if d}
  {@const row = d.kind === 'trädrad'}
  <Section title="Vald {row ? 'trädrad' : 'plantering'} ({n} träd)">
    <select class="wide" value={d.type} onchange={e => set(x => { x.type = (e.target as HTMLSelectElement).value; x.art = artOf(x.type); })}>
      {#each D.treeTypes as t (t.stage)}<option value={t.stage}>{t.label}</option>{/each}
    </select>
    <label class="check"><input type="checkbox" checked={!!d.blandad} onchange={e => set(x => { x.blandad = (e.target as HTMLInputElement).checked; })} />
      Blandad ålder (alla storlekar av arten)</label>
    <div class="row"><Num label="Avstånd" value={d.avstand} min={2} max={50} step={0.5} unit="m" onchange={v => set(x => { x.avstand = v; })} /></div>
    {#if row}
      <div class="row"><span class="muted">Sidor</span>
        <div class="seg">
          <button class:on={+(d.sidor ?? 1) !== 2} onclick={() => set(x => { x.sidor = 1; })}>En</button>
          <button class:on={+(d.sidor ?? 1) === 2} onclick={() => set(x => { x.sidor = 2; })}>Båda (allé)</button>
        </div></div>
      <div class="row"><Num label="Från linjen" value={d.forskjutning} min={0} max={30} step={0.5} unit="m" onchange={v => set(x => { x.forskjutning = v; })} /></div>
    {:else}
      <div class="row"><Num label="Från kanten" value={d.kant} min={0} max={30} step={0.5} unit="m" onchange={v => set(x => { x.kant = v; })} /></div>
    {/if}
    <Slider label="Oregelbundet" value={Math.round((d.jitter || 0) * 100)} format={v => v + ' %'}
            oninput={v => { d.jitter = v / 100; editor.onChanged(); }} onchange={v => set(x => { x.jitter = v / 100; })} />
    <div class="row"><button class="btn" onclick={() => set(x => { x.seed = Math.floor(Math.random() * 1e9); })}><Dices size={14} />Slumpa om</button>
      <button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />Ta bort</button></div>
    <p class="muted small">Dra de blå punkterna för att ändra {row ? 'linjen' : 'ytan'}. Samma inställningar ger samma träd i bygget.</p>
  </Section>
{/if}

<Section title="Fri höjd under kronan">
  <label class="check"><input type="checkbox" checked={!!fri} onchange={e => setFree((e.target as HTMLInputElement).checked ? ALLE : null)} />
    Lyft kronan {d ? '' : '(nya träd)'}</label>
  {#if fri}
    <div class="row"><Num label="Fri höjd" value={fri} min={MIN_FRI} max={MAX_FRI} step={STEG} unit="m" onchange={v => setFree(v)} />
      <button class="btn" class:on={fri === ALLE} onclick={() => setFree(ALLE)}>{m(ALLE)} m (allé)</button></div>
  {/if}
  <p class="muted small">
    {#if gren}Grenverket börjar på {m(gren)} m{fri && fri <= gren ? ', så trädet är redan så högt' : ''}.
    {:else if gren === null}Höjden till lägsta gren går inte att mäta (spelets trädfiler saknas på servern).
    {:else if gren === undefined && stage}Mäter höjden till lägsta gren …{/if}
    Med lyft krona blir trädet ett prydnadsträd: stammen förlängs, kronan behåller sin form, maskinerna går fria under
    grenarna och bara stammen har kollision. Det går inte att fälla.</p>
  <WarningList kind="trad" />
</Section>

<Section title="Träden från senaste bygget">
  <p class="muted small">{D.genTrees.length} träd, mörkgröna barrträd och ljusgröna lövträd, större ju äldre. Dra ett träd för att flytta det,
    eller klicka på det för att byta art. Det blir då ett utsatt träd. Större områden utan träd ritar du som en yta
    <b>inga träd</b> under Mark.</p>
</Section>

<style>
  .wide { width: 100%; }
  .seg { display: flex; padding: 2px; background: var(--panel-2); border-radius: 6px; }
  .seg button { height: 26px; padding: 0 10px; border: 0; border-radius: 5px; background: transparent; cursor: pointer; color: var(--muted); }
  .seg button.on { background: var(--panel); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, .14); }
</style>
