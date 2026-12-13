<script lang="ts">
  // Läget Klimat: kartans environment.xml (klimat.py). SMHI:s värden för kartans plats, med det du ändrar
  // ovanpå per årstid, och spelets egna kartor i grått bredvid som jämförelse.
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import { BASE_NAMES, SEASON_KEYS, SEASON_MONTHS, SEASON_NAMES, WEATHER, klimat, type BaseKey } from '../../lib/klimat.svelte';
  import { editor } from '../../lib/state.svelte';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';
  import Slider from '../Slider.svelte';

  $effect(() => { void editor.klimat.station; void editor.klimat.bas; klimat.load(); });
  const info = $derived(klimat.info);
  const s = $derived(klimat.season);
  const v = $derived(klimat.values(s));
  const smhi = $derived(info?.smhi.arstider[s]);
  const games = $derived(info ? (Object.keys(BASE_NAMES) as BaseKey[]).filter(b => info.spelkartor[b]) : []);
  const base = $derived((editor.klimat.bas || info?.bas || 'mapEU') as BaseKey);
  const lat = $derived(editor.klimat.latitud ?? info?.latitud_karta);
  const sum = $derived(v ? WEATHER.reduce((a, w) => a + (v[w.key] || 0), 0) : 0);
  const fmt = (x: number | null | undefined) => (x === null || x === undefined ? '–' : String(Math.round(x * 10) / 10).replace('.', ','));
  const fmt2 = (x: number) => String(Math.round(x * 100) / 100).replace('.', ',');
  const baseFog = $derived(info?.spelkartor[base]?.arstider[s]?.dimma);
  const gameTemps = (b: BaseKey) => { const g = info?.spelkartor[b]?.arstider[s]; return g ? `${fmt(g.tmin)}…${fmt(g.tmax)}` : '–'; };

  function setTop(k: 'station' | 'bas' | 'latitud', value: number | string | undefined) {
    if (value === undefined) delete editor.klimat[k]; else (editor.klimat as Record<string, unknown>)[k] = value;
    editor.commit('klimat');
  }
</script>

<Section title="Klimat">
  <p class="muted small">Bygget gör en egen environment.xml: spelets karta som grund, med temperaturer, väder och dimma per
    årstid och solens latitud härifrån. Värdena börjar som SMHI:s för kartans plats; det du ändrar läggs ovanpå.</p>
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
    <p class="muted small">Temperatur {info.smhi.ar[0]}–{info.smhi.ar[1]}, nederbörd från {info.nederbord_station.namn}.</p>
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

  <Section>
    <div class="tabs" role="tablist">
      {#each SEASON_KEYS as k (k)}
        <button role="tab" class:on={s === k} aria-selected={s === k} onclick={() => (klimat.season = k)}>
          {SEASON_NAMES[k]}{klimat.changed(k) ? ' •' : ''}</button>
      {/each}
    </div>
    <p class="muted small">{SEASON_MONTHS[s]}</p>
  </Section>

  {#if v && smhi}
    <Section title="Temperatur">
      <div class="row">
        <Num label="Lägst" value={v.tmin} min={-50} max={v.tmax} step={0.5} unit="°C" width={60} onchange={x => klimat.set(s, 'tmin', x)} />
        <Num label="Högst" value={v.tmax} min={v.tmin} max={50} step={0.5} unit="°C" width={60} onchange={x => klimat.set(s, 'tmax', x)} />
      </div>
      <p class="muted small">SMHI: {fmt(smhi.tmin)}…{fmt(smhi.tmax)} °C (9 av 10 dygn håller sig inom), medel
        {fmt(smhi.medel_min)}…{fmt(smhi.medel_max)} °C.<br />Spelets kartor:
        {#each games as b (b)}{b} {gameTemps(b)}{' '}{/each}</p>
    </Section>

    <Section title="Väder">
      {#each WEATHER as w (w.key)}
        <Slider label={w.name} value={v[w.key] ?? 0} min={0} max={w.key === 'tromb' ? 5 : 100} step={1} format={x => `${x} %`}
                onchange={x => klimat.set(s, w.key, x)} />
        <div class="game muted small">{#each games as b (b)}{b} {klimat.gameShare(b, s, w.type) ?? '–'} %{' '}{/each}</div>
      {/each}
      <p class="muted small">Andelen dagar med varje väder{sum !== 100 ? ` (summan är ${sum} %, spelet räknar om till andelar)` : ''}.
        SMHI: {fmt((smhi.torrt ?? 0) * 100)} % utan nederbörd, {fmt((smhi.regn ?? 0) * 100)} % regn, {fmt((smhi.sno ?? 0) * 100)} % snö.
        Torra dagar delas mellan sol och moln som i grunden. Hagel och tromber har ingen SMHI-statistik: som standard
        1 % hagel på våren och sommaren och inga tromber. En vädertyp som årstiden saknar i grunden (regn på vintern)
        kopieras från en annan årstid, med snö högst 2 °C och regn lägst 1 °C.</p>
    </Section>

    <Section title="Dimma">
      <Slider label="Dimma" value={v.dimma} min={0} max={3} step={0.1} format={x => (x === 0 ? 'av' : `${fmt(x)}×`)}
              onchange={x => klimat.set(s, 'dimma', x)} />
      <p class="muted small">Markdimmans och höjddimmans täthet gånger faktorn: 0 ingen dimma, 1 som i spelets karta.
        {#if baseFog !== null && baseFog !== undefined}Markdimma i {base}: täthet upp till {fmt2(baseFog)} → {fmt2(Math.min(1, baseFog * v.dimma))}.{/if}</p>
    </Section>

    {#if klimat.changed(s)}
      <Section>
        <button class="btn" onclick={() => klimat.reset(s)}><RotateCcw size={14} />{SEASON_NAMES[s]}: tillbaka till SMHI</button>
      </Section>
    {/if}
  {/if}
{/if}

<style>
  .field { display: grid; gap: 4px; margin: 6px 0; color: var(--muted); }
  .field select { width: 100%; }
  .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin: 6px 0; }
  .tabs { display: flex; gap: 2px; padding: 3px; background: var(--panel-2); border-radius: 8px; }
  .tabs button { flex: 1; height: 28px; border: 0; border-radius: 6px; background: transparent; cursor: pointer; color: var(--muted); }
  .tabs button.on { background: var(--panel); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, .14); font-weight: 600; }
  .game { margin: -4px 0 4px 100px; }
  .small { font-size: 12px; }
  .err { color: var(--danger, #c0392b); }
  .warn { color: var(--warn); }
</style>
