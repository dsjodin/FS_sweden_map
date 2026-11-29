// Byggeditorns 3D-vy: terrängen med höjderna och marklagren från förhandsvisningen
// (scripts/forhandsvisning.py), spelets egna marktexturer om de finns (speltexturer.py), vatten,
// träd och byggnader. Koordinater som i spelet: x österut, z söderut, y uppåt, origo i kartans mitt.
//
// Det här är ingen kopia av spelets grafik: byggnader och maskiner är enkla lådor med rätt mått,
// träden enkla former med rätt storlek, och gräs och grödor ritas inte. Marken, vägarna, vattnet och
// höjderna kommer däremot från samma uträkning som bygget.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const CONIFERS = /^(spruce|pinus|lodgepole)/;
const MAX_GRID = 1025;                       // högst så många höjdpunkter per sida i terrängnätet
const NEAR_TREES = 350;                      // m från kameran där träden ritas med spelets modeller
const MAX_NEAR = 6000;                       // högst så många träd med riktiga modeller
const MOVE_UPDATE = 80;                      // m kameran ska flytta sig innan träden närmast räknas om

const VERT = `
  varying vec3 vN; varying vec2 vXZ; varying float vDist;
  void main() {
    vN = normal; vXZ = position.xz;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vDist = -mv.z;
    gl_Position = projectionMatrix * mv;
  }`;
const FRAG = `
  precision highp float;
  uniform sampler2D labels; uniform float labelRes; uniform float size;
  uniform sampler2D t0, t1, t2, t3, t4, t5;
  uniform float unit[6]; uniform float useTex[6]; uniform vec3 col[6];
  uniform vec3 sun; uniform vec3 fogColor; uniform float fogFar;
  varying vec3 vN; varying vec2 vXZ; varying float vDist;
  vec3 layerColor(int i, vec2 p) {
    vec3 c = col[5];
    if (i == 0) c = useTex[0] > 0.5 ? texture2D(t0, p / unit[0]).rgb : col[0];
    else if (i == 1) c = useTex[1] > 0.5 ? texture2D(t1, p / unit[1]).rgb : col[1];
    else if (i == 2) c = useTex[2] > 0.5 ? texture2D(t2, p / unit[2]).rgb : col[2];
    else if (i == 3) c = useTex[3] > 0.5 ? texture2D(t3, p / unit[3]).rgb : col[3];
    else if (i == 4) c = useTex[4] > 0.5 ? texture2D(t4, p / unit[4]).rgb : col[4];
    else if (useTex[5] > 0.5) c = texture2D(t5, p / unit[5]).rgb;
    return c;
  }
  int labelAt(vec2 px) {
    vec2 uv = (clamp(px, vec2(0.0), vec2(labelRes - 1.0)) + 0.5) / labelRes;
    return int(texture2D(labels, uv).r * 255.0 + 0.5);
  }
  void main() {
    // Marklagret i de fyra närmaste pixlarna (1 m) blandas, så att kanterna blir mjuka som i spelet.
    vec2 px = (vXZ + size * 0.5) / size * labelRes - 0.5;
    vec2 i0 = floor(px), f = px - i0;
    vec3 c = layerColor(labelAt(i0), vXZ) * (1.0 - f.x) * (1.0 - f.y)
           + layerColor(labelAt(i0 + vec2(1.0, 0.0)), vXZ) * f.x * (1.0 - f.y)
           + layerColor(labelAt(i0 + vec2(0.0, 1.0)), vXZ) * (1.0 - f.x) * f.y
           + layerColor(labelAt(i0 + vec2(1.0, 1.0)), vXZ) * f.x * f.y;
    vec3 n = normalize(vN);
    float light = 0.42 + 0.7 * max(dot(n, normalize(sun)), 0.0);
    vec3 rgb = c * light;
    float fog = clamp(vDist / fogFar, 0.0, 1.0);
    gl_FragColor = vec4(mix(rgb, fogColor, fog * fog), 1.0);
  }`;

export class View3D {
  constructor(el, api) {
    this.el = el; this.api = api; this.visible = false; this.keys = new Set(); this.meta = null;
    this.renderer = new THREE.WebGLRenderer({antialias: true});
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(this.renderer.domElement);
    this.scene = new THREE.Scene();
    this.sky = new THREE.Color(0xbcd3e6);
    this.scene.background = this.sky;
    this.scene.fog = new THREE.Fog(this.sky, 600, 3000);
    this.camera = new THREE.PerspectiveCamera(55, 1, 0.5, 20000);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.maxPolarAngle = Math.PI * 0.49;
    this.controls.enableDamping = true;
    this.sun = new THREE.Vector3(0.5, 0.8, 0.3).normalize();
    const dl = new THREE.DirectionalLight(0xffffff, 1.6); dl.position.copy(this.sun).multiplyScalar(1000);
    this.scene.add(dl, new THREE.HemisphereLight(0xdfefff, 0x5b5a40, 1.0));
    this.groups = {};
    this.models = new Map(); this.loader = new GLTFLoader(); this.modelInfo = {ok: 0, fel: new Set()};
    this.bgen = 0; this.tgen = 0; this.treeCenter = null; this.treeBusy = false; this.treeList = [];
    this.info = document.createElement('div'); this.info.className = 'v3info'; el.appendChild(this.info);
    this.info.innerHTML = `<b>3D</b> · vänster mus vrider, höger flyttar, hjulet zoomar · <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> går,
      <kbd>Q</kbd>/<kbd>E</kbd> ned/upp, <kbd>Shift</kbd> fortare · <span class="v3stat"></span>`;
    addEventListener('resize', () => this.resize());
    addEventListener('keydown', e => { if (this.visible && !/INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) this.keys.add(e.key.toLowerCase()); });
    addEventListener('keyup', e => this.keys.delete(e.key.toLowerCase()));
    this.clock = new THREE.Clock();
  }

  status(text) { this.info.querySelector('.v3stat').textContent = text; }

  resize() {
    const w = this.el.clientWidth, h = this.el.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h); this.camera.aspect = w / h; this.camera.updateProjectionMatrix();
  }

  show(center) {
    this.visible = true; this.el.hidden = false; this.resize();
    if (center && this.meta) this.lookAt(center);
    this.clock.getDelta(); this.loop();
  }

  hide() { this.visible = false; this.el.hidden = true; }

  lookAt([x, y]) {                    // x österut, y norrut (byggeditorns meter)
    const g = this.heightAt(x, y), d = this.camera.position.clone().sub(this.controls.target);
    if (d.length() < 1) d.set(0, 250, 350);
    this.controls.target.set(x, g, -y);
    this.camera.position.copy(this.controls.target).add(d);
  }

  heightAt(x, y) {                     // bilinjärt i höjdnätet, x österut och y norrut
    if (!this.h) return 0;
    const {n, cell, size} = this.grid, c = (x + size / 2) / cell, r = (size / 2 - y) / cell;
    const c0 = Math.max(0, Math.min(n - 2, Math.floor(c))), r0 = Math.max(0, Math.min(n - 2, Math.floor(r)));
    const fc = Math.max(0, Math.min(1, c - c0)), fr = Math.max(0, Math.min(1, r - r0)), H = this.h;
    return H[r0 * n + c0] * (1 - fc) * (1 - fr) + H[r0 * n + c0 + 1] * fc * (1 - fr)
         + H[(r0 + 1) * n + c0] * (1 - fc) * fr + H[(r0 + 1) * n + c0 + 1] * fc * fr;
  }

  async textures(info) {               // spelets marktexturer, annars färgerna från översiktskartan
    if (this.tex) return;
    const loader = new THREE.TextureLoader(), max = this.renderer.capabilities.getMaxAnisotropy();
    const white = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1); white.needsUpdate = true;
    this.tex = await Promise.all(info.layers.map(name => new Promise(res => {
      if (!info.files.includes(name + '_diffuse')) return res(null);
      loader.load('tex/' + name + '_diffuse.png', t => {
        t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = max; t.colorSpace = THREE.SRGBColorSpace; res(t);
      }, undefined, () => res(null));
    })));
    this.texInfo = info;
    this.texWhite = white;
  }

  async load(meta, texInfo) {
    this.meta = meta;
    await this.textures(texInfo);
    const v = '?v=' + meta.version;
    const [buf, labels] = await Promise.all([
      fetch('prev/hojd.bin' + v).then(r => r.arrayBuffer()),
      new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = 'prev/index.png' + v; })]);
    let H = new Float32Array(buf), n = meta.n, cell = meta.cell;
    if (n > MAX_GRID) {                // stora kartor: glesare nät
      const k = Math.ceil((n - 1) / (MAX_GRID - 1)), m = Math.floor((n - 1) / k) + 1, out = new Float32Array(m * m);
      for (let r = 0; r < m; r++) for (let c = 0; c < m; c++) out[r * m + c] = H[r * k * n + c * k];
      H = out; n = m; cell *= k;
    }
    this.h = H; this.grid = {n, cell, size: (n - 1) * cell};
    const first = !this.terrain;
    this.buildTerrain(labels, meta);
    this.buildWater(meta.water);
    this.refreshObjects();
    if (first) {
      const c = this.api.center();
      this.camera.position.set(c[0], this.heightAt(...c) + 350, -c[1] + 450);
      this.lookAt(c);
    }
    this.status(`förhandsvisning ${meta.ms} ms`);
  }

  buildTerrain(labelImg, meta) {
    const {n, size} = this.grid;
    const cv = document.createElement('canvas'); cv.width = labelImg.width; cv.height = labelImg.height;
    const ctx = cv.getContext('2d'); ctx.drawImage(labelImg, 0, 0);
    const px = ctx.getImageData(0, 0, cv.width, cv.height).data, lab = new Uint8Array(cv.width * cv.height);
    for (let i = 0; i < lab.length; i++) lab[i] = px[i * 4];
    const lt = new THREE.DataTexture(lab, cv.width, cv.height, THREE.RedFormat, THREE.UnsignedByteType);
    lt.magFilter = lt.minFilter = THREE.NearestFilter; lt.flipY = false; lt.needsUpdate = true;
    if (!this.terrain || this.terrain.geometry.parameters.widthSegments !== n - 1) {
      if (this.terrain) { this.scene.remove(this.terrain); this.terrain.geometry.dispose(); }
      const g = new THREE.PlaneGeometry(size, size, n - 1, n - 1);
      g.rotateX(-Math.PI / 2);
      const info = this.texInfo, cols = info.layers.map(l => new THREE.Color(...(info.colors[l] || [128, 128, 128]).map(x => x / 255)));
      const uni = {labels: {value: lt}, labelRes: {value: cv.width}, size: {value: meta.size},
        unit: {value: info.layers.map(l => info.unitSize[l] || 2)}, useTex: {value: this.tex.map(t => t ? 1 : 0)},
        col: {value: cols}, sun: {value: this.sun}, fogColor: {value: this.sky}, fogFar: {value: 3500}};
      this.tex.forEach((t, i) => { uni['t' + i] = {value: t || this.texWhite}; });
      this.terrain = new THREE.Mesh(g, new THREE.ShaderMaterial({uniforms: uni, vertexShader: VERT, fragmentShader: FRAG}));
      this.scene.add(this.terrain);
    } else {
      const u = this.terrain.material.uniforms;
      u.labels.value.dispose(); u.labels.value = lt; u.labelRes.value = cv.width;
    }
    const pos = this.terrain.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) pos.setY(i, this.h[i]);
    pos.needsUpdate = true;
    this.terrain.geometry.computeVertexNormals();
    this.terrain.geometry.computeBoundingSphere();
  }

  group(name) {                        // en grupp objekt som byggs om från början
    if (this.groups[name]) {
      this.scene.remove(this.groups[name]);
      this.groups[name].traverse(o => { if (o.geometry && !o.geometry.userData.keep) o.geometry.dispose(); });
    }
    return this.scene.add(this.groups[name] = new THREE.Group()), this.groups[name];
  }

  buildWater(meshes) {
    const g = this.group('water');
    const mat = new THREE.MeshPhongMaterial({color: 0x2f5f78, specular: 0xa8c8dc, shininess: 90, transparent: true, opacity: 0.82});
    for (const [, verts, faces] of meshes || []) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(verts.flatMap(([x, y, z]) => [x, z + 0.03, -y]), 3));
      geo.setIndex(faces.flat()); geo.computeVertexNormals();
      const m = new THREE.Mesh(geo, mat); m.material.side = THREE.DoubleSide; g.add(m);
    }
  }

  refreshObjects() {                   // träd och byggnader ur byggeditorns tillstånd
    if (!this.h) return;
    this.treeList = this.api.trees(); this.treeCenter = null; this.updateTrees();
    this.buildBuildings(this.api.buildings());
  }

  // Spelets och moddarnas modeller (scripts/modeller.py gör om dem till GLB). Varje modell blir en
  // lista med delar (geometri i modellens koordinater och material), som ritas med instansering.
  model(kind, key) {
    const id = kind + ':' + key;
    if (!this.models.has(id)) this.models.set(id, (async () => {
      const url = kind === 'ref' ? 'api/modell?ref=' + encodeURIComponent(key) : 'api/tradmodell?stage=' + encodeURIComponent(key);
      const r = await (await fetch(url)).json();
      if (!r.ok) { this.modelInfo.fel.add(`${key}: ${r.fel}`); return null; }
      const gltf = await this.loader.loadAsync(r.url);
      gltf.scene.updateMatrixWorld(true);
      const parts = [];
      gltf.scene.traverse(o => {
        if (!o.isMesh) return;
        const geo = o.geometry.clone().applyMatrix4(o.matrixWorld);
        geo.userData.keep = true;
        parts.push({geometry: geo, material: o.material});
      });
      this.modelInfo.ok++;
      return parts.length ? parts : null;
    })().catch(e => { this.modelInfo.fel.add(`${key}: ${e.message || e}`); return null; }));
    return this.models.get(id);
  }

  instanced(parts, matrices, group) {
    for (const part of parts) {
      const im = new THREE.InstancedMesh(part.geometry, part.material, matrices.length);
      matrices.forEach((m, i) => im.setMatrixAt(i, m));
      im.castShadow = im.receiveShadow = true;
      group.add(im);
    }
  }

  simpleTrees(list, g) {                // enkla former: långt bort, eller när modellen saknas
    const con = list.filter(t => CONIFERS.test(t[2] || '')), broad = list.filter(t => !CONIFERS.test(t[2] || ''));
    const height = st => { const m = /stage0*(\d+)/.exec(st || ''); return 4 + (m ? +m[1] : 3) * 2.4; };
    const add = (items, geo, color, crownAt) => {
      if (!items.length) return;
      const crown = new THREE.InstancedMesh(geo, new THREE.MeshLambertMaterial({color}), items.length);
      const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.06, 0.09, 1, 5).translate(0, 0.5, 0),
                                            new THREE.MeshLambertMaterial({color: 0x5a4632}), items.length);
      const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
      items.forEach(([x, y, st], i) => {
        const h = height(st), gy = this.heightAt(x, y);
        crown.setMatrixAt(i, m.compose(p.set(x, gy + h * crownAt, -y), q, s.set(h, h, h)));
        trunk.setMatrixAt(i, m.compose(p.set(x, gy, -y), q, s.set(h * 0.3, h, h * 0.3)));   // stammen 0,2–0,4 m tjock
      });
      g.add(crown, trunk);
    };
    add(con, new THREE.ConeGeometry(0.17, 0.82, 7).translate(0, 0.41, 0), 0x234d2a, 0.18);
    add(broad, new THREE.IcosahedronGeometry(0.26, 1).scale(1, 0.9, 1), 0x4f7f34, 0.62);
  }

  async updateTrees() {                 // spelets trädmodeller närmast kameran, enkla former längre bort
    if (this.treeBusy) { this.treePending = true; return; }
    this.treeBusy = true;
    const gen = ++this.tgen, t = this.controls.target, cx = t.x, cy = -t.z;
    this.treeCenter = [cx, cy];
    const d2 = ([x, y]) => (x - cx) ** 2 + (y - cy) ** 2;
    const near = this.treeList.filter(tr => d2(tr) < NEAR_TREES ** 2).sort((a, b) => d2(a) - d2(b)).slice(0, MAX_NEAR);
    const nearSet = new Set(near);
    const stages = [...new Set(near.map(tr => tr[2]).filter(Boolean))];
    const models = Object.fromEntries(await Promise.all(stages.map(async st => [st, await this.model('stage', st)])));
    this.treeBusy = false;
    if (this.treePending) { this.treePending = false; this.updateTrees(); return; }
    if (gen !== this.tgen) return;
    const g = this.group('trees');
    this.simpleTrees(this.treeList.filter(tr => !nearSet.has(tr) || !models[tr[2]]), g);
    const q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), p = new THREE.Vector3(), one = new THREE.Vector3(1, 1, 1);
    for (const st of stages) {
      if (!models[st]) continue;
      const mats = near.filter(tr => tr[2] === st).map(([x, y]) => {
        const turn = ((Math.sin(x * 12.9898 + y * 78.233) * 43758.5453) % 1) * Math.PI * 2;   // fast slumpvridning per träd
        return new THREE.Matrix4().compose(p.set(x, this.heightAt(x, y), -y), q.setFromAxisAngle(up, turn), one);
      });
      this.instanced(models[st], mats, g);
    }
    this.showModelStatus();
  }

  buildBuildings(list) {                // moddarnas byggnader, lådor tills modellen har laddats eller om den saknas
    const gen = ++this.bgen, g = this.group('buildings');
    if (!list.length) return;
    const walls = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0),
                                          new THREE.MeshLambertMaterial({color: 0x9c3b2e}), list.length);
    const roofShape = new THREE.Shape([new THREE.Vector2(-0.5, 0), new THREE.Vector2(0.5, 0), new THREE.Vector2(0, 0.5)]);
    const roofGeo = new THREE.ExtrudeGeometry(roofShape, {depth: 1, bevelEnabled: false}).translate(0, 0, -0.5);
    const roofs = new THREE.InstancedMesh(roofGeo, new THREE.MeshLambertMaterial({color: 0x3b3b3b}), list.length);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
    const place = b => new THREE.Matrix4().compose(new THREE.Vector3(b.x, this.heightAt(b.x, b.y), -b.y),
      new THREE.Quaternion().setFromAxisAngle(up, b.rot * Math.PI / 180), new THREE.Vector3(1, 1, 1));
    list.forEach((b, i) => {
      const gy = this.heightAt(b.x, b.y), wall = Math.max(3, Math.min(8, Math.min(b.w, b.l) * 0.45));
      q.setFromAxisAngle(up, b.rot * Math.PI / 180);
      walls.setMatrixAt(i, m.compose(p.set(b.x, gy, -b.y), q, s.set(b.w, wall, b.l)));
      roofs.setMatrixAt(i, m.compose(p.set(b.x, gy + wall, -b.y), q, s.set(b.w * 1.05, Math.min(b.w, 12) * 0.7, b.l * 1.04)));
    });
    g.add(walls, roofs);
    const byFile = new Map();
    list.forEach((b, i) => { if (b.file) { if (!byFile.has(b.file)) byFile.set(b.file, []); byFile.get(b.file).push(i); } });
    const zero = new THREE.Matrix4().makeScale(0, 0, 0);
    for (const [file, idx] of byFile) {
      this.model('ref', file).then(parts => {
        if (!parts || gen !== this.bgen) return;
        this.instanced(parts, idx.map(i => place(list[i])), g);
        idx.forEach(i => { walls.setMatrixAt(i, zero); roofs.setMatrixAt(i, zero); });
        walls.instanceMatrix.needsUpdate = roofs.instanceMatrix.needsUpdate = true;
        this.showModelStatus();
      });
    }
  }

  showModelStatus() {
    const f = this.modelInfo.fel.size;
    this.status(`förhandsvisning ${this.meta ? this.meta.ms : '?'} ms · ${this.modelInfo.ok} modeller` + (f ? `, ${f} saknas` : ''));
    this.info.title = [...this.modelInfo.fel].slice(0, 20).join('\n');
  }

  move(dt) {                           // gå med WASD, Q/E ned och upp
    const k = this.keys;
    if (!k.size) return;
    const speed = (k.has('shift') ? 120 : 30) * dt, f = new THREE.Vector3();
    this.camera.getWorldDirection(f); f.y = 0; f.normalize();
    const r = new THREE.Vector3(-f.z, 0, f.x), d = new THREE.Vector3();
    if (k.has('w')) d.add(f); if (k.has('s')) d.sub(f); if (k.has('d')) d.add(r); if (k.has('a')) d.sub(r);
    d.multiplyScalar(speed);
    if (k.has('e')) d.y += speed; if (k.has('q')) d.y -= speed;
    this.camera.position.add(d); this.controls.target.add(d);
  }

  loop() {
    if (!this.visible) return;
    requestAnimationFrame(() => this.loop());
    const dt = Math.min(this.clock.getDelta(), 0.1);
    this.move(dt);
    this.controls.update();
    const p = this.camera.position, ground = this.heightAt(p.x, -p.z) + 1.8;
    if (p.y < ground) p.y = ground;     // aldrig under marken
    const t = this.controls.target;
    if (this.h && (!this.treeCenter || Math.hypot(t.x - this.treeCenter[0], -t.z - this.treeCenter[1]) > MOVE_UPDATE)) this.updateTrees();
    this.renderer.render(this.scene, this.camera);
  }
}
