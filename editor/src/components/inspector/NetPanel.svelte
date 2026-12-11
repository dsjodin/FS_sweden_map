<script lang="ts">
  import Scissors from '@lucide/svelte/icons/scissors';
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { adoptGen, deleteSelected, isNet, isWaterLine, removeGen, splitAt } from '../../lib/actions';
  import { ROAD, VERGE } from '../../lib/legend';
  import { editor } from '../../lib/state.svelte';
  import type { Drawing, GenWater } from '../../lib/types';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';
  import Slider from '../Slider.svelte';
  import BridgePanel from './BridgePanel.svelte';
  import { allBridges } from '../../lib/bridges';

  const D = $derived(editor.data!);
  const sel = $derived(editor.sel);
  const d = $derived(sel?.kind === 'drawing' && isNet(sel.d) ? sel.d : null);
  const pt = $derived(sel?.kind === 'drawing' ? sel.pt : -1);
  const waterTypes = $derived([...Object.keys(D.waterLines), ...Object.keys(D.waterAreas)]);
  const counts = $derived({
    roads: editor.drawings.filter(x => x.kind === 'väg').length, waters: editor.drawings.filter(x => x.kind === 'vatten').length,
    adopted: editor.drawings.filter(x => x.ersatter && x.kind !== 'bort').length, removed: editor.drawings.filter(x => x.kind === 'bort').length,
  });
  const save = () => editor.commit('drawings');
  const live = () => editor.onDrawingsChanged();
  function set(fn: (d: Drawing) => void) { if (d) { fn(d); save(); } }
  const pct = (v: number) => Math.round(v * 100) + ' %';
  const bridge = $derived(editor.sel?.kind === 'bridge' ? allBridges().find(x => x.id === (editor.sel as { id: string }).id) ?? null : null);
</script>

{#if bridge}<BridgePanel b={bridge} />{/if}

{#if editor.tool === 'väg' || editor.tool === 'valj'}
  <Section title="Ny väg">
    <select class="wide" value={editor.opts.roadProfile} onchange={e => (editor.opts.roadProfile = (e.target as HTMLSelectElement).value)}>
      {#each Object.entries(D.profiles) as [k, [t, w]] (k)}<option value={k}>{k} ({t}, {w} m)</option>{/each}
    </select>
    {#if editor.tool === 'valj'}<div class="row"><button class="btn" onclick={() => editor.setTool('väg')}>Rita väg (R)</button></div>{/if}
  </Section>
{/if}
{#if editor.tool === 'vatten' || editor.tool === 'valj'}
  <Section title="Nytt vatten">
    <select class="wide" value={editor.opts.waterType} onchange={e => (editor.opts.waterType = (e.target as HTMLSelectElement).value)}>
      {#each waterTypes as k (k)}<option>{k}</option>{/each}
    </select>
    {#if editor.opts.waterType === 'dike'}
      <label class="check"><input type="checkbox" checked={editor.opts.dryDitch}
        onchange={e => (editor.opts.dryDitch = (e.target as HTMLInputElement).checked)} />Utan vatten (torrt dike)</label>{/if}
    {#if editor.tool === 'valj'}<div class="row"><button class="btn" onclick={() => editor.setTool('vatten')}>
      Rita {D.waterLines[editor.opts.waterType] ? 'vattendrag' : 'vattenyta'} (W)</button></div>{/if}
  </Section>
{/if}
{#if editor.tool !== 'valj'}
  <Section><p class="muted small">Klicka punkt för punkt, dubbelklicka eller <kbd>Enter</kbd> avslutar. Vägarnas ändar fäster mot andra vägar
    inom 3 m.</p></Section>
{/if}

{#if sel?.kind === 'gen'}
  {@const f = sel.f}
  <Section title="{sel.what === 'väg' ? 'Väg' : (f as GenWater).linje ? 'Vattendrag' : 'Vattenyta'} från datan">
    <div>{f.klass}{sel.what === 'väg' ? `, ${(D.roadStyle[f.klass] || ['', 4])[1]} m` : ''}</div>
    <div class="row"><button class="btn primary" onclick={() => adoptGen(sel.what, f)}>Ta över och ändra</button>
      <button class="btn danger" onclick={() => removeGen(sel.what, f)}>Ta bort helt</button>
      {#if sel.what === 'väg' || (f as GenWater).linje}
        <button class="btn" class:on={editor.tool === 'ihopvag'} onclick={() => editor.setTool('ihopvag')}>Slå ihop med … (J)</button>{/if}</div>
    {#if editor.tool === 'ihopvag'}<p class="small">Klicka på {sel.what === 'väg' ? 'vägen' : 'vattendraget'} som ska fogas till den här.</p>{/if}
    <p class="muted small">När du tar över blir den en ritad kopia, och bygget använder den i stället för originalet. Tar du bort kopian
      kommer originalet tillbaka.</p>
  </Section>
{/if}

{#if d && d.kind === 'väg'}
  <Section title="Vald väg{d.ersatter ? ' (övertagen)' : ''}">
    <div class="grid">
      <span class="muted">Profil</span>
      <select value={d.profil || ''} onchange={e => set(x => { const v = (e.target as HTMLSelectElement).value; x.profil = v;
        if (v) [x.type, x.width] = D.profiles[v]; })}>
        <option value="">egen</option>{#each Object.keys(D.profiles) as k (k)}<option>{k}</option>{/each}
      </select>
      <span class="muted">Ytskikt</span>
      <select value={d.type} onchange={e => set(x => { x.type = (e.target as HTMLSelectElement).value; x.profil = ''; })}>
        {#each Object.keys(ROAD) as t (t)}<option>{t}</option>{/each}
      </select>
      <span class="muted">Bredd</span>
      <Num value={d.width} min={2} max={15} step={0.5} unit="m" onchange={v => set(x => { x.width = v; x.profil = ''; })} />
    </div>
    <Slider label="Kurvor" value={Math.round((d.kurva || 0) * 100)} format={v => (v ? v + ' %' : 'raka')}
            oninput={v => { d.kurva = v / 100; live(); }} onchange={v => set(x => { x.kurva = v / 100; })} />
  </Section>
  <Section title="Vägren och diken">
    <div class="row"><Num label="Vägren" value={d.vagren?.bredd ?? 0} min={0} max={5} step={0.5} unit="m"
        onchange={v => set(x => { x.vagren = { typ: x.vagren?.typ || 'gräs', bredd: v }; })} />
      <select value={d.vagren?.typ || 'gräs'} onchange={e => set(x => { x.vagren = { bredd: x.vagren?.bredd ?? 1, typ: (e.target as HTMLSelectElement).value }; })}>
        {#each Object.keys(VERGE) as t (t)}<option>{t}</option>{/each}
      </select></div>
    <label class="check"><input type="checkbox" checked={!!d.dike}
      onchange={e => set(x => { if ((e.target as HTMLInputElement).checked) x.dike = { bredd: 1.5, djup: 0.5 }; else delete x.dike; })} />Diken</label>
    {#if d.dike}
      <div class="row indent"><Num label="Bredd" value={d.dike.bredd} min={0.5} max={6} step={0.5} width={54} onchange={v => set(x => { x.dike!.bredd = v; })} />
        <Num label="Djup" value={d.dike.djup} min={0.1} max={3} step={0.1} unit="m" width={54} onchange={v => set(x => { x.dike!.djup = v; })} /></div>
      <label class="check indent"><input type="checkbox" checked={!!d.dike.torrt}
        onchange={e => set(x => { if ((e.target as HTMLInputElement).checked) x.dike!.torrt = true; else delete x.dike!.torrt; })} />Utan vatten</label>
      <p class="muted small">{d.dike.torrt ? 'Dikena blir gräsdiken: bara rännan, utan vatten och kaveldun' : 'Dikena blir vattendiken som de ritade'},
        utanför vägrenen. Där en annan väg korsar går de i trumma.</p>
    {/if}
  </Section>
  <Section title="Vägbank">
    <label class="check"><input type="checkbox" checked={!!d.vagbank}
      onchange={e => set(x => { if ((e.target as HTMLInputElement).checked) x.vagbank = { utjamning: 30, slant: 6 }; else delete x.vagbank; })} />
      Jämna ut terrängen längs vägen</label>
    {#if d.vagbank}
      <div class="row indent"><Num label="Utjämning" value={d.vagbank.utjamning} min={2} max={200} step={2} width={58} onchange={v => set(x => { x.vagbank!.utjamning = v; })} />
        <Num label="Slänt" value={d.vagbank.slant} min={1} max={30} unit="m" width={50} onchange={v => set(x => { x.vagbank!.slant = v; })} /></div>
      <p class="muted small">Höjden i mitten utjämnas över så många meter och möter terrängen så långt ut. Diken grävs utanför vägrenen.</p>
    {/if}
  </Section>
{:else if d && isWaterLine(d)}
  <Section title="Valt vattendrag{d.ersatter ? ' (övertaget)' : ''}">
    <select class="wide" value={d.type} onchange={e => set(x => { x.type = (e.target as HTMLSelectElement).value; if (x.type !== 'dike') delete x.torrt; })}>
      {#each Object.keys(D.waterLines) as t (t)}<option>{t}</option>{/each}
    </select>
    {#if d.type === 'dike'}
      <label class="check"><input type="checkbox" checked={!!d.torrt}
        onchange={e => set(x => { if ((e.target as HTMLInputElement).checked) x.torrt = true; else delete x.torrt; })} />Utan vatten (torrt dike)</label>
      {#if d.torrt}<p class="muted small">Bara rännan, med gräs i botten och utan kaveldun. Trummorna under vägarna finns kvar.</p>{/if}
    {/if}
    <div class="row"><Num label="Bredd" value={d.bredd} min={0.5} max={30} step={0.5} width={54} onchange={v => set(x => { x.bredd = v; })} />
      <Num label="Djup" value={d.djup} min={0.1} max={5} step={0.1} unit="m" width={54} onchange={v => set(x => { x.djup = v; })} /></div>
    <Slider label="Kurvor" value={Math.round((d.kurva || 0) * 100)} format={v => (v ? pct(v / 100) : 'raka')}
            oninput={v => { d.kurva = v / 100; live(); }} onchange={v => set(x => { x.kurva = v / 100; })} />
  </Section>
{:else if d}
  <Section title="Vald {d.type}{d.ersatter ? ' (övertagen)' : ''}">
    <div class="row"><select value={d.type} onchange={e => set(x => { x.type = (e.target as HTMLSelectElement).value; })}>
        {#each Object.keys(D.waterAreas) as t (t)}<option>{t}</option>{/each}</select>
      <Num label="Djup" value={d.djup} min={0.3} max={10} step={0.1} unit="m" onchange={v => set(x => { x.djup = v; })} /></div>
  </Section>
{/if}
{#if d}
  <Section>
    <div class="row">
      {#if (d.kind === 'väg' || isWaterLine(d)) && pt > 0 && pt < (d.points?.length ?? 0) - 1}
        <button class="btn" onclick={() => splitAt(d, pt)}><Scissors size={14} />Dela vid punkten</button>{/if}
      {#if d.kind === 'väg' || isWaterLine(d)}
        <button class="btn" class:on={editor.tool === 'ihopvag'} onclick={() => editor.setTool('ihopvag')}>Slå ihop med … (J)</button>{/if}
      <button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />{d.ersatter ? 'Ta bort ändringen' : 'Ta bort'}</button>
    </div>
    {#if editor.tool === 'ihopvag'}<p class="small">Klicka på {d.kind === 'väg' ? 'vägen' : 'vattendraget'} som ska fogas till den här.
      Närmaste ändar fogas ihop, och ett glapp blir en rak bit.</p>{/if}
    {#if d.ersatter_fler?.length}<p class="muted small">Ihopslagen av {d.ersatter_fler.length + 1} från datan. Tar du bort den kommer de
      tillbaka som de var.</p>{/if}
    <p class="muted small">Dra de stora punkterna, dra en liten punkt för att lägga till en ny, högerklicka (eller <kbd>Alt</kbd>+klicka) för att
      ta bort en punkt. Klicka på en punkt för att kunna dela där.</p>
  </Section>
{/if}

<Section>
  <p class="muted small">{counts.roads} ritade vägar, {counts.waters} ritade vatten, {counts.adopted} övertagna och {counts.removed} borttagna från datan.
    {#if !D.roads.length && !D.waters.length}<b>Bygg kartan en gång</b> så visas vägarna och vattnet från datan.{/if}
    {allBridges().length} korsningar mellan väg och vatten: klicka på en bro (brun ruta) för att ändra den.</p>
</Section>

<style>
  .wide { width: 100%; }
  .grid { display: grid; grid-template-columns: 70px 1fr; gap: 6px 8px; align-items: center; margin-bottom: 4px; }
  .indent { padding-left: 23px; }
</style>
