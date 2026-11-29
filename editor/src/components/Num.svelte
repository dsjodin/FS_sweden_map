<script lang="ts">
  // Ett tal med namn och enhet. Ändringen sparas när fältet lämnas eller med Enter (som också lämnar
  // fältet, så att kortkommandona går till kartan igen).
  let { label = '', value, min = -Infinity, max = Infinity, step = 1, unit = '', width = 64, onchange }:
    { label?: string; value: number | undefined; min?: number; max?: number; step?: number; unit?: string; width?: number;
      onchange: (v: number) => void } = $props();
  function change(e: Event) {
    const v = parseFloat((e.target as HTMLInputElement).value.replace(',', '.'));
    if (Number.isFinite(v)) onchange(Math.min(max, Math.max(min, v)));
  }
</script>

<label class="num">
  {#if label}<span class="l">{label}</span>{/if}
  <input type="number" {min} {max} {step} value={value ?? ''} style:width="{width}px" onchange={change}
         onkeydown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }} />
  {#if unit}<span class="u">{unit}</span>{/if}
</label>

<style>
  .num { display: inline-flex; align-items: center; gap: 6px; }
  .l { color: var(--muted); }
  .u { color: var(--muted); }
</style>
