<script lang="ts">
  // Verktygsfältet: lägena, lägets verktyg, ångra och gör om, 2D/3D, Claude, tema, hjälp och Bygg.
  import Box from '@lucide/svelte/icons/box';
  import CircleHelp from '@lucide/svelte/icons/circle-help';
  import Download from '@lucide/svelte/icons/download';
  import Hammer from '@lucide/svelte/icons/hammer';
  import LoaderCircle from '@lucide/svelte/icons/loader-circle';
  import MapIcon from '@lucide/svelte/icons/map';
  import Monitor from '@lucide/svelte/icons/monitor';
  import Moon from '@lucide/svelte/icons/moon';
  import Redo2 from '@lucide/svelte/icons/redo-2';
  import Sparkles from '@lucide/svelte/icons/sparkles';
  import Sun from '@lucide/svelte/icons/sun';
  import Undo2 from '@lucide/svelte/icons/undo-2';
  import Upload from '@lucide/svelte/icons/upload';
  import { claude } from '../lib/claude.svelte';
  import { files } from '../lib/filer.svelte';
  import { MODES, modeDef, toolDef } from '../lib/modes';
  import { editor } from '../lib/state.svelte';
  import { ui } from '../lib/ui.svelte';

  const tools = $derived(modeDef(editor.mode).tools);
  const undoLabel = $derived(editor.history.undo.at(-1)?.label);
  const redoLabel = $derived(editor.history.redo.at(-1)?.label);
  const themes = ['system', 'ljust', 'mörkt'] as const;
  function nextTheme() { ui.theme = themes[(themes.indexOf(ui.theme) + 1) % 3]; ui.persist(); }
</script>

<header class="bar">
  <div class="row1">
    <div class="brand" title={editor.data?.title}>{editor.data?.title || 'Byggeditor'}</div>
    <nav class="modes" aria-label="Lägen">
      {#each MODES as m (m.id)}
        <button class="mode" class:on={editor.mode === m.id} onclick={() => editor.setMode(m.id)} title="{m.label} ({m.key})">
          <m.icon size={17} /><span>{m.label}</span>
        </button>
      {/each}
    </nav>
    <div class="grow"></div>
    <div class="group">
      <button class="btn icon" disabled={!undoLabel} onclick={() => editor.undo()} title={undoLabel ? `Ångra: ${undoLabel} (Ctrl+Z)` : 'Inget att ångra'}>
        <Undo2 size={16} /></button>
      <button class="btn icon" disabled={!redoLabel} onclick={() => editor.redo()} title={redoLabel ? `Gör om: ${redoLabel} (Ctrl+Y)` : 'Inget att göra om'}>
        <Redo2 size={16} /></button>
    </div>
    <div class="seg" role="group" aria-label="Vy">
      <button class:on={editor.view === '2d'} onclick={() => (editor.view = '2d')} title="Karta (Tab växlar)"><MapIcon size={15} />2D</button>
      <button class:on={editor.view === '3d'} onclick={() => (editor.view = '3d')} title="3D som i spelet (Tab växlar)"><Box size={15} />3D</button>
    </div>
    <div class="group">
      <button class="btn icon claude" class:on={ui.claudeOpen} onclick={() => (ui.claudeOpen = !ui.claudeOpen)}
              title={claude.available ? 'Claude (C)' : `Claude: ${claude.why || 'inte tillgängligt'}`}>
        <Sparkles size={16} />{#if claude.proposals.length}<span class="badge">{claude.proposals.length}</span>{/if}
      </button>
      <button class="btn icon" onclick={nextTheme} title="Tema: {ui.theme}">
        {#if ui.theme === 'ljust'}<Sun size={16} />{:else if ui.theme === 'mörkt'}<Moon size={16} />{:else}<Monitor size={16} />{/if}
      </button>
      <button class="btn icon" onclick={() => (ui.shortcutsOpen = true)} title="Kortkommandon (?)"><CircleHelp size={16} /></button>
    </div>
    <button class="btn build" class:on={files.open} onclick={() => (files.open = true)}
            title="Ladda upp moddar, spelets filer och sparfiler till servern">
      {#if files.active}<LoaderCircle size={16} class="spin" />{:else}<Upload size={16} />{/if}Filer
    </button>
    <button class="btn build" disabled={ui.building || !ui.mapFile?.finns} onclick={() => (ui.downloadOpen = true)}
            title={ui.mapFile?.finns ? `Ladda ner ${ui.mapFile.namn}.zip för att prova i FS25` : 'Bygg kartan först'}>
      <Download size={16} />Ladda ner
    </button>
    <button class="btn primary build" disabled={ui.building} onclick={() => ui.build()} title="Spara allt och bygg kartan (Ctrl+B)">
      {#if ui.building}<LoaderCircle size={16} class="spin" />Bygger …{:else}<Hammer size={16} />Bygg kartan{/if}
    </button>
  </div>
  <div class="row2" role="toolbar" aria-label="Verktyg">
    {#each tools as t (t.id)}
      <button class="tool" class:on={editor.tool === t.id} title={t.help}
              onclick={() => { if (t.id === 'fri' || t.id === 'nyfordon') ui.catalogOpen = true; else editor.setTool(t.id); }}>
        <t.icon size={16} /><span>{t.label}</span><kbd>{t.key}</kbd>
      </button>
    {/each}
    <span class="help">{toolDef(editor.mode, editor.tool)?.help || ''}</span>
  </div>
</header>

<style>
  .bar { background: var(--panel); border-bottom: 1px solid var(--line); min-width: 0; }
  .row1 { display: flex; align-items: center; gap: 8px; height: 50px; padding: 0 10px; }
  .row2 { display: flex; align-items: center; gap: 4px; height: 42px; padding: 0 10px; border-top: 1px solid var(--line);
          background: var(--panel-2); overflow-x: auto; scrollbar-width: none; }
  .brand { font-weight: 650; max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 6px; }
  .modes { display: flex; gap: 2px; padding: 3px; background: var(--panel-2); border-radius: 8px; }
  .mode { display: flex; align-items: center; gap: 7px; height: 34px; padding: 0 12px; border: 0; border-radius: 6px;
          background: transparent; cursor: pointer; color: var(--muted); white-space: nowrap; }
  .mode:hover { color: var(--text); }
  .mode.on { background: var(--panel); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, .14); font-weight: 600; }
  .tool { display: flex; align-items: center; gap: 6px; height: 32px; padding: 0 8px 0 10px; border: 1px solid transparent;
          border-radius: 6px; background: transparent; cursor: pointer; white-space: nowrap; }
  .tool:hover { background: var(--panel); border-color: var(--line); }
  .tool.on { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); font-weight: 600; }
  .tool kbd { font-size: 10px; opacity: .8; }
  .help { margin-left: 12px; color: var(--muted); font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .grow { flex: 1; }
  .group { display: flex; gap: 4px; }
  .seg { display: flex; padding: 3px; background: var(--panel-2); border-radius: 8px; }
  .seg button { display: flex; align-items: center; gap: 5px; height: 28px; padding: 0 10px; border: 0; border-radius: 6px;
                background: transparent; cursor: pointer; color: var(--muted); font-weight: 600; }
  .seg button.on { background: var(--panel); color: var(--text); box-shadow: 0 1px 3px rgba(0, 0, 0, .14); }
  .claude { position: relative; color: var(--claude); }
  .claude.on { border-color: var(--claude); background: color-mix(in srgb, var(--claude) 14%, transparent); color: var(--claude); }
  .badge { position: absolute; top: -5px; right: -5px; min-width: 16px; height: 16px; padding: 0 4px; border-radius: 8px;
           background: var(--claude); color: #fff; font-size: 10px; line-height: 16px; }
  .build { height: 34px; }
  :global(.spin) { animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (max-width: 1250px) { .mode span { display: none; } .brand { display: none; } }
</style>
