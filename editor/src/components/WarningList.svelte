<script lang="ts">
  // Varningarna för byggnader, maskiner eller träd, med en rad per objekt. Ett klick väljer objektet.
  import { editor } from '../lib/state.svelte';
  import { currentWarnings } from '../lib/warnings';
  import { ALLE } from '../lib/tradkrona.svelte';
  import Section from './Section.svelte';

  let { kind }: { kind: 'bygg' | 'fordon' | 'trad' } = $props();
  const list = $derived(currentWarnings().filter(w => w.kind === kind));
  function pick(i: number) {
    const w = list[i];
    if (w.placed) editor.sel = { kind: 'placed', p: w.placed };
    else if (w.vehicle) editor.sel = { kind: 'vehicle', id: w.vehicle };
    else if (w.drawing) editor.sel = { kind: 'drawing', d: w.drawing, pt: -1 };
  }
</script>

{#if list.length}
  <Section title="Varningar ({list.length})">
    <p class="muted small">Röda streckade ringar i kartan. Klicka på en rad för att välja objektet.
      {#if kind === 'bygg'}En byggnad på en gårdsväg eller infart kan vara rätt, eftersom de vägarna ofta går fram till husen.{/if}
      {#if kind === 'trad'}Grenverket hänger lägre än {ALLE.toString().replace('.', ',')} m över vägen, och där fastnar maskinerna.
        Sätt <b>fri höjd under kronan</b> för trädet eller raden.{/if}</p>
    {#each list as w, i (i)}
      <button class="warn" onclick={() => pick(i)}><b>{w.name}</b>: {w.why.join(', ')}</button>
    {/each}
  </Section>
{/if}

<style>
  .warn { display: block; width: 100%; text-align: left; padding: 4px 8px; margin: 3px 0; border: 0; border-left: 3px solid #ff1744;
          background: transparent; color: inherit; cursor: pointer; font-size: 12px; }
  .warn:hover { background: var(--panel-2); }
</style>
