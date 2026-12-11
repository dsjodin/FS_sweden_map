<script lang="ts">
  // Val av en del ur modellen (en nod i i3d-filens scen, modeller.list_parts): till exempel stolpen eller sektionen
  // ur ett staket som har alla delar i samma fil. Måtten för delen hämtas när den väljs (detaljer.measure).
  import { api } from '../../lib/api';
  import { measure } from '../../lib/detaljer';
  import type { DetailModel } from '../../lib/types';

  let { model, onchange }: { model: DetailModel; onchange: (m: DetailModel) => void } = $props();
  let parts = $state<{ nod: string; namn: string; djup: number; former: number }[]>([]);
  let error = $state('');
  let busy = $state(false);
  $effect(() => {
    const fil = model.fil;
    parts = []; error = '';
    api.parts(fil).then(r => { if (fil !== model.fil) return; if (r.ok) parts = r.delar || []; else error = r.fel || 'okänt fel'; })
      .catch(e => { error = (e as Error).message; });
  });
  async function pick(nod: string) {
    busy = true;
    const m: DetailModel = { ...model };
    if (nod) m.nod = nod; else delete m.nod;
    onchange(await measure(m));
    busy = false;
  }
</script>

<label class="part">
  <span class="muted">Del</span>
  <select value={model.nod || ''} disabled={busy} onchange={e => pick((e.target as HTMLSelectElement).value)}>
    <option value="">Hela modellen</option>
    {#each parts as p (p.nod)}
      <option value={p.nod} disabled={!p.former}>{'  '.repeat(p.djup)}{p.namn}{p.former ? ` (${p.former})` : ''}</option>
    {/each}
  </select>
</label>
{#if error}<p class="muted small">Delarna går inte att läsa: {error}</p>{/if}

<style>
  .part { display: flex; align-items: center; gap: 8px; margin-top: 6px; }
  .part select { flex: 1; min-width: 0; }
</style>
