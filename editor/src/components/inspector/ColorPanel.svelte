<script lang="ts">
  // Egna färger på en miljöbyggnads material (farger.py): modellens material listas med sin färg, och en vald
  // färg sparas som p.farger[materialId]. 3D-vyn och bygget färgar likadant.
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import { api } from '../../lib/api';
  import { editor } from '../../lib/state.svelte';
  import type { Placed } from '../../lib/types';
  import Section from '../Section.svelte';

  let { p }: { p: Placed } = $props();
  type Mat = { id: string; namn: string; textur: string | null; farg: string; andel?: number };
  const cache = new Map<string, Promise<{ ok: boolean; fel?: string; material?: Mat[] }>>();
  let mats = $state<Mat[]>([]);
  let error = $state('');
  let loading = $state(false);
  let active = $state<string | null>(null);

  // Svenska husfärger
  const PRESETS: [string, string][] = [
    ['Falurött', '#7d2a1d'], ['Ockragult', '#c9a04a'], ['Ljusgult', '#e6d28c'], ['Vitt', '#f0ede4'], ['Ljusgrått', '#b9b8b2'],
    ['Grått', '#7b7d7c'], ['Blågrått', '#6f7f8c'], ['Mörkgrönt', '#3f4f3b'], ['Svart', '#262626'],
  ];

  $effect(() => {
    const file = p.file;
    loading = true; error = '';
    if (!cache.has(file)) cache.set(file, api.materials(file));
    cache.get(file)!.then(r => {
      if (p.file !== file) return;
      mats = r.material || []; error = r.ok ? '' : r.fel || 'okänt fel';
    }).catch(e => { error = String((e as Error).message || e); }).finally(() => { loading = false; });
  });

  function setColor(id: string, hex: string | null) {
    const f = { ...(p.farger || {}) };
    if (hex) f[id] = hex; else delete f[id];
    if (Object.keys(f).length) p.farger = f; else delete p.farger;
    editor.commit('placed');
  }
  const label = (m: Mat) => m.namn + (m.textur && m.textur.toLowerCase() !== m.namn.toLowerCase() ? ` · ${m.textur}` : '');
</script>

<Section title="Färger">
  {#if loading && !mats.length}<p class="muted small">Läser modellens material …</p>
  {:else if error}<p class="muted small">Materialen gick inte att läsa: {error}</p>
  {:else}
    <p class="muted small">Materialen med störst yta står först, oftast fasaden. Klicka på ett material och välj färg. Med textur
      (brädor, puts) blir mönstret kvar i den nya färgen.
      {#if p.file.startsWith('$data')}Spelets egna byggnader får inte färgerna i spelet än, bara här.{/if}</p>
    <div class="mats">
      {#each mats as m (m.id)}
        {@const own = p.farger?.[m.id]}
        <div class="mat" class:on={active === m.id}>
          <button class="name" onclick={() => (active = active === m.id ? null : m.id)} title={label(m)}>
            <span class="sw" style:background={own || m.farg}></span><span class="txt">{label(m)}</span>
            {#if m.andel !== undefined}<span class="pct">{m.andel >= 0.01 ? Math.round(m.andel * 100) : '<1'} %</span>{/if}
          </button>
          <input type="color" value={own || m.farg} onchange={e => setColor(m.id, (e.target as HTMLInputElement).value)} title="Egen färg" />
          {#if own}<button class="btn icon" onclick={() => setColor(m.id, null)} title="Modellens färg"><RotateCcw size={13} /></button>{/if}
        </div>
        {#if active === m.id}
          <div class="presets">
            {#each PRESETS as [name, hex] (hex)}
              <button class="chip" style:background={hex} title={name} onclick={() => setColor(m.id, hex)}></button>
            {/each}
          </div>
        {/if}
      {/each}
    </div>
    {#if p.farger}<button class="btn" onclick={() => { delete p.farger; editor.commit('placed'); }}>Alla material som i modellen</button>{/if}
  {/if}
</Section>

<style>
  .mats { display: flex; flex-direction: column; gap: 2px; max-height: 320px; overflow-y: auto; margin: 6px 0; }
  .mat { display: flex; align-items: center; gap: 6px; padding: 2px 4px; border-radius: 6px; }
  .mat.on { background: var(--accent-soft); }
  .name { flex: 1; display: flex; align-items: center; gap: 8px; min-width: 0; border: 0; background: transparent; cursor: pointer;
          text-align: left; padding: 3px 0; color: var(--text); }
  .txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
  .pct { margin-left: auto; color: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; flex: none; }
  .sw { width: 16px; height: 16px; border-radius: 4px; border: 1px solid var(--line); flex: none; }
  input[type='color'] { width: 30px; height: 24px; padding: 0; border: 1px solid var(--line); border-radius: 4px; background: none; }
  .presets { display: flex; flex-wrap: wrap; gap: 5px; padding: 4px 4px 8px 28px; }
  .chip { width: 22px; height: 22px; border-radius: 50%; border: 1px solid var(--line); cursor: pointer; }
  .chip:hover { outline: 2px solid var(--accent); }
</style>
