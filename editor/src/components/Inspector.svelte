<script lang="ts">
  // Egenskapspanelen till höger: lägets verktyg och det valda objektet.
  import { editor } from '../lib/state.svelte';
  import AreaPanel from './inspector/AreaPanel.svelte';
  import BuildingPanel from './inspector/BuildingPanel.svelte';
  import NetPanel from './inspector/NetPanel.svelte';
  import StartPanel from './inspector/StartPanel.svelte';
  import TreePanel from './inspector/TreePanel.svelte';
  import VehiclePanel from './inspector/VehiclePanel.svelte';
  import FieldPanel from './inspector/FieldPanel.svelte';
  import DetailPanel from './inspector/DetailPanel.svelte';
  import KlimatPanel from './inspector/KlimatPanel.svelte';
</script>

<aside class="panel">
  {#if editor.data}
    {#if editor.mode === 'bygg'}<BuildingPanel />
    {:else if editor.mode === 'mala'}<AreaPanel />
    {:else if editor.mode === 'vag'}<NetPanel />
    {:else if editor.mode === 'trad'}<TreePanel />
    {:else if editor.mode === 'start'}<StartPanel />
    {:else if editor.mode === 'falt'}<FieldPanel />
    {:else if editor.mode === 'detalj'}<DetailPanel />
    {:else if editor.mode === 'klimat'}<KlimatPanel />
    {:else}<VehiclePanel />{/if}
  {/if}
</aside>

<style>
  .panel { width: 320px; flex: none; overflow-y: auto; background: var(--panel); border-left: 1px solid var(--line); }
</style>
