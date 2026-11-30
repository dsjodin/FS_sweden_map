<script lang="ts">
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import RotateCw from '@lucide/svelte/icons/rotate-cw';
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { deleteSelected, rotateSelected, vehicleCount } from '../../lib/actions';
  import { editor } from '../../lib/state.svelte';
  import { ui } from '../../lib/ui.svelte';
  import { members, vehInfo } from '../../lib/vehicles';
  import Section from '../Section.svelte';
  import WarningList from '../WarningList.svelte';

  const D = $derived(editor.data!);
  const VE = $derived(editor.VE);
  const id = $derived(editor.sel?.kind === 'vehicle' ? editor.sel.id : null);
  const ms = $derived(id ? members(D, VE, id) : []);
  function resetGroup() { for (const m of ms) delete VE.flytt[m.id]; editor.commit('vehicles'); }
  function resetAll() { VE.flytt = {}; VE.lankar = []; VE.lossa = []; editor.commit('vehicles'); }
  function undoRemoved() { VE.bort = []; editor.commit('vehicles'); }
</script>

{#if id}
  <Section title={ms.length > 1 ? `Vald grupp (${ms.length})` : 'Vald maskin'}>
    <ul class="list">{#each ms as m (m.id)}<li class:me={m.id === id}>{vehInfo(D, m.file).name}</li>{/each}</ul>
    <div class="row">
      <button class="btn" onclick={() => rotateSelected(-15)}><RotateCcw size={14} />15°</button>
      <button class="btn" onclick={() => rotateSelected(-1)}><RotateCcw size={14} />1°</button>
      <button class="btn" onclick={() => rotateSelected(1)}><RotateCw size={14} />1°</button>
      <button class="btn" onclick={() => rotateSelected(15)}><RotateCw size={14} />15°</button>
      <button class="btn" onclick={() => rotateSelected(180)}>Vänd</button>
    </div>
    <div class="row"><button class="btn danger" onclick={deleteSelected}><Trash2 size={14} />Ta bort</button>
      {#if ms.some(m => VE.flytt[m.id])}<button class="btn" onclick={resetGroup}>Tillbaka till ursprunglig plats</button>{/if}</div>
  </Section>
{:else if editor.tool === 'nyfordon' && editor.opts.newVehicle}
  <Section title="Lägg till maskin"><p>Klicka i kartan där <b>{editor.opts.newVehicle.name}</b> ska stå. <kbd>Esc</kbd> avbryter.</p></Section>
{/if}

<Section title="Startgårdens maskiner">
  <p>{vehicleCount()} maskiner.</p>
  <p class="muted small">Dra en maskin för att flytta den med allt som hör ihop med den: påkopplade redskap och maskiner lastade på en vagn.
    <kbd>Q</kbd>/<kbd>E</kbd> vrider (med <kbd>Shift</kbd> 15°), <kbd>Delete</kbd> tar bort. <kbd>Shift</kbd>+klick på en annan maskin kopplar
    ihop eller isär. Den röda pilen visar fronten, streckade rutor har okända mått. Höjden räknas om vid bygget.</p>
  <div class="row"><button class="btn" onclick={() => (ui.catalogOpen = true)}>Lägg till maskin (N)</button></div>
  {#if VE.bort.length}<div class="row"><span class="muted">{VE.bort.length} borttagna</span>
    <button class="btn" onclick={undoRemoved}>Ta tillbaka</button></div>{/if}
  {#if Object.keys(VE.flytt).length || VE.lankar.length || VE.lossa.length}
    <div class="row"><button class="btn" onclick={resetAll}>Återställ alla flyttar och kopplingar</button></div>{/if}
</Section>

<WarningList kind="fordon" />

<style>
  .list { margin: 0 0 6px; padding-left: 18px; }
  .me { font-weight: 650; }
</style>
