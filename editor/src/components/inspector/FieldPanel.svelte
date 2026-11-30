<script lang="ts">
  // Fält-läget: gröda per fält, delning med en linje och sammanslagning av grannfält (faltandringar.json).
  import Trash2 from '@lucide/svelte/icons/trash-2';
  import { FRUIT_COLOR, cropOf, fruitSv, money, removeFieldEdit, setCrop } from '../../lib/falt';
  import { editor } from '../../lib/state.svelte';
  import Section from '../Section.svelte';

  const D = $derived(editor.data!);
  const sel = $derived(editor.sel);
  const fe = $derived(editor.FE);
  const fruits = $derived([...(D.fruits || ['WHEAT', 'BARLEY', 'OAT', 'CANOLA', 'GRASS']), 'PLOWED']);
  const LEGEND = ['wheat', 'barley', 'oat', 'canola', 'grass', 'plowed'];
</script>

{#if !D.fields.length}
  <Section title="Fält"><p>Bygg kartan en gång, så visas fälten här.</p></Section>
{:else}
  {#if sel?.kind === 'field'}
    {@const f = sel.f}
    {@const o = cropOf(f)}
    <Section title="Fält {f.nr}">
      <p>{f.ha} ha åker.{#if f.pris != null} Markområdet är {f.mark_ha} ha och kostar {money(f.pris)}.{/if}</p>
      <label class="row">Gröda
        <select value={o?.groda || ''} onchange={e => setCrop(f, (e.target as HTMLSelectElement).value, sel.at)}>
          <option value="">Som i datan</option>
          {#each fruits as fr (fr)}<option value={fr}>{fruitSv(fr)}</option>{/each}
        </select></label>
      <p class="muted small">Grödan är skördeklar vid nytt spel, eller plöjd. {o ? `Vald: ${fruitSv(o.groda)}.` : `Nu ${fruitSv(f.fruit)} enligt senaste bygget.`}
        Bara grödor vars värden i växtlagren är kontrollerade går att välja.</p>
      <div class="row">
        <button class="btn" class:on={editor.tool === 'ihop'} onclick={() => editor.setTool('ihop')}>Slå ihop med … (H)</button>
        <button class="btn" class:on={editor.tool === 'dela'} onclick={() => editor.setTool('dela')}>Dela (D)</button>
      </div>
      {#if editor.tool === 'ihop'}<p class="small">Klicka på grannfältet som ska bli en del av fält {f.nr}.</p>{/if}
    </Section>
  {:else if sel?.kind === 'fieldedit'}
    <Section title={sel.what === 'dela' ? 'Delning' : 'Sammanslagning'}>
      <p class="muted small">{sel.what === 'dela' ? 'Fälten som linjen korsar delas vid nästa bygge, med en ren på 3 m längs linjen.'
        : 'Fälten blir ett vid nästa bygge. Ligger en väg eller ett dike emellan skriver bygget en varning och låter dem vara.'}</p>
      <div class="row"><button class="btn danger" onclick={() => removeFieldEdit(sel.what, sel.i)}><Trash2 size={14} />Ta bort</button></div>
    </Section>
  {:else if editor.tool === 'dela'}
    <Section title="Dela fält">
      <p>Klicka punkt för punkt tvärs över fältet. Dubbelklicka eller tryck <kbd>Enter</kbd> för att avsluta, <kbd>Esc</kbd> avbryter.</p>
      <p class="muted small">Längs linjen blir det en ren på 3 m, och varje del blir ett eget fält med eget markområde.</p>
    </Section>
  {:else if editor.tool === 'ihop'}
    <Section title="Slå ihop"><p>Klicka på det första fältet och sedan på grannfältet.</p></Section>
  {/if}

  <Section title="Fält">
    <p class="legend">{#each LEGEND as k (k)}<span><i style="background:{FRUIT_COLOR[k]}"></i>{fruitSv(k)}</span>{/each}</p>
    <p class="muted small">Fälten från senaste bygget, färgade efter gröda. Ändringarna görs vid nästa bygge, och numren kan då ändras.
      Valen sparas som punkter i fälten, så de gäller ändå.</p>
    <p>{fe.groda.length} valda grödor, {fe.dela.length} delningar och {fe.sla_ihop.length} sammanslagningar.</p>
    <p class="muted small">Orange streckade linjer delar fält, lila prickade slår ihop dem. Klicka på en linje för att välja den.
      {#if !D.fields.some(f => f.pris != null)}Markområdenas storlek och pris syns efter nästa bygge.{/if}</p>
  </Section>
{/if}

<style>
  .legend { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 12px; }
  .legend i { display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 4px; vertical-align: -1px; }
  select { margin-left: 8px; }
</style>
