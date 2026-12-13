<script lang="ts">
  // Läget Klimat: en tabell i stället för kartan, med en kolumn per årstid och en rad per inställning.
  // Varje ruta är det kartan får. Värdena börjar som standard (SMHI:s, och spelets för dimman, hagel 1 %
  // och inga tromber); en ändrad ruta markeras och ↺ tar tillbaka standardvärdet. Grått: spelets karta.
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import { BASE_NAMES, SEASON_KEYS, SEASON_MONTHS, SEASON_NAMES, WEATHER, klimat, type BaseKey } from '../lib/klimat.svelte';
  import { editor } from '../lib/state.svelte';
  import type { Season, SeasonKey, SeasonValues } from '../lib/types';

  const info = $derived(klimat.info);
  const base = $derived((editor.klimat.bas || info?.bas || 'mapEU') as BaseKey);
  const game = $derived(info?.spelkartor[base]);
  const fmt = (x: number | null | undefined, d = 1) =>
    x === null || x === undefined || !Number.isFinite(x) ? '–' : String(Math.round(x * 10 ** d) / 10 ** d).replace('.', ',');

  type Row = {
    key: keyof Season & keyof SeasonValues; name: string; unit: string; step: number; min: number; max: number;
    scale?: (s: SeasonKey) => number;                     // visat värde = sparat × scale (andel som procent, täthet)
    maxOf?: (s: SeasonKey) => number;                     // högsta visade värde, när det beror på årstiden
    digits?: number;
    hint: (s: SeasonKey, v: SeasonValues) => string;      // grå rad under värdet
  };
  type Group = { title: string; help: string; rows: Row[] };

  const gameOf = (s: SeasonKey) => game?.arstider[s];
  const groups: Group[] = $derived([
    {
      title: 'Temperatur', help: 'spannet som 9 av 10 dygn håller sig inom',
      rows: [
        { key: 'tmin', name: 'Lägst', unit: '°C', step: 0.5, min: -50, max: 50, hint: s => `spelet ${fmt(gameOf(s)?.tmin)}` },
        { key: 'tmax', name: 'Högst', unit: '°C', step: 0.5, min: -50, max: 50, hint: s => `spelet ${fmt(gameOf(s)?.tmax)}` },
      ],
    },
    {
      title: 'Väder', help: 'andelen dagar med varje väder',
      rows: WEATHER.map(w => ({
        key: w.key, name: w.name, unit: '%', step: 1, min: 0, max: w.key === 'tromb' ? 10 : 100,
        hint: (s: SeasonKey) => `spelet ${klimat.gameShare(base, s, w.type) ?? '–'} %`,
      })),
    },
    {
      title: 'Dimma', help: 'morgondimma; spelet väljer varje dag en täthet mellan lägsta och tätast (0 ingen, 1 mycket tät)',
      rows: [
        { key: 'dimma', name: 'Tätast', unit: '', step: 0.05, min: 0, max: 4, digits: 2,
          scale: s => gameOf(s)?.dimma || 1, maxOf: s => (gameOf(s)?.dimma ? 1 : 4),
          hint: (s, v) => {
            const g = gameOf(s)?.dimma;
            if (!g) return 'spelet har ingen dimma (faktor)';
            const d = Math.min(1, g * v.dimma);
            return d === 0 ? 'ingen dimma' : Math.abs(d - g) < 1e-6 ? 'som spelet' : `spelet ${fmt(g, 2)}`;
          } },
        { key: 'dimma_ofta', name: 'Hur ofta', unit: '%', step: 5, min: 0, max: 100, scale: () => 100,
          hint: (s, v) => {
            const g = gameOf(s)?.dimma;
            if (!g) return '';
            const hi = Math.min(1, g * v.dimma);
            if (hi === 0) return 'ingen dimma';
            const often = Math.round(100 * (gameOf(s)?.dimma_min ?? 0) / g);
            return `tätheten ${fmt(hi * v.dimma_ofta, 2)}–${fmt(hi, 2)} varje dag${Math.round(100 * v.dimma_ofta) === often ? ', som spelet' : ''}`;
          } },
      ],
    },
  ]);

  const weatherSum = (v: SeasonValues) => WEATHER.reduce((a, w) => a + (v[w.key] || 0), 0);
  const shown = (s: SeasonKey, r: Row, x: number | undefined) => {
    if (x === undefined || x === null) return '';
    const k = 10 ** (r.digits ?? 1);
    return Math.round(x * (r.scale?.(s) ?? 1) * k) / k;
  };

  function change(s: SeasonKey, r: Row, e: Event) {
    const x = parseFloat((e.target as HTMLInputElement).value.replace(',', '.'));
    if (!Number.isFinite(x)) return;
    const v = Math.min(r.maxOf?.(s) ?? r.max, Math.max(r.min, x));
    const stored = v / (r.scale?.(s) ?? 1);
    klimat.set(s, r.key, Math.round(stored * 1e4) / 1e4);
  }
</script>

<div class="klimatvy" data-testid="klimatvy">
  {#if !info}
    <div class="msg muted">{klimat.error || 'Hämtar klimatet från SMHI …'}</div>
  {:else}
    <h2>Klimatet i kartan <span class="muted">· {info.station.namn} {info.smhi.ar[0]}–{info.smhi.ar[1]}, grund {BASE_NAMES[base]}</span></h2>
    <p class="muted small intro">Varje ruta är det kartan får den årstiden. Värdena börjar som SMHI:s för kartans plats.
      Skriv ett nytt värde i en ruta för att ändra den. Ändrade rutor är <span class="mark">markerade</span>, och
      <RotateCcw size={11} /> tar tillbaka standardvärdet. Grått under varje ruta: spelets karta.</p>
    <table>
      <thead>
        <tr>
          <th></th>
          {#each SEASON_KEYS as s (s)}
            <th class="season">
              <div class="sname">{SEASON_NAMES[s]}</div>
              <div class="muted small">{SEASON_MONTHS[s]}</div>
              {#if klimat.changed(s)}
                <button class="reset all" data-testid="klimat-reset-{s}" title="{SEASON_NAMES[s]}: tillbaka till standard"
                        onclick={() => klimat.reset(s)}><RotateCcw size={12} /> hela årstiden</button>
              {/if}
            </th>
          {/each}
        </tr>
      </thead>
      {#each groups as g (g.title)}
        <tbody>
          <tr class="group"><th colspan="5">{g.title} <span class="muted small">{g.help}</span></th></tr>
          {#each g.rows as r (r.key)}
            <tr>
              <th class="rname">{r.name} <span class="muted">{r.unit}</span></th>
              {#each SEASON_KEYS as s (s)}
                {@const v = klimat.values(s)}
                {@const ch = klimat.isChanged(s, r.key)}
                <td class:changed={ch}>
                  {#if v}
                    <div class="cell">
                      <input type="number" step={r.step} min={r.min} max={r.maxOf?.(s) ?? r.max} value={shown(s, r, v[r.key])}
                             data-testid="klimat-{s}-{r.key}" aria-label="{SEASON_NAMES[s]}: {r.name}"
                             onchange={e => change(s, r, e)}
                             onkeydown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }} />
                      {#if ch}
                        <button class="reset" title="Tillbaka till {shown(s, r, info.standard[s]?.[r.key])}"
                                onclick={() => klimat.resetField(s, r.key)}><RotateCcw size={12} /></button>
                      {/if}
                    </div>
                    <div class="hint">{r.hint(s, v)}</div>
                  {/if}
                </td>
              {/each}
            </tr>
          {/each}
          {#if g.title === 'Väder'}
            <tr class="sum">
              <th class="rname">Summa</th>
              {#each SEASON_KEYS as s (s)}
                {@const v = klimat.values(s)}
                {@const t = v ? weatherSum(v) : 0}
                <td>
                  <div class="bar" title="Kartans väder">
                    {#each WEATHER as w (w.key)}
                      {#if v && v[w.key] > 0}<i style:width="{100 * v[w.key] / (t || 1)}%" style:background={w.color} title="{w.name} {v[w.key]} %"></i>{/if}
                    {/each}
                  </div>
                  <div class="hint"><span class:warn={t !== 100}>{t} %</span>{t !== 100 ? ', spelet räknar om till andelar' : ''}</div>
                </td>
              {/each}
            </tr>
          {/if}
        </tbody>
      {/each}
    </table>
    <div class="legend muted small">
      {#each WEATHER as w (w.key)}<span><i style:background={w.color}></i>{w.name}</span>{/each}
    </div>
  {/if}
</div>

<style>
  .klimatvy { position: absolute; inset: 0; z-index: 950; overflow: auto; padding: 18px 24px; background: var(--bg); }
  .msg { display: grid; place-items: center; height: 100%; }
  h2 { margin: 0 0 4px; font-size: 16px; }
  h2 .muted { font-weight: 400; font-size: 13px; }
  .intro { margin: 0 0 10px; max-width: 760px; line-height: 1.5; }
  .mark { background: var(--accent-soft); color: var(--text); padding: 0 4px; border-radius: 3px; }
  .small { font-size: 12px; }
  table { border-collapse: separate; border-spacing: 6px 2px; }
  th, td { text-align: left; vertical-align: top; }
  th.season { min-width: 150px; padding: 4px 6px 6px; }
  thead th { position: sticky; top: -18px; z-index: 1; background: var(--bg); }
  .sname { font-weight: 600; font-size: 14px; }
  tr.group th { padding: 14px 0 4px; font-weight: 600; border-bottom: 1px solid var(--line); }
  tr.group .muted { font-weight: 400; margin-left: 6px; }
  .rname { font-weight: 400; color: var(--text); padding: 7px 10px 0 0; white-space: nowrap; }
  td { padding: 4px 6px; border-radius: 6px; }
  td.changed { background: var(--accent-soft); }
  .cell { display: flex; align-items: center; gap: 4px; }
  .cell input { width: 74px; }
  .hint { font-size: 11px; color: var(--muted); margin-top: 2px; }
  .reset { display: inline-flex; align-items: center; gap: 3px; border: 0; background: transparent; color: var(--muted);
    cursor: pointer; padding: 2px 4px; border-radius: 4px; font-size: 11px; }
  .reset:hover { color: var(--text); background: var(--panel-2); }
  .reset.all { margin: 4px 0 0 -4px; }
  .warn { color: var(--warn); }
  .bar { display: flex; height: 12px; border-radius: 3px; overflow: hidden; width: 140px; margin-top: 6px; background: var(--panel-2); }
  .bar i { display: block; height: 100%; }
  .legend { display: flex; gap: 14px; margin-top: 14px; }
  .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
</style>
