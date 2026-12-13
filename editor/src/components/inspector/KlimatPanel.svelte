<script lang="ts">
  // Läget Klimat: kartans environment.xml (klimat.py). SMHI:s värden för kartans plats, med det du ändrar
  // ovanpå per årstid, och spelets egna kartor i grått bredvid som jämförelse.
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import { BASE_NAMES, klimat, type BaseKey } from '../../lib/klimat.svelte';
  import { editor } from '../../lib/state.svelte';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';

  $effect(() => { void editor.klimat.station; void editor.klimat.bas; klimat.load(); });
  const info = $derived(klimat.info);
  const games = $derived(info ? (Object.keys(BASE_NAMES) as BaseKey[]).filter(b => info.spelkartor[b]) : []);
  const base = $derived((editor.klimat.bas || info?.bas || 'mapEU') as BaseKey);
  const lat = $derived(editor.klimat.latitud ?? info?.latitud_karta);
  const fmt = (x: number | null | undefined) => (x === null || x === undefined ? '–' : String(Math.round(x * 10) / 10).replace('.', ','));

  function setTop(k: 'station' | 'bas' | 'latitud', value: number | string | undefined) {
    if (value === undefined) delete editor.klimat[k]; else (editor.klimat as Record<string, unknown>)[k] = value;
    editor.commit('klimat');
  }
</script>

<Section title="Klimat">
  <p class="muted small">Bygget gör en egen environment.xml: spelets karta som grund, med temperaturer, väder och dimma per
    årstid och solens latitud härifrån. Värdena per årstid ställer du in i tabellen i mitten. De börjar som SMHI:s för
    kartans plats, och det du ändrar läggs ovanpå.</p>
  {#if klimat.loading && !info}<p class="muted">Hämtar från SMHI … första gången tar det några sekunder.</p>{/if}
  {#if klimat.error}<p class="err">{klimat.error}</p>
    <button class="btn" onclick={() => klimat.load(true)}>Försök igen</button>{/if}
</Section>

{#if info}
  <Section title="SMHI och grund">
    <label class="field">Station
      <select value={info.station.id} onchange={e => setTop('station', +(e.target as HTMLSelectElement).value)}>
        {#each info.stationer as st (st.id)}
          <option value={st.id}>{st.namn}, {fmt(st.km)} km, sedan {st.fran}</option>
        {/each}
      </select>
    </label>
    <p class="muted small">Temperatur {info.smhi.ar[0]}–{info.smhi.ar[1]}, nederbörd från {info.nederbord_station.namn}.
      Hagel och tromber har ingen SMHI-statistik: som standard 1 % hagel på våren och sommaren och inga tromber.</p>
    <label class="field">Spelets karta som grund
      <select value={base} onchange={e => setTop('bas', (e.target as HTMLSelectElement).value)}>
        {#each Object.entries(BASE_NAMES) as [b, name] (b)}
          <option value={b} disabled={!info.spelkartor[b as BaseKey]}>{name}{info.spelkartor[b as BaseKey] ? '' : ' (saknas)'}</option>
        {/each}
      </select>
    </label>
    {#if !games.length}
      <p class="warn small">Spelets klimatfiler finns inte på servern. Kör spel_export.ps1 (panelen Filer) så kommer de med.
        Utan dem behåller bygget spelets amerikanska klimat.</p>
    {:else}
      <p class="muted small">Vind, moln, regnets och snöns utseende och vädrets längd kommer från grunden.
        Spelets tre kartor har samma väder, de skiljer sig i ljus och himmel.</p>
    {/if}
    <div class="row">
      <Num label="Latitud" value={lat} min={-89} max={89} step={0.1} unit="°" onchange={x => setTop('latitud', x)} />
      {#if editor.klimat.latitud !== undefined}
        <button class="btn" title="Kartans läge" onclick={() => setTop('latitud', undefined)}><RotateCcw size={14} />{fmt(info.latitud_karta)}°</button>
      {/if}
    </div>
    <p class="muted small">Solens höjd och skuggornas längd. {#each games as b (b)}{b} {fmt(info.spelkartor[b]?.latitud)}°{' '}{/each}</p>
  </Section>

{/if}

<style>
  .field { display: grid; gap: 4px; margin: 6px 0; color: var(--muted); }
  .field select { width: 100%; }
  .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin: 6px 0; }
  .small { font-size: 12px; }
  .err { color: var(--danger, #c0392b); }
  .warn { color: var(--warn); }
</style>
