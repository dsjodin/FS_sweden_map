<script lang="ts">
  // Skjutreglage med värdet bredvid. oninput medan man drar, onchange när man släpper.
  let { label, value, min = 0, max = 100, step = 1, format = (v: number) => String(v), oninput, onchange }:
    { label: string; value: number; min?: number; max?: number; step?: number; format?: (v: number) => string;
      oninput?: (v: number) => void; onchange: (v: number) => void } = $props();
</script>

<label class="slider">
  <span class="l">{label}</span>
  <input type="range" {min} {max} {step} {value}
         oninput={e => oninput?.(+(e.target as HTMLInputElement).value)}
         onchange={e => onchange(+(e.target as HTMLInputElement).value)} />
  <span class="v">{format(value)}</span>
</label>

<style>
  .slider { display: grid; grid-template-columns: 92px 1fr 56px; align-items: center; gap: 8px; margin: 6px 0; }
  .l { color: var(--muted); }
  .v { text-align: right; font-variant-numeric: tabular-nums; }
  input { width: 100%; }
</style>
