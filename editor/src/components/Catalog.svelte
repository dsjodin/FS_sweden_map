<script lang="ts">
  // Katalogfönstret: moddbyggnader (Byggnader) eller maskiner (Maskiner), med sökning, filter och
  // "passar bäst" för vald kontur.
  import Search from '@lucide/svelte/icons/search';
  import X from '@lucide/svelte/icons/x';
  import { pickDetailModel, placeOn } from '../lib/actions';
  import { addMillBuilding } from '../lib/falt';
  import { GAME, modKey } from '../lib/tools';
  import { fit } from '../lib/geo';
  import { editor } from '../lib/state.svelte';
  import type { CatalogItem, VehicleCatalogItem } from '../lib/types';
  import { ui } from '../lib/ui.svelte';

  const D = $derived(editor.data!);
  const vehicles = $derived(editor.mode === 'fordon');
  const foot = $derived(editor.sel?.kind === 'foot' ? editor.sel.b : null);
  const o = editor.opts;
  let input: HTMLInputElement | undefined = $state();
  $effect(() => { if (ui.catalogOpen) setTimeout(() => input?.focus(), 0); });

  const mods = $derived.by(() => {
    const n: Record<string, number> = {};
    for (const c of D.catalog) n[modKey(c)] = (n[modKey(c)] || 0) + 1;
    return Object.entries(n).sort((a, b) => (a[0] === GAME ? -1 : b[0] === GAME ? 1 : a[0].localeCompare(b[0])));
  });
  // Byggnadernas kategorier i den valda modden (spelets: sellingPoints, productionPoints, silos …)
  const buildingCategories = $derived.by(() => {
    const n: Record<string, number> = {};
    for (const c of D.catalog) if (!o.catalogMod || modKey(c) === o.catalogMod) n[c.category || '?'] = (n[c.category || '?'] || 0) + 1;
    return Object.entries(n).sort((a, b) => a[0].localeCompare(b[0]));
  });
  $effect(() => { if (o.catalogCategory && !buildingCategories.some(([k]) => k === o.catalogCategory)) o.catalogCategory = ''; });
  const categories = $derived([...new Set(D.vehicleCatalog.map(c => c.category || ''))].filter(Boolean).sort());
  const words = (q: string) => q.toLowerCase().split(/\s+/).filter(Boolean);

  const buildings = $derived.by(() => {
    const w = words(o.catalogQuery);
    return D.catalog.filter(c => (!o.catalogMod || modKey(c) === o.catalogMod) && (!o.catalogCategory || (c.category || '?') === o.catalogCategory)
        && w.every(x => `${c.name} ${c.mod || 'spelet'} ${c.category} ${c.file}`.toLowerCase().includes(x)))
      .map(c => ({ c, s: foot ? fit(foot, c) + (c.guess ? 1000 : 0) : 0 }))
      .sort((a, z) => a.s - z.s || a.c.name.localeCompare(z.c.name));
  });
  const machines = $derived.by(() => {
    const w = words(o.vehicleQuery);
    return D.vehicleCatalog.filter(c => (!o.vehicleCategory || c.category === o.vehicleCategory)
      && w.every(x => `${c.name} ${c.brand || ''} ${c.category || ''} ${c.mod || ''} ${c.file}`.toLowerCase().includes(x)));
  });
  const LIMIT = 400;
  const TITLES = { mottagning: 'Byggnad vid spannmålsmottagningen', staket: 'Staketets sektion', stolpe: 'Staketets stolpe',
                   dekoration: 'Dekoration', modell: 'Ny modell' } as const;

  $effect(() => { if (!ui.catalogOpen) ui.catalogFor = null; });
  function pickBuilding(c: CatalogItem) {
    ui.catalogOpen = false;
    if (ui.catalogFor === 'mottagning') { ui.catalogFor = null; addMillBuilding(c); return; }
    if (ui.catalogFor) { const what = ui.catalogFor; ui.catalogFor = null; pickDetailModel(what, c); return; }
    if (foot) { placeOn(foot, c); return; }
    editor.setTool('fri');
    o.freeItem = { path: c.path, name: c.name, width: c.width, length: c.length, mod: c.mod, thumb: c.thumb };
  }
  function pickVehicle(c: VehicleCatalogItem) {
    ui.catalogOpen = false;
    editor.setTool('nyfordon');
    o.newVehicle = { file: c.file, name: c.name, mod: c.mod };
  }
  const vthumb = (t?: string) => (t ? 'fimg/' + t.split('/').pop() : '');
</script>

{#if ui.catalogOpen}
  <div class="backdrop" role="presentation" onclick={() => (ui.catalogOpen = false)}></div>
  <div class="dialog" role="dialog" aria-label="Katalog">
    <header>
      <h2>{ui.catalogFor ? TITLES[ui.catalogFor] : vehicles ? 'Maskiner' : foot ? `Byggnad till konturen (${foot.length} × ${foot.width} m)` : 'Placera en byggnad fritt'}</h2>
      <button class="btn icon" onclick={() => (ui.catalogOpen = false)} title="Stäng (Esc)"><X size={16} /></button>
    </header>
    <div class="filters">
      <label class="search"><Search size={15} />
        {#if vehicles}<input bind:this={input} type="search" placeholder="Sök maskin, märke, kategori eller fil" bind:value={o.vehicleQuery} />
        {:else}<input bind:this={input} type="search" placeholder="Sök i katalogen" bind:value={o.catalogQuery} />{/if}
      </label>
      {#if vehicles}
        <select bind:value={o.vehicleCategory}><option value="">Alla kategorier</option>{#each categories as k (k)}<option>{k}</option>{/each}</select>
      {:else}
        <select bind:value={o.catalogMod}><option value="">Alla moddar och spelet ({D.catalog.length})</option>
          {#each mods as [m, n] (m)}<option value={m}>{m === GAME ? 'Spelet' : m} ({n})</option>{/each}</select>
        <select bind:value={o.catalogCategory}><option value="">Alla kategorier</option>
          {#each buildingCategories as [k, n] (k)}<option value={k}>{k} ({n})</option>{/each}</select>
      {/if}
      <span class="muted">{vehicles ? machines.length : buildings.length} träffar{foot && !vehicles ? ', bäst passande först' : ''}</span>
    </div>
    <div class="grid">
      {#if vehicles}
        {#each machines.slice(0, LIMIT) as c (c.file)}
          <button class="card" onclick={() => pickVehicle(c)} title={c.file}>
            {#if c.thumb}<img src={vthumb(c.thumb)} alt="" loading="lazy" />{:else}<span class="ph"></span>{/if}
            <b>{c.name}</b><span class="muted small">{c.brand || ''}{c.brand && c.category ? ', ' : ''}{c.category || ''}</span>
            <span class="small">{c.width ? `${c.width} × ${c.length} m` : 'mått saknas'}</span>
          </button>
        {:else}<p class="muted">Inga träffar. Kör fordon_katalog.py om katalogen är tom.</p>{/each}
      {:else}
        {#each buildings.slice(0, LIMIT) as { c, s } (c.path)}
          <button class="card" class:good={foot && !c.guess && s < 3} onclick={() => pickBuilding(c)} title={c.no_image ? `${c.file}\nIngen bild: ${c.no_image}` : c.file}>
            {#if c.thumb}<img src={c.thumb} alt="" loading="lazy" />{:else}<span class="ph noimg">ingen bild</span>{/if}
            <b>{c.name}</b><span class="muted small">{c.mod || 'spelet'}{c.category ? ', ' + c.category : ''}</span>
            <span class="small">{c.guess ? 'mått saknas' : `${c.width} × ${c.length} m`}{foot && !c.guess ? `, ±${s.toFixed(1)} m` : ''}</span>
          </button>
        {:else}<p class="muted">Inga träffar. Kör mod_katalog.py om katalogen är tom.</p>{/each}
      {/if}
    </div>
    {#if (vehicles ? machines.length : buildings.length) > LIMIT}<p class="muted more">Visar {LIMIT}: sök eller filtrera för att se resten.</p>{/if}
  </div>
{/if}

<style>
  .backdrop { position: fixed; inset: 0; background: rgba(10, 14, 20, .35); z-index: 1500; }
  .dialog { position: fixed; inset: 6vh 8vw; z-index: 1501; display: flex; flex-direction: column; background: var(--panel);
            border-radius: 12px; box-shadow: var(--shadow); overflow: hidden; }
  header { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--line); }
  h2 { margin: 0; font-size: 16px; }
  .filters { display: flex; gap: 10px; align-items: center; padding: 10px 16px; border-bottom: 1px solid var(--line); }
  .search { display: flex; align-items: center; gap: 6px; flex: 1; max-width: 460px; padding-left: 8px; border: 1px solid var(--line);
            border-radius: 6px; background: var(--panel); }
  .search input { border: 0; flex: 1; background: transparent; outline: none; }
  .grid { flex: 1; overflow-y: auto; padding: 14px 16px; display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
          gap: 10px; align-content: start; }
  .card { display: flex; flex-direction: column; gap: 2px; padding: 8px; border: 1px solid var(--line); border-radius: 8px;
          background: var(--panel); cursor: pointer; text-align: left; min-width: 0; }
  .card:hover { border-color: var(--accent); background: var(--accent-soft); }
  .card.good { border-color: var(--ok); }
  .card img, .ph { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; border-radius: 5px; background: var(--panel-2); margin-bottom: 4px; }
  .noimg { display: flex; align-items: center; justify-content: center; color: var(--muted); font-size: 12px; }
  .card b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .more { padding: 0 16px 12px; }
</style>
