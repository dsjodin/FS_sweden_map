<script lang="ts">
  // Kartväljaren i verktygsfältet: kartans titel, och en lista med de andra kartorna, startsidan och guiden.
  // Kartan byts genom att gå till dess adress (/k/<namn>/), så att allt läses in på nytt.
  import ChevronDown from '@lucide/svelte/icons/chevron-down';
  import { mapUrl, maps, PHASE_LABEL, rootUrl, route } from '../lib/kartor.svelte';
  import { saved } from '../lib/api';

  let { title }: { title: string } = $props();
  let open = $state(false);
  const r = route();
  const current = r.view === 'start' ? '' : r.map;

  async function toggle() {
    open = !open;
    if (open) maps.load();
  }
  /** Spara det som väntar innan sidan byts. */
  async function go(e: MouseEvent, href: string) {
    e.preventDefault();
    open = false;
    await saved();
    location.href = href;
  }
</script>

<svelte:window onkeydown={e => { if (open && e.key === 'Escape') { e.stopPropagation(); open = false; } }} />
<div class="sw">
  <button class="brand" onclick={toggle} aria-expanded={open} title="Byt karta">
    <span>{title}</span><ChevronDown size={14} />
  </button>
  {#if open}
    <div class="backdrop" role="presentation" onclick={() => (open = false)}></div>
    <div class="menu" role="menu">
      <h3>Kartor</h3>
      {#if !maps.info}<p class="muted small pad">Läser …</p>{/if}
      {#each maps.info?.kartor || [] as k (k.namn)}
        {@const ready = k.fas === 'data' || k.fas === 'byggd'}
        <a role="menuitem" class:on={k.namn === current} href={mapUrl(k.namn, !ready)} onclick={e => go(e, mapUrl(k.namn, !ready))}>
          <span class="t">{k.titel}</span><span class="muted small">{ready ? k.namn : PHASE_LABEL[k.fas] + ', förbered'}</span>
        </a>
      {/each}
      <hr />
      <a role="menuitem" href={mapUrl(current, true)} onclick={e => go(e, mapUrl(current, true))}>Förbered datan igen …</a>
      <a role="menuitem" href={rootUrl()} onclick={e => go(e, rootUrl())}>Alla kartor och Ny karta</a>
    </div>
  {/if}
</div>

<style>
  .sw { position: relative; }
  .brand { display: flex; align-items: center; gap: 4px; max-width: 220px; height: 34px; padding: 0 8px; border: 1px solid transparent;
           border-radius: 6px; background: none; cursor: pointer; font-weight: 650; }
  .brand span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .brand:hover, .brand[aria-expanded='true'] { background: var(--panel-2); border-color: var(--line); }
  .backdrop { position: fixed; inset: 0; z-index: 1400; }
  .menu { position: absolute; top: 40px; left: 0; z-index: 1401; width: 280px; max-height: 70vh; overflow-y: auto; padding: 8px 6px;
          background: var(--panel); border: 1px solid var(--line); border-radius: 10px; box-shadow: var(--shadow); }
  h3 { padding: 0 8px; margin: 2px 0 6px; }
  .pad { padding: 0 8px; }
  a { display: flex; flex-direction: column; padding: 6px 8px; border-radius: 6px; color: inherit; text-decoration: none; }
  a:hover { background: var(--panel-2); }
  a.on { background: var(--accent-soft); }
  .t { font-weight: 600; }
  hr { border: 0; border-top: 1px solid var(--line); margin: 6px 4px; }
</style>
