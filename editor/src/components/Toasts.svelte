<script lang="ts">
  import { editor } from '../lib/state.svelte';
</script>

{#if editor.conflict}
  <div class="conflict" role="alert">
    <b>{editor.conflict} har ändrats någon annanstans</b>, troligen i en annan flik eller på en annan dator. Det du ändrar här
    sparas inte längre, så att ingenting skrivs över.
    <button class="btn" onclick={() => location.reload()}>Ladda om sidan</button>
  </div>
{/if}
<div class="toasts" aria-live="polite">
  {#each editor.notes as n (n.id)}<div class="toast" class:fel={n.kind === 'fel'}>{n.text}</div>{/each}
</div>

<style>
  .toasts { position: fixed; left: 50%; bottom: 44px; transform: translateX(-50%); z-index: 2000; display: flex; flex-direction: column;
            gap: 6px; align-items: center; pointer-events: none; }
  .toast { max-width: 560px; padding: 8px 14px; background: var(--panel); border: 1px solid var(--line); border-left: 4px solid var(--accent);
           border-radius: 8px; box-shadow: var(--shadow); }
  .toast.fel { border-left-color: var(--danger); }
  .conflict { position: fixed; top: 58px; left: 50%; transform: translateX(-50%); z-index: 2001; max-width: 620px; padding: 10px 14px;
              background: var(--panel); border: 1px solid var(--danger); border-left: 4px solid var(--danger); border-radius: 8px;
              box-shadow: var(--shadow); display: flex; gap: 12px; align-items: center; }
</style>
