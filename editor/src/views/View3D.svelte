<script lang="ts">
  // 3D-vyn. Motorn (lib/scene3d.ts) ritar terrängen och objekten; härifrån får den objekten ur
  // editorns tillstånd, och dess mushändelser går till samma verktyg som 2D-kartan (tools.ts).
  import { builtBuildings, millTriggerPoint } from '../lib/falt';
  import House from '@lucide/svelte/icons/house';
  import { onMount } from 'svelte';
  import { isArea, isHeightDrawing, isNet, isWaterLine, openFields, openLand, replacedIds } from '../lib/actions';
  import { DECORATION, decorationCorners, isDetail, layout, modelRef, SECTION } from '../lib/detaljer';
  import { plain } from '../lib/plain.svelte';
  import { allBridges, rect } from '../lib/bridges';
  import { api } from '../lib/api';
  import { describeHit } from '../lib/describe';
  import { corners, curve, farmCorners, inside, offsetLine } from '../lib/geo';
  import { allTrees, handles, hitTest } from '../lib/hittest';
  import { Scene3D, type Building3D, type Line3D, type Pointer3D } from '../lib/scene3d';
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

  // Handtagen (punkterna i det valda) går först, sedan en modell under muspekaren, sedan marken.
  const hitOf = (x: Pointer3D) => handles(x.p, x.tol) || (x.at && hitTest(x.at, Math.max(2, x.tol))) || hitTest(x.p, x.tol);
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
  /** Nya moddar eller spelets filer på servern: modellerna hämtas på nytt. */
  export function forgetModels() { s?.forgetModels(); scheduleAll(); }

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
  function buildings(): Building3D[] {
    return editor.placed.map((p): Building3D => ({ x: p.x, y: p.y, rot: p.rot, w: p.w, l: p.l, file: p.file, scale: p.miljo ? p.skala : undefined,
      colors: p.miljo ? p.farger : undefined }))
      .concat(builtBuildings())                    // mottagningen och spelets gårdsbyggnader, som bygget sätter ut
      .concat(details());
  }
  /** Staketens sektioner och stolpar och dekorationerna (detaljer.ts), som bygget lägger ut dem. */
  function details(): Building3D[] {
    if (!ui.layers.detaljer) return [];
    const out: Building3D[] = [];
    for (const d of editor.drawings) {
      if (!isDetail(d)) continue;
      const sizeOf = (ref: string) => {
        const m = [d.modell, d.stolpe].find(x => x && modelRef(x) === ref);
        return (m?.matt || (d.kind === 'dekoration' ? DECORATION : [SECTION, 1, 0.2])) as [number, number, number];
      };
      for (const it of layout(d)) {
        const size = sizeOf(it.ref);
        out.push({ x: it.x, y: it.y, rot: it.rot, w: size[0], l: size[2], file: it.ref, scale: it.skala,
                   detail: { mitt: it.mitt, alfa: it.alfa, ends: it.ends, lyft: it.lyft, size } });
      }
    }
    return out;
  }
  /** Spelets fordon står som data/vehicles/… i sparfilen; modellerna hämtas som $data/…. */
  const gameFile = (f: string) => (f.startsWith('data/') ? '$' + f : f);
  function vehicles() {
    const d = editor.data!;
    return allVehicles(d, editor.VE).map(v => { const p = pose(v, editor.VE), i = vehInfo(d, v.file); return { x: p.x, y: p.y, rot: p.rot, w: i.w, l: i.l, file: gameFile(v.file) }; });
  }
  /** Det som dras i och ritas just nu: ändras vid varje musrörelse, så det är litet. */
  // Höjd- och klonpenseln: penselns ring och draget som ett band med penselns bredd (inte bara en linje)
  const BRUSH = 0x7e57c2, RAISE = 0x8d6e63, LOWER = 0x3b6fd9;
  function ring([x, y]: Pt, r: number): Pt[] {
    return Array.from({ length: 36 }, (_, i) => [x + r * Math.cos((i * Math.PI) / 18), y + r * Math.sin((i * Math.PI) / 18)] as Pt);
  }
  function band(pts: Pt[], r: number, color: number, lines: Line3D[]) {
    if (pts.length >= 2) for (const s of [r, -r]) lines.push({ pts: offsetLine(pts, s), color });
    lines.push({ pts: ring(pts[0], r), color, closed: true });
    if (pts.length >= 2) lines.push({ pts: ring(pts[pts.length - 1], r), color, closed: true });
  }
  function brushOverlay(lines: Line3D[]) {
    const t = editor.tool, cur = editor.cursor;
    if (t !== 'hojdpensel' && t !== 'hojdklon') return;
    const hb = editor.opts.heightBrush, cb = editor.opts.cloneBrush;
    const r = (t === 'hojdklon' ? cb.bredd : hb.bredd) / 2;
    const color = t === 'hojdklon' ? BRUSH : editor.stroke?.erase ? LOWER : RAISE;
    if (cur) lines.push({ pts: ring(cur, r), color, closed: true });
    if (t === 'hojdklon') {                                  // varifrån höjden tas
      const at: Pt | null = cb.offset && cur ? [cur[0] + cb.offset[0], cur[1] + cb.offset[1]] : !cb.offset ? cb.source : null;
      if (at) lines.push({ pts: ring(at, r), color: 0xffffff, closed: true });
      if (cb.source) {
        const [x, y] = cb.source, k = Math.max(r, 4);
        lines.push({ pts: [[x - k, y], [x + k, y]], color: BRUSH }, { pts: [[x, y - k], [x, y + k]], color: BRUSH });
      }
    }
    if (editor.stroke?.pts.length) band(editor.stroke.pts, r, color, lines);
  }

  function overlayLive() {
    const lines: Line3D[] = [], points: { p: Pt; color: number }[] = [];
    const c = editor.current, st = editor.stroke, sel = editor.sel, m = editor.mode;
    brushOverlay(lines);
    if (c?.points?.length) {
      lines.push({ pts: c.kind === 'yta' || c.kind === 'plantering' ? c.points : curve(c.points, c.kurva), color: EDIT, closed: isArea(c) });
      c.points.forEach(p => points.push({ p, color: EDIT }));
    }
    if (st && editor.tool !== 'hojdpensel' && editor.tool !== 'hojdklon')
      lines.push({ pts: st.pts, color: st.erase ? 0xe53935 : editor.tool === 'lasso' ? SEL : EDIT, closed: editor.tool === 'lasso' });
    if (sel?.kind === 'drawing' && sel.d.points && isHeightDrawing(sel.d)) {   // valt drag: bandet, och klonens källa
      const d = sel.d;
      band(d.points!, (d.bredd || 2) / 2, SEL, lines);
      if (d.kind === 'höjdklon' && d.kalla) lines.push({ pts: d.points!.map(q => [q[0] + d.kalla![0], q[1] + d.kalla![1]] as Pt), color: BRUSH });
    } else if (sel?.kind === 'drawing' && sel.d.points) {
      const d = sel.d;
      lines.push({ pts: isNet(d) ? curve(d.points!, d.kurva) : d.points!, color: SEL, closed: isArea(d) });
      if (d.kind !== 'träd' && d.kind !== 'höjddrag' && d.kind !== 'höjdklon') {      // höjdpenselns drag har inga punkter att dra i
        d.points!.forEach((p, i) => points.push({ p, color: i === sel.pt ? EDIT : 0xffffff }));
        if (m !== 'trad') for (let i = 0; i < (isArea(d) ? d.points!.length : d.points!.length - 1); i++) {
          const a = d.points![i], b = d.points![(i + 1) % d.points!.length];
          points.push({ p: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], color: 0x8fb8ee });
        }
      }
    }
    for (const ln of genOutline()) { lines.push({ pts: ln.pts, color: SEL, closed: ln.closed }); ln.pts.forEach(p => points.push({ p, color: 0xffffff })); }
    if (sel?.kind === 'placed') lines.push({ pts: corners(sel.p), color: SEL, closed: true });
    if (sel?.kind === 'drawing' && sel.d.kind === 'dekoration') { const c = decorationCorners(sel.d); if (c) lines.push({ pts: c, color: SEL, closed: true }); }
    if (sel?.kind === 'bridge') { const b = allBridges().find(x => x.id === sel.id); if (b) lines.push({ pts: rect(b), color: SEL, closed: true }); }
    if (sel?.kind === 'foot') lines.push({ pts: sel.b.poly, color: SEL, closed: true });
    if (sel?.kind === 'vehicle') {
      for (const v of allVehicles(editor.data!, editor.VE)) if (v.id === sel.id) {
        const p = pose(v, editor.VE), i = vehInfo(editor.data!, v.file);
        lines.push({ pts: corners({ x: p.x, y: p.y, w: i.w + 0.6, l: i.l + 0.6, rot: p.rot }), color: SEL, closed: true });
      }
    }
    return { lines, points };
  }

  /** Det valda från datan (fält, tomt, väg, vatten) med sina punkter. */
  function genOutline(): { pts: Pt[]; closed: boolean }[] {
    const sel = editor.sel;
    if (sel?.kind === 'gen') return [{ pts: sel.f.points, closed: sel.what === 'vatten' && !('linje' in sel.f && sel.f.linje) }];
    if (sel?.kind === 'genland') return [{ pts: sel.a.points, closed: true }];
    if (sel?.kind === 'genfield') return (editor.data?.fieldsBase || []).filter(f => f.id === sel.id).map(f => ({ pts: f.poly, closed: true }));
    return [];
  }

  /** Lägets konturer (byggnader, ytor, fält, tomter, gården): byggs om bara när de ändras. Det valda
   *  hoppas över (det ritas i overlayLive), så att en dragning inte bygger om allt. */
  function overlay() {
    const lines: Line3D[] = [], d0 = editor.data!, sel = editor.sel, m = editor.mode;
    const selD = sel?.kind === 'drawing' ? sel.d : null;
    if (m === 'bygg') {
      const done = new Set(editor.placed.map(p => p.ref));
      for (const b of d0.buildings) {
        if ((editor.opts.hideSmall && b.area < 30) || (sel?.kind === 'foot' && sel.b === b) || (editor.opts.onlyOpen && done.has(b.id))) continue;
        lines.push({ pts: b.poly, color: done.has(b.id) ? 0x3fd16b : 0xff4b4b, closed: true });
      }
    }
    if (m === 'mala') {
      for (const d of editor.drawings) if (d.kind === 'yta' && d !== selD && d.type !== 'inga träd' && d.points)
        lines.push({ pts: d.points, color: 0xffffff, closed: true });
      for (const f of openFields()) if (!(sel?.kind === 'genfield' && sel.id === f.id))
        for (const r of [f.poly, ...(f.halen || [])]) lines.push({ pts: r, color: 0xd9822b, closed: true });
      for (const a of openLand()) if (!(sel?.kind === 'genland' && sel.a.id === a.id)) lines.push({ pts: a.points, color: 0xa5d66f, closed: true });
    }
    if (m === 'vag') for (const d of editor.drawings) if (isNet(d) && d !== selD && d.points)
      lines.push({ pts: isWaterLine(d) || d.kind === 'väg' ? curve(d.points, d.kurva) : d.points, color: d.kind === 'väg' ? 0xffffff : 0x3b8fd9, closed: isArea(d) });
    if (m === 'start') {
      const s0 = editor.start;
      if (s0.gard) lines.push({ pts: farmCorners(s0, ...s0.gard), color: SEL, closed: true });
      const trig = millTriggerPoint();          // lossningsytan vid spannmålsmottagningen
      if (trig) lines.push({ pts: Array.from({ length: 24 }, (_, k) => [trig[0] + 6 * Math.cos(k * Math.PI / 12), trig[1] + 6 * Math.sin(k * Math.PI / 12)] as Pt),
                             color: 0xff6d00, closed: true });
      const own = s0.falt.length > 0;
      for (const f of d0.fields) {
        const color = (own ? s0.falt.some(p => inside(p, f.poly)) : f.start) ? 0xe53935 : 0xffb347;
        for (const r of [f.poly, ...(f.halen || [])]) lines.push({ pts: r, color, closed: true });   // hålen (åkerholmar) också
      }
    }
    return { lines, points: [] };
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
    if (pending.has('l')) s.setOverlay(overlayLive(), true);
    pending.clear();
  }
  const scheduleAll = () => ['b', 't', 'v', 'o', 'l'].forEach(schedule);
  function pushAll() { scheduleAll(); }

  // Varje del byggs om bara när det den visar har ändrats: att dra i ett fälts hörn ska inte bygga om träden.
  const TREES = new Set(['träd', 'trädrad', 'plantering']);
  $effect(() => { if (ready && visible) { JSON.stringify([editor.placed, editor.start]); void editor.data?.sites; schedule('b'); } });
  $effect(() => { if (ready && visible) { JSON.stringify(editor.drawings.filter(isDetail)); void ui.layers.detaljer; schedule('b'); } });
  $effect(() => {
    if (!ready || !visible) return;
    JSON.stringify(editor.drawings.filter(d => TREES.has(d.kind) || (d.kind === 'yta' && d.type === 'inga träd')));
    void editor.data?.genTrees; schedule('t');
  });
  $effect(() => { if (ready && visible) { JSON.stringify(editor.VE); schedule('v'); } });
  // Vägarnas kanter till gräset: datans vägar (utom övertagna) och de ritade, med grusvägren.
  $effect(() => {
    if (!ready || !visible || !s) return;
    const d = editor.data!, gone = replacedIds();
    const list = d.roads.filter(f => !gone.has(f.id) && f.points.length >= 2)
      .map(f => ({ pts: f.points, half: (d.roadStyle[f.klass] || ['', 4])[1] / 2 }));
    for (const r of editor.drawings) if (r.kind === 'väg' && r.points && r.points.length >= 2)
      list.push({ pts: plain(curve(r.points, r.kurva)), half: (r.width || 4) / 2 + (r.vagren?.typ === 'grus' ? r.vagren.bredd : 0) });
    s.setRoads(list);
  });
  // Gräsets zoner, samma som bygget: tomterna, åkrarna och ritade ytor med egen gräshöjd.
  $effect(() => {
    if (!ready || !visible || !s) return;
    const k = editor.kanter, ytor = editor.drawings.filter(d => d.kind === 'yta' && d.points);
    const zones = {
      mark: k.gras_mark, tomt: k.gras_tomt, slaget: k.slaget, vagren: k.vagren, akerren: k.akerren,
      lawns: [...openLand().filter(a => a.klass === 'tomt').map(a => a.points),
              ...ytor.filter(d => d.type === 'tomt').map(d => plain(d.points!))],
      fields: [...openFields().map(f => f.poly), ...ytor.filter(d => d.type === 'åker').map(d => plain(d.points!))],
      areas: ytor.filter(d => d.grashojd && (d.type === 'gräs' || d.type === 'tomt' || d.type === 'gräshöjd'))
        .map(d => ({ pts: plain(d.points!), kind: d.grashojd! })),
    };
    clearTimeout(zoneTimer);                           // under en dragning: gräset räknas om när den är klar
    zoneTimer = setTimeout(() => s?.setGrassZones(zones), 250);
  });
  let zoneTimer: ReturnType<typeof setTimeout> | undefined;
  // Broarna från förhandsvisningen.
  $effect(() => { if (ready && visible && s) s.setBridges((ui.preview?.broar || []).filter(b => b.typ !== 'vagbank')); });
  // Konturerna: läser inte punkterna i det valda, så en dragning bygger inte om dem.
  $effect(() => {
    if (!ready || !visible) return;
    overlay();                                         // läser det överlägget beror på
    schedule('o');
  });
  $effect(() => {
    if (!ready || !visible) return;
    JSON.stringify(overlayLive());
    schedule('l');
  });
  $effect(() => { if (s) s.pickModels = editor.mode === 'bygg' || editor.mode === 'trad' || editor.mode === 'fordon' || editor.mode === 'detalj'; });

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
    s.onTimings = t => { ui.tider3d = t; };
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
