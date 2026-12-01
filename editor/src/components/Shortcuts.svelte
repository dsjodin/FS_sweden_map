<script lang="ts">
  import X from '@lucide/svelte/icons/x';
  import { MODES } from '../lib/modes';
  import { ui } from '../lib/ui.svelte';

  const GENERAL: [string, string][] = [
    ['1–6', 'Byt läge'], ['Tab', 'Växla mellan 2D och 3D'], ['Ctrl+Z / Ctrl+Y', 'Ångra och gör om'], ['Ctrl+B', 'Bygg kartan'],
    ['Esc', 'Avbryt, avmarkera, stäng'], ['Delete', 'Ta bort det valda'], ['Pilar', 'Flytta 0,5 m (Shift: 2 m)'],
    ['Q / E', 'Vrid 1° (Shift: 15°)'], ['F', 'Vänd byggnaden 180°'], ['C', 'Claude'], ['?', 'Den här listan'],
  ];
  const DRAW: [string, string][] = [['Dubbelklick / Enter', 'Avsluta ritningen'], ['Backspace', 'Ta bort senaste punkten'],
    ['Högerklick / Alt+klick', 'Ta bort en punkt'], ['Shift + pensel', 'Sudda'], ['Shift + höjdpensel', 'Sänk marken'], ['Alt + klick (klonpensel)', 'Välj källan']];
  const VIEW3D: [string, string][] = [['Vänster musknapp', 'Vrid runt mitten'], ['Höger musknapp', 'Panorera'],
    ['Mitten + dra', 'Höjd'], ['Hjul (Shift: fint)', 'Zooma mot muspekaren'], ['Vykuben', 'Klicka på en sida, kant eller hörn']];
</script>

{#if ui.shortcutsOpen}
  <div class="backdrop" role="presentation" onclick={() => (ui.shortcutsOpen = false)}></div>
  <div class="dialog" role="dialog" aria-label="Kortkommandon">
    <header><h2>Kortkommandon</h2><button class="btn icon" onclick={() => (ui.shortcutsOpen = false)}><X size={16} /></button></header>
    <div class="cols">
      <div><h3>Allmänt</h3>{#each GENERAL as [k, t] (k)}<div class="k"><kbd>{k}</kbd><span>{t}</span></div>{/each}
        <h3>Rita</h3>{#each DRAW as [k, t] (k)}<div class="k"><kbd>{k}</kbd><span>{t}</span></div>{/each}
        <h3>3D-vyn</h3>{#each VIEW3D as [k, t] (k)}<div class="k"><kbd>{k}</kbd><span>{t}</span></div>{/each}</div>
      <div>{#each MODES as m (m.id)}<h3>{m.key} {m.label}</h3>
        {#each m.tools as t (t.id)}<div class="k"><kbd>{t.key}</kbd><span>{t.label}</span></div>{/each}{/each}</div>
    </div>
  </div>
{/if}

<style>
  .backdrop { position: fixed; inset: 0; background: rgba(10, 14, 20, .35); z-index: 1500; }
  .dialog { position: fixed; top: 50%; left: 50%; transform: translate(-50%, -50%); width: min(760px, 94vw); max-height: 88vh; overflow: auto;
            z-index: 1501; background: var(--panel); border-radius: 12px; box-shadow: var(--shadow); }
  header { display: flex; align-items: center; justify-content: space-between; padding: 12px 16px; border-bottom: 1px solid var(--line); }
  h2 { margin: 0; font-size: 16px; }
  h3 { margin-top: 14px; }
  .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; padding: 4px 18px 18px; }
  .k { display: grid; grid-template-columns: 150px 1fr; gap: 8px; align-items: center; padding: 2px 0; }
  .k kbd { justify-self: start; }
</style>
