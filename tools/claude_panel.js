// Claude i byggeditorn (scripts/claude_editor.py): en kommandorad på svenska och automatiska
// byggnadsförslag. Claude lägger förslag, som ritas lila och streckade i kartan, och inget ändras
// förrän du godkänner dem. Ett godkännande blir ett steg att ångra.
// Laddas efter huvudskriptet i byggeditor.html och använder dess globala variabler.
let claudeInfo = {available: false, why: ''}, claudeText = '', claudeOpen = true, claudeStatus = null;
let claudeSel = new Set(), claudeSeen = new Set(), claudePoll = null;
const propLayer = L.layerGroup().addTo(map);
const PROP = '#8e44ad';

function claudeState() {                              // det Claude får veta om läget i editorn
  const b = map.getBounds(), sel = selDraw ? `ritning ${drawings.indexOf(selDraw)} (${selDraw.kind} ${selDraw.type || ''})`
    : selFoot ? `byggnad ${selFoot.id}` : selPlace ? `placerad ${selPlace.name}` : '';
  return {drawings, placed, start, view: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(v => Math.round(v)),
          selection: sel};
}
function claudeHtml() {
  if (!claudeInfo.available) return `<details class="claude"><summary>Claude</summary>
    <p class="muted">Inte tillgängligt: ${esc(claudeInfo.why || 'okänt fel')}.</p></details>`;
  const st = claudeStatus || {}, running = !!st.running, props = st.proposals || [];
  return `<details class="claude" id="cdet" ${claudeOpen ? 'open' : ''}><summary>Claude${props.length ? ` · ${props.length} förslag` : ''}${running ? ' · arbetar …' : ''}</summary>
    <textarea id="cq" rows="2" placeholder="Till exempel: allé av ek från vägen till gården, eller granskog på 2 ha norr om fält 14"
      style="width:100%;box-sizing:border-box">${esc(claudeText)}</textarea>
    <div class="row"><button class="primary" id="csend" ${running ? 'disabled' : ''}>Skicka</button>
      <button id="cnew" ${running ? 'disabled' : ''}>Ny konversation</button>
      <button id="cbld" ${running ? 'disabled' : ''} title="Claude väljer moddbyggnad till varje kontur utan byggnad">Föreslå byggnader …</button></div>
    <div id="clog">${claudeLogHtml()}</div><div id="cprops">${claudePropsHtml()}</div></details>`;
}
function claudeLogHtml() {
  const st = claudeStatus;
  if (!st) return '<p class="muted">Claude ser fälten, de verkliga byggnaderna, vägarna, vattnet, katalogen och dina ritningar, '
    + 'aldrig ortofotot. Enter skickar, Shift+Enter ger ny rad.</p>';
  return `<pre style="max-height:140px">${esc((st.log || []).slice(-12).join('\n'))}</pre>`
    + (st.error ? `<p style="color:#c62828">${esc(st.error)}</p>` : '')
    + (st.usage ? `<p class="muted">${st.usage.input + st.usage.cache_read} in, ${st.usage.output} ut token i konversationen,
       ungefär ${st.usd} USD.</p>` : '');
}
function claudePropsHtml() {
  const props = (claudeStatus && claudeStatus.proposals) || [];
  if (!props.length) return '';
  return `<h2>Förslag</h2>${props.map(p => `<label class="row" style="margin:4px 0" data-cp="${p.id}">
      <input type="checkbox" data-cid="${p.id}" ${claudeSel.has(p.id) ? 'checked' : ''}> <span>${esc(p.text)}</span></label>`).join('')}
    <div class="row"><button class="primary" id="cok">Godkänn valda</button><button id="cno">Avvisa alla</button></div>`;
}
function bindClaude() {
  const q = document.getElementById('cq');
  const det = document.getElementById('cdet');
  if (det) det.ontoggle = () => { claudeOpen = det.open; };
  if (!q) return;
  q.oninput = () => { claudeText = q.value; };
  q.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); claudeSend(); } };
  document.getElementById('csend').onclick = claudeSend;
  document.getElementById('cnew').onclick = async () => {
    await fetch('api/claude/ny', {method: 'POST', body: '{}'}); claudeStatus = null; claudeSel.clear(); drawProposals(); panel();
  };
  document.getElementById('cbld').onclick = claudeBuildings;
  bindProps();
}
function bindProps() {
  side.querySelectorAll('[data-cid]').forEach(el => el.onchange = () => {
    const id = +el.dataset.cid; if (el.checked) claudeSel.add(id); else claudeSel.delete(id); drawProposals();
  });
  side.querySelectorAll('[data-cp] span').forEach(el => el.onclick = e => {   // klick på texten: visa förslaget
    e.preventDefault(); const p = claudeStatus.proposals.find(x => x.id === +el.parentNode.dataset.cp); if (p) zoomTo(p);
  });
  const ok = document.getElementById('cok'), no = document.getElementById('cno');
  if (ok) ok.onclick = claudeAccept;
  if (no) no.onclick = () => claudeDrop(claudeStatus.proposals.map(p => p.id));
}
function showClaude() {                               // uppdatera bara Claude-delen, inte hela panelen
  const log = document.getElementById('clog'), props = document.getElementById('cprops');
  if (!log) { panel(); return; }
  log.innerHTML = claudeLogHtml(); props.innerHTML = claudePropsHtml(); bindProps();
  const sum = document.querySelector('#cdet summary'), st = claudeStatus || {}, n = (st.proposals || []).length;
  if (sum) sum.textContent = 'Claude' + (n ? ` · ${n} förslag` : '') + (st.running ? ' · arbetar …' : '');
  ['csend', 'cnew', 'cbld'].forEach(id => { const b = document.getElementById(id); if (b) b.disabled = !!st.running; });
}
async function claudePost(path, body) {
  const r = await fetch(path, {method: 'POST', body: JSON.stringify(body)}), j = await r.json();
  if (!r.ok) throw new Error(j.error || r.status);
  return j;
}
async function claudeSend() {
  const text = claudeText.trim();
  if (!text) return;
  try { await claudePost('api/claude', {text, state: claudeState()}); } catch (e) { note('Claude: ' + e.message); return; }
  claudeText = ''; const q = document.getElementById('cq'); if (q) q.value = '';
  claudeFollow();
}
async function claudeBuildings() {
  let est;
  try { est = await claudePost('api/claude/byggnader', {uppskatta: true, state: claudeState(), mod: modFilter}); }
  catch (e) { note('Claude: ' + e.message); return; }
  if (!est.konturer) { note('Alla konturer har redan en byggnad.'); return; }
  if (!confirm(`Claude väljer byggnad till ${est.konturer} konturer utan byggnad${modFilter ? ' (bara ' + modFilter + ')' : ''}, i ${est.omgangar} `
               + `omgångar. Det kostar ungefär ${est.usd} USD. Köra?`)) return;
  try { await claudePost('api/claude/byggnader', {state: claudeState(), mod: modFilter}); } catch (e) { note('Claude: ' + e.message); return; }
  claudeFollow();
}
function claudeFollow() {                             // läs läget tills Claude är klar
  clearTimeout(claudePoll);
  const tick = async () => {
    try { claudeStatus = await (await fetch('api/claude')).json(); } catch (e) { claudePoll = setTimeout(tick, 3000); return; }
    for (const p of claudeStatus.proposals) if (!claudeSeen.has(p.id)) { claudeSeen.add(p.id); claudeSel.add(p.id); }   // nya förslag är valda
    showClaude(); drawProposals();
    if (claudeStatus.running) claudePoll = setTimeout(tick, 1500);
  };
  claudeStatus = Object.assign(claudeStatus || {}, {running: true}); showClaude(); tick();
}
function propShapes(p) {                              // [Leaflet-lager] för ett förslag
  const o = {color: PROP, weight: 2.5, dashArray: '6 4', fillColor: PROP, fillOpacity: 0.15, interactive: false};
  const d = p.data, pts = d.points ? d.points.map(q => ll(...q)) : [];
  if (p.typ === 'ritning') {
    const out = [];
    if (d.kind === 'yta' || d.kind === 'plantering' || (d.kind === 'vatten' && !isWaterLine(d))) out.push(L.polygon(pts, o));
    else if (d.kind === 'väg' || d.kind === 'vatten') out.push(L.polyline(curve(d.points, d.kurva).map(q => ll(...q)),
      {...o, weight: Math.max(3, (+d.width || +d.bredd || 3) * ppm())}));
    else out.push(L.polyline(pts, o));
    if (d.kind === 'trädrad' || d.kind === 'plantering')
      for (const [x, y, st] of treesOf(d)) out.push(L.circle(ll(x, y), {renderer: canvas, radius: genRadius(st), color: PROP, weight: 1,
                                                                         fillColor: PROP, fillOpacity: 0.5, interactive: false}));
    return out;
  }
  if (p.typ === 'byggnad') return [L.polygon(corners(d), o)];
  if (p.typ === 'bort') return [(d.was.points || []).length >= 3 ? L.polygon(d.was.points.map(q => ll(...q)), {...o, color: '#e53935'})
                                                                 : L.polyline((d.was.points || []).map(q => ll(...q)), {...o, color: '#e53935'})];
  if (p.typ === 'start') {
    const s0 = start; start = {...start, ...d}; const c = farmCorners(...d.gard); start = s0;
    return [L.polygon(c, o)];
  }
  if (p.typ === 'startfalt') return d.falt.map(q => L.circleMarker(ll(...q), {radius: 8, color: PROP, weight: 3, interactive: false}));
  return [];
}
function drawProposals() {
  propLayer.clearLayers();
  for (const p of (claudeStatus && claudeStatus.proposals) || []) {
    if (!claudeSel.has(p.id)) continue;
    for (const s of propShapes(p)) s.addTo(propLayer);
  }
}
function zoomTo(p) {
  const shapes = propShapes(p), g = L.featureGroup(shapes);
  if (shapes.length) map.fitBounds(g.getBounds().pad(0.6), {maxZoom: 2});
}
async function claudeAccept() {
  const props = claudeStatus.proposals.filter(p => claudeSel.has(p.id));
  for (const p of props) {
    const d = JSON.parse(JSON.stringify(p.data));
    if (p.typ === 'ritning') drawings.push(d);
    else if (p.typ === 'byggnad') { if (typeof d.ref === 'number') placed = placed.filter(x => x.ref !== d.ref); placed.push(d); }
    else if (p.typ === 'bort') { const w = JSON.stringify(d.was); drawings = drawings.filter(x => JSON.stringify(x) !== w); }
    else if (p.typ === 'start') Object.assign(start, d);
    else if (p.typ === 'startfalt') start.falt = d.falt;
  }
  save(); saveDrawings(); saveStart();                // hela godkännandet blir ett steg att ångra
  draw(); drawGenerated(); note(`${props.length} förslag godkända.`);
  await claudeDrop(props.map(p => p.id));             // de som inte var valda ligger kvar
}
async function claudeDrop(ids) {
  try { await claudePost('api/claude/rensa', {ids}); } catch (e) { /* listan rensas ändå här */ }
  claudeStatus.proposals = claudeStatus.proposals.filter(p => !ids.includes(p.id));
  ids.forEach(id => claudeSel.delete(id));
  drawProposals(); showClaude();
}
fetch('api/claude').then(r => r.json()).then(j => {
  claudeInfo = j; if (j.proposals && j.proposals.length) { claudeStatus = j; j.proposals.forEach(p => claudeSel.add(p.id)); }
  if (D) { panel(); drawProposals(); }
  if (j.running) claudeFollow();
}).catch(() => {});
