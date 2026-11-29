<script lang="ts">
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { deleteSelected } from '../../lib/actions';
  import { AREA, AREA_HELP } from '../../lib/legend';
  import { editor } from '../../lib/state.svelte';
  import Section from '../Section.svelte';
  import Slider from '../Slider.svelte';

  const sel = $derived(editor.sel?.kind === 'drawing' && editor.sel.d.kind === 'yta' ? editor.sel.d : null);
  const types = Object.keys(AREA);
</script>

<Section title={editor.tool === 'pensel' ? 'Pensel' : editor.tool === 'yta' ? 'Rita yta' : 'Ny yta'}>
  <div class="types">
    {#each types as t (t)}
      <button class="type" class:on={editor.opts.areaType === t} onclick={() => (editor.opts.areaType = t)} title={AREA_HELP[t]}>
        <span class="sw" style:background={AREA[t]}></span>{t}
      </button>
    {/each}
  </div>
  <p class="muted small">{AREA_HELP[editor.opts.areaType]}.</p>
  {#if editor.tool === 'pensel'}
    <Slider label="Radie" value={editor.opts.brushRadius} min={2} max={50} format={v => v + ' m'}
            oninput={v => (editor.opts.brushRadius = v)} onchange={v => (editor.opts.brushRadius = v)} />
    <p class="muted small">Måla med musen: draget slås ihop med ytor av samma typ som det rör. Håll <kbd>Shift</kbd> när du börjar
      för att sudda.</p>
  {:else if editor.tool === 'yta'}
    <p class="muted small">Klicka punkt för punkt. Dubbelklicka eller <kbd>Enter</kbd> avslutar, <kbd>Backspace</kbd> tar bort senaste
      punkten, <kbd>Esc</kbd> avbryter.</p>
  {:else}
    <div class="row"><button class="btn" onclick={() => editor.setTool('yta')}>Rita yta (A)</button>
      <button class="btn" onclick={() => editor.setTool('pensel')}>Pensel (B)</button></div>
  {/if}
</Section>

{#if sel}
  <Section title="Vald yta">
    <div class="row">
      <select value={sel.type} onchange={e => { sel.type = (e.target as HTMLSelectElement).value; editor.commit('drawings'); }}>
        {#each types as t (t)}<option>{t}</option>{/each}
      </select>
      <button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />Ta bort</button>
    </div>
    <p class="muted small">{sel.points?.length} hörn. Dra de blå hörnen för att ändra formen, dra en liten punkt för att lägga till ett hörn,
      högerklicka för att ta bort.</p>
  </Section>
{/if}
<Section>
  <p class="muted small">Ytor tar över det som fanns där, i den ordning de ritas. Vägar, åar och sjöar ritas under Vägar och vatten.</p>
</Section>

<style>
  .types { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; }
  .type { display: flex; gap: 8px; align-items: center; height: 30px; padding: 0 8px; border: 1px solid var(--line); border-radius: 6px;
          background: var(--panel); cursor: pointer; text-align: left; }
  .type.on { border-color: var(--accent); background: var(--accent-soft); }
  .sw { width: 14px; height: 14px; border-radius: 3px; flex: none; border: 1px solid rgba(0, 0, 0, .2); }
</style>
