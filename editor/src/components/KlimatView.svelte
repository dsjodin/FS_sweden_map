<script lang="ts">
  // Läget Klimat: diagram i stället för kartan. Per årstid temperaturspannet (vårt och spelets grund) och
  // andelen dagar med varje väder. Klick på en årstid väljer den i panelen.
  import { BASE_NAMES, SEASON_KEYS, SEASON_MONTHS, SEASON_NAMES, WEATHER, klimat, type BaseKey } from '../lib/klimat.svelte';
  import { editor } from '../lib/state.svelte';

  const info = $derived(klimat.info);
  const base = $derived((editor.klimat.bas || info?.bas || 'mapEU') as BaseKey);
  const game = $derived(info?.spelkartor[base]);
  const W = 760, COL = 190, TOP = 40, H = 260, T0 = -30, T1 = 40;
  const y = (t: number) => TOP + H * (T1 - t) / (T1 - T0);
  const ticks = [-30, -20, -10, 0, 10, 20, 30, 40];
  const fmt = (x: number | null | undefined) => (x === null || x === undefined ? '–' : String(Math.round(x * 10) / 10).replace('.', ','));

  /** Andelarna (0..1) för en stapel: vår (värdena) eller spelets (vikterna). */
  function ours(s: typeof SEASON_KEYS[number]) {
    const v = klimat.values(s);
    if (!v) return [];
    const total = WEATHER.reduce((a, w) => a + (v[w.key] || 0), 0) || 1;
    return WEATHER.map(w => ({ ...w, share: (v[w.key] || 0) / total }));
  }
  function theirs(s: typeof SEASON_KEYS[number]) {
    const vk = game?.arstider[s]?.vikter;
    if (!vk) return [];
    const total = Object.values(vk).reduce((a, b) => a + b, 0) || 1;
    const known = WEATHER.map(w => ({ ...w, share: (vk[w.type] || 0) / total }));
    const rest = 1 - known.reduce((a, w) => a + w.share, 0);
    return rest > 0.005 ? [...known, { key: 'annat', name: 'Annat', type: '', color: '#d8d2c4', share: rest }] : known;
  }
  function stack(parts: { share: number; color: string; name: string }[]) {
    let x0 = 0;
    return parts.map(p => { const r = { ...p, x0 }; x0 += p.share; return r; });
  }
</script>

<div class="klimatvy" data-testid="klimatvy">
  {#if !info}
    <div class="msg muted">{klimat.error || 'Hämtar klimatet från SMHI …'}</div>
  {:else}
    <h2>Klimatet i kartan <span class="muted">· {info.station.namn} {info.smhi.ar[0]}–{info.smhi.ar[1]}, grund {BASE_NAMES[base]}</span></h2>
    <svg viewBox="0 0 {W + 40} {TOP + H + 190}" role="img" aria-label="Temperatur och väder per årstid">
      {#each ticks as t (t)}
        <line x1="34" x2={W + 30} y1={y(t)} y2={y(t)} class:zero={t === 0} class="grid" />
        <text x="28" y={y(t) + 4} class="tick" text-anchor="end">{t}°</text>
      {/each}
      {#each SEASON_KEYS as s, i (s)}
        {@const v = klimat.values(s)}
        {@const g = game?.arstider[s]}
        {@const sm = info.smhi.arstider[s]}
        {@const cx = 40 + COL * i + COL / 2}
        <g class="season" class:on={klimat.season === s} role="button" tabindex="0"
           onclick={() => (klimat.season = s)} onkeydown={e => { if (e.key === 'Enter') klimat.season = s; }}>
          <rect x={cx - COL / 2 + 4} y={TOP - 30} width={COL - 8} height={H + 210} rx="8" class="hit" />
          <text x={cx} y={TOP - 14} text-anchor="middle" class="name">{SEASON_NAMES[s]}{klimat.changed(s) ? ' •' : ''}</text>
          <text x={cx} y={TOP - 1} text-anchor="middle" class="tick">{SEASON_MONTHS[s]}</text>
          {#if g && g.tmin !== null && g.tmax !== null}
            <rect x={cx + 6} y={y(g.tmax)} width="22" height={Math.max(2, y(g.tmin) - y(g.tmax))} rx="4" class="game" />
            <text x={cx + 32} y={y(g.tmax) + 4} class="tick">{fmt(g.tmax)}</text>
            <text x={cx + 32} y={y(g.tmin) + 4} class="tick">{fmt(g.tmin)}</text>
          {/if}
          {#if v}
            <rect x={cx - 30} y={y(v.tmax)} width="30" height={Math.max(2, y(v.tmin) - y(v.tmax))} rx="5" class="ours" />
            <text x={cx - 34} y={y(v.tmax) + 4} text-anchor="end" class="val">{fmt(v.tmax)}</text>
            <text x={cx - 34} y={y(v.tmin) + 4} text-anchor="end" class="val">{fmt(v.tmin)}</text>
            {#if sm.medel_min !== null && sm.medel_max !== null}
              <line x1={cx - 30} x2={cx} y1={y(sm.medel_max)} y2={y(sm.medel_max)} class="mean" />
              <line x1={cx - 30} x2={cx} y1={y(sm.medel_min)} y2={y(sm.medel_min)} class="mean" />
            {/if}
          {/if}
          {#each [{ label: 'Kartan', parts: ours(s), yy: TOP + H + 30 }, { label: base, parts: theirs(s), yy: TOP + H + 92 }] as bar (bar.label)}
            <text x={cx - COL / 2 + 14} y={bar.yy - 6} class="tick">{bar.label}</text>
            {#each stack(bar.parts) as p (p.name)}
              {#if p.share > 0}
                <rect x={cx - COL / 2 + 14 + p.x0 * (COL - 28)} y={bar.yy} width={p.share * (COL - 28)} height="26" fill={p.color}>
                  <title>{p.name} {Math.round(p.share * 100)} %</title></rect>
                {#if p.share > 0.12}
                  <text x={cx - COL / 2 + 14 + (p.x0 + p.share / 2) * (COL - 28)} y={bar.yy + 17} text-anchor="middle" class="pct">
                    {Math.round(p.share * 100)}</text>
                {/if}
              {/if}
            {/each}
            {#if !bar.parts.length}<text x={cx} y={bar.yy + 17} text-anchor="middle" class="tick">saknas</text>{/if}
          {/each}
        </g>
      {/each}
    </svg>
    <div class="legend small">
      <span><i class="ours"></i>Kartans temperatur (lägst–högst)</span><span><i class="mean"></i>SMHI medel av dygnens lägsta och högsta</span>
      <span><i class="game"></i>{base}</span>
      {#each WEATHER as w (w.key)}<span><i style:background={w.color}></i>{w.name}</span>{/each}
    </div>
  {/if}
</div>

<style>
  .klimatvy { position: absolute; inset: 0; z-index: 950; overflow: auto; padding: 18px 24px; background: var(--bg, var(--panel)); }
  h2 { margin: 0 0 10px; font-size: 16px; }
  h2 .muted { font-weight: 400; font-size: 13px; }
  svg { width: 100%; max-width: 980px; display: block; }
  .msg { display: grid; place-items: center; height: 100%; }
  .grid { stroke: var(--line); stroke-width: 1; }
  .grid.zero { stroke: var(--muted); stroke-dasharray: 4 3; }
  .tick { font-size: 11px; fill: var(--muted); }
  .val { font-size: 12px; fill: var(--text); font-variant-numeric: tabular-nums; }
  .name { font-size: 14px; font-weight: 600; fill: var(--text); }
  .pct { font-size: 11px; fill: #1d1d1d; pointer-events: none; }
  .ours { fill: var(--accent); }
  .game { fill: var(--muted); opacity: .45; }
  .mean { stroke: #fff; stroke-width: 2; }
  .hit { fill: transparent; }
  .season { cursor: pointer; outline: none; }
  .season.on .hit { fill: var(--accent-soft); }
  .legend { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 6px; color: var(--muted); }
  .legend i { display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 5px; vertical-align: -2px; }
  .legend i.ours { background: var(--accent); }
  .legend i.game { background: var(--muted); opacity: .45; }
  .legend i.mean { background: #fff; border: 1px solid var(--line); }
  .small { font-size: 12px; }
</style>
