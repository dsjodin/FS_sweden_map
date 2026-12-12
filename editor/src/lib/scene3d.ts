// 3D-vyn: terrängen med höjderna och marklagren från förhandsvisningen (scripts/forhandsvisning.py),
// spelets marktexturer om de finns (speltexturer.py), vatten, träd, byggnader och maskiner.
// Koordinater som i spelet: x österut, z söderut, y uppåt, origo i kartans mitt. Utåt (api och
// händelser) används editorns meter: x österut, y norrut.
//
// Byggnaderna och träden är spelets och moddarnas egna modeller (scripts/modeller.py). Ljuset och gräset
// är three.js egna, inte spelets, och grödor visas inte. Den här filen vet inget om editorns tillstånd:
// View3D.svelte ger den objekten och tar emot mushändelserna.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { treeTurn } from './geo';
import type { GrassKind, PreviewMeta, Pt, TextureInfo } from './types';

const CONIFERS = /^(spruce|pinus|lodgepole)/;
const MAX_GRID = 1025;                       // högst så många höjdpunkter per sida i terrängnätet
const NEAR_TREES = 200;                      // m från kameran där träden ritas med spelets modeller
const MAX_NEAR = 1500;                       // högst så många träd med riktiga modeller
const ZOOM_SPEED = 3;                        // cirka 15 % av avståndet per hack på hjulet (OrbitControls: 5 %)
const MOVE_UPDATE = 80;                      // m kameran ska flytta sig innan träden närmast räknas om
const DETAIL = 300;                          // m: sidan på rutan med spelets fulla höjdupplösning runt kameran (2 m)
const DETAIL_FINE = 200;                     // m: samma med 1 m mellan höjdpunkterna (ungefär lika många hörn)
const GRASS_R = 60;                          // m: gräs ritas så här långt från kameran
const GRASS_STEP = 0.6;                      // m mellan grästuvorna
const GRASS_VIEW = 180;                      // m: gräset ritas bara när kameran är så här nära marken

const TEX_SIZE = 512;                         // px per sida för marktexturerna i 3D-vyn (spelets är upp till 1024)
/** Shaderns deklarationer för n marklager. Texturerna ligger i två texturarrayer (färg och normal), ett lager
 *  per marklager, så att antalet marklager inte begränsas av hur många texturer en shader får läsa. */
const splatDecl = (n: number) => `
  precision highp sampler2DArray;
  uniform sampler2D labels; uniform float labelRes; uniform vec3 labelRect;   // marklagerbildens ruta: (x0, z0, sida)
  uniform sampler2DArray texArr, nrmArr;
  uniform float unit[${n}]; uniform float useTex[${n}]; uniform float useNrm[${n}]; uniform vec3 col[${n}];
  uniform vec4 hole;                          // rutan där det täta nätet ligger: (x0, z0, x1, z1), tom om x0 > x1
  varying vec2 vXZ; varying vec3 vWN;
  vec3 splatN;
  vec3 layerColor(int i, vec2 p) {
    i = clamp(i, 0, ${n - 1});
    return useTex[i] > 0.5 ? texture(texArr, vec3(p / unit[i], float(i))).rgb : col[i];
  }
  vec3 layerNormal(int i, vec2 p) {           // tangentrummets normal (x, y i texturen, z ut ur ytan)
    i = clamp(i, 0, ${n - 1});
    vec3 c = useNrm[i] > 0.5 ? texture(nrmArr, vec3(p / unit[i], float(i))).rgb : vec3(0.5, 0.5, 1.0);
    return c * 2.0 - 1.0;
  }
  int labelAt(vec2 px) {
    vec2 uv = (clamp(px, vec2(0.0), vec2(labelRes - 1.0)) + 0.5) / labelRes;
    return int(texture2D(labels, uv).r * 255.0 + 0.5);
  }
`;
const SPLAT_MAIN = `
  if (hole.x < hole.z && vXZ.x > hole.x && vXZ.x < hole.z && vXZ.y > hole.y && vXZ.y < hole.w) discard;
  vec2 lp = (vXZ - labelRect.xy) / labelRect.z * labelRes - 0.5;
  vec2 i0 = floor(lp), f = lp - i0;
  int a = labelAt(i0), b = labelAt(i0 + vec2(1.0, 0.0)), c = labelAt(i0 + vec2(0.0, 1.0)), d = labelAt(i0 + vec2(1.0, 1.0));
  float wa = (1.0 - f.x) * (1.0 - f.y), wb = f.x * (1.0 - f.y), wc = (1.0 - f.x) * f.y, wd = f.x * f.y;
  diffuseColor.rgb *= layerColor(a, vXZ) * wa + layerColor(b, vXZ) * wb + layerColor(c, vXZ) * wc + layerColor(d, vXZ) * wd;
  vec3 tn = layerNormal(a, vXZ) * wa + layerNormal(b, vXZ) * wb + layerNormal(c, vXZ) * wc + layerNormal(d, vXZ) * wd;
  vec3 N = normalize(vWN), T = normalize(vec3(1.0, 0.0, 0.0) - N * N.x), B = cross(T, N);
  splatN = normalize(T * tn.x + B * tn.y + N * max(tn.z, 0.2));
`;

/** Grässtrån som genomskinlig bild, ritad på en canvas. Hela bilden har gräsets färg, även där den
 *  är genomskinlig, så att kanterna inte blir svarta när den skalas ned (mipmappning). */
function grassTexture(): THREE.Texture {
  const cv = document.createElement('canvas'); cv.width = 128; cv.height = 128;
  const g = cv.getContext('2d')!;
  g.fillStyle = 'rgb(225,232,210)'; g.fillRect(0, 0, 128, 128);
  const img = g.getImageData(0, 0, 128, 128);
  for (let i = 3; i < img.data.length; i += 4) img.data[i] = 0;        // samma färg, helt genomskinlig
  g.putImageData(img, 0, 0);
  for (let i = 0; i < 90; i++) {
    const x = 4 + Math.random() * 120, h = 40 + Math.random() * 85, lean = (Math.random() - 0.5) * 36;
    const k = 0.8 + Math.random() * 0.25;          // ljust och neutralt: färgen kommer från markens grästextur
    g.strokeStyle = `rgb(${(235 * k) | 0},${(242 * k) | 0},${(220 * k) | 0})`; g.lineWidth = 2 + Math.random() * 2.5;
    g.lineCap = 'round';
    g.beginPath(); g.moveTo(x, 128); g.quadraticCurveTo(x + lean * 0.3, 128 - h * 0.6, x + lean, 128 - h); g.stroke();
  }
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.premultiplyAlpha = false; return t;
}

/** Gräsets zoner (samma som bygget, build_map.paint_vegetation): standard för öppen mark och tomter,
 *  slaget och örter från vägkanten, örter längs åkerkanterna och ritade ytor med egen höjd. */
export interface GrassZones {
  mark: GrassKind; tomt: GrassKind; slaget: number; vagren: number; akerren: number;
  lawns: Pt[][]; fields: Pt[][]; areas: { pts: Pt[]; kind: GrassKind }[];
}
/** Brornas färger per material (broar.MATERIALS). */
const BRIDGE_COLORS: Record<string, number> = { betong: 0x9e9e99, sten: 0x857f75, mur: 0x8c7366, tra: 0x6b4d30, stal: 0x5a5e66, plat: 0x8f9399, inne: 0x383836, morker: 0x050505 };
/** Tuvans höjd i meter per gräshöjd (0 = inga tuvor, bara marken). */
const GRASS_HEIGHT: Record<GrassKind, number> = { klippt: 0, kort: 0.13, mellan: 0.32, högt: 0.6, örter: 0.55 };

/** Polygoner i ett rutnät: ger den sista (i ordning) som innehåller punkten, eller -1. */
function polyIndex(polys: Pt[][]): (x: number, y: number) => number {
  const CELL = 25, grid = new Map<string, number[]>();
  const bbs = polys.map(pts => { let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
    for (const [x, y] of pts) { a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); } return [a, b, c, d]; });
  polys.forEach((_, k) => { const [a, b, c, d] = bbs[k];
    for (let i = Math.floor(a / CELL); i <= Math.floor(c / CELL); i++) for (let j = Math.floor(b / CELL); j <= Math.floor(d / CELL); j++) {
      const key = i + ',' + j; (grid.get(key) || grid.set(key, []).get(key)!).push(k); } });
  const inside = (x: number, y: number, P: Pt[]) => { let c = false;
    for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
      const [xi, yi] = P[i], [xj, yj] = P[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c; }
    return c; };
  return (x, y) => { let hit = -1;
    for (const k of grid.get(Math.floor(x / CELL) + ',' + Math.floor(y / CELL)) || []) {
      const [a, b, c, d] = bbs[k];
      if (k > hit && x >= a && x <= c && y >= b && y <= d && inside(x, y, polys[k])) hit = k; }
    return hit; };
}

/** Linjesträckor nära (cx, cy) i ett rutnät: ger avståndet till närmaste sträcka minus dess halva
 *  bredd, eller Infinity längre bort än reach. */
function segIndex(lines: { pts: Pt[]; half: number; closed?: boolean }[], cx: number, cy: number, r: number, reach: number) {
  const CELL = 10, grid = new Map<string, [number, number, number, number, number][]>();
  for (const ln of lines) {
    const P = ln.closed ? [...ln.pts, ln.pts[0]] : ln.pts, m = ln.half + reach;
    for (let i = 0; i < P.length - 1; i++) {
      const [x0, y0] = P[i], [x1, y1] = P[i + 1];
      if (Math.max(x0, x1) < cx - r - m || Math.min(x0, x1) > cx + r + m || Math.max(y0, y1) < cy - r - m || Math.min(y0, y1) > cy + r + m) continue;
      for (let a = Math.floor((Math.min(x0, x1) - m) / CELL); a <= Math.floor((Math.max(x0, x1) + m) / CELL); a++)
        for (let b = Math.floor((Math.min(y0, y1) - m) / CELL); b <= Math.floor((Math.max(y0, y1) + m) / CELL); b++) {
          const k = a + ',' + b; (grid.get(k) || grid.set(k, []).get(k)!).push([x0, y0, x1, y1, ln.half]);
        }
    }
  }
  return (x: number, y: number) => {
    let best = Infinity;
    for (const [x0, y0, x1, y1, half] of grid.get(Math.floor(x / CELL) + ',' + Math.floor(y / CELL)) || []) {
      const dx = x1 - x0, dy = y1 - y0, L = dx * dx + dy * dy || 1, u = Math.max(0, Math.min(1, ((x - x0) * dx + (y - y0) * dy) / L));
      best = Math.min(best, Math.hypot(x - x0 - u * dx, y - y0 - u * dy) - half);
    }
    return best;
  };
}

export interface Building3D {
  x: number; y: number; rot: number; w: number; l: number; file?: string; scale?: [number, number, number];
  colors?: Record<string, string>;      // miljöbyggnadens egna färger per material (farger.py)
  /** Staketets sektion eller stolpe, eller en dekoration (detaljer.ts): som detaljer.add_to_i3d i bygget,
   *  flytt · vridning(y) · lutning(z, ur markens höjd i ends) · alfa(y) · skala · (−mitt). size: modellens mått
   *  (x, y, z) för lådan tills modellen har laddats. */
  detail?: { mitt: [number, number]; alfa: number; ends: [Pt, Pt] | null; lyft: number; size: [number, number, number] };
}
export interface Vehicle3D { x: number; y: number; rot: number; w: number; l: number; file?: string }
/** Färgvalet som en fast sträng (sorterat), för cachen och servern: '' utan färger. */
function colorKey(colors?: Record<string, string>): string {
  const keys = Object.keys(colors || {}).sort();
  return keys.length ? JSON.stringify(Object.fromEntries(keys.map(k => [k, colors![k].toLowerCase()]))) : '';
}

/** Rutan [väst, syd, öst, nord] (kartans meter) där höjderna a och b (n × n, cell m) skiljer sig, eller null. */
export function changedBox(a: Float32Array, b: Float32Array, n: number, cell: number): [number, number, number, number] | null {
  let r0 = n, r1 = -1, c0 = n, c1 = -1;
  for (let r = 0; r < n; r++) {
    const o = r * n;
    for (let c = 0; c < n; c++) if (a[o + c] !== b[o + c]) {
      if (r < r0) r0 = r; if (r > r1) r1 = r; if (c < c0) c0 = c; if (c > c1) c1 = c;
    }
  }
  if (r1 < 0) return null;
  const half = ((n - 1) * cell) / 2;
  return [c0 * cell - half - cell, half - (r1 + 1) * cell, (c1 + 1) * cell - half, half - r0 * cell + cell];
}

export type Tree3D = [number, number, string, number?];      // x, y, storlek, vridning (grader)
export interface Line3D { pts: Pt[]; color: number; closed?: boolean }
/** Det täta nätets marklager med full upplösning (prev/ruta): textur, upplösning och ruta som uniforms. */
interface DetailLabels {
  tex: { value: THREE.DataTexture }; res: { value: number }; rect: { value: THREE.Vector3 };
  data: Uint8Array; x0: number; y0: number; side: number;
}
const OVERLAY_LIFT = 0.35;                 // m över marken för det som ritas
export interface Overlay3D { lines: Line3D[]; points: { p: Pt; color: number }[] }

/** Mushändelserna i kartans meter. p är punkten på marken, at punkten under en modell om en träffades. */
export interface Pointer3D { p: Pt; at: Pt | null; tol: number; e: PointerEvent | MouseEvent }
export interface Handlers3D {
  down(ev: Pointer3D): boolean;               // true: redigeringen tog händelsen (dra), kameran ska inte vridas
  move(ev: Pointer3D): void;
  up(ev: Pointer3D): void;
  click(ev: Pointer3D): void;
  dblclick(ev: Pointer3D): void;
  contextmenu(ev: Pointer3D): void;
  hover(ev: Pointer3D): void;
}

type Part = { geometry: THREE.BufferGeometry; material: THREE.Material | THREE.Material[] };
interface Detail { h: Float32Array; n: number; cell: number; x0: number; y0: number }

export class Scene3D {
  el: HTMLElement;
  visible = false;
  meta: PreviewMeta | null = null;
  status: (text: string, title?: string) => void = () => {};
  private on: Handlers3D;
  renderer: THREE.WebGLRenderer;
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(55, 1, 0.5, 20000);
  controls: OrbitControls;
  private sky = new THREE.Color(0xbcd3e6);
  private sun = new THREE.Vector3(0.45, 0.7, 0.35).normalize();
  private sunLight: THREE.DirectionalLight;
  private h: Float32Array | null = null;
  private grid = { n: 0, cell: 1, size: 0 };
  private detailSide = DETAIL;                 // m, DETAIL eller DETAIL_FINE efter höjdkartans avstånd
  private detail: Detail | null = null;
  private detailLabels: DetailLabels | null = null;
  private detailAt: Pt | null = null;
  private detailBusy = false;
  private detailMesh: THREE.Mesh<THREE.PlaneGeometry, THREE.Material> | null = null;
  private grassAt: Pt | null = null;
  private grassNear = false;
  private grassTex = grassTexture();
  private grassGeo: THREE.BufferGeometry | null = null;
  private grassMat: THREE.Material | null = null;
  private groups: Record<string, THREE.Group> = {};
  private models = new Map<string, Promise<Part[] | null>>();
  private modelReady = new Map<string, Part[] | null>();   // modeller som har kommit (eller saknas: null)
  private loader = new GLTFLoader();
  private modelInfo = { ok: 0, fel: new Set<string>(), asked: 0, done: 0 };
  private bgen = 0; private tgen = 0; private vgen = 0;
  private treeCenter: Pt | null = null; private treeBusy = false; private treePending = false;
  private treeList: Tree3D[] = [];
  /** De enkla träden (alla träd), byggda en gång per trädlista: instans per träd i barr- eller lövformen. */
  private far: { meshes: THREE.InstancedMesh[][]; kind: Uint8Array; slot: Int32Array } | null = null;
  private hidden = new Set<number>();          // träd som ritas med spelets modell: deras enkla form är dold
  /** Tider i ms för 3D-vyns delar (senaste öppning eller uppdatering), för statusraden. */
  timings: Record<string, number> = {};
  onTimings: (t: Record<string, number>) => void = () => {};
  private modelT0 = 0; private modelNew = 0;
  private buildings: Building3D[] = [];
  private vehicles: Vehicle3D[] = [];
  private overlay: Overlay3D = { lines: [], points: [] };
  private overlayLive: Overlay3D = { lines: [], points: [] };
  /** Varje linje i overlay och overlayLive med sin utsträckning, så att bara de som når en ändrad ruta draperas om. */
  private overlayObjs: { line: THREE.Line; l: Line3D; bb: [number, number, number, number] }[][] = [[], []];
  /** Flyttar byggnaderna och maskinerna inom en ruta till marken där, utan att bygga om dem (placeIn). */
  private movers: { buildings?: (inside: (x: number, y: number) => boolean) => boolean;
                    vehicles?: (inside: (x: number, y: number) => boolean) => boolean } = {};
  private roads: { pts: Pt[]; half: number }[] = [];
  private grassColor: THREE.Color | null = null;
  private zones: GrassZones = { mark: 'kort', tomt: 'klippt', slaget: 1.5, vagren: 4, akerren: 2, lawns: [], fields: [], areas: [] };
  private terrain: THREE.Mesh<THREE.PlaneGeometry, THREE.Material> | null = null;
  private hole = new THREE.Vector4(1, 0, 0, 0);
  private labels: { data: Uint8Array; res: number } | null = null;
  private labelUniform: { value: THREE.DataTexture } | null = null;
  private labelResUniform = { value: 1 };
  private texArr: THREE.DataArrayTexture | null = null;
  private nrmArr: THREE.DataArrayTexture | null = null;
  private useTex: number[] = [];
  private useNrm: number[] = [];
  private grassImg: HTMLImageElement | null = null;
  private texInfo: TextureInfo | null = null;
  private clock = new THREE.Clock();
  private cubeRenderer: THREE.WebGLRenderer | null = null;
  private cubeScene = new THREE.Scene();
  private cubeCam = new THREE.PerspectiveCamera(30, 1, 0.1, 20);
  private cube: THREE.Mesh | null = null;
  private ro: ResizeObserver;
  private frame = 0;
  /** Scenen ritas bara om när något har ändrats (kameran, objekten, överlägget), inte varje bildruta. */
  private dirty = true;
  private lastCam = '';
  /** Träffa byggnader, träd och maskiner med musen (bara i lägen där de går att flytta). */
  pickModels = true;
  invalidate() { this.dirty = true; }

  constructor(el: HTMLElement, cubeEl: HTMLCanvasElement, on: Handlers3D) {
    this.el = el; this.on = on;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping; this.renderer.toneMappingExposure = 1.1;
    this.renderer.shadowMap.enabled = true; this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.domElement.style.display = 'block';
    el.prepend(this.renderer.domElement);
    this.scene.background = this.sky;
    this.scene.fog = new THREE.Fog(this.sky, 600, 3000);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    // Styrning som i Fusion 360: vänster vrider runt punkten mitt i vyn, scrollhjulet nedtryckt ändrar
    // höjden (se setupEditing), höger flyttar längs marken, hjulet zoomar mot muspekaren.
    Object.assign(this.controls, { maxPolarAngle: Math.PI * 0.499, enableDamping: false, screenSpacePanning: false,
                                   zoomToCursor: true, minDistance: 3, maxDistance: 6000, rotateSpeed: 0.8, zoomSpeed: ZOOM_SPEED });
    // Shift + hjul: fin zoom (lyssnaren före OrbitControls sätter hastigheten för just det hacket)
    this.renderer.domElement.addEventListener('wheel', e => { this.controls.zoomSpeed = e.shiftKey ? ZOOM_SPEED / 5 : ZOOM_SPEED; },
                                              { capture: true, passive: true });
    this.controls.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: null as unknown as THREE.MOUSE, RIGHT: THREE.MOUSE.PAN };
    const dl = this.sunLight = new THREE.DirectionalLight(0xfff4e0, 2.4);
    dl.castShadow = true; dl.shadow.mapSize.set(2048, 2048); dl.shadow.bias = -0.0004; dl.shadow.normalBias = 0.6;
    Object.assign(dl.shadow.camera, { left: -220, right: 220, top: 220, bottom: -220, near: 1, far: 2000 });
    this.scene.add(dl, dl.target, new THREE.HemisphereLight(0xcfe3ff, 0x4a4630, 1.1));
    this.camera.position.set(0, 350, 450);
    this.setupEditing();
    this.setupCube(cubeEl);
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(el);
  }

  dispose() {
    this.visible = false; cancelAnimationFrame(this.frame); this.ro.disconnect();
    this.controls.dispose(); this.renderer.dispose(); this.cubeRenderer?.dispose();
  }

  resize() {
    const w = this.el.clientWidth, h = this.el.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h); this.camera.aspect = w / h; this.camera.updateProjectionMatrix();
    this.dirty = true;
  }

  show() { if (this.visible) return; this.visible = true; this.dirty = true; this.resize(); this.clock.getDelta(); this.loop(); }
  hide() { this.visible = false; cancelAnimationFrame(this.frame); }
  get ready() { return !!this.h; }

  /** Punkten mitt i vyn (vridpunkten), i kartans meter. */
  center(): Pt { const t = this.controls.target; return [t.x, -t.z]; }

  /** Ungefär den synliga delen av kartan: [väst, syd, öst, nord]. */
  bounds(): [number, number, number, number] {
    const [x, y] = this.center(), r = this.camera.position.distanceTo(this.controls.target) * Math.tan((this.camera.fov * Math.PI) / 360) * 1.4;
    return [x - r * this.camera.aspect, y - r, x + r * this.camera.aspect, y + r];
  }

  /** Skärmpunkten (clientX, clientY) för en punkt på marken, för tester. */
  toScreen([x, y]: Pt): [number, number] {
    const v = new THREE.Vector3(x, this.heightAt(x, y), -y).project(this.camera), r = this.renderer.domElement.getBoundingClientRect();
    return [r.left + ((v.x + 1) / 2) * r.width, r.top + ((1 - v.y) / 2) * r.height];
  }

  lookAt([x, y]: Pt) {
    const g = this.heightAt(x, y), d = this.camera.position.clone().sub(this.controls.target);
    if (d.length() < 1) d.set(0, 250, 350);
    this.controls.target.set(x, g, -y);
    this.camera.position.copy(this.controls.target).add(d);
  }

  heightAt(x: number, y: number): number {
    const d = this.detail;
    if (d) {                            // spelets fulla upplösning nära kameran
      const c = (x - d.x0) / d.cell, r = (d.y0 - y) / d.cell;
      if (c >= 0 && r >= 0 && c <= d.n - 1 && r <= d.n - 1) {
        const c0 = Math.min(d.n - 2, Math.floor(c)), r0 = Math.min(d.n - 2, Math.floor(r)), fc = c - c0, fr = r - r0, H = d.h;
        return H[r0 * d.n + c0] * (1 - fc) * (1 - fr) + H[r0 * d.n + c0 + 1] * fc * (1 - fr)
             + H[(r0 + 1) * d.n + c0] * (1 - fc) * fr + H[(r0 + 1) * d.n + c0 + 1] * fc * fr;
      }
    }
    if (!this.h) return 0;
    const { n, cell, size } = this.grid, c = (x + size / 2) / cell, r = (size / 2 - y) / cell;
    const c0 = Math.max(0, Math.min(n - 2, Math.floor(c))), r0 = Math.max(0, Math.min(n - 2, Math.floor(r)));
    const fc = Math.max(0, Math.min(1, c - c0)), fr = Math.max(0, Math.min(1, r - r0)), H = this.h;
    return H[r0 * n + c0] * (1 - fc) * (1 - fr) + H[r0 * n + c0 + 1] * fc * (1 - fr)
         + H[(r0 + 1) * n + c0] * (1 - fc) * fr + H[(r0 + 1) * n + c0 + 1] * fc * fr;
  }

  /** Spelets marktexturer, annars färgerna från översiktskartan. Varje textur skalas till TEX_SIZE och läggs
   *  som ett lager i en texturarray; marklager utan textur får färgen från översiktskartan i stället. */
  async textures(info: TextureInfo) {
    if (this.texArr) return;
    const load = (name: string) => new Promise<HTMLImageElement | null>(res => {
      if (!info.files.includes(name)) return res(null);
      const img = new Image();
      img.onload = () => res(img); img.onerror = () => res(null);
      img.src = `tex/${name}.png?s=${TEX_SIZE}&v=${info.version ?? 0}`;    // skalad på servern, sparas i webbläsaren
    });
    const [diff, nrm] = await Promise.all([Promise.all(info.layers.map(l => load(l + '_diffuse'))),
                                           Promise.all(info.layers.map(l => load(l + '_normal')))]);
    const n = info.layers.length, S = TEX_SIZE, cv = document.createElement('canvas');
    cv.width = cv.height = S;
    const g = cv.getContext('2d', { willReadFrequently: true })!;
    const stack = (imgs: (HTMLImageElement | null)[], srgb: boolean) => {
      const data = new Uint8Array(S * S * 4 * n);
      imgs.forEach((img, i) => {
        if (!img) return;
        // vänd bilden som TextureLoader gör (flipY), så att normalerna pekar åt samma håll som förut
        g.setTransform(1, 0, 0, -1, 0, S); g.clearRect(0, 0, S, S); g.drawImage(img, 0, 0, S, S);
        g.setTransform(1, 0, 0, 1, 0, 0);
        data.set(g.getImageData(0, 0, S, S).data, i * S * S * 4);
      });
      const t = new THREE.DataArrayTexture(data, S, S, n);
      t.format = THREE.RGBAFormat; t.type = THREE.UnsignedByteType;
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true;
      t.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
      if (srgb) t.colorSpace = THREE.SRGBColorSpace;
      t.needsUpdate = true;
      return t;
    };
    this.texArr = stack(diff, true); this.nrmArr = stack(nrm, false);
    this.useTex = diff.map(t => (t ? 1 : 0)); this.useNrm = nrm.map(t => (t ? 1 : 0));
    this.grassImg = diff[info.layers.indexOf('grass01')] ?? null;
    this.texInfo = info;
  }

  /** Ny förhandsvisning: höjderna, marklagren och vattnet. Bara rutan där höjderna har ändrats byggs om
   *  (terrängen och objekten där); första gången allt. */
  async load(meta: PreviewMeta, texInfo: TextureInfo) {
    this.meta = meta;
    const T: Record<string, number> = {};
    let t = performance.now();
    const lap = (name: string) => { const now = performance.now(); T[name] = Math.round(now - t); t = now; };
    if (!this.texArr) { await this.textures(texInfo); lap('texturer'); }
    const v = '?v=' + meta.version;
    const [buf, labels] = await Promise.all([
      fetch('prev/hojd.bin' + v).then(r => r.arrayBuffer()),
      new Promise<HTMLImageElement>((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = 'prev/index.png' + v; })]);
    lap('hämta');
    let H = new Float32Array(buf), n = meta.n, cell = meta.cell;
    if (n > MAX_GRID) {                // stora kartor: glesare nät
      const k = Math.ceil((n - 1) / (MAX_GRID - 1)), m = Math.floor((n - 1) / k) + 1, out = new Float32Array(m * m);
      for (let r = 0; r < m; r++) for (let c = 0; c < m; c++) out[r * m + c] = H[r * k * n + c * k];
      H = out; n = m; cell *= k;
    }
    const same = !!this.h && this.terrain !== null && this.grid.n === n && this.grid.cell === cell;
    const box = same ? changedBox(this.h!, H, n, cell) : null;
    this.h = H; this.grid = { n, cell, size: (n - 1) * cell };
    this.buildLabels(labels);
    lap('marklager');
    if (!same) this.buildTerrain();
    else if (box) this.updateTerrain(box);
    lap('terräng');
    this.buildWater(meta.water);
    if (!same) {
      this.detail = null; this.detailAt = null;
      this.rebuildObjects();
    } else if (box) this.placeIn(box);
    if (this.detail) this.detailAt = null;       // den täta rutan hämtas igen: höjderna och marklagren där kan ha ändrats
    lap('objekt');
    T['träd'] = this.treeList.length;
    if (box) T['ändrad ruta (m)'] = Math.round(Math.max(box[2] - box[0], box[3] - box[1]));
    this.report(T);
    this.dirty = true;
    this.showModelStatus();
  }

  private report(T: Record<string, number>) { this.timings = T; this.onTimings(T); }

  /** Rutan [väst, syd, öst, nord] som det täta nätet täcker, eller null. */
  private detailBox(): [number, number, number, number] | null {
    const d = this.detail;
    if (!d) return null;
    const side = (d.n - 1) * d.cell;
    return [d.x0, d.y0 - side, d.x0 + side, d.y0];
  }

  /** Terrängens material. own: egna marklager (det täta nätet runt kameran), annars hela kartans. */
  private terrainMaterial(hole: THREE.Vector4, own?: DetailLabels): THREE.Material {
    const info = this.texInfo!;
    const cols = info.layers.map(l => new THREE.Color(...((info.colors[l] || [128, 128, 128]).map(x => x / 255) as [number, number, number])));
    cols.forEach(c => c.convertSRGBToLinear());
    const s = this.meta!.size;
    const uni: Record<string, { value: unknown }> = {
      labels: own ? own.tex : this.labelUniform!, labelRes: own ? own.res : this.labelResUniform,
      labelRect: own ? own.rect : { value: new THREE.Vector3(-s / 2, -s / 2, s) },
      unit: { value: info.layers.map(l => info.unitSize[l] || 2) }, useTex: { value: this.useTex }, useNrm: { value: this.useNrm },
      col: { value: cols }, hole: { value: hole }, texArr: { value: this.texArr }, nrmArr: { value: this.nrmArr } };
    const mat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.95, metalness: 0 });
    mat.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, uni);
      sh.vertexShader = 'varying vec2 vXZ;\nvarying vec3 vWN;\n' + sh.vertexShader
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvXZ = (modelMatrix * vec4(transformed, 1.0)).xz; vWN = normalize(mat3(modelMatrix) * normal);');
      sh.fragmentShader = splatDecl(info.layers.length) + sh.fragmentShader
        .replace('#include <map_fragment>', SPLAT_MAIN)
        .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nnormal = normalize((viewMatrix * vec4(splatN, 0.0)).xyz);');
    };
    return mat;
  }

  private buildLabels(labelImg: HTMLImageElement) {
    const cv = document.createElement('canvas'); cv.width = labelImg.width; cv.height = labelImg.height;
    const ctx = cv.getContext('2d', { willReadFrequently: true })!; ctx.drawImage(labelImg, 0, 0);
    const px = ctx.getImageData(0, 0, cv.width, cv.height).data, lab = new Uint8Array(cv.width * cv.height);
    for (let i = 0; i < lab.length; i++) lab[i] = px[i * 4];
    this.labels = { data: lab, res: cv.width };
    const lt = new THREE.DataTexture(lab, cv.width, cv.height, THREE.RedFormat, THREE.UnsignedByteType);
    lt.magFilter = lt.minFilter = THREE.NearestFilter; lt.flipY = false; lt.needsUpdate = true;
    if (!this.labelUniform) this.labelUniform = { value: lt };
    else { this.labelUniform.value.dispose(); this.labelUniform.value = lt; }
    this.labelResUniform.value = cv.width;
  }

  private buildTerrain() {
    const { n, size } = this.grid;
    if (!this.terrain || this.terrain.geometry.parameters.widthSegments !== n - 1) {
      if (this.terrain) { this.scene.remove(this.terrain); this.terrain.geometry.dispose(); }
      const g = new THREE.PlaneGeometry(size, size, n - 1, n - 1);
      g.rotateX(-Math.PI / 2);
      this.terrain = new THREE.Mesh(g, this.terrainMaterial(this.hole));
      this.terrain.receiveShadow = true;
      this.scene.add(this.terrain);
    }
    const pos = this.terrain.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) pos.setY(i, this.h![i]);
    pos.needsUpdate = true;
    this.setNormals(0, n - 1, 0, n - 1);
    this.terrain.geometry.computeBoundingSphere();
    this.hole.set(1, 0, 0, 0);
    this.grassAt = null;                 // räknas om kring kameran i loop()
  }

  /** Terrängen bara i rutan box (kartans meter) efter en ändring. */
  private updateTerrain(box: [number, number, number, number]) {
    const { n, cell, size } = this.grid, H = this.h!, pos = this.terrain!.geometry.attributes.position;
    const c0 = Math.max(0, Math.floor((box[0] + size / 2) / cell)), c1 = Math.min(n - 1, Math.ceil((box[2] + size / 2) / cell));
    const r0 = Math.max(0, Math.floor((size / 2 - box[3]) / cell)), r1 = Math.min(n - 1, Math.ceil((size / 2 - box[1]) / cell));
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) pos.setY(r * n + c, H[r * n + c]);
    pos.needsUpdate = true;
    this.setNormals(Math.max(0, r0 - 1), Math.min(n - 1, r1 + 1), Math.max(0, c0 - 1), Math.min(n - 1, c1 + 1));
    this.terrain!.geometry.computeBoundingSphere();
    this.grassAt = null;
  }

  /** Normalerna i rutnätets rader r0–r1 och kolumner c0–c1, ur höjdskillnaderna mot grannarna (raderna går
   *  söderut, z växer, kolumnerna österut). */
  private setNormals(r0: number, r1: number, c0: number, c1: number) {
    const { n, cell } = this.grid, H = this.h!, geo = this.terrain!.geometry;
    let nrm = geo.attributes.normal as THREE.BufferAttribute;
    if (!nrm || nrm.count !== n * n) { nrm = new THREE.BufferAttribute(new Float32Array(n * n * 3), 3); geo.setAttribute('normal', nrm); }
    const a = nrm.array as Float32Array;
    for (let r = r0; r <= r1; r++) {
      const ru = Math.max(0, r - 1), rd = Math.min(n - 1, r + 1);
      for (let c = c0; c <= c1; c++) {
        const cl = Math.max(0, c - 1), cr = Math.min(n - 1, c + 1);
        const dx = (H[r * n + cr] - H[r * n + cl]) / ((cr - cl) * cell), dz = (H[rd * n + c] - H[ru * n + c]) / ((rd - ru) * cell);
        const len = Math.hypot(dx, 1, dz), i = (r * n + c) * 3;
        a[i] = -dx / len; a[i + 1] = 1 / len; a[i + 2] = -dz / len;
      }
    }
    nrm.needsUpdate = true;
  }

  /** Tätt nät (2 m) kring kameran, ur förhandsvisningens fulla höjdkarta. */
  private async updateDetail() {
    if (this.detailBusy || !this.meta) return;
    this.detailBusy = true;
    const t0 = performance.now(), before = this.detailBox();
    const t = this.controls.target, cx = Math.round(t.x / 2) * 2, cy = Math.round(-t.z / 2) * 2;
    this.detailAt = [cx, cy];
    try {
      const r = await (await fetch(`prev/ruta?x=${cx}&y=${cy}&r=${this.detailSide / 2}&v=${this.meta.version}`)).json();
      if (!r.ok) return;
      const t1 = performance.now();
      const raw = Uint8Array.from(atob(r.h), (ch: string) => ch.charCodeAt(0));
      const h = new Float32Array(raw.buffer), n: number = r.n, side = (n - 1) * r.cell;
      this.detail = { h, n, cell: r.cell, x0: r.x0, y0: r.y0 };
      this.detailSide = r.cell < 1.5 ? DETAIL_FINE : DETAIL;
      this.setDetailLabels(r);
      if (!this.detailMesh || this.detailMesh.geometry.parameters.widthSegments !== n - 1) {
        if (this.detailMesh) { this.scene.remove(this.detailMesh); this.detailMesh.geometry.dispose(); }
        const g = new THREE.PlaneGeometry(side, side, n - 1, n - 1); g.rotateX(-Math.PI / 2);
        this.detailMesh = new THREE.Mesh(g, this.terrainMaterial(new THREE.Vector4(1, 0, 0, 0), this.detailLabels ?? undefined));
        this.detailMesh.receiveShadow = true; this.scene.add(this.detailMesh);
      }
      const pos = this.detailMesh.geometry.attributes.position;
      for (let i = 0; i < pos.count; i++) pos.setY(i, h[i]);
      pos.needsUpdate = true;
      this.detailMesh.position.set(r.x0 + side / 2, 0, -(r.y0 - side / 2));
      this.detailMesh.geometry.computeVertexNormals(); this.detailMesh.geometry.computeBoundingSphere();
      const m = 2 * this.grid.cell;     // grovnätet hålls kvar en bit in under kanterna, så att inga glipor syns
      this.hole.set(r.x0 + m, -r.y0 + m, r.x0 + side - m, -r.y0 + side - m);
      this.grassAt = null;
      this.dirty = true;
      const t2 = performance.now();
      const now = this.detailBox()!;     // objekten står på det täta nätets höjder: bara de i rutorna flyttas
      this.placeIn(before ? [Math.min(before[0], now[0]), Math.min(before[1], now[1]), Math.max(before[2], now[2]), Math.max(before[3], now[3])] : now);
      const t3 = performance.now(), T = { ...this.timings };
      delete T['tät ruta'];
      this.report({ ...T, 'tät ruta: hämta': Math.round(t1 - t0), 'tät ruta: terräng': Math.round(t2 - t1),
                    'tät ruta: objekt': Math.round(t3 - t2) });
    } catch { this.detailAt = null; } finally { this.detailBusy = false; }
  }

  /** Marklagren med full upplösning för det täta nätets ruta (r.lab), eller hela kartans om servern inte skickar
   *  dem. Samma uniforms behålls, så materialet behöver inte göras om. */
  private setDetailLabels(r: { labN?: number; labX0?: number; labY0?: number; labSide?: number; lab?: string }) {
    if (!r.lab || !r.labN) {
      if (this.detailLabels) { this.detailLabels.tex.value = this.labelUniform!.value; this.detailLabels.res.value = this.labelResUniform.value;
        const s = this.meta!.size; this.detailLabels.rect.value.set(-s / 2, -s / 2, s); this.detailLabels.data = new Uint8Array(0); }
      return;
    }
    const m = r.labN, data = Uint8Array.from(atob(r.lab), (ch: string) => ch.charCodeAt(0));
    const tex = new THREE.DataTexture(data, m, m, THREE.RedFormat, THREE.UnsignedByteType);
    tex.magFilter = tex.minFilter = THREE.NearestFilter; tex.flipY = false; tex.needsUpdate = true;
    const rect = new THREE.Vector3(r.labX0!, -r.labY0!, r.labSide!);
    if (!this.detailLabels) this.detailLabels = { tex: { value: tex }, res: { value: m }, rect: { value: rect }, data, x0: r.labX0!, y0: r.labY0!, side: r.labSide! };
    else {
      const d = this.detailLabels;
      if (d.tex.value !== this.labelUniform?.value) d.tex.value.dispose();
      d.tex.value = tex; d.res.value = m; d.rect.value.copy(rect); d.data = data; d.x0 = r.labX0!; d.y0 = r.labY0!; d.side = r.labSide!;
    }
  }

  private labelAt(x: number, y: number): number {
    const D = this.detailLabels;
    if (D && D.data.length && x >= D.x0 && x < D.x0 + D.side && y <= D.y0 && y > D.y0 - D.side) {   // full upplösning nära kameran
      const m = D.res.value, c = Math.floor(((x - D.x0) / D.side) * m), r = Math.floor(((D.y0 - y) / D.side) * m);
      return D.data[Math.min(r, m - 1) * m + Math.min(c, m - 1)];
    }
    const L = this.labels, s = this.meta!.size;
    if (!L) return -1;
    const c = Math.floor(((x + s / 2) / s) * L.res), r = Math.floor(((s / 2 - y) / s) * L.res);
    return c < 0 || r < 0 || c >= L.res || r >= L.res ? -1 : L.data[r * L.res + c];
  }

  /** Grästuvor på gräsytorna (marklager 0) närmast kameran. Tre korsade plan per tuva, lutade och
   *  vridna slumpvis så att de syns även uppifrån, färgade som marklagrets gräs och glesare mot kanten. */
  /** Medelfärgen i spelets grästextur (marklagret grass01), eller översiktskartans färg. */
  private grassBase(): THREE.Color {
    if (this.grassColor) return this.grassColor;
    const info = this.texInfo, img = this.grassImg;
    let rgb = (info?.colors?.grass01 || [126, 146, 84]) as number[];
    if (img && (img as HTMLImageElement).width) {
      const cv = document.createElement('canvas'); cv.width = cv.height = 8;
      const g = cv.getContext('2d')!; g.drawImage(img as CanvasImageSource, 0, 0, 8, 8);
      const d = g.getImageData(0, 0, 8, 8).data; rgb = [0, 0, 0];
      for (let k = 0; k < d.length; k += 4) { rgb[0] += d[k]; rgb[1] += d[k + 1]; rgb[2] += d[k + 2]; }
      rgb = rgb.map(v => v / 64);
    }
    return (this.grassColor = new THREE.Color(...(rgb.map(c => c / 255) as [number, number, number])).convertSRGBToLinear());
  }

  /** Vägsträckorna nära (cx, cy) i ett rutnät, och ett test för om en punkt ligger på en väg. */
  private onRoad(cx: number, cy: number, r: number): (x: number, y: number) => boolean {
    const CELL = 10, grid = new Map<string, [number, number, number, number, number][]>();
    for (const rd of this.roads) for (let i = 0; i < rd.pts.length - 1; i++) {
      const [x0, y0] = rd.pts[i], [x1, y1] = rd.pts[i + 1], m = rd.half + 0.7;   // där övergången från grus till gräs slutar
      if (Math.max(x0, x1) < cx - r - m || Math.min(x0, x1) > cx + r + m || Math.max(y0, y1) < cy - r - m || Math.min(y0, y1) > cy + r + m) continue;
      for (let a = Math.floor((Math.min(x0, x1) - m) / CELL); a <= Math.floor((Math.max(x0, x1) + m) / CELL); a++)
        for (let b = Math.floor((Math.min(y0, y1) - m) / CELL); b <= Math.floor((Math.max(y0, y1) + m) / CELL); b++) {
          const k = a + ',' + b; (grid.get(k) || grid.set(k, []).get(k)!).push([x0, y0, x1, y1, m]);
        }
    }
    return (x, y) => {
      for (const [x0, y0, x1, y1, m] of grid.get(Math.floor(x / CELL) + ',' + Math.floor(y / CELL)) || []) {
        const dx = x1 - x0, dy = y1 - y0, L = dx * dx + dy * dy || 1, u = Math.max(0, Math.min(1, ((x - x0) * dx + (y - y0) * dy) / L));
        if (Math.hypot(x - x0 - u * dx, y - y0 - u * dy) < m) return true;
      }
      return false;
    };
  }

  private updateGrass() {
    const t = this.controls.target, cx = t.x, cy = -t.z, g = this.group('grass');
    this.grassAt = [cx, cy];
    if (this.camera.position.distanceTo(t) > GRASS_VIEW) return;          // högt uppifrån syns gräset inte
    const roadLayers = new Set((this.texInfo?.roadLayers || ['gravel01', 'asphalt01']).map(n => this.texInfo?.layers.indexOf(n) ?? -1));
    const road = this.onRoad(cx, cy, GRASS_R), z = this.zones;
    const roadDist = segIndex(this.roads, cx, cy, GRASS_R, Math.max(z.vagren, z.slaget));
    const fieldDist = segIndex(z.fields.map(pts => ({ pts, half: 0, closed: true })), cx, cy, GRASS_R, z.akerren + 1.5);
    const inLawn = polyIndex(z.lawns), inArea = polyIndex(z.areas.map(a => a.pts));
    const kindAt = (x: number, y: number): GrassKind => {           // samma ordning som bygget
      let k = z.mark;
      if (z.akerren > 0 && fieldDist(x, y) <= z.akerren + 1.5) k = 'örter';
      const dr = roadDist(x, y);
      if (dr <= z.vagren) k = 'örter';
      if (dr <= z.slaget) k = 'kort';
      if (inLawn(x, y) >= 0) k = z.tomt;
      const a = inArea(x, y);
      return a >= 0 ? z.areas[a].kind : k;
    };
    const pts: [number, number, number, number, boolean][] = [];    // x, y, slump, höjd (m), örter
    let seed = 1;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let y = Math.floor((cy - GRASS_R) / GRASS_STEP) * GRASS_STEP; y < cy + GRASS_R; y += GRASS_STEP)
      for (let x = Math.floor((cx - GRASS_R) / GRASS_STEP) * GRASS_STEP; x < cx + GRASS_R; x += GRASS_STEP) {
        seed = (Math.abs(Math.round(x * 73856093) ^ Math.round(y * 19349663)) % 2147483646) + 1;   // samma tuvor varje gång
        const px = x + (rnd() - 0.5) * GRASS_STEP, py = y + (rnd() - 0.5) * GRASS_STEP;
        const d = Math.hypot(px - cx, py - cy) / GRASS_R;
        if (d > 1 || rnd() < d * d * d) continue;                             // glesare mot kanten
        const lab = this.labelAt(px, py);
        // Gräsmark, eller vägens pixlar utanför vägens verkliga kant (marklagret har en pixel per meter).
        if ((lab !== 0 && !roadLayers.has(lab)) || road(px, py)) continue;
        const kind = kindAt(px, py), h = GRASS_HEIGHT[kind];
        if (h > 0) pts.push([px, py, rnd(), h, kind === 'örter']);
      }
    if (!pts.length) return;
    if (!this.grassGeo) {
      const blade = () => new THREE.PlaneGeometry(0.7, 0.38).translate(0, 0.19, 0);
      const planes = [0, 1, 2].map(i => blade().rotateY((i * Math.PI) / 3));
      const pos = planes.flatMap(p => [...p.attributes.position.array]);
      const uv = planes.flatMap(p => [...p.attributes.uv.array]);
      const idx = planes.flatMap((p, i) => [...p.index!.array].map(k => k + i * 4));
      this.grassGeo = new THREE.BufferGeometry();
      this.grassGeo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      this.grassGeo.setAttribute('normal', new THREE.Float32BufferAttribute(pos.map((_, i) => (i % 3 === 1 ? 1 : 0)), 3));   // uppåt: ljust som marken
      this.grassGeo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
      this.grassGeo.setIndex(idx); this.grassGeo.userData.keep = true;
      this.grassMat = new THREE.MeshStandardMaterial({ map: this.grassTex, alphaTest: 0.35, alphaToCoverage: true,
                                                       side: THREE.DoubleSide, roughness: 1 });
      // Båda sidorna av strået belyses som marken (normalen uppåt), annars blir baksidorna svarta.
      this.grassMat.onBeforeCompile = sh => {
        sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_begin>',
          THREE.ShaderChunk.normal_fragment_begin.replace('normal *= faceDirection;', ''));
      };
    }
    const base = this.grassBase();
    const im = new THREE.InstancedMesh(this.grassGeo, this.grassMat!, pts.length);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), p = new THREE.Vector3(), s = new THREE.Vector3();
    const col = new THREE.Color(), hsl = { h: 0, s: 0, l: 0 };
    base.getHSL(hsl);
    pts.forEach(([x, y, r, h, herb], i) => {
      const d = Math.hypot(x - cx, y - cy) / GRASS_R, fade = 1 - 0.8 * d * d;            // mindre mot kanten
      const k = (0.7 + r * 0.6) * fade, hk = (h / 0.38) * (0.75 + r * 0.5) * fade;      // tuvan är 0,38 m hög
      e.set((r - 0.5) * 0.5, r * 6.28, ((r * 7.3) % 1 - 0.5) * 0.5);            // lutar upp till ±14°
      im.setMatrixAt(i, m.compose(p.set(x, this.heightAt(x, y) - 0.02, -y), q.setFromEuler(e), s.set(k, hk, k)));
      const f = (r * 97.13) % 1;                                                 // örter: inslag av hundkex och vallmo
      if (herb && f < 0.07) col.setRGB(0.85, 0.85, 0.78);
      else if (herb && f < 0.1) col.setRGB(0.75, 0.12, 0.08);
      else col.setHSL(hsl.h + (r - 0.5) * 0.03 - (herb ? 0.02 : 0), Math.min(1, hsl.s * 1.05), Math.min(1, hsl.l * (0.95 + r * 0.35) * (herb ? 1.08 : 1)));
      im.setColorAt(i, col);
    });
    im.receiveShadow = true;
    g.add(im);
  }

  /** En grupp objekt som byggs om från början. */
  private group(name: string): THREE.Group {
    const old = this.groups[name];
    if (old) {
      this.scene.remove(old);
      old.traverse(o => { const g = (o as THREE.Mesh).geometry; if (g && !g.userData.keep) g.dispose(); });
    }
    const g = this.groups[name] = new THREE.Group();
    this.scene.add(g);
    this.dirty = true;
    return g;
  }

  private buildWater(meshes: PreviewMeta['water']) {
    const g = this.group('water');
    const mat = new THREE.MeshPhongMaterial({ color: 0x2f5f78, specular: 0xa8c8dc, shininess: 90, transparent: true, opacity: 0.82,
                                              side: THREE.DoubleSide });
    for (const [, verts, faces] of meshes || []) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(verts.flatMap(([x, y, z]) => [x, z + 0.03, -y]), 3));
      geo.setIndex(faces.flat()); geo.computeVertexNormals();
      g.add(new THREE.Mesh(geo, mat));
    }
  }

  // --- Objekten -----------------------------------------------------------------------------------
  setTrees(list: Tree3D[]) {
    this.treeList = list;
    if (this.h) { this.buildFarTrees(); this.treeCenter = null; this.updateTrees(); }
    if (Object.keys(this.timings).length) this.report({ ...this.timings, 'träd': list.length });
  }
  setBuildings(list: Building3D[]) { this.buildings = list; if (this.h) this.buildBuildings(); }
  /** Glöm modellerna som har hämtats: efter en ny version av en modd (eller spelets filer) hämtas de på nytt
   *  när byggnaderna, maskinerna och träden byggs om. Servern ger då en ny GLB-fil (modeller.source_stamp). */
  forgetModels() {
    this.models.clear(); this.modelReady.clear();
    this.modelInfo = { ok: 0, fel: new Set<string>(), asked: 0, done: 0 };
  }
  /** Vägarnas mittlinjer och halva bredd (m): gräset slutar vid vägens verkliga kant, inte i trappsteg. */
  setRoads(list: { pts: Pt[]; half: number }[]) { this.roads = list; this.grassAt = null; }
  setGrassZones(z: GrassZones) { this.zones = z; this.grassAt = null; }

  /** Broarna från förhandsvisningen: trianglar per material i kartans meter (broar.for_editor). */
  setBridges(list: { mesh: [string, [number, number, number][], [number, number, number][], [number, number, number][]][] }[]) {
    const g = this.group('bridges');
    for (const b of list) for (const [name, verts, normals, tris] of b.mesh) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(verts.flatMap(([x, y, z]) => [x, z, -y]), 3));
      geo.setAttribute('normal', new THREE.Float32BufferAttribute(normals.flatMap(([x, y, z]) => [x, z, -y]), 3));
      geo.setIndex(tris.flat());
      const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: BRIDGE_COLORS[name] ?? 0x9e9e9e, roughness: 0.9 }));
      mesh.castShadow = mesh.receiveShadow = true;
      g.add(mesh);
    }
  }
  setVehicles(list: Vehicle3D[]) { this.vehicles = list; if (this.h) this.buildVehicles(); }
  /** Överlägget i två delar: konturerna (live = false) byggs om sällan, det som dras i (live = true) ofta. */
  setOverlay(o: Overlay3D, live = false) {
    if (live) this.overlayLive = o; else this.overlay = o;
    if (this.h) this.buildOverlay(live);
  }
  private rebuildObjects() {
    if (!this.h) return;
    this.buildFarTrees(); this.treeCenter = null; this.updateTrees();
    this.buildBuildings(); this.buildVehicles(); this.buildOverlay(false); this.buildOverlay(true);
  }

  /** Objekten i rutan box (kartans meter) efter att höjderna har ändrats där. Byggnader och maskiner byggs om
   *  bara om någon står i rutan, träden flyttas ett och ett. */
  private placeIn(box: [number, number, number, number]) {
    const M = 25, inside = (x: number, y: number) => x >= box[0] - M && x <= box[2] + M && y >= box[1] - M && y <= box[3] + M;
    this.placeFarTrees(inside);
    const t = this.controls.target;
    if (inside(t.x, -t.z) || this.treeList.some(([x, y], i) => this.hidden.has(i) && inside(x, y))) this.treeCenter = null;
    if (this.buildings.some(b => inside(b.x, b.y)) && !this.movers.buildings?.(inside)) this.buildBuildings();
    if (this.vehicles.some(v => inside(v.x, v.y)) && !this.movers.vehicles?.(inside)) this.buildVehicles();
    this.redrape(false, box, M); this.redrape(true, box, M);
  }

  /** Linjerna och punkterna i en overlay som når rutan box (plus marginalen M) draperas om på marken där. */
  private redrape(live: boolean, box: [number, number, number, number], M: number) {
    const o = live ? this.overlayLive : this.overlay;
    const inside = ([x, y]: Pt) => x >= box[0] - M && x <= box[2] + M && y >= box[1] - M && y <= box[3] + M;
    if (o.points.some(pt => inside(pt.p))) { this.buildOverlay(live); return; }     // punkterna: få, byggs om
    for (const ob of this.overlayObjs[live ? 1 : 0]) {
      const bb = ob.bb;
      if (bb[2] < box[0] - M || bb[0] > box[2] + M || bb[3] < box[1] - M || bb[1] > box[3] + M) continue;
      ob.line.geometry.dispose();
      ob.line.geometry = new THREE.BufferGeometry().setFromPoints(this.drape(ob.l.pts, ob.l.closed));
      this.dirty = true;
    }
  }

  /** Startgårdens maskiner: spelets eller moddens modell (scripts/modeller.py), och en låda med rätt mått tills
   *  modellen har laddats eller om den saknas. */
  private buildVehicles() {
    const gen = ++this.vgen, g = this.group('vehicles'), list = this.vehicles;
    this.movers.vehicles = undefined;
    if (!list.length) return;
    const box = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0),
                                        new THREE.MeshLambertMaterial({ color: 0xe8c33a }), list.length);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0);
    const setBox = (v: Vehicle3D, i: number) => box.setMatrixAt(i, m.compose(new THREE.Vector3(v.x, this.heightAt(v.x, v.y), -v.y),
      q.setFromAxisAngle(up, (v.rot * Math.PI) / 180), new THREE.Vector3(v.w, Math.min(3.5, Math.max(1.5, v.w)), v.l)));
    list.forEach(setBox);
    box.castShadow = true;
    g.add(box);
    const place = (v: Vehicle3D) => new THREE.Matrix4().compose(new THREE.Vector3(v.x, this.heightAt(v.x, v.y), -v.y),
      new THREE.Quaternion().setFromAxisAngle(up, (v.rot * Math.PI) / 180), new THREE.Vector3(1, 1, 1));
    const byFile = new Map<string, number[]>();
    list.forEach((v, i) => { if (v.file) { if (!byFile.has(v.file)) byFile.set(v.file, []); byFile.get(v.file)!.push(i); } });
    const zero = new THREE.Matrix4().makeScale(0, 0, 0);
    const slots: [THREE.InstancedMesh, number][][] = list.map(() => []), loaded = new Uint8Array(list.length);
    this.movers.vehicles = inside => {                     // bara höjden under dem: flytta, bygg inte om
      list.forEach((v, i) => {
        if (!inside(v.x, v.y)) return;
        if (!loaded[i]) setBox(v, i);
        const mm = place(v);
        for (const [im, k] of slots[i]) { im.setMatrixAt(k, mm); im.instanceMatrix.needsUpdate = true; }
      });
      box.instanceMatrix.needsUpdate = true; this.dirty = true;
      return true;
    };
    for (const [file, idx] of byFile) {
      this.model('ref', file).then(parts => {
        if (!parts || gen !== this.vgen) return;
        for (const im of this.instanced(parts, idx.map(i => place(list[i])), g)) idx.forEach((i, k) => slots[i].push([im, k]));
        idx.forEach(i => { box.setMatrixAt(i, zero); loaded[i] = 1; });
        box.instanceMatrix.needsUpdate = true;
        this.dirty = true;
        this.showModelStatus();
      });
    }
  }

  /** Spelets och moddarnas modeller (GLB från scripts/modeller.py) som delar att rita med instansering. */
  private model(kind: 'ref' | 'stage', key: string, colors?: Record<string, string>): Promise<Part[] | null> {
    const ck = colorKey(colors), id = kind + ':' + key + (ck ? '|' + ck : '');
    if (!this.models.has(id)) {
      if (this.modelInfo.asked === this.modelInfo.done) { this.modelT0 = performance.now(); this.modelNew = 0; }   // en ny omgång
      this.modelInfo.asked++; this.showModelStatus();
    }
    if (!this.models.has(id)) this.models.set(id, (async () => {
      const url = kind === 'ref' ? 'api/modell?ref=' + encodeURIComponent(key) + (ck ? '&farger=' + encodeURIComponent(ck) : '')
        : 'api/tradmodell?stage=' + encodeURIComponent(key.split('@')[0])        // "@4.5": fri höjd under kronan
          + (key.includes('@') ? '&fri_hojd=' + encodeURIComponent(key.split('@')[1]) : '');
      const r = await (await fetch(url)).json();
      if (!r.ok) { this.modelInfo.fel.add(`${key}: ${r.fel}`); return null; }
      if ((r.ms ?? 0) > 300) this.modelNew++;                           // gjord nu, inte sparad sedan tidigare
      const gltf = await this.loader.loadAsync(r.url);
      gltf.scene.updateMatrixWorld(true);
      const parts: Part[] = [];
      gltf.scene.traverse(o => {
        const mesh = o as THREE.Mesh;
        if (!mesh.isMesh) return;
        const geo = mesh.geometry.clone().applyMatrix4(mesh.matrixWorld);
        geo.userData.keep = true;
        for (const m of [mesh.material].flat()) if (m.alphaTest > 0) m.alphaToCoverage = true;   // löv: mjuka kanter
        parts.push({ geometry: geo, material: mesh.material });
      });
      this.modelInfo.ok++;
      return parts.length ? parts : null;
    })().catch(e => { this.modelInfo.fel.add(`${key}: ${(e as Error).message || e}`); return null; })
      .then(r => { this.modelReady.set(id, r); return r; })
      .finally(() => {
        this.modelInfo.done++; this.showModelStatus();
        if (this.modelInfo.done === this.modelInfo.asked)
          this.report({ ...this.timings, modeller: Math.round(performance.now() - this.modelT0), 'modeller gjorda nu': this.modelNew });
      }));
    return this.models.get(id)!;
  }

  private instanced(parts: Part[], matrices: THREE.Matrix4[], group: THREE.Group): THREE.InstancedMesh[] {
    const out: THREE.InstancedMesh[] = [];
    for (const part of parts) {
      const im = new THREE.InstancedMesh(part.geometry, part.material, matrices.length);
      matrices.forEach((m, i) => im.setMatrixAt(i, m));
      im.castShadow = im.receiveShadow = true;
      group.add(im); out.push(im);
    }
    this.dirty = true;
    return out;
  }

  /** Enkla former för alla träd (barr: kon, löv: klot), en instans per träd. Byggs när trädlistan eller hela
   *  terrängen byts; de närmaste med spelets modell döljs (updateTrees). Långt bort: inga skuggor. */
  private buildFarTrees() {
    const g = this.group('treesFar'), list = this.treeList, kind = new Uint8Array(list.length), slot = new Int32Array(list.length);
    const count = [0, 0];
    list.forEach((t, i) => { const k = CONIFERS.test(t[2] || '') ? 0 : 1; kind[i] = k; slot[i] = count[k]++; });
    const geos = [new THREE.ConeGeometry(0.17, 0.82, 7).translate(0, 0.41, 0), new THREE.IcosahedronGeometry(0.26, 1).scale(1, 0.9, 1)];
    const colors = [0x234d2a, 0x4f7f34];
    const trunkGeo = new THREE.CylinderGeometry(0.06, 0.09, 1, 5).translate(0, 0.5, 0), trunkMat = new THREE.MeshLambertMaterial({ color: 0x5a4632 });
    const meshes = [0, 1].map(k => {
      if (!count[k]) return [];
      const crown = new THREE.InstancedMesh(geos[k], new THREE.MeshLambertMaterial({ color: colors[k] }), count[k]);
      const trunk = new THREE.InstancedMesh(trunkGeo, trunkMat, count[k]);
      g.add(crown, trunk);
      return [crown, trunk];
    });
    this.far = { meshes, kind, slot };
    this.hidden.clear();
    this.placeFarTrees(() => true);
  }

  private farM = new THREE.Matrix4(); private farQ = new THREE.Quaternion(); private farS = new THREE.Vector3(); private farP = new THREE.Vector3();
  private static ZERO = new THREE.Matrix4().makeScale(0, 0, 0);
  /** Lägg träd i (eller göm dem, om de ritas med modell) i de enkla formerna. */
  private placeFar(i: number) {
    const f = this.far!, [crown, trunk] = f.meshes[f.kind[i]], j = f.slot[i];
    if (this.hidden.has(i)) { crown.setMatrixAt(j, Scene3D.ZERO); trunk.setMatrixAt(j, Scene3D.ZERO); return; }
    const [x, y, st] = this.treeList[i], m = /stage0*(\d+)/.exec(st || ''), h = 4 + (m ? +m[1] : 3) * 2.4;
    const gy = this.heightAt(x, y), at = f.kind[i] === 0 ? 0.18 : 0.62, M = this.farM, p = this.farP, s = this.farS, q = this.farQ;
    crown.setMatrixAt(j, M.compose(p.set(x, gy + h * at, -y), q, s.set(h, h, h)));
    trunk.setMatrixAt(j, M.compose(p.set(x, gy, -y), q, s.set(h * 0.3, h, h * 0.3)));   // stammen 0,2–0,4 m tjock
  }

  private placeFarTrees(pick: (x: number, y: number) => boolean) {
    if (!this.far) return;
    this.treeList.forEach(([x, y], i) => { if (pick(x, y)) this.placeFar(i); });
    this.farDirty();
  }

  private farDirty() {
    for (const ms of this.far?.meshes || []) for (const im of ms) { im.instanceMatrix.needsUpdate = true; im.computeBoundingSphere(); }
    this.dirty = true;
  }

  /** Spelets trädmodeller närmast kameran; deras enkla former döljs. De enkla träden längre bort rörs inte. */
  private async updateTrees() {
    if (this.treeBusy) { this.treePending = true; return; }
    const gen = ++this.tgen, t = this.controls.target, cx = t.x, cy = -t.z;
    this.treeCenter = [cx, cy];
    const d2 = (i: number) => (this.treeList[i][0] - cx) ** 2 + (this.treeList[i][1] - cy) ** 2;
    const near: number[] = [];
    this.treeList.forEach((_, i) => { if (d2(i) < NEAR_TREES ** 2) near.push(i); });
    near.sort((a, b) => d2(a) - d2(b)).splice(MAX_NEAR);
    const stages = [...new Set(near.map(i => this.treeList[i][2]).filter(Boolean))];
    // Ritas direkt med de modeller som finns och enkla former för resten, och igen när resten har kommit:
    // träden ska aldrig saknas medan modellerna görs om.
    const draw = () => {
      const has = (st: string) => this.modelReady.get('stage:' + st);
      const g = this.group('trees');
      const q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), p = new THREE.Vector3(), one = new THREE.Vector3(1, 1, 1);
      const shown = new Set<number>();
      for (const st of stages) {
        const parts = has(st);
        if (!parts) continue;
        const mine = near.filter(i => this.treeList[i][2] === st);
        mine.forEach(i => shown.add(i));
        const mats = mine.map(i => {
          const [x, y, , rot] = this.treeList[i], turn = ((rot ?? treeTurn(x, y)) * Math.PI) / 180;   // som i spelet (tree_turn)
          return new THREE.Matrix4().compose(p.set(x, this.heightAt(x, y), -y), q.setFromAxisAngle(up, turn), one);
        });
        this.instanced(parts, mats, g);
      }
      if (this.far) {                                    // enkla former: göm de nya närmaste, visa de som lämnade
        const changed = [...this.hidden].filter(i => !shown.has(i)).concat([...shown].filter(i => !this.hidden.has(i)));
        this.hidden = shown;
        changed.forEach(i => this.placeFar(i));
        if (changed.length) this.farDirty();
      }
      this.showModelStatus();
    };
    draw();
    const missing = stages.filter(st => !this.modelReady.has('stage:' + st));
    if (!missing.length) return;
    this.treeBusy = true;
    await Promise.all(missing.map(st => this.model('stage', st)));
    this.treeBusy = false;
    if (this.treePending) { this.treePending = false; this.updateTrees(); return; }
    if (gen === this.tgen) draw();
  }

  /** Moddarnas byggnader, lådor tills modellen har laddats eller om den saknas. */
  private buildBuildings() {
    const gen = ++this.bgen, g = this.group('buildings'), list = this.buildings;
    this.movers.buildings = undefined;
    if (!list.length) return;
    const walls = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0),
                                          new THREE.MeshLambertMaterial({ color: 0x9c3b2e }), list.length);
    const roofShape = new THREE.Shape([new THREE.Vector2(-0.5, 0), new THREE.Vector2(0.5, 0), new THREE.Vector2(0, 0.5)]);
    const roofGeo = new THREE.ExtrudeGeometry(roofShape, { depth: 1, bevelEnabled: false }).translate(0, 0, -0.5);
    const roofs = new THREE.InstancedMesh(roofGeo, new THREE.MeshLambertMaterial({ color: 0x3b3b3b }), list.length);
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
    const rad = (deg: number) => (deg * Math.PI) / 180, zAxis = new THREE.Vector3(0, 0, 1);
    const detailMatrix = (b: Building3D) => {
      const dt = b.detail!;
      let y = this.heightAt(b.x, b.y), pitch = 0;
      if (dt.ends) {
        const [[ax, ay], [bx, by]] = dt.ends, ha = this.heightAt(ax, ay), hb = this.heightAt(bx, by);
        y = (ha + hb) / 2; pitch = Math.atan2(hb - ha, Math.hypot(bx - ax, by - ay) || 1);
      }
      return new THREE.Matrix4().makeTranslation(b.x, y + dt.lyft, -b.y)
        .multiply(new THREE.Matrix4().makeRotationY(rad(b.rot)))
        .multiply(new THREE.Matrix4().makeRotationAxis(zAxis, pitch))
        .multiply(new THREE.Matrix4().makeRotationY(rad(dt.alfa)))
        .multiply(new THREE.Matrix4().makeScale(...(b.scale || [1, 1, 1])))
        .multiply(new THREE.Matrix4().makeTranslation(-dt.mitt[0], 0, -dt.mitt[1]));
    };
    const place = (b: Building3D) => b.detail ? detailMatrix(b) : new THREE.Matrix4().compose(new THREE.Vector3(b.x, this.heightAt(b.x, b.y), -b.y),
      new THREE.Quaternion().setFromAxisAngle(up, (b.rot * Math.PI) / 180), new THREE.Vector3(...(b.scale || [1, 1, 1])));
    const flat = new THREE.Matrix4().makeScale(0, 0, 0);
    const setBox = (b: Building3D, i: number) => {
      if (b.detail) {                                     // en låda med modellens mått tills modellen har laddats
        const [sx, sy, sz] = b.detail.size;
        walls.setMatrixAt(i, detailMatrix(b).multiply(new THREE.Matrix4().makeTranslation(b.detail.mitt[0], 0, b.detail.mitt[1]))
          .multiply(new THREE.Matrix4().makeScale(Math.max(sx, 0.05), Math.max(sy, 0.05), Math.max(sz, 0.05))));
        roofs.setMatrixAt(i, flat);
        return;
      }
      const gy = this.heightAt(b.x, b.y), wall = Math.max(3, Math.min(8, Math.min(b.w, b.l) * 0.45));
      q.setFromAxisAngle(up, (b.rot * Math.PI) / 180);
      walls.setMatrixAt(i, m.compose(p.set(b.x, gy, -b.y), q, s.set(b.w, wall, b.l)));
      roofs.setMatrixAt(i, m.compose(p.set(b.x, gy + wall, -b.y), q, s.set(b.w * 1.05, Math.min(b.w, 12) * 0.7, b.l * 1.04)));
    };
    list.forEach(setBox);
    walls.castShadow = roofs.castShadow = walls.receiveShadow = true;
    g.add(walls, roofs);
    const byFile = new Map<string, number[]>();
    list.forEach((b, i) => {                              // en grupp per modell och färgval
      if (!b.file) return;
      const k = b.file + '|' + colorKey(b.colors);
      if (!byFile.has(k)) byFile.set(k, []);
      byFile.get(k)!.push(i);
    });
    const zero = new THREE.Matrix4().makeScale(0, 0, 0);
    const slots: [THREE.InstancedMesh, number][][] = list.map(() => []), loaded = new Uint8Array(list.length);
    this.movers.buildings = inside => {                    // bara höjden under dem: flytta, bygg inte om
      list.forEach((b, i) => {
        if (!inside(b.x, b.y)) return;
        if (!loaded[i]) setBox(b, i);
        if (!slots[i].length) return;
        const mm = place(b);
        for (const [im, k] of slots[i]) { im.setMatrixAt(k, mm); im.instanceMatrix.needsUpdate = true; }
      });
      walls.instanceMatrix.needsUpdate = roofs.instanceMatrix.needsUpdate = true; this.dirty = true;
      return true;
    };
    for (const [, idx] of byFile) {
      this.model('ref', list[idx[0]].file!, list[idx[0]].colors).then(parts => {
        if (!parts || gen !== this.bgen) return;
        for (const im of this.instanced(parts, idx.map(i => place(list[i])), g)) idx.forEach((i, k) => slots[i].push([im, k]));
        idx.forEach(i => { walls.setMatrixAt(i, zero); roofs.setMatrixAt(i, zero); loaded[i] = 1; });
        walls.instanceMatrix.needsUpdate = roofs.instanceMatrix.needsUpdate = true;
        this.dirty = true;
        this.showModelStatus();
      });
    }
  }

  /** Linjen pts draperad på marken, med en punkt var 2:a meter mellan hörnen. */
  private drape(pts: Pt[], closed?: boolean): THREE.Vector3[] {
    const lift = OVERLAY_LIFT;
    const out: THREE.Vector3[] = [];
    const all = closed && pts.length > 2 ? [...pts, pts[0]] : pts;
    for (let i = 0; i < all.length; i++) {
      const [x0, y0] = all[i];
      out.push(new THREE.Vector3(x0, this.heightAt(x0, y0) + lift, -y0));
      if (i < all.length - 1) {                            // följ marken mellan punkterna
        const [x1, y1] = all[i + 1], n = Math.min(400, Math.floor(Math.hypot(x1 - x0, y1 - y0) / (this.detail?.cell ?? 2)));
        for (let k = 1; k < n; k++) {
          const x = x0 + ((x1 - x0) * k) / n, y = y0 + ((y1 - y0) * k) / n;
          out.push(new THREE.Vector3(x, this.heightAt(x, y) + lift, -y));
        }
      }
    }
    return out;
  }

  /** Det som ritas och väljs i editorn, draperat på marken. */
  private buildOverlay(live: boolean) {
    const o = live ? this.overlayLive : this.overlay, g = this.group(live ? 'overlayLive' : 'overlay');
    const lift = OVERLAY_LIFT, objs: { line: THREE.Line; l: Line3D; bb: [number, number, number, number] }[] = [];
    this.overlayObjs[live ? 1 : 0] = objs;
    for (const l of o.lines) {
      if (!l.pts || l.pts.length < 2) continue;
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(this.drape(l.pts, l.closed)),
                                  new THREE.LineBasicMaterial({ color: l.color, depthTest: false, transparent: true }));
      line.renderOrder = 999; g.add(line);
      const xs = l.pts.map(q => q[0]), ys = l.pts.map(q => q[1]);
      objs.push({ line, l, bb: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] });
    }
    const byColor = new Map<number, Pt[]>();
    for (const pt of o.points) { if (!byColor.has(pt.color)) byColor.set(pt.color, []); byColor.get(pt.color)!.push(pt.p); }
    for (const [color, pts] of byColor) {
      const geo = new THREE.BufferGeometry().setFromPoints(pts.map(([x, y]) => new THREE.Vector3(x, this.heightAt(x, y) + lift, -y)));
      const ps = new THREE.Points(geo, new THREE.PointsMaterial({ color, size: 9, sizeAttenuation: false, depthTest: false, transparent: true }));
      ps.renderOrder = 1000; g.add(ps);
    }
  }

  private showModelStatus() {
    const { fel, ok, asked, done } = this.modelInfo, f = fel.size;
    const wait = asked > done ? `gör om modeller: ${done} av ${asked}, ` : '';    // lådorna är tillfälliga
    this.status(wait + `${ok} modeller` + (f ? `, ${f} saknas` : ''), [...fel].slice(0, 20).join('\n'));
  }

  // --- Redigering: händelserna går till editorns verktyg i kartans meter -------------------------
  private setupEditing() {
    const dom = this.renderer.domElement, ray = new THREE.Raycaster();
    const aim = (x: number, y: number) => {
      const r = dom.getBoundingClientRect();
      ray.setFromCamera(new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, (-(y - r.top) / r.height) * 2 + 1), this.camera);
      return ray;
    };
    // Klick på en byggnad, ett träd eller en maskin: punkten under modellen, så att editorn väljer
    // just den och inte marken bakom.
    const objectAt = (e: MouseEvent): Pt | null => {
      const groups = ['buildings', 'trees', 'vehicles'].map(n => this.groups[n]).filter(Boolean);
      const hits = aim(e.clientX, e.clientY).intersectObjects(groups, true).filter(h => h.instanceId !== undefined);
      if (!hits.length) return null;
      const m = new THREE.Matrix4(), p = new THREE.Vector3();
      (hits[0].object as THREE.InstancedMesh).getMatrixAt(hits[0].instanceId!, m);
      p.setFromMatrixPosition(m);
      return [p.x, -p.z];
    };
    // Hur många meter 8 pixlar är vid punkten (för att träffa punkter och linjer).
    const tolAt = (p: Pt) => {
      const d = this.camera.position.distanceTo(new THREE.Vector3(p[0], this.heightAt(p[0], p[1]), -p[1]));
      return (8 * 2 * d * Math.tan((this.camera.fov * Math.PI) / 360)) / Math.max(1, dom.clientHeight);
    };
    const ev = (e: PointerEvent | MouseEvent, objects: boolean): Pointer3D | null => {
      const r = aim(e.clientX, e.clientY).ray, at = objects && this.pickModels ? objectAt(e) : null;
      // En dragning följer ett vågrätt plan i höjd med det man tog tag i, så att den inte hoppar
      // mellan marken bakom en modell och marken under den.
      const y0 = at ? this.heightAt(at[0], at[1]) : plane;
      let p: Pt | null = null;
      if (y0 !== null && Math.abs(r.direction.y) > 1e-4) {
        const t = (y0 - r.origin.y) / r.direction.y;
        if (t > 0) { const q = r.origin.clone().addScaledVector(r.direction, t); p = [q.x, -q.z]; }
      }
      p ||= this.groundHit(r);
      if (!p) return null;
      return { p, at, tol: tolAt(p), e };
    };
    let plane: number | null = null;
    let down: { x: number; y: number; button: number; edit: boolean } | null = null, lift: { x: number; y: number } | null = null;
    let hoverT = 0;
    dom.addEventListener('pointerdown', e => {                 // före OrbitControls (capture): redigering går först
      (document.activeElement as HTMLElement | null)?.blur?.();
      if (!this.h) return;
      if (e.button === 1) {                                    // scrollhjulet nedtryckt: höjd och sidled
        e.preventDefault(); e.stopImmediatePropagation(); dom.setPointerCapture(e.pointerId);
        lift = { x: e.clientX, y: e.clientY };
        return;
      }
      down = { x: e.clientX, y: e.clientY, button: e.button, edit: false };
      if (e.button !== 0) return;
      plane = null;
      const x = ev(e, true);
      if (x) plane = this.heightAt(x.at?.[0] ?? x.p[0], x.at?.[1] ?? x.p[1]);
      if (x && this.on.down(x)) {                              // ett handtag, en byggnad eller pensel: dra, vrid inte
        down.edit = true; e.stopImmediatePropagation(); dom.setPointerCapture(e.pointerId);
        return;
      }
      plane = null;
      this.pivotToCenter();                                    // vrid runt punkten mitt i vyn
    }, { capture: true });
    dom.addEventListener('mousedown', e => { if (e.button === 1) e.preventDefault(); });   // ingen autoscroll i Windows
    dom.addEventListener('pointermove', e => {
      if (lift) {
        const dx = e.clientX - lift.x, dy = e.clientY - lift.y, k = this.camera.position.distanceTo(this.controls.target) * 0.0025 + 0.05;
        lift = { x: e.clientX, y: e.clientY };
        const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrix, 0).setY(0).normalize();
        const d = right.multiplyScalar(-dx * k).add(new THREE.Vector3(0, -dy * k, 0));   // dra uppåt: högre
        this.camera.position.add(d); this.controls.target.add(d);
        return;
      }
      if (down?.edit) { const x = ev(e, false); if (x) this.on.move(x); return; }
      if (down) return;
      const now = performance.now();
      if (now - hoverT > 80) { hoverT = now; const x = ev(e, true); if (x) this.on.hover(x); }
    });
    dom.addEventListener('pointerup', e => {
      if (lift) { lift = null; return; }
      if (!down) return;
      const moved = Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5, was = down;
      down = null;
      if (was.button !== 0) return;
      const x = ev(e, !was.edit);
      if (was.edit) { if (x) this.on.up(x); else this.on.up({ p: [0, 0], at: null, tol: 1, e }); }
      plane = null;
      if (!moved && x) this.on.click(x);
    });
    dom.addEventListener('dblclick', e => { const x = ev(e, false); if (x) this.on.dblclick(x); });
    dom.addEventListener('contextmenu', e => {                // högerklick: ta bort punkt (om musen inte flyttats)
      e.preventDefault();
      const x = ev(e, false);
      if (x) this.on.contextmenu(x);
    });
  }

  /** Vridpunkten till marken mitt i vyn, utan att kameran rör sig. */
  private pivotToCenter() {
    const ray = new THREE.Raycaster();
    ray.setFromCamera(new THREE.Vector2(0, 0), this.camera);
    const h = this.groundHit(ray.ray);
    if (!h) return;
    const p = new THREE.Vector3(h[0], this.heightAt(h[0], h[1]), -h[1]);
    if (p.distanceTo(this.camera.position) > 8) this.controls.target.copy(p);   // inte en punkt precis framför kameran
  }

  // --- Vykuben uppe till höger: visar riktningen, klick på en sida, kant eller ett hörn byter vy -------
  private setupCube(cv: HTMLCanvasElement) {
    const size = 120;
    cv.width = cv.height = size * 2;
    this.cubeRenderer = new THREE.WebGLRenderer({ canvas: cv, alpha: true, antialias: true });
    const label = (text: string, bg: string) => {
      const c = document.createElement('canvas'); c.width = c.height = 128;
      const g = c.getContext('2d')!;
      g.fillStyle = bg; g.fillRect(0, 0, 128, 128); g.strokeStyle = '#7a8796'; g.lineWidth = 6; g.strokeRect(3, 3, 122, 122);
      g.fillStyle = '#1f2a36'; g.font = `bold ${text.length > 2 ? 30 : 52}px system-ui, sans-serif`;
      g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, 64, 66);
      const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
      return new THREE.MeshBasicMaterial({ map: t });
    };
    // BoxGeometry-sidorna: +x (öster), -x (väster), +y (upp), -y (ned), +z (söder), -z (norr)
    this.cube = new THREE.Mesh(new THREE.BoxGeometry(1.4, 1.4, 1.4),
      [label('Ö', '#e8eef5'), label('V', '#e8eef5'), label('OVAN', '#d7e6f7'), label('UNDER', '#e8eef5'),
       label('S', '#e8eef5'), label('N', '#e8eef5')]);
    this.cubeScene.add(this.cube);
    const axis = (dir: THREE.Vector3, color: number, text: string) => {
      const o = new THREE.Vector3(-0.85, -0.85, 0.85), to = o.clone().addScaledVector(dir, 1.25);
      this.cubeScene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([o, to]), new THREE.LineBasicMaterial({ color })));
      const c = document.createElement('canvas'); c.width = c.height = 64;
      const g = c.getContext('2d')!; g.fillStyle = `#${color.toString(16).padStart(6, '0')}`; g.font = 'bold 44px system-ui';
      g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, 32, 34);
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
      sp.position.copy(to).addScaledVector(dir, 0.18); sp.scale.setScalar(0.35); this.cubeScene.add(sp);
    };
    axis(new THREE.Vector3(1, 0, 0), 0xd23b3b, 'X'); axis(new THREE.Vector3(0, 1, 0), 0x2f9e44, 'Y'); axis(new THREE.Vector3(0, 0, 1), 0x2b6cd6, 'Z');
    const ray = new THREE.Raycaster();
    let drag: { x: number; y: number; moved: boolean } | null = null;
    cv.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: e.clientY, moved: false }; cv.setPointerCapture(e.pointerId); e.stopPropagation(); });
    cv.addEventListener('pointermove', e => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 2) drag.moved = true;
      drag.x = e.clientX; drag.y = e.clientY;
      if (drag.moved) this.orbitBy(-dx * 0.012, -dy * 0.012);
    });
    cv.addEventListener('pointerup', e => {
      const was = drag; drag = null;
      if (!was || was.moved) return;
      const r = cv.getBoundingClientRect();
      ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, (-(e.clientY - r.top) / r.height) * 2 + 1), this.cubeCam);
      const hit = ray.intersectObject(this.cube!)[0];
      if (!hit) return;
      const p = hit.point, dir = new THREE.Vector3(...(['x', 'y', 'z'] as const).map(k => (Math.abs(p[k]) > 0.45 ? Math.sign(p[k]) : 0)));
      this.viewFrom(dir);                                       // sida, kant eller hörn efter var man klickade
    });
  }

  home() { this.viewFrom(new THREE.Vector3(0, 0.62, 0.78), 650); }

  /** Vrid kameran runt vridpunkten (vinklar i radianer). */
  orbitBy(dTheta: number, dPhi: number) {
    const t = this.controls.target, off = this.camera.position.clone().sub(t), sph = new THREE.Spherical().setFromVector3(off);
    sph.theta += dTheta;
    sph.phi = Math.max(0.001, Math.min(this.controls.maxPolarAngle, sph.phi + dPhi));
    this.camera.position.copy(t).add(new THREE.Vector3().setFromSpherical(sph));
    this.camera.lookAt(t);
  }

  /** Mjukt till en vy från riktningen dir (från vridpunkten mot kameran). */
  viewFrom(dir: THREE.Vector3, dist?: number) {
    if (dir.lengthSq() === 0) return;
    if (dir.y < 0) dir.y = 0;            // aldrig under marken
    dir.normalize();
    if (Math.abs(dir.y) > 0.999) dir.set(0, 1, 0.002).normalize();   // rakt uppifrån, med norr uppåt
    this.pivotToCenter();
    const t = this.controls.target, from = this.camera.position.clone().sub(t);
    const d = dist || from.length(), to = dir.clone().multiplyScalar(d), start = performance.now();
    const q0 = new THREE.Quaternion(), q = new THREE.Quaternion().setFromUnitVectors(from.clone().normalize(), dir);
    const step = (now: number) => {
      const k = Math.min(1, (now - start) / 350), e = k * k * (3 - 2 * k);
      const v = from.clone().normalize().applyQuaternion(q0.clone().slerp(q, e)).multiplyScalar(from.length() + (to.length() - from.length()) * e);
      this.camera.position.copy(t).add(v); this.camera.lookAt(t);
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  private renderCube() {
    if (!this.cubeRenderer) return;
    const off = this.camera.position.clone().sub(this.controls.target).normalize().multiplyScalar(4.4);
    this.cubeCam.position.copy(off); this.cubeCam.up.copy(this.camera.up); this.cubeCam.lookAt(0, 0, 0);
    this.cubeRenderer.render(this.cubeScene, this.cubeCam);
  }

  /** Första punkten där strålen når marken: [x österut, y norrut]. */
  groundHit(r: THREE.Ray): Pt | null {
    if (!this.h) return null;
    const p = r.origin.clone(), d = r.direction;
    let t = 0, prev: number | null = null;
    for (let i = 0; i < 4000 && t < 12000; i++) {
      p.copy(r.origin).addScaledVector(d, t);
      const above = p.y - this.heightAt(p.x, -p.z);
      if (above <= 0) {
        if (prev === null) return [p.x, -p.z];
        let a = prev, b = t;                                  // halvera fram till marken
        for (let k = 0; k < 20; k++) {
          const m = (a + b) / 2; p.copy(r.origin).addScaledVector(d, m);
          if (p.y - this.heightAt(p.x, -p.z) > 0) a = m; else b = m;
        }
        p.copy(r.origin).addScaledVector(d, b);
        return [p.x, -p.z];
      }
      prev = t; t += Math.max(0.25, above * 0.5);
    }
    return null;
  }

  private loop() {
    if (!this.visible) return;
    this.frame = requestAnimationFrame(() => this.loop());
    this.controls.update();
    const c = this.camera.position, tt = this.controls.target;
    const cam = `${c.x.toFixed(3)},${c.y.toFixed(3)},${c.z.toFixed(3)},${tt.x.toFixed(3)},${tt.y.toFixed(3)},${tt.z.toFixed(3)}`;
    if (cam !== this.lastCam) { this.lastCam = cam; this.dirty = true; }
    const p = this.camera.position, ground = this.heightAt(p.x, -p.z) + 1.8;
    if (p.y < ground) p.y = ground;     // aldrig under marken
    const t = this.controls.target, sl = this.sunLight;
    sl.target.position.copy(t); sl.position.copy(t).addScaledVector(this.sun, 800);    // skuggorna följer kameran
    if (this.h && (!this.detailAt || Math.hypot(t.x - this.detailAt[0], -t.z - this.detailAt[1]) > this.detailSide / 4)) this.updateDetail();
    const near = this.camera.position.distanceTo(t) <= GRASS_VIEW;
    if (near !== this.grassNear) { this.grassNear = near; this.grassAt = null; }
    if (this.h && this.detail && (!this.grassAt || Math.hypot(t.x - this.grassAt[0], -t.z - this.grassAt[1]) > GRASS_R / 3)) this.updateGrass();
    if (this.h && (!this.treeCenter || Math.hypot(t.x - this.treeCenter[0], -t.z - this.treeCenter[1]) > MOVE_UPDATE)) this.updateTrees();
    if (!this.dirty) return;
    this.dirty = false;
    this.renderer.render(this.scene, this.camera);
    this.renderCube();
  }
}
