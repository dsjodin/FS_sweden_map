<script lang="ts">
  // Editorns ram: verktygsfältet, lagerpanelen, vyn (2D eller 3D), egenskapspanelen och statusraden.
  import { onMount } from 'svelte';
  import Catalog from './components/Catalog.svelte';
  import ClaudePanel from './components/ClaudePanel.svelte';
  import Inspector from './components/Inspector.svelte';
  import LayerPanel from './components/LayerPanel.svelte';
  import Shortcuts from './components/Shortcuts.svelte';
  import StatusBar from './components/StatusBar.svelte';
  import Toasts from './components/Toasts.svelte';
  import Toolbar from './components/Toolbar.svelte';
  import DownloadPanel from './components/DownloadPanel.svelte';
  import FilesPanel from './components/FilesPanel.svelte';
  import { api, saved } from './lib/api';
  import { claude } from './lib/claude.svelte';
  import { files } from './lib/filer.svelte';
  import { rootUrl } from './lib/kartor.svelte';
  import { onKey } from './lib/keys';
  import { editor } from './lib/state.svelte';
  import { ui } from './lib/ui.svelte';
  import Map2D from './views/Map2D.svelte';
  import KlimatView from './components/KlimatView.svelte';
  import View3D from './views/View3D.svelte';

  let error = $state<string | null>(null);
  let map2d: Map2D | undefined = $state();
  let view3d: View3D | undefined = $state();
  let seen3d = $state(false);
  /** Filer dras in över fönstret: släpps de laddas de upp till servern (panelen Filer). */
  let dragging = $state(false);
  const hasFiles = (e: DragEvent) => !!e.dataTransfer?.types.includes('Files');

  $effect(() => { document.documentElement.dataset.theme = ui.theme; });
  $effect(() => { if (editor.view === '3d') seen3d = true; });
  // Samma plats i båda vyerna: 3D-vyn tittar där kartan stod, och tillbaka.
  let lastView = '2d';
  $effect(() => {
    const v = editor.view;
    if (v === lastView) return;
    if (v === '3d' && map2d) view3d?.lookAt(map2d.center());
    if (v === '2d' && view3d) { const c = view3d.center(); if (c) map2d?.centerOn(c); }
    lastView = v;
  });

  async function load() {
    const d = await api.data();
    editor.load(d);
    document.title = `${d.title} – Byggeditor`;
  }

  onMount(() => {
    const err = (msg: string) => editor.note('Fel i editorn: ' + msg, 'fel');
    window.addEventListener('error', e => err(e.message));
    window.addEventListener('unhandledrejection', e => err(String((e.reason as Error)?.message || e.reason)));
    window.addEventListener('keydown', onKey);
    editor.onDrawingsChanged = () => ui.schedulePreview();
    editor.onChanged = () => view3d?.refresh();
    ui.onPreview = m => view3d?.preview(m);
    ui.refreshMapFile();
    ui.onBuilt = async () => { await load().catch(() => {}); ui.version++; ui.runPreview(); view3d?.reload(); };
    // Nya moddar, maskiner, spelets texturer eller en importerad sparfil: läs om datan (det som sparats först).
    files.onChanged = async () => {
      await saved(); await load().catch(() => {}); view3d?.forgetModels(); view3d?.reload();
      editor.note('Filerna på servern är uppdaterade och katalogen är inläst.', 'info');
    };
    files.refresh();
    claude.view = () => (editor.view === '3d' && view3d?.bounds()) || map2d?.bounds() || [0, 0, 0, 0];
    claude.show = pts => { if (editor.view === '3d') view3d?.lookAt(pts[0]); else map2d?.show(pts); };
    // För testerna (tests/e2e): tillståndet och kartpunkt till skärmpunkt i den vy som visas.
    Object.assign(window, { byggeditor: { editor, ui, claude,
      toScreen: (p: [number, number]) => (editor.view === '3d' ? view3d?.toScreen(p) : map2d?.toScreen(p)),
      setView: (p: [number, number], z: number) => map2d?.setView(p, z), ready3d: () => !!view3d?.isReady() } });
    load().then(() => { ui.runPreview(); claude.init(); }).catch(e => { error = (e as Error).message; });
    return () => window.removeEventListener('keydown', onKey);
  });
</script>

<svelte:window
  ondragenter={e => { if (hasFiles(e) && editor.data) { e.preventDefault(); dragging = true; } }}
  ondragover={e => { if (hasFiles(e) && editor.data) e.preventDefault(); }}
  ondragleave={e => { if (!e.relatedTarget) dragging = false; }}
  ondrop={e => { dragging = false;                 // panelens egen yta har redan tagit emot filerna (defaultPrevented)
                 if (!hasFiles(e) || !editor.data || e.defaultPrevented) return;
                 e.preventDefault(); if (e.dataTransfer?.files.length) files.upload(e.dataTransfer.files); }} />

{#if error}
  <div class="center"><div class="box"><h2>Kunde inte öppna kartan</h2><p>{error}</p>
    <p class="muted">En ny karta behöver sin data innan den går att redigera. Det görs i guiden.</p>
    <div class="row"><a class="btn primary" href="forbered">Förbered kartan</a><a class="btn" href={rootUrl()}>Alla kartor</a></div></div></div>
{:else if !editor.data}
  <div class="center muted">Läser kartan …</div>
{:else}
  <div class="app">
    <Toolbar />
    <div class="main">
      <LayerPanel />
      <div class="view">
        <Map2D bind:this={map2d} visible={editor.view === '2d'} />
        {#if seen3d}<div class="v3" class:hidden={editor.view !== '3d'}><View3D bind:this={view3d} visible={editor.view === '3d'} start={() => map2d?.center()} /></div>{/if}
        {#if editor.mode === 'klimat'}<KlimatView />{/if}
        <ClaudePanel />
      </div>
      <Inspector />
    </div>
    <StatusBar />
  </div>
  <Catalog />
  <DownloadPanel />
  <FilesPanel />
  {#if dragging && !files.open}<div class="dropall" role="presentation"><div>Släpp för att ladda upp till servern</div></div>{/if}
  <Shortcuts />
  <Toasts />
{/if}

<style>
  .app { display: flex; flex-direction: column; height: 100%; }
  .main { flex: 1; display: flex; min-height: 0; }
  .view { position: relative; flex: 1; min-width: 0; overflow: hidden; }
  .v3 { position: absolute; inset: 0; z-index: 900; }
  .v3.hidden { visibility: hidden; pointer-events: none; }
  .center { display: grid; place-items: center; height: 100%; }
  .dropall { position: fixed; inset: 0; z-index: 1600; display: grid; place-items: center; pointer-events: none;
             background: color-mix(in srgb, var(--accent) 18%, transparent); border: 3px dashed var(--accent); }
  .dropall div { padding: 14px 22px; border-radius: 10px; background: var(--panel); box-shadow: var(--shadow); font-size: 15px; font-weight: 600; }
  a.btn { text-decoration: none; }
  .box { max-width: 520px; padding: 20px 24px; background: var(--panel); border-radius: 12px; box-shadow: var(--shadow); }
</style>
