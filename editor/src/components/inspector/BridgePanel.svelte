<script lang="ts">
  // En vald bro: typ, variant, mått, räcken och läge. Ändringarna gäller korsningen och sparas i broar.json.
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
  import RotateCw from '@lucide/svelte/icons/rotate-cw';
  import { pipe, resetBridge, setBridge, settingsFor, shape } from '../../lib/bridges';
  import { editor } from '../../lib/state.svelte';
  import type { Bridge, BridgeSettings } from '../../lib/types';
  import Num from '../Num.svelte';
  import Section from '../Section.svelte';

  let { b }: { b: Bridge } = $props();
  const g = $derived(shape(b));
  const rör = $derived(pipe(b));
  const s = $derived(settingsFor(b));
  const val = <K extends keyof BridgeSettings>(k: K, fallback: NonNullable<BridgeSettings[K]>) => (s?.[k] ?? fallback) as NonNullable<BridgeSettings[K]>;
  const mods = $derived((editor.data?.catalog || []).filter(c => /bro|bridge|brücke/i.test(`${c.name} ${c.category} ${c.file}`)));
</script>

<Section title="Korsning med {b.water}">
  <div class="seg">
    {#each [['bro', 'Bro'], ['trumma', 'Trumma'], ['vagbank', 'Vägbank']] as [k, label] (k)}
      <button class:on={val('typ', b.typ) === k} onclick={() => setBridge(b, 'typ', k as BridgeSettings['typ'])}>{label}</button>
    {/each}
  </div>
  <p class="muted small">
    {#if val('typ', b.typ) === 'bro'}Vattnet går under bron, och vägen går upp till däcket från terrängen.
    {:else if val('typ', b.typ) === 'trumma'}Vattnet går i ett rör under vägen, som på en vanlig väg över ett dike.
    {:else}Ingen öppning: vägen går på en bank genom vattnet.{/if}
    Vattnet är {b.span.toFixed(1)} m brett här, vägen {b.road} m.</p>
</Section>

{#if val('typ', b.typ) === 'bro'}
  <Section title="Bron">
    <div class="grid">
      <span class="muted">Variant</span>
      <select value={val('variant', b.variant)} onchange={e => setBridge(b, 'variant', (e.target as HTMLSelectElement).value as BridgeSettings['variant'])}>
        <option value="betong">Betong</option><option value="tra">Trä</option><option value="sten">Sten</option>
        <option value="modd">Modell ur moddkatalogen</option>
      </select>
      {#if val('variant', b.variant) === 'modd'}
        <span class="muted">Modell</span>
        <select value={s?.modell ?? ''} onchange={e => { const c = mods.find(m => m.path === (e.target as HTMLSelectElement).value);
          setBridge(b, 'modell', c?.path ?? null); if (c) setBridge(b, 'mod', c.mod); }}>
          <option value="">välj …</option>
          {#each mods as c (c.path)}<option value={c.path}>{c.name} ({c.mod})</option>{/each}
        </select>
      {:else}
        <span class="muted">Räcken</span>
        <select value={val('racken', b.racken)} onchange={e => setBridge(b, 'racken', (e.target as HTMLSelectElement).value as BridgeSettings['racken'])}>
          <option value="stal">Stål</option><option value="tra">Trä</option><option value="sten">Stenmur</option><option value="inga">Inga</option>
        </select>
      {/if}
    </div>
    {#if val('variant', b.variant) === 'modd' && !mods.length}
      <p class="muted small">Inga broar i moddkatalogen (namn med "bro" eller "bridge"). Lägg brommoddar i data/mods och kör mod_katalog.py.</p>
    {/if}
    <div class="row"><Num label="Längd" value={g.langd} min={2} max={200} step={0.5} unit="m" width={58} onchange={v => setBridge(b, 'langd', v)} />
      <Num label="Bredd" value={g.bredd} min={2} max={30} step={0.5} unit="m" width={58} onchange={v => setBridge(b, 'bredd', v)} /></div>
    <div class="row"><Num label="Fri höjd över vattnet" value={val('hojd', b.hojd)} min={0.2} max={10} step={0.1} unit="m" width={58}
      onchange={v => setBridge(b, 'hojd', v)} /></div>
    {#if val('variant', b.variant) === 'modd'}
      <div class="row"><Num label="Lyft" value={val('lyft', b.lyft)} min={-5} max={5} step={0.1} unit="m" width={58} onchange={v => setBridge(b, 'lyft', v)} /></div>
    {/if}
    <p class="muted small">Däcket ligger {b.h.toFixed(1)} m över kartans nollnivå: vägens höjd vid brofästena, men minst vattnet plus fri höjd.</p>
  </Section>
{:else if val('typ', b.typ) === 'trumma'}
  <Section title="Trumman">
    <div class="grid">
      <span class="muted">Röret</span>
      <select value={val('variant', b.variant) === 'plat' ? 'plat' : 'betong'}
              onchange={e => setBridge(b, 'variant', (e.target as HTMLSelectElement).value as BridgeSettings['variant'])}>
        <option value="betong">Betongrör</option><option value="plat">Korrugerad plåt</option>
      </select>
    </div>
    <div class="row"><Num label="Diameter" value={rör.diameter} min={0.3} max={6} step={0.1} unit="m" width={58}
      onchange={v => setBridge(b, 'diameter', v)} /></div>
    <p class="muted small">Röret är {rör.length.toFixed(1)} m: under vägen och 0,6 m ut i diket på var sida. Diket går fram till vägkanten,
      och röret ligger i dikets botten men minst 0,3 m under vägen.</p>
  </Section>
{/if}
{#if val('typ', b.typ) !== 'vagbank'}
  <Section title="Läge">
    <div class="row"><Num label="Längs vägen" value={val('skift', 0)} min={-50} max={50} step={0.5} unit="m" width={58} onchange={v => setBridge(b, 'skift', v)} /></div>
    <div class="row"><span class="muted">Vridning {val('vridning', 0).toFixed(0)}°</span>
      <button class="btn" onclick={() => setBridge(b, 'vridning', val('vridning', 0) - 5)}><RotateCcw size={14} />5°</button>
      <button class="btn" onclick={() => setBridge(b, 'vridning', val('vridning', 0) - 1)}><RotateCcw size={14} />1°</button>
      <button class="btn" onclick={() => setBridge(b, 'vridning', val('vridning', 0) + 1)}><RotateCw size={14} />1°</button>
      <button class="btn" onclick={() => setBridge(b, 'vridning', val('vridning', 0) + 5)}><RotateCw size={14} />5°</button></div>
    <p class="muted small">Dra {val('typ', b.typ) === 'trumma' ? 'trumman' : 'bron'} i kartan för att flytta den längs vägen.</p>
  </Section>
{/if}
{#if s}<Section><button class="btn" onclick={() => resetBridge(b)}>Som standard</button></Section>{/if}

<style>
  .seg { display: flex; padding: 2px; background: var(--panel-2); border-radius: 6px; margin-bottom: 6px; }
  .seg button { flex: 1; height: 28px; border: 0; border-radius: 5px; background: transparent; cursor: pointer; color: var(--muted); }
  .seg button.on { background: var(--panel); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, .14); font-weight: 600; }
  .grid { display: grid; grid-template-columns: 70px 1fr; gap: 6px 8px; align-items: center; margin-bottom: 6px; }
</style>
