<script lang="ts">
  // 2D-kartan (Leaflet). Lagren ritas från editorns tillstånd. Inget lager tar emot klick själv:
  // mushändelserna går till verktygen (tools.ts) med punkten och det som träffades (hittest.ts).
  import L from 'leaflet';
  import 'leaflet/dist/leaflet.css';
  import { onMount } from 'svelte';
  import { genParts, isArea, isNet, isWaterLine, openFields, openLand, replacedIds } from '../lib/actions';
  import { CONIFERS, corners, curve, farmCorners, inside, offsetLine, treeRadius, treesOf } from '../lib/geo';
  import { describeHit } from '../lib/describe';
  import { AREA, DRY_DITCH, EDIT, FIELD, LAND, PROP, ROAD, SEL, VERGE, WATER } from '../lib/legend';
  import { hitTest } from '../lib/hittest';
  import { claude } from '../lib/claude.svelte';
  import { noTreeTest } from '../lib/plain.svelte';
  import { allBridges, rect, shape } from '../lib/bridges';
  import { editor } from '../lib/state.svelte';
  import * as tools from '../lib/tools';
  import type { Pt } from '../lib/types';
  import { ui } from '../lib/ui.svelte';
  import { allVehicles, pose, vehGroups, vehInfo } from '../lib/vehicles';
  import { FRUIT_COLOR, cropOf, fruitOf, millBuildings, millCorners, millTriggerPoint, outsideMill, shownMill } from '../lib/falt';
  import { isRemoved, placements, sgInfo, sgPose } from '../lib/sparfil';
  import { currentWarnings } from '../lib/warnings';
  import { decorationCorners, fencePlan } from '../lib/detaljer';

  let { visible = true }: { visible?: boolean } = $props();
  let el: HTMLDivElement;
  let map: L.Map;
  const canvas = L.canvas({ padding: 0.5 });
  const ll = (p: Pt): L.LatLngExpression => [p[1], p[0]];
  const xy = (e: L.LatLng): Pt => [e.lng, e.lat];
  const ppm = () => Math.pow(2, ui.zoom);                 // pixlar per meter (zoom 0 = 1 px/m)
  const px = (m: number) => Math.max(2, m * ppm());
  const groups: Record<string, L.LayerGroup> = {};
  const group = (name: string) => (groups[name] ||= L.layerGroup().addTo(map));
  // Varje lager har en egen canvas: när ett handtag flyttas ritas bara det lagret om, inte tiotusentals träd.
  const renderers: Record<string, L.Canvas> = {};
  const rend = (name: string) => (renderers[name] ||= L.canvas({ padding: 0.5 }));
  let ready = $state(false);

  export function center(): Pt { return map ? xy(map.getCenter()) : [0, 0]; }
  export function centerOn(p: Pt) { map?.setView(ll(p), map.getZoom(), { animate: false }); }
  export function toScreen(p: Pt): [number, number] {
    const q = map.latLngToContainerPoint(ll(p)), r = el.getBoundingClientRect();
    return [r.left + q.x, r.top + q.y];
  }
  export function setView(p: Pt, zoom: number) { map.setView(ll(p), zoom, { animate: false }); }
  export function invalidate() { map?.invalidateSize(); }
  export function bounds(): [number, number, number, number] {
    const b = map.getBounds();
    return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
  }
  /** Visa punkterna (till exempel ett förslag från Claude). */
  export function show(pts: Pt[]) {
    if (!pts.length) return;
    map.fitBounds(L.latLngBounds(pts.map(ll)).pad(0.6), { maxZoom: 2 });
  }

  onMount(() => {
    const d = editor.data!;
    map = L.map(el, { crs: L.CRS.Simple, minZoom: -4, maxZoom: 5, zoomSnap: 0.25, doubleClickZoom: false, attributionControl: false,
                      zoomControl: false, boxZoom: false });
    L.control.zoom({ position: 'bottomright' }).addTo(map);
    map.createPane('bakgrund').style.zIndex = '250';
    map.createPane('stod').style.zIndex = '260';
    map.fitBounds([[-d.half, -d.half], [d.half, d.half]]);
    ui.zoom = map.getZoom();
    map.on('zoomend', () => { ui.zoom = map.getZoom(); });
    L.rectangle([[-d.half, -d.half], [d.half, d.half]], { color: '#fff', weight: 1, dashArray: '6 4', fill: false, interactive: false }).addTo(map);

    // Mushändelser till verktygen
    const ev = (e: L.LeafletMouseEvent, button = e.originalEvent.button) => {
      const p = xy(e.latlng);
      return { p, hit: hitTest(p, 8 / ppm()), shift: e.originalEvent.shiftKey, alt: e.originalEvent.altKey, button };
    };
    // Musknappen ned tas före Leaflet (capture på kartans ruta): tar ett verktyg den, panorerar inte
    // kartan, och dragningen följs här tills knappen släpps.
    const at = (e: MouseEvent) => xy(map.mouseEventToLatLng(e));
    el.addEventListener('mousedown', e => {
      if (e.button !== 0 || (e.target as HTMLElement).closest('.leaflet-control')) return;
      (document.activeElement as HTMLElement | null)?.blur?.();     // kortkommandona ska gå till kartan, inte ett fält
      const p = at(e);
      if (!tools.down({ p, hit: hitTest(p, 8 / ppm()), shift: e.shiftKey, alt: e.altKey, button: 0 })) return;
      e.stopPropagation(); e.preventDefault();
      const move = (ev: MouseEvent) => tools.move(at(ev));
      const up = (ev: MouseEvent) => { tools.move(at(ev)); tools.up(); document.removeEventListener('mousemove', move); document.removeEventListener('mouseup', up); };
      document.addEventListener('mousemove', move);
      document.addEventListener('mouseup', up);
    }, { capture: true });
    let hoverT = 0;
    map.on('mousemove', (e: L.LeafletMouseEvent) => {
      tools.move(xy(e.latlng));
      const now = performance.now();
      if (now - hoverT > 80 && !tools.dragging()) { hoverT = now; editor.hover = describeHit(hitTest(xy(e.latlng), 8 / ppm())); }
    });
    el.addEventListener('mouseleave', () => { editor.cursor = null; });
    map.on('click', (e: L.LeafletMouseEvent) => tools.click(ev(e)));
    map.on('dblclick', () => tools.dblclick());
    map.on('contextmenu', (e: L.LeafletMouseEvent) => { tools.down(ev(e, 2)); tools.up(); });
    ready = true;
    return () => map.remove();
  });

  $effect(() => { if (visible && map) setTimeout(() => map.invalidateSize(), 0); });

  // --- Bakgrund -------------------------------------------------------------------------------
  let baseLayer: L.ImageOverlay | null = null, orthoOver: L.ImageOverlay | null = null;
  $effect(() => {
    if (!ready) return;
    const d = editor.data!, v = ui.version;
    const bg = (part: string) => d.backgrounds.find(b => b.file.includes(part));
    const src = ui.base === 'preview' ? (ui.preview ? { file: 'prev/marklager.png', half: d.half } : bg('marklager'))
      : ui.base === 'marklager' ? bg('marklager') : ui.base === 'overview' ? bg('overview') : ui.base === 'ortofoto' ? bg('ortofoto')
      : ui.base === 'markomraden' ? bg('markomraden') : null;
    baseLayer?.remove(); baseLayer = null;
    if (src) baseLayer = L.imageOverlay(`${src.file}?v=${v}`, [[-src.half, -src.half], [src.half, src.half]], { pane: 'bakgrund' }).addTo(map);
  });
  $effect(() => {
    if (!ready) return;
    const o = editor.data!.backgrounds.find(b => b.file.includes('ortofoto'));
    orthoOver?.remove(); orthoOver = null;
    if (o && ui.layers.ortho && ui.base !== 'ortofoto')
      orthoOver = L.imageOverlay(o.file, [[-o.half, -o.half], [o.half, o.half]], { pane: 'stod', opacity: ui.orthoOpacity }).addTo(map);
  });

  // Höjdändringarna i Mark-läget (forhandsvisning.delta_image): sänkt mark blå, höjd brun, starkare ju mer
  let deltaOver: L.ImageOverlay | null = null;
  $effect(() => {
    if (!ready) return;
    const v = ui.version, half = editor.data!.half;
    deltaOver?.remove(); deltaOver = null;
    if (ui.layers.hojdandring && editor.mode === 'mala' && ui.preview)
      deltaOver = L.imageOverlay(`prev/hojdandring.png?v=${v}`, [[-half, -half], [half, half]], { pane: 'stod', opacity: 0.85 }).addTo(map);
  });

  // --- Verkliga byggnader och placerade byggnader ----------------------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('foot'), canvas = rend('foot'); g.clearLayers();
    if (!ui.layers.foot) return;
    const done = new Set(editor.placed.map(p => p.ref)), sel = editor.sel, bygg = editor.mode === 'bygg';
    for (const b of editor.data!.buildings) {
      if ((editor.opts.hideSmall && b.area < 30) || (editor.opts.onlyOpen && done.has(b.id))) continue;
      const isSel = sel?.kind === 'foot' && sel.b.id === b.id;
      L.polygon(b.poly.map(ll), { renderer: canvas, interactive: false, weight: isSel ? 3 : bygg ? 1.5 : 1,
        color: isSel ? SEL : done.has(b.id) ? '#3fd16b' : '#ff4b4b', opacity: bygg ? 1 : 0.5, fillOpacity: bygg ? 0.08 : 0.03 }).addTo(g);
    }
  });
  $effect(() => {
    if (!ready) return;
    const g = group('placed'), canvas = rend('placed'); g.clearLayers();
    if (!ui.layers.placed) return;
    const sel = editor.sel;
    for (const p of editor.placed) {
      const isSel = sel?.kind === 'placed' && sel.p === p;
      L.polygon(corners(p).map(ll), { renderer: canvas, interactive: false, color: isSel ? SEL : '#3a8dde', weight: isSel ? 3 : 1.5,
        fillColor: '#3a8dde', fillOpacity: 0.35 }).addTo(g);
      const r = ((p.rot + (editor.doors[p.file] || 0)) * Math.PI) / 180;      // pil mot dörren
      const tip: Pt = [p.x + Math.sin(r) * (p.l / 2 + 3), p.y - Math.cos(r) * (p.l / 2 + 3)];
      L.polyline([ll([p.x, p.y]), ll(tip)], { renderer: canvas, interactive: false, color: SEL, weight: 3 }).addTo(g);
      L.circleMarker(ll(tip), { renderer: canvas, interactive: false, radius: 4, color: SEL, fillOpacity: 1 }).addTo(g);
    }
  });

  // --- Objekten från sparfilen (placeringar.json): grå, streckade när de tas bort vid nästa bygge ----------
  $effect(() => {
    if (!ready) return;
    const g = group('sparfil'), canvas = rend('sparfil'); g.clearLayers();
    if (!ui.layers.sparfil) return;
    const sel = editor.sel, bygg = editor.mode === 'bygg';
    void editor.plRemoved.length;
    for (const sp of placements()) {
      const gone = isRemoved(sp), isSel = sel?.kind === 'savegame' && sel.p.filename === sp.filename
        && sel.p.position[0] === sp.position[0] && sel.p.position[2] === sp.position[2];
      L.polygon(corners(sgPose(sp)).map(ll), { renderer: canvas, interactive: false, color: isSel ? SEL : gone ? '#9e9e9e' : '#5f6368',
        weight: isSel ? 3 : 1.5, dashArray: gone || sgInfo(sp).guess ? '4 4' : undefined, fillColor: '#bdbdbd',
        fillOpacity: gone ? 0.03 : bygg ? 0.45 : 0.25 }).addTo(g);
    }
  });

  // --- Ritade ytor ------------------------------------------------------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('areas'), canvas = rend('areas'); g.clearLayers();
    if (!ui.layers.areas) return;
    // En effekt per yta: när ett hörn dras ritas bara den ytan om.
    for (const d of editor.drawings.filter(x => x.kind === 'yta')) $effect(() => {
      if (!d.points || d.points.length < 3) return;
      const sel = editor.sel, mala = editor.mode === 'mala';
      const isSel = sel?.kind === 'drawing' && sel.d === d, c = AREA[d.type || ''] || '#fff';
      const layer = L.polygon([d.points.map(ll), ...(d.halen || []).map(h => h.map(ll))], { renderer: canvas, interactive: false,
        color: isSel ? SEL : c, weight: isSel ? 3 : 2, dashArray: d.type === 'sudda vägar' || d.type === 'inga träd' ? '6 4' : undefined,
        fillColor: c, fillOpacity: mala ? 0.35 : 0.2 }).addTo(g);
      return () => { g.removeLayer(layer); };
    });
  });

  // --- Höjdpenselns drag: bruna höjer, blå sänker, så breda som de verkar ------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('hojd'), canvas = rend('hojd'); g.clearLayers();
    if (!ui.layers.areas) return;
    const sel = editor.sel, mala = editor.mode === 'mala';
    void ui.zoom;
    for (const d of editor.drawings) {
      if ((d.kind !== 'höjddrag' && d.kind !== 'höjdklon') || !d.points?.length) continue;
      const isSel = sel?.kind === 'drawing' && sel.d === d;
      const c = d.kind === 'höjdklon' ? '#7e57c2' : (d.meter || 0) > 0 ? '#8d6e63' : '#3b6fd9';
      if (isSel && d.kind === 'höjdklon' && d.kalla)        // varifrån klonen tar höjden
        L.polyline(d.points.map(q => ll([q[0] + d.kalla![0], q[1] + d.kalla![1]])), { renderer: canvas, interactive: false, color: '#7e57c2',
          weight: d.points.length > 1 ? 2 : 0, dashArray: '6 5' }).addTo(g);
      const o = { renderer: canvas, interactive: false, color: isSel ? SEL : c, opacity: mala ? 0.45 : 0.2 };
      if (d.points.length === 1) L.circle(ll(d.points[0]), { ...o, radius: (d.bredd || 2) / 2, weight: isSel ? 3 : 1, fillColor: c, fillOpacity: mala ? 0.35 : 0.15 }).addTo(g);
      else L.polyline(d.points.map(ll), { ...o, weight: px(d.bredd || 2), lineCap: 'round', lineJoin: 'round' }).addTo(g);
    }
  });

  // --- Klonpenseln: källpunkten (kryss) och var källan ligger för muspekaren (ring) -------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('klon'), canvas = rend('klon'); g.clearLayers();
    if (editor.tool === 'hojdpensel' && editor.cursor) {      // höjdpenselns bredd vid muspekaren
      L.circle(ll(editor.cursor), { renderer: canvas, interactive: false, radius: editor.opts.heightBrush.bredd / 2,
        color: '#8d6e63', weight: 1.5, fill: false }).addTo(g);
    }
    if (editor.tool !== 'hojdklon') return;
    const cb = editor.opts.cloneBrush, c = editor.cursor, r = cb.bredd / 2;
    void ui.zoom;
    if (cb.source) {
      const [x, y] = cb.source, k = Math.max(r, 4);
      for (const [a, b] of [[[x - k, y], [x + k, y]], [[x, y - k], [x, y + k]]] as [Pt, Pt][])
        L.polyline([ll(a), ll(b)], { renderer: canvas, interactive: false, color: '#7e57c2', weight: 2 }).addTo(g);
    }
    const at: Pt | null = cb.offset && c ? [c[0] + cb.offset[0], c[1] + cb.offset[1]] : !cb.offset ? cb.source : null;
    if (at) L.circle(ll(at), { renderer: canvas, interactive: false, radius: r, color: '#7e57c2', weight: 2, dashArray: '4 4', fill: false }).addTo(g);
    if (c) L.circle(ll(c), { renderer: canvas, interactive: false, radius: r, color: '#7e57c2', weight: 1.5, fill: false }).addTo(g);
  });

  // --- Fält och markytor från bygget (kan tas över i Mark-läget) ----------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('land'), canvas = rend('land'); g.clearLayers();
    if (!ui.layers.land) return;
    const sel = editor.sel, on = editor.mode === 'mala';
    void editor.drawings.length;
    for (const a of openLand()) {
      const isSel = sel?.kind === 'genland' && sel.a.id === a.id, c = LAND[a.klass];
      L.polygon([a.points.map(ll), ...a.halen.map(h => h.map(ll))], { renderer: canvas, interactive: false, color: isSel ? SEL : c,
        weight: isSel ? 3 : on ? 1.5 : 1, opacity: on ? 1 : 0.5, dashArray: '3 4', fillColor: c, fillOpacity: on ? 0.15 : 0.05 }).addTo(g);
    }
    for (const f of openFields()) {
      const isSel = sel?.kind === 'genfield' && sel.id === f.id;
      L.polygon([f.poly.map(ll), ...(f.halen || []).map(h => h.map(ll))], { renderer: canvas, interactive: false, color: isSel ? SEL : FIELD, weight: isSel ? 3 : on ? 1.5 : 1,
        opacity: on ? 0.9 : 0.4, fillColor: FIELD, fillOpacity: on ? 0.12 : 0.03 }).addTo(g);
    }
  });

  // --- Vägar och vatten -------------------------------------------------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('net'), canvas = rend('net'); g.clearLayers();
    if (!ui.layers.net) return;
    const d0 = editor.data!, zoom = ui.zoom, gone = replacedIds(), sel = editor.sel, on = editor.mode === 'vag';
    void zoom;
    for (const f of d0.waters) {
      if (gone.has(f.id) || f.points.length < (f.linje ? 2 : 3)) continue;
      const isSel = sel?.kind === 'gen' && sel.f === f;
      const o = { renderer: canvas, interactive: false, color: isSel ? SEL : WATER, opacity: 0.7 };
      (f.linje ? L.polyline(f.points.map(ll), { ...o, weight: px(2.4) + (isSel ? 3 : 0) })
               : L.polygon(f.points.map(ll), { ...o, weight: isSel ? 3 : 1, fillOpacity: 0.3 })).addTo(g);
    }
    for (const f of d0.roads) {
      if (gone.has(f.id) || f.points.length < 2) continue;
      const [layer, width] = d0.roadStyle[f.klass] || ['gravel01', 4], isSel = sel?.kind === 'gen' && sel.f === f;
      L.polyline(f.points.map(ll), { renderer: canvas, interactive: false, weight: px(width) + (isSel ? 3 : 0), opacity: on ? 0.85 : 0.5,
        color: isSel ? SEL : layer === 'asphalt01' ? '#5b6168' : '#d9c48f' }).addTo(g);
    }
  });
  // Ritade vägar och vatten: en effekt per ritning, så att bara den som ändras ritas om.
  $effect(() => {
    if (!ready) return;
    const g = group('netDrawn'), canvas = rend('netDrawn'); g.clearLayers();
    if (!ui.layers.net) return;
    for (const d of editor.drawings.filter(isNet)) $effect(() => {
      if (!d.points || d.points.length < (isArea(d) ? 3 : 2)) return;
      void ui.zoom;
      const sel = editor.sel, mine = L.layerGroup().addTo(g);
      const isSel = sel?.kind === 'drawing' && sel.d === d, pts = curve(d.points, d.kurva), lls = pts.map(ll);
      if (d.kind === 'väg') {
        const w = d.width || 4, v = d.vagren?.bredd || 0;
        if (isSel) L.polyline(lls, { renderer: canvas, interactive: false, color: SEL, weight: px(w + 2 * v) + 8, opacity: 0.9 }).addTo(mine);
        if (d.dike) for (const side of [1, -1])
          L.polyline(offsetLine(pts, side * (w / 2 + v + d.dike.bredd / 2)).map(ll), { renderer: canvas, interactive: false,
            color: d.dike.torrt ? DRY_DITCH : WATER, weight: Math.max(1, d.dike.bredd * ppm()), opacity: d.dike.torrt ? 0.7 : 0.45,
            dashArray: '6 4' }).addTo(mine);
        if (v > 0) L.polyline(lls, { renderer: canvas, interactive: false, color: VERGE[d.vagren!.typ] || VERGE.grus, weight: px(w + 2 * v) }).addTo(mine);
        L.polyline(lls, { renderer: canvas, interactive: false, color: ROAD[d.type || ''] || '#999', weight: px(w) }).addTo(mine);
      } else if (isWaterLine(d)) {
        if (isSel) L.polyline(lls, { renderer: canvas, interactive: false, color: SEL, weight: px(d.bredd || 2.4) + 8 }).addTo(mine);
        L.polyline(lls, { renderer: canvas, interactive: false, color: d.torrt ? DRY_DITCH : WATER, weight: px(d.bredd || 2.4), opacity: 0.9,
          ...(d.torrt ? { dashArray: '8 5' } : {}) }).addTo(mine);
      } else {
        L.polygon(lls, { renderer: canvas, interactive: false, color: isSel ? SEL : WATER, weight: isSel ? 4 : 1.5, fillColor: WATER, fillOpacity: 0.45 }).addTo(mine);
      }
      return () => { g.removeLayer(mine); };
    });
  });

  // --- Broar där vägar korsar vatten -----------------------------------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('bridges'), canvas = rend('bridges'); g.clearLayers();
    if (!ui.layers.net) return;
    const sel = editor.sel, on = editor.mode === 'vag';
    void JSON.stringify(editor.broar);
    for (const b of allBridges()) {
      const s = shape(b), isSel = sel?.kind === 'bridge' && sel.id === b.id;
      const col = s.typ === 'bro' ? '#8d6e63' : s.typ === 'trumma' ? WATER : '#9e9e9e';
      L.polygon(rect(b).map(ll), { renderer: canvas, interactive: false, color: isSel ? SEL : col, weight: isSel ? 3 : on ? 2 : 1,
        dashArray: s.typ === 'bro' ? undefined : '4 3', fillColor: col, fillOpacity: s.typ === 'bro' ? (on ? 0.75 : 0.5) : 0.15 }).addTo(g);
    }
  });

  // --- Träd -------------------------------------------------------------------------------------
  const treeFill = (st: string) => (CONIFERS.test(st || '') ? '#1f6b2c' : '#6cc04a');
  $effect(() => {
    if (!ready) return;
    const g = group('genTrees'), canvas = rend('genTrees'); g.clearLayers();
    if (!ui.layers.genTrees) return;
    const gone = noTreeTest();
    for (const [x, y, st] of editor.data!.genTrees) {
      if (gone(x, y)) continue;
      L.circle(ll([x, y]), { renderer: canvas, interactive: false, radius: treeRadius(st), weight: 1, color: '#0d2a10', fillColor: treeFill(st), fillOpacity: 0.85 }).addTo(g);
    }
  });
  $effect(() => {
    if (!ready) return;
    const g = group('trees'), canvas = rend('trees'); g.clearLayers();
    if (!ui.layers.trees) return;
    const sel = editor.sel, types = editor.data!.treeTypes;
    for (const d of editor.drawings) {
      const isSel = sel?.kind === 'drawing' && sel.d === d;
      if (d.kind === 'träd' && d.points)
        L.circle(ll(d.points[0]), { renderer: canvas, interactive: false, radius: treeRadius(d.type || ''), color: isSel ? SEL : '#0b3d0b',
          weight: isSel ? 3 : 1.5, fillColor: treeFill(d.type || ''), fillOpacity: 0.9 }).addTo(g);
      else if ((d.kind === 'trädrad' || d.kind === 'plantering') && d.points && d.points.length >= 2) {
        const o = { renderer: canvas, interactive: false, color: isSel ? SEL : '#2e7d32', weight: isSel ? 3 : 1.5, dashArray: '5 4' };
        (d.kind === 'trädrad' ? L.polyline(d.points.map(ll), o) : L.polygon(d.points.map(ll), { ...o, fillOpacity: 0.06 })).addTo(g);
        for (const [x, y, st] of treesOf(d, types))
          L.circle(ll([x, y]), { renderer: canvas, interactive: false, radius: treeRadius(st), weight: 1, color: '#0b3d0b', fillColor: treeFill(st), fillOpacity: 0.9 }).addTo(g);
      }
    }
  });

  // --- Staket och dekorationer (läget Detaljer) --------------------------------------------------
  const FENCE = '#8d5a2b', DECO = '#c2185b';
  $effect(() => {
    if (!ready) return;
    const g = group('detaljer'), canvas = rend('detaljer'); g.clearLayers();
    if (!ui.layers.detaljer) return;
    const sel = editor.sel, on = editor.mode === 'detalj';
    void ui.zoom;
    for (const d of editor.drawings) {
      const isSel = sel?.kind === 'drawing' && sel.d === d;
      if (d.kind === 'staket' && d.points && d.points.length >= 2) {
        if (isSel) L.polyline(d.points.map(ll), { renderer: canvas, interactive: false, color: SEL, weight: 9, opacity: 0.6 }).addTo(g);
        L.polyline(d.points.map(ll), { renderer: canvas, interactive: false, color: FENCE, weight: on ? 3.5 : 2.5 }).addTo(g);
        if (ui.zoom >= 0) for (const [q] of fencePlan(d).joints)        // skarvarna, där stolparna står
          L.circleMarker(ll(q), { renderer: canvas, interactive: false, radius: d.stolpe ? 3 : 2, color: FENCE, weight: 1,
            fillColor: d.stolpe ? FENCE : '#fff', fillOpacity: 1 }).addTo(g);
      } else if (d.kind === 'dekoration' && d.points?.length) {
        const c = decorationCorners(d);
        if (c) L.polygon(c.map(ll), { renderer: canvas, interactive: false, color: isSel ? SEL : DECO, weight: isSel ? 3 : 1.5,
          fillColor: DECO, fillOpacity: on ? 0.55 : 0.35 }).addTo(g);
        L.circleMarker(ll(d.points[0]), { renderer: canvas, interactive: false, radius: 3, color: isSel ? SEL : DECO, weight: 1.5,
          fillColor: '#fff', fillOpacity: 1 }).addTo(g);
      }
    }
  });

  // --- Startgård och fält, maskiner ------------------------------------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('start'), canvas = rend('start'); g.clearLayers();
    if (!ui.layers.start) return;
    const s = editor.start, own = s.falt.length > 0, on = editor.mode === 'start';
    if (on) for (const f of editor.data!.fields) {
      const chosen = own ? s.falt.some(p => inside(p, f.poly)) : !!f.start;
      L.polygon([f.poly.map(ll), ...(f.halen || []).map(h => h.map(ll))], { renderer: canvas, interactive: false, color: chosen ? '#e53935' : '#ffb347', weight: chosen ? 2.5 : 1,
        dashArray: chosen && !own ? '5 4' : undefined, fillColor: '#e53935', fillOpacity: chosen ? 0.35 : 0.04 }).addTo(g);
    }
    if (s.gard) L.polygon(farmCorners(s, ...s.gard).map(ll), { renderer: canvas, interactive: false, color: '#ffd400', weight: 3,
      fillColor: '#ffd400', fillOpacity: on ? 0.25 : 0.08 }).addTo(g);
    void JSON.stringify([s.mottagning, s.mottagning_bredd, s.mottagning_langd, s.mottagning_byggnader]);
    const m = shownMill();                  // spannmålsmottagningen: egen heldragen, byggets streckad
    if (m) {
      L.polygon(millCorners(m).map(ll), { renderer: canvas, interactive: false, color: editor.sel?.kind === 'mill' ? SEL : '#8e24aa',
        weight: m.own ? 3 : 2, dashArray: m.own ? undefined : '6 5', fillColor: '#8e24aa', fillOpacity: on ? 0.2 : 0.05 }).addTo(g);
      const trig = millTriggerPoint();      // lossningsytan: spelets mottagning har ingen byggnad
      if (trig) {
        L.circle(ll(trig), { renderer: canvas, interactive: false, radius: 6, color: '#ff6d00', weight: 2.5, dashArray: '4 3', fill: false }).addTo(g);
        L.circleMarker(ll(trig), { renderer: canvas, interactive: false, radius: 3, color: '#ff6d00', fillOpacity: 1 }).addTo(g);
      }
      const selI = editor.sel?.kind === 'millbuilding' ? editor.sel.i : -1;
      for (const b of millBuildings())      // byggnaderna vid mottagningen
        L.polygon(corners(b).map(ll), { renderer: canvas, interactive: false, color: b.i === selI ? SEL : outsideMill(b) ? '#e53935' : '#3a8dde',
          weight: b.i === selI ? 3 : 1.5, fillColor: '#3a8dde', fillOpacity: on ? 0.45 : 0.25 }).addTo(g);
    }
  });

  // --- Fält-läget: fälten efter gröda, delningar och sammanslagningar --------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('falt'), canvas = rend('falt'); g.clearLayers();
    if (!ui.layers.falt || editor.mode !== 'falt') return;
    const sel = editor.sel, fe = editor.FE;
    void JSON.stringify(fe);
    for (const f of editor.data!.fields) {
      const isSel = sel?.kind === 'field' && sel.f.nr === f.nr;
      L.polygon([f.poly.map(ll), ...(f.halen || []).map(h => h.map(ll))], { renderer: canvas, interactive: false, color: isSel ? SEL : '#4a3018', weight: isSel ? 3 : 1,
        fillColor: FRUIT_COLOR[fruitOf(f)] || '#9e9e9e', fillOpacity: cropOf(f) ? 0.75 : 0.55 }).addTo(g);
    }
    const isEdit = (what: string, i: number) => sel?.kind === 'fieldedit' && sel.what === what && sel.i === i;
    fe.dela.forEach((line, i) => L.polyline(line.map(ll), { renderer: canvas, interactive: false, color: isEdit('dela', i) ? SEL : '#ff6d00',
      weight: isEdit('dela', i) ? 5 : 4, dashArray: '8 6' }).addTo(g));
    fe.sla_ihop.forEach((pts, i) => {
      const c = isEdit('sla_ihop', i) ? SEL : '#7b1fa2';
      L.polyline(pts.map(ll), { renderer: canvas, interactive: false, color: c, weight: 4, dashArray: '2 7' }).addTo(g);
      for (const q of pts) L.circleMarker(ll(q), { renderer: canvas, interactive: false, radius: 5, color: c, fillColor: '#fff', fillOpacity: 1, weight: 2 }).addTo(g);
    });
  });

  // --- Varningar: röda streckade ringar runt byggnader och maskiner ----------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('warn'), canvas = rend('warn'); g.clearLayers();
    if (!ui.layers.warn) return;
    for (const w of currentWarnings())
      L.polygon(w.ring.map(ll), { renderer: canvas, interactive: false, color: '#ff1744', weight: 2.5, dashArray: '3 5', fill: false }).addTo(g);
  });
  $effect(() => {
    if (!ready) return;
    const g = group('vehicles'), canvas = rend('vehicles'); g.clearLayers();
    if (!ui.layers.vehicles) return;
    const d = editor.data!, VE = editor.VE, groupsOf = vehGroups(d, VE), sel = editor.sel;
    const selG = sel?.kind === 'vehicle' ? groupsOf[sel.id] : null;
    for (const v of allVehicles(d, VE)) {
      const info = vehInfo(d, v.file), p = pose(v, VE), inSel = selG !== null && groupsOf[v.id] === selG;
      L.polygon(corners({ x: p.x, y: p.y, w: info.w, l: info.l, rot: p.rot }).map(ll), { renderer: canvas, interactive: false,
        color: inSel ? SEL : '#20304a', weight: sel?.kind === 'vehicle' && sel.id === v.id ? 4 : inSel ? 2.5 : 1.5,
        fillColor: '#e8c33a', fillOpacity: 0.8, dashArray: info.guess ? '4 3' : undefined }).addTo(g);
      const r = (p.rot * Math.PI) / 180, tip: Pt = [p.x + Math.sin(r) * (info.l / 2 + 1.5), p.y - Math.cos(r) * (info.l / 2 + 1.5)];
      L.polyline([ll([p.x, p.y]), ll(tip)], { renderer: canvas, interactive: false, color: '#c62828', weight: 3 }).addTo(g);
    }
  });

  // --- Det som ritas just nu, handtag och Claudes förslag --------------------------------------
  $effect(() => {
    if (!ready) return;
    const g = group('edit'), canvas = rend('edit'); g.clearLayers();
    const c = editor.current, st = editor.stroke, sel = editor.sel, zoom = ui.zoom;
    void zoom;
    if (c?.points?.length) {
      const pts = c.kind === 'yta' || c.kind === 'plantering' ? c.points : curve(c.points, c.kurva);
      (isArea(c) ? L.polygon(pts.map(ll), { renderer: canvas, color: EDIT, dashArray: '4 4', fillOpacity: 0.15, interactive: false })
                 : L.polyline(pts.map(ll), { renderer: canvas, color: EDIT, dashArray: '4 4', interactive: false })).addTo(g);
      for (const p of c.points) L.circleMarker(ll(p), { renderer: canvas, radius: 4, color: EDIT, interactive: false }).addTo(g);
    }
    if (st?.pts.length) {
      const col = st.erase ? '#e53935' : editor.tool === 'lasso' ? SEL : AREA[editor.opts.areaType];
      if (editor.tool === 'pensel') L.polyline(st.pts.map(ll), { renderer: canvas, color: col, weight: 2 * editor.opts.brushRadius * ppm(), opacity: 0.45,
        lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(g);
      else if (editor.tool === 'hojdpensel') L.polyline(st.pts.map(ll), { renderer: canvas, color: st.erase ? '#3b6fd9' : '#8d6e63',
        weight: Math.max(2, editor.opts.heightBrush.bredd * ppm()), opacity: 0.5, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(g);
      else if (editor.tool === 'hojdklon') L.polyline(st.pts.map(ll), { renderer: canvas, color: '#7e57c2',
        weight: Math.max(2, editor.opts.cloneBrush.bredd * ppm()), opacity: 0.5, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(g);
      else L.polygon(st.pts.map(ll), { renderer: canvas, color: col, dashArray: '5 4', fillOpacity: 0.1, interactive: false }).addTo(g);
    }
    if (sel?.kind === 'drawing' && sel.d.points) {
      const d = sel.d, m = editor.mode, P = sel.d.points;
      const editable = (m === 'mala' && d.kind === 'yta') || (m === 'vag' && isNet(d)) || (m === 'trad' && (d.kind === 'trädrad' || d.kind === 'plantering'))
        || (m === 'detalj' && d.kind === 'staket');
      if (editable) {
        const n = P.length, closed = isArea(d);
        if (m !== 'trad') for (let i = 0; i < (closed ? n : n - 1); i++) {
          const a = P[i], b = P[(i + 1) % n];
          L.circleMarker(ll([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]), { renderer: canvas, radius: 4, color: EDIT, fillColor: EDIT, fillOpacity: 0.5, weight: 1, interactive: false }).addTo(g);
        }
        P.forEach((p, i) => L.circleMarker(ll(p), { renderer: canvas, radius: i === sel.pt ? 8 : 6, color: EDIT, fillColor: i === sel.pt ? EDIT : '#fff',
          fillOpacity: 1, weight: 2, interactive: false }).addTo(g));
      }
    }
    for (const part of genParts())                         // det valda från datan: punkterna går att dra direkt
      for (const q of part.pts) L.circleMarker(ll(q), { renderer: canvas, radius: 4.5, color: EDIT, fillColor: '#fff', fillOpacity: 1, weight: 1.5,
        interactive: false }).addTo(g);
    for (const pr of claude.status?.proposals || []) {
      if (!claude.selected.has(pr.id)) continue;
      const o = { renderer: canvas, color: PROP, weight: 2.5, dashArray: '6 4', fillColor: PROP, fillOpacity: 0.15, interactive: false };
      const dd = pr.data;
      if (pr.typ === 'ritning' && dd.points?.length) (isArea(dd) ? L.polygon(dd.points.map(ll), o) : L.polyline(curve(dd.points, dd.kurva).map(ll), o)).addTo(g);
      else if (pr.typ === 'byggnad') L.polygon(corners(dd).map(ll), o).addTo(g);
      else if (pr.typ === 'start') L.polygon(farmCorners({ ...editor.start, ...dd }, ...dd.gard as Pt).map(ll), o).addTo(g);
      else if (pr.typ === 'startfalt') for (const q of dd.falt) L.circleMarker(ll(q), { renderer: canvas, radius: 8, color: PROP, weight: 3, interactive: false }).addTo(g);
      else if (pr.typ === 'bort' && dd.was?.points?.length) L.polygon(dd.was.points.map(ll), { ...o, color: '#e53935' }).addTo(g);
    }
  });

  $effect(() => { if (ready) el.classList.toggle('drawing', editor.tool !== 'valj'); });
</script>

<div class="map" bind:this={el}></div>

<style>
  .map { position: absolute; inset: 0; background: var(--map-bg); isolation: isolate; }
  .map:global(.drawing) { cursor: crosshair; }
</style>
