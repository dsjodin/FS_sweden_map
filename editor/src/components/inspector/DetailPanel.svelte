<script lang="ts">
  // Läget Detaljer: staket (en sektion upprepad längs en linje, med stolpar i skarvarna) och dekorationer (en modell
  // på en punkt). Båda blir fasta modeller i kartan, som miljöbyggnaderna (scripts/detaljer.py).
  import FlipHorizontal from '@lucide/svelte/icons/flip-horizontal-2';
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import RotateCw from '@lucide/svelte/icons/rotate-cw';
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { deleteSelected, rotateSelected, setDetailModel } from '../../lib/actions';
  import { alongZ, fencePlan, isDetail, sectionLength } from '../../lib/detaljer';
  import { editor } from '../../lib/state.svelte';
  import type { DetailModel, Drawing } from '../../lib/types';
  import { ui } from '../../lib/ui.svelte';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';
  import PartSelect from './PartSelect.svelte';

  const d = $derived(editor.sel?.kind === 'drawing' && isDetail(editor.sel.d) ? editor.sel.d : null);
  const o = editor.opts;
  const plan = $derived(d?.kind === 'staket' ? fencePlan(d) : null);
  const nameOf = (m?: DetailModel | null) => (m ? `${m.namn || m.fil.split('/').pop()}${m.nod ? ', del ' + m.nod : ''}` : '');
  const size = (m?: DetailModel) => (m?.matt ? m.matt.map(v => v.toFixed(2).replace('.', ',')).join(' × ') + ' m' : 'mått saknas');
  function set(fn: (d: Drawing) => void) { if (d) { fn(d); editor.commit('drawings'); } }
  function setScale(axis: 0 | 1 | 2 | 'alla', v: number) {
    set(x => {
      const sk = [...(x.skala || [1, 1, 1])] as [number, number, number];
      if (axis === 'alla') sk[0] = sk[1] = sk[2] = v; else sk[axis] = v;
      x.skala = sk;
    });
  }
  /** Stolpen ur samma modell som sektionen: välj sedan delen. */
  function sameModelPost(x: Drawing) {
    setDetailModel(x, 'stolpe', { fil: x.modell!.fil, namn: x.modell!.namn, mod: x.modell!.mod });
  }
</script>

<Section title="Nya staket och dekorationer">
  <div class="row"><span class="grow">Staket: {o.fenceModel ? nameOf(o.fenceModel) : 'ingen sektion vald'}</span>
    <button class="btn" onclick={() => ui.chooseModel('staket')}>Välj</button></div>
  <div class="row"><span class="grow">Dekoration: {o.decoModel ? nameOf(o.decoModel) : 'ingen modell vald'}</span>
    <button class="btn" onclick={() => ui.chooseModel('dekoration')}>Välj</button></div>
  <p class="muted small">
    {#if editor.tool === 'staket'}Klicka punkt för punkt längs staketet, dubbelklicka eller <kbd>Enter</kbd> avslutar.
    {:else if editor.tool === 'dekoration'}Klicka där dekorationen ska stå, en gång för varje. <kbd>Esc</kbd> slutar.
    {:else}Modellerna väljs i katalogen, bland moddarnas och spelets byggnader. Sök till exempel på
      <i>fence</i>, <i>gate</i>, <i>flag</i>, <i>bench</i> eller <i>decoration</i>.{/if}
  </p>
  <p class="muted small">Staket och dekorationer blir fasta modeller i kartan, som miljöbyggnaderna: modden kopieras in och
    blir inget beroende, och modellen har ingen funktion i spelet (en grind går inte att öppna).</p>
</Section>

{#if d?.kind === 'staket' && d.modell}
  {@const m = d.modell}
  <Section title="Valt staket ({plan?.sections.length ?? 0} sektioner{d.stolpe ? `, ${plan?.joints.length ?? 0} stolpar` : ''})">
    <div class="row"><b class="grow">Sektion: {nameOf(m)}</b><button class="btn" onclick={() => ui.chooseModel('modell')}>Byt</button></div>
    <p class="muted small">{size(m)}, längs modellens {alongZ(m) ? 'z' : 'x'}</p>
    <PartSelect model={m} onchange={nm => setDetailModel(d, 'modell', nm)} />
    <div class="row top">
      {#if d.stolpe}<b class="grow">Stolpe: {nameOf(d.stolpe)}</b>
        <button class="btn" onclick={() => ui.chooseModel('stolpe')}>Byt</button>
        <button class="btn icon" onclick={() => setDetailModel(d, 'stolpe', null)} title="Inga stolpar"><Trash2 size={14} /></button>
      {:else}<span class="grow muted">Inga stolpar</span>
        <button class="btn" onclick={() => sameModelPost(d)} title="Stolpen är en annan del av samma modell">Ur samma</button>
        <button class="btn" onclick={() => ui.chooseModel('stolpe')}>Välj</button>{/if}
    </div>
    {#if d.stolpe}<PartSelect model={d.stolpe} onchange={nm => setDetailModel(d, 'stolpe', nm)} />{/if}
  </Section>
  <Section title="Utläggning">
    <div class="row"><Num label="Sektion var" value={Math.round((d.avstand ?? sectionLength(m) * (d.skala?.[alongZ(m) ? 2 : 0] ?? 1)) * 100) / 100}
      min={0.2} max={50} step={0.1} unit="m" onchange={v => set(x => { x.avstand = v; })} />
      {#if d.avstand !== undefined}<button class="btn" onclick={() => set(x => { delete x.avstand; })} title="Sektionens egen längd">Egen</button>{/if}</div>
    <label class="check"><input type="checkbox" checked={d.strack !== false} onchange={e => set(x => { if ((e.target as HTMLInputElement).checked) delete x.strack; else x.strack = false; })} />
      Sträck sektionerna så att de möts i skarvarna</label>
    <label class="check"><input type="checkbox" checked={!!d.luta} onchange={e => set(x => { x.luta = (e.target as HTMLInputElement).checked; })} />
      Luta med marken</label>
    <div class="row"><Num label="Höjd" value={d.skala?.[1] ?? 1} min={0.1} max={10} step={0.1} unit="×" onchange={v => setScale(1, v)} />
      <Num label="Lyft" value={d.lyft ?? 0} min={-5} max={20} step={0.05} unit="m" onchange={v => set(x => { x.lyft = v; })} /></div>
    <div class="row"><button class="btn" onclick={() => rotateSelected(180)}><FlipHorizontal size={14} />Vänd</button>
      <button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />Ta bort</button></div>
    <p class="muted small">Dra de blå punkterna för att ändra linjen och de små för att lägga till en punkt. Varje rak bit delas i
      så många sektioner som får plats. <b>Vänd</b> vrider sektionerna ett halvt varv, om framsidan ska åt andra hållet.</p>
  </Section>
{:else if d?.kind === 'dekoration' && d.modell}
  {@const m = d.modell}
  <Section title="Vald dekoration">
    <div class="row"><b class="grow">{nameOf(m)}</b><button class="btn" onclick={() => ui.chooseModel('modell')}>Byt</button>
      <button class="btn danger icon" onclick={deleteSelected} title="Ta bort (Delete)"><Trash2 size={14} /></button></div>
    <p class="muted small">{size(m)}</p>
    <PartSelect model={m} onchange={nm => setDetailModel(d, 'modell', nm)} />
  </Section>
  <Section title="Vridning {(d.vridning ?? 0).toFixed(0)}°">
    <div class="row">
      {#each [-90, -15] as v (v)}<button class="btn" onclick={() => rotateSelected(v)}><RotateCcw size={14} />{-v}°</button>{/each}
      {#each [15, 90] as v (v)}<button class="btn" onclick={() => rotateSelected(v)}><RotateCw size={14} />{v}°</button>{/each}
    </div>
    <div class="row"><Num label="Vridning" value={d.vridning ?? 0} min={-180} max={180} step={5} unit="°"
      onchange={v => set(x => { x.vridning = v; })} /></div>
    <p class="muted small"><kbd>Q</kbd>/<kbd>E</kbd> vrider 1° (med <kbd>Shift</kbd> 15°). Dra dekorationen för att flytta den,
      piltangenterna flyttar 0,5 m.</p>
  </Section>
  <Section title="Storlek och höjd">
    <div class="row"><Num label="Skala" value={d.skala?.[0] ?? 1} min={0.1} max={10} step={0.1} unit="×" onchange={v => setScale('alla', v)} />
      <Num label="Höjd" value={d.skala?.[1] ?? 1} min={0.1} max={10} step={0.1} unit="×" onchange={v => setScale(1, v)} /></div>
    <div class="row"><Num label="Lyft" value={d.lyft ?? 0} min={-5} max={50} step={0.05} unit="m" onchange={v => set(x => { x.lyft = v; })} /></div>
    <p class="muted small">Skala ändrar hela modellen, höjd bara på höjden. Lyft flyttar den upp eller ned från marken.</p>
  </Section>
{/if}

<style>
  .grow { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; }
  .top { margin-top: 10px; }
</style>
