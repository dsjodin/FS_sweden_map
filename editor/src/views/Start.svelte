<script lang="ts">
  // Startsidan: kartorna på servern, hur långt de har kommit, och Ny karta. Öppna går till editorn
  // (/k/<namn>/), Förbered till guiden (/k/<namn>/forbered).
  import CircleAlert from '@lucide/svelte/icons/circle-alert';
  import LoaderCircle from '@lucide/svelte/icons/loader-circle';
  import Plus from '@lucide/svelte/icons/plus';
  import Trash from '@lucide/svelte/icons/trash';
  import { onMount } from 'svelte';
  import NewMap from '../components/NewMap.svelte';
  import { km, mapUrl, maps, PHASE_LABEL, when } from '../lib/kartor.svelte';
  import type { MapStatus, SourceKey } from '../lib/types';

  let creating = $state(false);
  let removing = $state<string | null>(null);
  let confirmText = $state('');
  let removeError = $state('');
  let timer: ReturnType<typeof setTimeout> | undefined;

  const SOURCES: [SourceKey, string][] = [['osm', 'OSM'], ['falt', 'fält'], ['hojd', 'höjd'], ['marktacke', 'marktäcke'],
                                          ['trad', 'träd'], ['ortofoto', 'ortofoto']];
  const missing = (k: MapStatus) => SOURCES.filter(([key]) => !k.kallor[key]).map(([, label]) => label);
  const canOpen = (k: MapStatus) => k.fas === 'data' || k.fas === 'byggd';

  async function poll() {
    await maps.load();
    clearTimeout(timer);
    if (maps.info?.kartor.some(k => k.arbetar || k.bygger)) timer = setTimeout(poll, 2500);
  }
  async function remove(k: MapStatus) {
    removeError = '';
    try { await maps.remove(k.namn, confirmText.trim()); removing = null; confirmText = ''; }
    catch (e) { removeError = (e as Error).message; }
  }
  onMount(() => { document.title = 'Kartor – Byggeditor'; poll(); return () => clearTimeout(timer); });
</script>

<div class="page">
  <header class="top">
    <div class="brand">Byggeditor</div>
    <span class="muted">FS25-kartor ur svenska öppna data</span>
    <span class="grow"></span>
    <button class="btn primary" onclick={() => (creating = true)}><Plus size={16} />Ny karta</button>
  </header>

  <main>
    <h1>Kartor</h1>
    {#if maps.error}<p class="err"><CircleAlert size={14} /> {maps.error}</p>{/if}
    {#if !maps.info}
      <p class="muted">Läser kartorna …</p>
    {:else if !maps.info.kartor.length}
      <div class="empty">
        <p>Inga kartor ännu.</p>
        <button class="btn primary" onclick={() => (creating = true)}><Plus size={16} />Skapa den första</button>
      </div>
    {:else}
      <ul class="cards">
        {#each maps.info.kartor as k (k.namn)}
          <li class="card" data-karta={k.namn}>
            <div class="head">
              <div class="title"><b>{k.titel}</b><code>{k.namn}</code></div>
              <span class="phase {k.fas}">{PHASE_LABEL[k.fas]}</span>
            </div>
            <div class="meta muted small">
              {[km(k.storlek), k.lan_namn, k.byggd && `byggd ${when(k.byggd)}`].filter(Boolean).join(' · ')}
            </div>
            {#if k.beskrivning}<p class="small">{k.beskrivning}</p>{/if}
            {#if k.arbetar}<p class="small busy"><LoaderCircle size={13} class="spin" /> Guiden hämtar data …</p>
            {:else if k.bygger}<p class="small busy"><LoaderCircle size={13} class="spin" /> Byggs …</p>
            {:else if missing(k).length}<p class="small muted">Saknas: {missing(k).join(', ')}</p>{/if}
            {#if k.inaktuell.length}<p class="small warn">Området har ändrats sedan datan hämtades.</p>{/if}
            <div class="row actions">
              {#if canOpen(k)}<a class="btn primary" href={mapUrl(k.namn)}>Öppna</a>{/if}
              <a class="btn" class:primary={!canOpen(k)} href={mapUrl(k.namn, true)}>Förbered</a>
              <span class="grow"></span>
              <button class="btn icon danger" title="Ta bort kartan" disabled={k.arbetar || k.bygger}
                      onclick={() => { removing = removing === k.namn ? null : k.namn; confirmText = ''; removeError = ''; }}>
                <Trash size={14} /></button>
            </div>
            {#if removing === k.namn}
              <div class="confirm">
                <p class="small">Tar bort <code>maps/{k.namn}</code>, <code>data/{k.namn}</code> och <code>build/{k.namn}</code>
                  på servern: allt som är gjort i editorn och all hämtad data. Det går inte att ångra. Skriv <b>{k.namn}</b> för att
                  bekräfta.</p>
                <div class="row">
                  <input type="text" bind:value={confirmText} placeholder={k.namn} spellcheck="false" aria-label="Kartans namn" />
                  <button class="btn primary danger-fill" disabled={confirmText.trim() !== k.namn} onclick={() => remove(k)}>Ta bort</button>
                  <button class="btn" onclick={() => (removing = null)}>Avbryt</button>
                </div>
                {#if removeError}<p class="err small">{removeError}</p>{/if}
              </div>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
    {#if maps.info && !maps.info.lm.finns}
      <p class="small muted note">Lantmäteriets konto är inte inlagt på servern. Det behövs för höjdmodellen, marktäcket och träden,
        och läggs in i guiden (eller som LM_USER och LM_PASSWORD i serverns <code>.env</code>).</p>
    {/if}
  </main>
</div>
{#if creating}<NewMap onclose={() => (creating = false)} />{/if}

<style>
  .page { height: 100%; overflow-y: auto; }
  .top { position: sticky; top: 0; z-index: 10; display: flex; align-items: center; gap: 12px; height: 54px; padding: 0 20px;
         background: var(--panel); border-bottom: 1px solid var(--line); }
  .brand { font-weight: 700; font-size: 15px; }
  main { max-width: 1100px; margin: 0 auto; padding: 20px; }
  h1 { font-size: 20px; margin: 4px 0 14px; }
  .cards { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
  .card { display: flex; flex-direction: column; padding: 14px 16px; background: var(--panel); border: 1px solid var(--line);
          border-radius: 10px; }
  .head { display: flex; align-items: flex-start; gap: 8px; }
  .title { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .title b { font-size: 15px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  code { font-size: 12px; color: var(--muted); }
  .confirm code { background: var(--panel-2); padding: 0 3px; border-radius: 3px; }
  .phase { flex: none; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 10px; background: var(--panel-2); color: var(--muted); }
  .phase.byggd { background: color-mix(in srgb, var(--ok) 16%, transparent); color: var(--ok); }
  .phase.data { background: var(--accent-soft); color: var(--accent); }
  .phase.omrade { background: color-mix(in srgb, var(--warn) 16%, transparent); color: var(--warn); }
  .meta { margin-top: 4px; }
  .actions { margin-top: auto; padding-top: 8px; }
  a.btn { text-decoration: none; }
  .busy { display: flex; align-items: center; gap: 5px; color: var(--accent); }
  .warn { color: var(--warn); }
  .err { color: var(--danger); display: flex; align-items: center; gap: 5px; }
  .confirm { margin-top: 8px; padding: 8px 10px; border-radius: 8px; background: color-mix(in srgb, var(--danger) 8%, transparent); }
  .confirm input { flex: 1; }
  .danger-fill { background: var(--danger); border-color: var(--danger); }
  .empty { padding: 40px; text-align: center; background: var(--panel); border: 1px dashed var(--line); border-radius: 10px; }
  .note { margin-top: 18px; }
  .note code { background: var(--panel-2); padding: 0 3px; border-radius: 3px; }
</style>
