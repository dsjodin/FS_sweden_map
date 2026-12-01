<script lang="ts">
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import RotateCw from '@lucide/svelte/icons/rotate-cw';
  import { rotateSelected } from '../../lib/actions';
  import { inside } from '../../lib/geo';
  import { editor } from '../../lib/state.svelte';
  import Num from '../Num.svelte';
  import { fruitSv, lastMill, millBuildings, millDims, millState, outsideMill, removeMillBuilding, rotateMill, rotateMillBuilding, setMillDims, setMillState, shownMill } from '../../lib/falt';
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { ui } from '../../lib/ui.svelte';
  import Section from '../Section.svelte';

  const D = $derived(editor.data!);
  const s = $derived(editor.start);
  const own = $derived(s.falt.length > 0);
  const chosen = $derived(D.fields.filter(f => (own ? s.falt.some(p => inside(p, f.poly)) : f.start)));
  const ha = $derived(chosen.reduce((a, f) => a + f.ha, 0));
  const save = () => editor.commit('start');
</script>

<Section title="Startgården">
  <div class="row">
    <button class="btn" class:on={editor.tool === 'gard'} onclick={() => editor.setTool('gard')}>
      {s.gard ? 'Flytta gården hit …' : 'Placera gården'} (G)</button>
    {#if s.gard}<button class="btn" onclick={() => { s.gard = null; save(); }}>Låt bygget välja plats</button>{/if}
  </div>
  {#if editor.tool === 'gard'}<p class="small">Klicka i kartan där gårdsplanen ska ligga.</p>{/if}
  {#if s.gard}
    <div class="row"><Num label="Bredd" value={s.bredd} min={20} max={400} step={5} onchange={v => { s.bredd = v; save(); }} />
      <Num label="Längd" value={s.langd} min={20} max={400} step={5} unit="m" onchange={v => { s.langd = v; save(); }} /></div>
    <div class="row"><span class="muted">Vridning {s.vridning.toFixed(0)}°</span>
      <button class="btn" onclick={() => rotateSelected(-15)}><RotateCcw size={14} />15°</button>
      <button class="btn" onclick={() => rotateSelected(-1)}><RotateCcw size={14} />1°</button>
      <button class="btn" onclick={() => rotateSelected(1)}><RotateCw size={14} />1°</button>
      <button class="btn" onclick={() => rotateSelected(15)}><RotateCw size={14} />15°</button></div>
    <label class="check"><input type="checkbox" checked={s.byggnader} onchange={e => { s.byggnader = (e.target as HTMLInputElement).checked; save(); }} />
      Spelets gårdshus, maskinhall och silo</label>
    {#if !s.byggnader}
      <label class="check"><input type="checkbox" checked={s.plana} onchange={e => { s.plana = (e.target as HTMLInputElement).checked; save(); }} />
        Plana hela gårdsplanen</label>
    {/if}
    <p class="muted small">Den gula rutan är gårdsplanen: {s.plana || s.byggnader ? 'marken planas och ' : 'terrängen behåller sina höjder, '}den
      är din från start. Dra den för att flytta, <kbd>Q</kbd>/<kbd>E</kbd> vrider (med <kbd>Shift</kbd> 15°).
      {#if !s.byggnader}Utan spelets byggnader: sätt ut egna under Byggnader, och ta med ett bostadshus (annars finns ingen säng).{/if}</p>
  {:else}
    <p class="muted small">Ingen plats vald: bygget väljer en ledig plats nära startpunkten, utanför fält, vägar och skog.</p>
  {/if}
</Section>

<Section title="Spannmålsmottagning">
  {@const ms = millState()}
  <div class="row">
    <button class="btn" class:on={editor.tool === 'mottagning'} onclick={() => editor.setTool('mottagning')}>
      {ms === 'egen' ? 'Flytta den hit …' : 'Placera själv …'} (M)</button>
    {#if ms !== 'bygget'}<button class="btn" onclick={() => setMillState('bygget')}>Låt bygget välja</button>{/if}
    {#if ms !== 'ingen'}<button class="btn" onclick={() => setMillState('ingen')}>Ingen mottagning</button>{/if}
  </div>
  {#if ms !== 'ingen'}
    {@const dims = millDims()}
    <div class="row"><Num label="Bredd" value={dims.bredd} min={20} max={200} step={5} onchange={v => setMillDims(v, dims.langd)} />
      <Num label="Längd" value={dims.langd} min={20} max={200} step={5} unit="m" onchange={v => setMillDims(dims.bredd, v)} /></div>
  {/if}
  {#if ms === 'egen' && s.mottagning}
    <div class="row"><span class="muted">Vridning {(s.mottagning.vridning || 0).toFixed(0)}°</span>
      <button class="btn" onclick={() => { editor.sel = { kind: 'mill' }; rotateMill(-15); }}><RotateCcw size={14} />15°</button>
      <button class="btn" onclick={() => { editor.sel = { kind: 'mill' }; rotateMill(-1); }}><RotateCcw size={14} />1°</button>
      <button class="btn" onclick={() => { editor.sel = { kind: 'mill' }; rotateMill(1); }}><RotateCw size={14} />1°</button>
      <button class="btn" onclick={() => { editor.sel = { kind: 'mill' }; rotateMill(15); }}><RotateCw size={14} />15°</button></div>
  {/if}
  <p class="muted small">
    {#if editor.tool === 'mottagning'}Klicka i kartan där mottagningen ska stå (<kbd>Esc</kbd> avbryter).
    {:else if ms === 'egen'}Den lila rutan är mottagningens yta, {millDims().bredd} × {millDims().langd} m planad mark med grus.
      Dra den för att flytta, <kbd>Q</kbd>/<kbd>E</kbd> vrider den när den är vald.
    {:else if ms === 'ingen'}Ingen mottagning. Sätt ut ett eget försäljningsställe under Byggnader (Spelet, kategorin sellingPoints),
      annars finns ingenstans att sälja spannmålen.
    {:else}Bygget väljer en ledig plats intill en länsväg, cirka 2 km från gården.
      {lastMill() ? 'Den streckade lila rutan visar var den hamnade senast. Dra den för att välja platsen själv.' : 'Bygg kartan så syns den här.'}{/if}
  </p>
  {#if ms !== 'ingen'}
    {@const mb = millBuildings()}
    {@const selI = editor.sel?.kind === 'millbuilding' ? editor.sel.i : -1}
    <h3 class="sub">Byggnader vid mottagningen</h3>
    <p class="muted small">Spelets mottagning är bara säljfunktionen: en lossningsyta{D.millTrigger ? ' (den orange ringen)' : ''} och en
      markör, ingen byggnad. Lägg till silor eller andra byggnader ur katalogen. De står på den planade ytan och följer med när
      mottagningen flyttas eller vrids. Dra en byggnad för att flytta den, <kbd>Q</kbd>/<kbd>E</kbd> vrider den.</p>
    {#each mb as b (b.i)}
      <div class="row mb" class:on={b.i === selI}>
        <button class="link grow" onclick={() => (editor.sel = { kind: 'millbuilding', i: b.i })}>{b.name}</button>
        {#if outsideMill(b)}<span class="warn small">utanför ytan</span>{/if}
        <button class="btn icon" title="Ta bort" onclick={() => removeMillBuilding(b.i)}><Trash2 size={14} /></button>
      </div>
    {/each}
    {#if selI >= 0}
      <div class="row"><span class="muted">Vridning</span>
        <button class="btn" onclick={() => rotateMillBuilding(selI, -15)}><RotateCcw size={14} />15°</button>
        <button class="btn" onclick={() => rotateMillBuilding(selI, 15)}><RotateCw size={14} />15°</button>
        <button class="btn" onclick={() => rotateMillBuilding(selI, 90)}>90°</button></div>
    {/if}
    <div class="row"><button class="btn" disabled={!shownMill()}
      onclick={() => { ui.catalogFor = 'mottagning'; ui.catalogOpen = true; }}>Lägg till byggnad …</button></div>
    {#if !shownMill()}<p class="muted small">Placera mottagningen eller bygg kartan först, så att den har en plats.</p>{/if}
    {#if mb.some(outsideMill)}<p class="small warn">En byggnad sticker ut ur den planade ytan. Flytta den, eller gör ytan större.</p>{/if}
  {/if}
</Section>

<Section title="Startfält">
  {#if !D.fields.length}
    <p>Bygg kartan en gång, så visas fälten här.</p>
  {:else}
    <p>{#if own}{chosen.length} fält valda, {ha.toFixed(1)} ha.{:else}Inga valda. Senaste bygget gav dig {chosen.length} fält
      ({ha.toFixed(1)} ha), streckade.{/if} Klicka på ett fält för att välja eller ta bort det.</p>
    {#if own}<button class="btn" onclick={() => { s.falt = []; save(); }}>Rensa valen (bygget väljer själv)</button>{/if}
    <ul class="fields">{#each chosen as f (f.nr)}<li>Fält {f.nr}, {fruitSv(f.fruit)}, {f.ha} ha</li>{/each}</ul>
    <p class="muted small">Fälten och numren är från senaste bygget. Valen sparas som punkter i fälten, så de gäller även om numren ändras.</p>
  {/if}
</Section>

<style>
  .warn { color: var(--danger); }
  .sub { margin: 12px 0 4px; font-size: 13px; }
  .mb { margin: 2px 0; padding: 2px 4px; border-radius: 6px; }
  .mb.on { background: var(--accent-soft); }
  .link { border: 0; background: none; color: inherit; cursor: pointer; padding: 0; text-align: left; }
  .fields { margin: 8px 0; padding-left: 18px; color: var(--muted); max-height: 200px; overflow: auto; }
</style>
