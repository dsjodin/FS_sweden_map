<script lang="ts">
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import RotateCw from '@lucide/svelte/icons/rotate-cw';
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { deleteSelected, fixDoor, placeOn, rotateSelected } from '../../lib/actions';
  import { fit } from '../../lib/geo';
  import { editor } from '../../lib/state.svelte';
  import { catalogMatches } from '../../lib/tools';
  import { ui } from '../../lib/ui.svelte';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';
  import WarningList from '../WarningList.svelte';
  import ColorPanel from './ColorPanel.svelte';
  import type { Placed } from '../../lib/types';
  import { isRemoved, placements, sgInfo, toggleRemoved } from '../../lib/sparfil';

  const sel = $derived(editor.sel);
  const best = $derived(sel?.kind === 'foot'
    ? catalogMatches().map(c => ({ c, s: fit(sel.b, c) })).sort((a, z) => a.s - z.s).slice(0, 6) : []);
  const onContour = $derived(sel?.kind === 'foot' ? editor.placed.find(p => p.ref === sel.b.id) : undefined);
  /** Miljöbyggnad på eller av. Av: skalan tas bort och måtten går tillbaka till modellens. */
  function setMiljo(p: Placed, on: boolean) {
    if (on) p.miljo = true;
    else {
      const [sx, , sz] = p.skala || [1, 1, 1];
      p.w = Math.round((p.w / sx) * 10) / 10; p.l = Math.round((p.l / sz) * 10) / 10;
      delete p.miljo; delete p.skala; delete p.farger;
    }
    editor.commit('placed');
  }
  /** Skala på en axel (0 bredd, 1 höjd, 2 längd); rutans mått följer med. */
  function setScale(p: Placed, axis: 0 | 1 | 2, v: number) {
    const sk: [number, number, number] = [...(p.skala || [1, 1, 1])] as [number, number, number];
    if (axis === 0) p.w = Math.round((p.w / sk[0]) * v * 10) / 10;
    if (axis === 2) p.l = Math.round((p.l / sk[2]) * v * 10) / 10;
    sk[axis] = v;
    p.skala = sk;
    editor.commit('placed');
  }
  const open = $derived(editor.data ? editor.data.buildings.filter(b => !editor.placed.some(p => p.ref === b.id)).length : 0);
</script>

{#if sel?.kind === 'placed'}
  {@const p = sel.p}
  <Section title="Placerad byggnad">
    <div class="head">
      {#if p.thumb}<img src={p.thumb} alt="" />{/if}
      <div><b>{p.name}</b><div class="muted small">{p.mod || 'spelet'}</div></div>
    </div>
    <div class="row"><Num label="Bredd" value={p.w} min={1} step={0.5} unit="m" onchange={v => { p.w = v; editor.commit('placed'); }} />
      <Num label="Längd" value={p.l} min={1} step={0.5} unit="m" onchange={v => { p.l = v; editor.commit('placed'); }} /></div>
    <p class="muted small">Måtten används för att planera marken och rita rutan.{p.miljo ? ' De följer skalan nedan.' : ' Ändra dem om moddens mått saknades.'}</p>
  </Section>
  <Section title="Miljöbyggnad">
    <label class="check"><input type="checkbox" checked={!!p.miljo} onchange={e => setMiljo(p, (e.target as HTMLInputElement).checked)} />
      Bara för utseendet, kan skalas</label>
    {#if p.miljo}
      {@const sk = p.skala || [1, 1, 1]}
      <div class="row"><Num label="Bredd" value={Math.round(sk[0] * 100)} min={30} max={300} step={5} unit="%" width={54} onchange={v => setScale(p, 0, v / 100)} />
        <Num label="Längd" value={Math.round(sk[2] * 100)} min={30} max={300} step={5} unit="%" width={54} onchange={v => setScale(p, 2, v / 100)} />
        <Num label="Höjd" value={Math.round(sk[1] * 100)} min={30} max={300} step={5} unit="%" width={54} onchange={v => setScale(p, 1, v / 100)} /></div>
      <p class="muted small">Byggnaden läggs fast i kartan i stället för som byggnad i spelet: den syns och går inte att köra igenom,
        men kan inte köpas, säljas eller användas. Olika skala på bredd och längd sträcker texturerna, så håll skillnaden liten.</p>
    {:else}
      <p class="muted small">För hus som bara ska finnas i landskapet. Då kan bredd, längd och höjd skalas, och materialen färgas.</p>
    {/if}
  </Section>
  {#if p.miljo}<ColorPanel {p} />{/if}
  <Section title="Vridning {p.rot.toFixed(0)}°">
    <div class="row">
      {#each [-90, -5, -1] as d (d)}<button class="btn" onclick={() => rotateSelected(d)}><RotateCcw size={14} />{-d}°</button>{/each}
      {#each [1, 5, 90] as d (d)}<button class="btn" onclick={() => rotateSelected(d)}><RotateCw size={14} />{d}°</button>{/each}
    </div>
    <div class="row"><button class="btn" onclick={() => rotateSelected(180)}>Vänd 180°</button>
      <button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />Ta bort</button></div>
    <p class="muted small">Dra för att flytta. <kbd>Q</kbd>/<kbd>E</kbd> vrider 1° (med <kbd>Shift</kbd> 15°), piltangenterna flyttar 0,5 m,
      <kbd>F</kbd> vänder.</p>
  </Section>
  <Section title="Var sitter dörren?">
    <p class="muted small">Den gula pilen ska peka mot dörren. Sitter dörren på en annan sida, tryck där den sitter. Alla {p.name}
      vrids då rätt, och modellen kommer ihåg det.</p>
    <div class="row"><button class="btn" onclick={() => fixDoor(180)}>Mitt emot</button>
      <button class="btn" onclick={() => fixDoor(90)}>90° vänster</button><button class="btn" onclick={() => fixDoor(-90)}>90° höger</button></div>
  </Section>
{:else if sel?.kind === 'savegame'}
  {@const sp = sel.p}
  {@const info = sgInfo(sp)}
  {@const gone = isRemoved(sp)}
  <Section title="Från sparfilen">
    <div><b>{info.name}</b></div>
    <div class="muted small">{sp.mod || 'spelet'}, {sp.filename}</div>
    <p class="muted small">Importerat med import_savegame.py (placeringar.json). Det går inte att flytta här: flytta det i spelet och
      importera sparfilen igen.{info.guess ? ' Måtten är okända, så rutan är 8 × 8 m.' : ''}</p>
    <div class="row"><button class="btn" class:danger={!gone} onclick={() => toggleRemoved(sp)}>
      {gone ? 'Behåll (ångra borttagningen)' : 'Ta bort vid nästa bygge'}</button></div>
    <p class="muted small">Borttagna objekt ritas streckade och sparas i placeringar_bort.json. <kbd>Delete</kbd> tar också bort.</p>
  </Section>
{:else if sel?.kind === 'foot'}
  {@const b = sel.b}
  <Section title="Verklig byggnad">
    <div><b>{b.type || 'Byggnad'}</b>{b.purpose && b.purpose !== b.type ? ', ' + b.purpose.replace(b.type + ';', '') : ''}{b.main ? ', huvudbyggnad' : ''}</div>
    <div class="muted">{b.length} × {b.width} m, {b.area} m²</div>
    {#if onContour}<p class="small">Har redan <b>{onContour.name}</b>. Ett nytt val byter ut den.</p>{/if}
  </Section>
  <Section title="Passar bäst">
    {#each best as { c, s } (c.path)}
      <button class="item" onclick={() => placeOn(b, c)}>
        {#if c.thumb}<img src={c.thumb} alt="" loading="lazy" />{:else}<span class="ph"></span>{/if}
        <span class="grow"><b>{c.name}</b><br /><span class="muted small">{c.width} × {c.length} m, avvikelse {s.toFixed(1)} m</span></span>
      </button>
    {:else}<p class="muted">Inga byggnader i katalogen matchar filtret.</p>{/each}
    <button class="btn block" onclick={() => (ui.catalogOpen = true)}>Hela katalogen …</button>
  </Section>
{:else if editor.tool === 'lasso'}
  <Section title="Fyll område">
    <p>Rita en slinga runt konturerna. Varje kontur utan byggnad inne i slingan får den byggnad som passar bäst,
      bland dem som katalogens filter visar.</p>
    <div class="row"><Num label="Högst" value={editor.opts.lassoMax} min={0.5} max={50} step={0.5} unit="m avvikelse"
      onchange={v => (editor.opts.lassoMax = v)} /></div>
    <p class="muted small">Filter: {editor.opts.catalogMod || 'alla moddar'}{editor.opts.catalogQuery ? `, "${editor.opts.catalogQuery}"` : ''}.
      <button class="link" onclick={() => (ui.catalogOpen = true)}>Ändra i katalogen</button></p>
  </Section>
{:else if editor.tool === 'fri' && editor.opts.freeItem}
  <Section title="Placera fritt"><p>Klicka i kartan där <b>{editor.opts.freeItem.name}</b> ska stå. <kbd>Esc</kbd> avbryter.</p></Section>
{:else}
  <Section title="Byggnader">
    <p>Klicka på en <b class="red">röd</b> kontur för att välja byggnad till den. <b class="green">Gröna</b> har redan en.</p>
    <p class="muted">{open} av {editor.data?.buildings.length ?? 0} konturer saknar byggnad, {editor.placed.length} byggnader placerade.</p>
    {#if placements().length}<p class="muted small">Grå rutor är {placements().length} objekt från sparfilen
      ({editor.plRemoved.length} tas bort vid nästa bygge). Klicka på dem för att ta bort.</p>{/if}
    <p class="muted small">Spelets försäljningsställen och produktioner finns i katalogen under Spelet, kategorierna sellingPoints och
      productionPoints{editor.data?.catalog.some(c => !c.mod) ? '' : ' (kör tools/byggnader_export.ps1 och mod_katalog.py för att få med dem)'}.</p>
    <div class="row"><button class="btn" onclick={() => editor.setTool('lasso')}>Fyll område (L)</button>
      <button class="btn" onclick={() => (ui.catalogOpen = true)}>Placera fritt (P)</button></div>
  </Section>
{/if}

<WarningList kind="bygg" />

<style>
  .head { display: flex; gap: 10px; align-items: center; margin-bottom: 6px; }
  .head img { width: 56px; height: 56px; object-fit: cover; border-radius: 6px; background: var(--panel-2); }
  .item { display: flex; gap: 10px; align-items: center; width: 100%; padding: 6px; margin-bottom: 4px; border: 1px solid var(--line);
          border-radius: 6px; background: var(--panel); text-align: left; cursor: pointer; }
  .item:hover { border-color: var(--accent); background: var(--accent-soft); }
  .item img, .ph { width: 44px; height: 44px; flex: none; object-fit: cover; border-radius: 4px; background: var(--panel-2); }
  .red { color: #e53935; } .green { color: var(--ok); }
  .link { border: 0; background: none; color: var(--accent); cursor: pointer; padding: 0; text-decoration: underline; }
</style>
