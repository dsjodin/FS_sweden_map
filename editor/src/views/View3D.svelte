<script lang="ts">
  // 3D-vyn. Motorn (lib/scene3d.ts) ritar terrängen och objekten; härifrån får den objekten ur
  // editorns tillstånd, och dess mushändelser går till samma verktyg som 2D-kartan (tools.ts).
  import House from '@lucide/svelte/icons/house';
  import { onMount } from 'svelte';
  import { isArea, isNet, isWaterLine, openFields, openLand } from '../lib/actions';
  import { api } from '../lib/api';
  import { describeHit } from '../lib/describe';
  import { corners, curve, farmCorners, inside } from '../lib/geo';
  import { allTrees, hitTest } from '../lib/hittest';
  import { Scene3D, type Line3D, type Pointer3D } from '../lib/scene3d';
  import { editor } from '../lib/state.svelte';
  import * as tools from '../lib/tools';
  import type { PreviewMeta, Pt, TextureInfo } from '../lib/types';
  import { ui } from '../lib/ui.svelte';
  import { allVehicles, pose, vehInfo } from '../lib/vehicles';

  let { visible = false, start }: { visible?: boolean; start?: () => Pt | undefined } = $props();
  let el: HTMLDivElement, cubeEl: HTMLCanvasElement;
  let s: Scene3D | null = null;
  let texInfo: TextureInfo | null = null;
  let status = $state('Laddar …'), statusTitle = $state('');
  let ready = $state(false);
  let mounted = $state(false);
  let loadedVersion = -1;

  const SEL = 0xffd400, EDIT = 0x1d6fd6;

  const hitOf = (x: Pointer3D) => (x.at && hitTest(x.at, Math.max(2, x.tol))) || hitTest(x.p, x.tol);
  const pev = (x: Pointer3D, button = 0): tools.PointerEv =>
    ({ p: x.p, hit: hitOf(x), shift: x.e.shiftKey, alt: x.e.altKey, button });

  export function lookAt(p: Pt | undefined) { if (p && s) s.lookAt(p); }
  export function center(): Pt | null { return s?.ready ? s.center() : null; }
  export function bounds() { return s?.ready ? s.bounds() : null; }
  export function toScreen(p: Pt) { return s?.ready ? s.toScreen(p) : null; }
  export function isReady() { return ready; }
  export function refresh() { scheduleAll(); }
  export function preview(m: PreviewMeta) { if (visible) load(m); }
  export function reload() { loadedVersion = -1; if (visible && ui.preview) load(ui.preview); }

  async function load(m: PreviewMeta) {
    if (!s || m.version === loadedVersion) return;
    loadedVersion = m.version;
    try {
      texInfo ||= await api.textures();
      const first = !s.ready;
      await s.load(m, texInfo);
      if (first) {
        ready = true;
        const c = start?.();
        if (c) s.lookAt(c);
        if (!texInfo.files.length) editor.note('Spelets marktexturer saknas, marken visas i enkla färger. Se tools/spel_export.ps1.');
        pushAll();
      }
    } catch (e) { loadedVersion = -1; editor.note('3D-vyn kunde inte laddas: ' + (e as Error).message, 'fel'); }
  }

  // --- Objekten och det som ritas, ur tillståndet -----------------------------------------------
  function buildings() {
    return editor.placed.map(p => ({ x: p.x, y: p.y, rot: p.rot, w: p.w, l: p.l, file: p.file }));
  }
  function vehicles() {
    const d = editor.data!;
    return allVehicles(d, editor.VE).map(v => { const p = pose(v, editor.VE), i = vehInfo(d, v.file); return { x: p.x, y: p.y, rot: p.rot, w: i.w, l: i.l }; });
  }
  function overlay() {
    const lines: Line3D[] = [], points: { p: Pt; color: number }[] = [], d0 = editor.data!;
    const c = editor.current, st = editor.stroke, sel = editor.sel, m = editor.mode;
    if (c?.points?.length) {
      lines.push({ pts: c.kind === 'yta' || c.kind === 'plantering' ? c.points : curve(c.points, c.kurva), color: EDIT, closed: isArea(c) });
      c.points.forEach(p => points.push({ p, color: EDIT }));
    }
    if (st) lines.push({ pts: st.pts, color: st.erase ? 0xe53935 : editor.tool === 'lasso' ? SEL : EDIT, closed: editor.tool === 'lasso' });
    if (sel?.kind === 'drawing' && sel.d.points) {
      const d = sel.d;
      lines.push({ pts: isNet(d) ? curve(d.points!, d.kurva) : d.points!, color: SEL, closed: isArea(d) });
      if (d.kind !== 'träd') {
        d.points!.forEach((p, i) => points.push({ p, color: i === sel.pt ? EDIT : 0xffffff }));
        if (m !== 'trad') for (let i = 0; i < (isArea(d) ? d.points!.length : d.points!.length - 1); i++) {
          const a = d.points![i], b = d.points![(i + 1) % d.points!.length];
          points.push({ p: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], color: 0x8fb8ee });
        }
      }
    }
    if (sel?.kind === 'gen') lines.push({ pts: sel.f.points, color: SEL, closed: sel.what === 'vatten' && !('linje' in sel.f && sel.f.linje) });
    if (sel?.kind === 'placed') lines.push({ pts: corners(sel.p), color: SEL, closed: true });
    if (sel?.kind === 'foot') lines.push({ pts: sel.b.poly, color: SEL, closed: true });
    if (m === 'bygg') {
      const done = new Set(editor.placed.map(p => p.ref));
      for (const b of d0.buildings) {
        if ((editor.opts.hideSmall && b.area < 30) || (sel?.kind === 'foot' && sel.b === b) || (editor.opts.onlyOpen && done.has(b.id))) continue;
        lines.push({ pts: b.poly, color: done.has(b.id) ? 0x3fd16b : 0xff4b4b, closed: true });
      }
    }
    if (m === 'mala') {
      for (const d of editor.drawings) if (d.kind === 'yta' && d.points && !(sel?.kind === 'drawing' && sel.d === d))
        lines.push({ pts: d.points, color: 0xffffff, closed: true });
      for (const f of openFields()) lines.push({ pts: f.poly, color: sel?.kind === 'genfield' && sel.id === f.id ? SEL : 0xd9822b, closed: true });
      for (const a of openLand()) lines.push({ pts: a.points, color: sel?.kind === 'genland' && sel.a.id === a.id ? SEL : 0xa5d66f, closed: true });
    }
    if (m === 'vag') for (const d of editor.drawings) if (isNet(d) && d.points && !(sel?.kind === 'drawing' && sel.d === d))
      lines.push({ pts: isWaterLine(d) || d.kind === 'väg' ? curve(d.points, d.kurva) : d.points, color: d.kind === 'väg' ? 0xffffff : 0x3b8fd9, closed: isArea(d) });
    if (m === 'start') {
      const s0 = editor.start;
      if (s0.gard) lines.push({ pts: farmCorners(s0, ...s0.gard), color: SEL, closed: true });
      const own = s0.falt.length > 0;
      for (const f of d0.fields) lines.push({ pts: f.poly, color: (own ? s0.falt.some(p => inside(p, f.poly)) : f.start) ? 0xe53935 : 0xffb347, closed: true });
    }
    if (sel?.kind === 'vehicle') {
      for (const v of allVehicles(d0, editor.VE)) if (v.id === sel.id) {
        const p = pose(v, editor.VE), i = vehInfo(d0, v.file);
        lines.push({ pts: corners({ x: p.x, y: p.y, w: i.w + 0.6, l: i.l + 0.6, rot: p.rot }), color: SEL, closed: true });
      }
    }
    return { lines, points };
  }

  // Varje del byggs om högst en gång per bildruta.
  const pending = new Set<string>();
  let raf = 0;
  function schedule(what: string) {
    pending.add(what);
    if (!raf) raf = requestAnimationFrame(flush);
  }
  function flush() {
    raf = 0;
    if (!s?.ready) return;
    if (pending.has('b')) s.setBuildings(buildings());
    if (pending.has('t')) s.setTrees(allTrees());
    if (pending.has('v')) s.setVehicles(vehicles());
    if (pending.has('o')) s.setOverlay(overlay());
    pending.clear();
  }
  const scheduleAll = () => ['b', 't', 'v', 'o'].forEach(schedule);
  function pushAll() { scheduleAll(); }

  $effect(() => { JSON.stringify(editor.placed); if (ready && visible) schedule('b'); });
  $effect(() => { JSON.stringify(editor.drawings); editor.data?.genTrees; if (ready && visible) schedule('t'); });
  $effect(() => { JSON.stringify(editor.VE); if (ready && visible) schedule('v'); });
  $effect(() => {
    JSON.stringify([editor.current, editor.stroke, editor.mode, editor.tool, editor.start, editor.opts.hideSmall, editor.opts.onlyOpen]);
    void editor.sel; if (editor.sel?.kind === 'drawing') JSON.stringify(editor.sel.d), editor.sel.pt;
    if (ready && visible) schedule('o');
  });

  $effect(() => {
    if (!mounted || !s) return;
    if (visible) {
      s.show();
      if (ui.preview) load(ui.preview); else ui.runPreview();
      if (ready) scheduleAll();
    } else s.hide();
  });

  onMount(() => {
    s = new Scene3D(el, cubeEl, {
      down: x => tools.down(pev(x)),
      move: x => { editor.cursor = x.p; tools.move(x.p); },
      up: () => tools.up(),
      click: x => tools.click(pev(x)),
      dblclick: () => tools.dblclick(),
      contextmenu: x => { tools.down(pev(x, 2)); tools.up(); },
      hover: x => { editor.cursor = x.p; editor.hover = describeHit(hitOf(x)); },
    });
    s.status = (t, title) => { status = t; statusTitle = title || ''; };
    const d = editor.data!;
    void d;
    mounted = true;
    return () => { cancelAnimationFrame(raf); s?.dispose(); s = null; };
  });
</script>

<div class="v3" bind:this={el} class:drawing={editor.tool !== 'valj'}>
  <canvas class="cube" bind:this={cubeEl} title="Klicka på en sida, kant eller hörn. Dra för att vrida."></canvas>
  <button class="home" onclick={() => s?.home()} title="Startvyn"><House size={16} /></button>
  <div class="info">
    <span>Vänster: vrid · mitten: höjd · höger: flytta · hjul: zooma (<kbd>Shift</kbd> fint)</span>
    <span class="st" title={statusTitle}>{ready ? status : 'Laddar terrängen …'}</span>
  </div>
  {#if !ready && ui.previewError}<div class="msg">3D-vyn behöver förhandsvisningen: {ui.previewError}</div>{/if}
</div>

<style>
  .v3 { position: absolute; inset: 0; background: #bcd3e6; }
  .v3.drawing :global(canvas:first-child) { cursor: crosshair; }
  .cube { position: absolute; top: 10px; right: 10px; width: 120px; height: 120px; cursor: pointer; }
  .home { position: absolute; top: 132px; right: 54px; width: 32px; height: 32px; display: grid; place-items: center; border: 1px solid var(--line);
          border-radius: 6px; background: var(--panel); color: var(--text); cursor: pointer; }
  .info { position: absolute; left: 10px; bottom: 10px; display: flex; gap: 12px; padding: 5px 10px; border-radius: 6px;
          background: color-mix(in srgb, var(--panel) 85%, transparent); color: var(--muted); font-size: 12px; pointer-events: auto; }
  .st { color: var(--text); }
  .msg { position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); padding: 12px 16px; background: var(--panel);
         border-radius: 8px; box-shadow: var(--shadow); }
</style>
