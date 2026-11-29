<script lang="ts">
  import type { Snippet } from 'svelte';
  let { title, children }: { title?: string; children: Snippet } = $props();
</script>

<section>
  {#if title}<h3>{title}</h3>{/if}
  {@render children()}
</section>

<style>
  section { padding: 12px 14px; border-bottom: 1px solid var(--line); }
  section:last-child { border-bottom: 0; }
</style>
