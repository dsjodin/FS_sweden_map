<script lang="ts">
  // Claude som en utfällbar panel: kommandoraden, loggen och förslagen.
  import Send from '@lucide/svelte/icons/send';
  import Sparkles from '@lucide/svelte/icons/sparkles';
  import X from '@lucide/svelte/icons/x';
  import { claude } from '../lib/claude.svelte';
  import { editor } from '../lib/state.svelte';
  import { ui } from '../lib/ui.svelte';

  let input: HTMLTextAreaElement | undefined = $state();
  $effect(() => { if (ui.claudeOpen) setTimeout(() => input?.focus(), 0); });
  const st = $derived(claude.status);
</script>

{#if ui.claudeOpen}
  <div class="drawer" role="dialog" aria-label="Claude">
    <header><Sparkles size={16} /><b class="grow">Claude</b>
      <button class="btn icon" onclick={() => (ui.claudeOpen = false)} title="Stäng (Esc)"><X size={16} /></button></header>
    {#if !claude.available}
      <p class="body muted">Inte tillgängligt: {claude.why || 'okänt fel'}.</p>
    {:else}
      <div class="body">
        <textarea bind:this={input} rows="3" bind:value={claude.text} disabled={claude.running}
          placeholder="Till exempel: allé av ek från vägen till gården, eller granskog på 2 ha norr om fält 14"
          onkeydown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); claude.send(); } e.stopPropagation(); }}></textarea>
        <div class="row">
          <button class="btn primary" disabled={claude.running || !claude.text.trim()} onclick={() => claude.send()}><Send size={14} />Skicka</button>
          <button class="btn" disabled={claude.running} onclick={() => claude.reset()}>Ny konversation</button>
          <button class="btn" disabled={claude.running} onclick={() => claude.buildings(editor.opts.catalogMod)}
                  title="Claude väljer moddbyggnad till varje kontur utan byggnad">Föreslå byggnader …</button>
        </div>
        {#if !st}
          <p class="muted small">Claude ser fälten, de verkliga byggnaderna, vägarna, vattnet, katalogen och dina ritningar, aldrig ortofotot.
            <kbd>Enter</kbd> skickar, <kbd>Shift</kbd>+<kbd>Enter</kbd> ger ny rad.</p>
        {:else}
          {#if st.answer}<div class="answer">{st.answer}</div>{/if}
          {#if st.log?.length}<pre class="log">{st.log.slice(-12).join('\n')}</pre>{/if}
          {#if st.error}<p class="err">{st.error}</p>{/if}
          {#if st.usage}<p class="muted small">{st.usage.input + st.usage.cache_read} in, {st.usage.output} ut token i konversationen,
            ungefär {st.usd} USD.</p>{/if}
        {/if}
      </div>
      {#if claude.proposals.length}
        <div class="props">
          <h3>Förslag ({claude.proposals.length})</h3>
          <div class="plist">
            {#each claude.proposals as p (p.id)}
              <div class="prop">
                <input type="checkbox" checked={claude.selected.has(p.id)} onchange={() => claude.toggle(p.id)} />
                <button class="ptext" onclick={() => claude.show(claude.points(p))} title="Visa i kartan">{p.text}</button>
              </div>
            {/each}
          </div>
          <div class="row"><button class="btn primary" disabled={!claude.selected.size} onclick={() => claude.accept()}>Godkänn valda</button>
            <button class="btn" onclick={() => claude.drop(claude.proposals.map(p => p.id))}>Avvisa alla</button></div>
          <p class="muted small">Förslagen ritas lila och streckade. Inget ändras förrän du godkänner, och ett godkännande blir ett steg att ångra.</p>
        </div>
      {/if}
    {/if}
  </div>
{/if}

<style>
  .drawer { position: absolute; top: 10px; right: 10px; bottom: 10px; width: 380px; z-index: 1100; display: flex; flex-direction: column;
            background: var(--panel); border: 1px solid var(--line); border-top: 3px solid var(--claude); border-radius: 10px;
            box-shadow: var(--shadow); overflow: hidden; }
  header { display: flex; align-items: center; gap: 8px; padding: 8px 10px 8px 14px; border-bottom: 1px solid var(--line); color: var(--claude); }
  header b { color: var(--text); }
  .grow { flex: 1; }
  .body { padding: 12px 14px; overflow-y: auto; }
  textarea { width: 100%; }
  .answer { white-space: pre-wrap; padding: 8px 10px; margin: 8px 0; background: var(--panel-2); border-radius: 6px; }
  .err { color: var(--danger); }
  .props { border-top: 1px solid var(--line); padding: 12px 14px; display: flex; flex-direction: column; min-height: 0; max-height: 55%; }
  .plist { overflow-y: auto; }
  .prop { display: flex; gap: 8px; align-items: flex-start; padding: 4px 0; }
  .prop input { margin-top: 3px; accent-color: var(--claude); }
  .ptext { border: 0; background: none; padding: 0; text-align: left; cursor: pointer; }
  .ptext:hover { color: var(--claude); }
</style>
