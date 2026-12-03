<script lang="ts">
  // Ny karta: sök en ort eller klicka i kartan, välj storlek och namn. Servern skriver maps/<namn>/area.json
  // (som new_map.py), hämtar OpenStreetMap och gör områdesväljaren. Sedan fortsätter guiden.
  // Kartbilden är OpenStreetMaps och hämtas av webbläsaren direkt från tile.openstreetmap.org.
  import L from 'leaflet';
  import 'leaflet/dist/leaflet.css';
  import LoaderCircle from '@lucide/svelte/icons/loader-circle';
  import Search from '@lucide/svelte/icons/search';
  import X from '@lucide/svelte/icons/x';
  import { onMount } from 'svelte';
  import { km, mapUrl, maps, suggestName } from '../lib/kartor.svelte';
  import type { Place } from '../lib/types';

  let { onclose }: { onclose: () => void } = $props();

  let el: HTMLDivElement | undefined = $state();
  let map: L.Map | undefined;
  let square: L.Rectangle | undefined;
  let point = $state<{ lat: number; lon: number } | null>(null);
  let size = $state(4096);
  let title = $state('');
  let name = $state('');
  let nameEdited = $state(false);
  let description = $state('');
  let query = $state('');
  let hits = $state<Place[]>([]);
  let searching = $state(false);
  let searchError = $state('');
  let busy = $state(false);
  let error = $state('');

  const sizes = $derived(maps.info?.storlekar || [2048, 4096, 8192]);
  const taken = $derived(new Set((maps.info?.kartor || []).map(k => k.namn)));
  const nameProblem = $derived(!name ? 'Ange ett namn.' : !/^[a-z0-9_]+$/.test(name)
    ? 'Bara små bokstäver a–z, siffror och _.' : taken.has(name) ? 'Det finns redan en karta med det namnet.' : '');
  $effect(() => { if (!nameEdited) name = suggestName(title); });

  /** Kartrutan i grader runt punkten (ungefär, för att visa storleken). */
  function bounds(p: { lat: number; lon: number }, m: number): L.LatLngBoundsExpression {
    const dLat = m / 2 / 111320, dLon = m / 2 / (111320 * Math.cos((p.lat * Math.PI) / 180));
    return [[p.lat - dLat, p.lon - dLon], [p.lat + dLat, p.lon + dLon]];
  }
  $effect(() => {
    if (!map || !point) return;
    const b = bounds(point, size);
    if (square) square.setBounds(b as L.LatLngBoundsLiteral);
    else square = L.rectangle(b, { color: '#1d6fd6', weight: 2, fillOpacity: 0.12 }).addTo(map);
  });

  function choose(p: { lat: number; lon: number }, zoom = false) {
    point = { lat: +p.lat.toFixed(5), lon: +p.lon.toFixed(5) };
    if (zoom) map?.flyToBounds(bounds(point, size * 2), { duration: 0.6 });
  }
  async function search() {
    if (!query.trim()) return;
    searching = true; searchError = '';
    try { hits = await maps.search(query.trim()); if (!hits.length) searchError = 'Ingen träff i Sverige.'; }
    catch (e) { searchError = (e as Error).message; hits = []; }
    searching = false;
  }
  function pick(h: Place) {
    choose(h, true);
    if (!title) title = h.namn.split(',')[0].trim();
    hits = [];
  }
  async function create() {
    if (!point || nameProblem) return;
    busy = true; error = '';
    try {
      await maps.create({ namn: name, titel: title.trim() || name, lat: point.lat, lon: point.lon, storlek: size,
                          beskrivning: description.trim() });
      location.href = mapUrl(name, true);
    } catch (e) { error = (e as Error).message; busy = false; }
  }

  onMount(() => {
    map = L.map(el!, { center: [62.5, 16], zoom: 5, zoomControl: true });
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 18, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-bidragsgivare',
    }).addTo(map);
    map.on('click', e => choose({ lat: e.latlng.lat, lon: e.latlng.lng }));
    return () => map?.remove();
  });
</script>

<svelte:window onkeydown={e => { if (e.key === 'Escape' && !busy) onclose(); }} />
<div class="backdrop" role="presentation" onclick={() => !busy && onclose()}></div>
<div class="dialog" role="dialog" aria-label="Ny karta">
  <header>
    <h2>Ny karta</h2>
    <button class="btn icon" onclick={onclose} disabled={busy} title="Stäng (Esc)"><X size={16} /></button>
  </header>
  <div class="body">
    <div class="side">
      <h3>1. Var</h3>
      <form class="search" onsubmit={e => { e.preventDefault(); search(); }}>
        <input type="search" placeholder="Ort, socken eller gård …" bind:value={query} />
        <button class="btn" type="submit" disabled={searching}>
          {#if searching}<LoaderCircle size={15} class="spin" />{:else}<Search size={15} />{/if}Sök</button>
      </form>
      {#if searchError}<p class="err small">{searchError}</p>{/if}
      {#if hits.length}
        <ul class="hits">{#each hits as h (h.namn + h.lat)}<li><button onclick={() => pick(h)}>{h.namn}</button></li>{/each}</ul>
      {/if}
      <p class="small muted">{#if point}Mittpunkt {point.lat.toLocaleString('sv-SE')}, {point.lon.toLocaleString('sv-SE')}. Klicka
        i kartan för att flytta den. Området finjusteras i nästa steg.{:else}Sök, eller klicka i kartan där kartans mitt ska vara.{/if}</p>

      <h3>2. Storlek</h3>
      <div class="sizes" role="group" aria-label="Storlek">
        {#each sizes as s (s)}
          <button class:on={size === s} onclick={() => (size = s)}><b>{km(s)}</b><span>{s} m{s === 2048 ? ' · standard' : ''}</span></button>
        {/each}
      </div>

      <h3>3. Namn</h3>
      <label class="field">Titel i spelet<input type="text" bind:value={title} placeholder="Vreta kloster" /></label>
      <label class="field">Kartans namn (mapp)
        <input type="text" bind:value={name} oninput={() => (nameEdited = true)} placeholder="vreta_kloster" spellcheck="false" /></label>
      {#if name && nameProblem}<p class="err small">{nameProblem}</p>{/if}
      <label class="field">Beskrivning (valfri)<input type="text" bind:value={description} /></label>

      {#if error}<p class="err">{error}</p>{/if}
      <button class="btn primary block create" disabled={!point || !!nameProblem || busy} onclick={create}>
        {#if busy}<LoaderCircle size={15} class="spin" />Skapar …{:else}Skapa och hämta OpenStreetMap{/if}</button>
      <p class="small muted">Länet slås upp från mittpunkten, för Topografi 10 och Lantmäteriets data.</p>
    </div>
    <div class="map" bind:this={el}></div>
  </div>
</div>

<style>
  .backdrop { position: fixed; inset: 0; background: rgba(10, 14, 20, .35); z-index: 1500; }
  .dialog { position: fixed; top: 4vh; left: 50%; transform: translateX(-50%); width: min(1100px, calc(100vw - 32px));
            height: 90vh; z-index: 1501; display: flex; flex-direction: column; background: var(--panel);
            border-radius: 12px; box-shadow: var(--shadow); overflow: hidden; }
  header { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--line); }
  h2 { margin: 0; font-size: 16px; }
  h3 { margin: 16px 0 6px; }
  h3:first-child { margin-top: 0; }
  .body { flex: 1; display: flex; min-height: 0; }
  .side { width: 330px; flex: none; padding: 14px 16px; overflow-y: auto; border-right: 1px solid var(--line); }
  .map { flex: 1; min-width: 0; cursor: crosshair; }
  .search { display: flex; gap: 6px; }
  .search input { flex: 1; }
  .hits { list-style: none; margin: 6px 0; padding: 0; border: 1px solid var(--line); border-radius: 6px; max-height: 200px; overflow-y: auto; }
  .hits button { display: block; width: 100%; text-align: left; padding: 6px 8px; border: 0; background: none; cursor: pointer; }
  .hits li + li { border-top: 1px solid var(--line); }
  .hits button:hover { background: var(--panel-2); }
  .sizes { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }
  .sizes button { display: flex; flex-direction: column; align-items: center; gap: 1px; padding: 7px 4px; border: 1px solid var(--line);
                  border-radius: 8px; background: var(--panel); cursor: pointer; }
  .sizes button span { font-size: 11px; color: var(--muted); }
  .sizes button.on { background: var(--accent); border-color: var(--accent); color: var(--accent-text); }
  .sizes button.on span { color: var(--accent-text); opacity: .85; }
  .field { display: flex; flex-direction: column; gap: 3px; margin: 6px 0; font-size: 12px; color: var(--muted); }
  .field input { color: var(--text); font-size: 13px; }
  .err { color: var(--danger); }
  .create { height: 36px; margin-top: 14px; }
  @media (max-width: 760px) {
    .body { flex-direction: column-reverse; }
    .side { width: auto; border-right: 0; border-top: 1px solid var(--line); max-height: 55%; }
  }
</style>
