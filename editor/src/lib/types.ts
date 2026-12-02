// Datan från byggeditor.py (/api/data) och det som editorn sparar. Koordinater i meter från kartans
// mitt: x österut, y norrut.
export type Pt = [number, number];

export interface Building {          // Topografi 10:s byggnadskontur
  id: number; type: string; purpose: string; main: boolean; area: number;
  poly: Pt[]; cx: number; cy: number; length: number; width: number; angle: number;
}
export interface CatalogItem {       // moddbyggnad, eller spelets byggnad med mod null (mod_katalog.py)
  path: string; mod: string | null; name: string; category?: string; file: string;
  width: number; length: number; guess?: boolean; thumb?: string | null;
  no_image?: string | null;          // varför butiksbilden saknas (mod_katalog.py)
}
export interface Placed {            // placerad moddbyggnad (byggnader.json)
  ref: number | string; file: string; mod: string | null; name: string; thumb?: string | null;
  w: number; l: number; x: number; y: number; rot: number;
  /** Miljöbyggnad: fast modell i kartans i3d, utan funktion i spelet, som kan skalas (miljobyggnader.py). */
  miljo?: boolean;
  /** Skala på bredd, höjd och längd för en miljöbyggnad; w och l är redan skalade. */
  skala?: [number, number, number];
  /** Egna färger per material för en miljöbyggnad: materialId → "#rrggbb" (farger.py). */
  farger?: Record<string, string>;
}
export interface Vagren { bredd: number; typ: string }
export interface Dike { bredd: number; djup: number }
export interface Vagbank { utjamning: number; slant: number }

/** Höjden inom en yta (drawings.terrain): lyft höjer eller sänker, kulle är högst mitt i ytan, plan planar. */
export type TerrainForm = 'lyft' | 'kulle' | 'plan';
export interface Terrang { form: TerrainForm; meter: number; kant: number }

export interface Drawing {           // ritningar.json (scripts/drawings.py)
  kind: 'yta' | 'väg' | 'vatten' | 'träd' | 'trädrad' | 'plantering' | 'bort'
    | 'delning'                      // bara medan en delningslinje ritas i Fält-läget (sparas i faltandringar.json)
    | 'höjddrag'                     // höjdpenseln: höjer (meter > 0) eller sänker marken längs draget, bredd m (drawings.stroke)
    | 'höjdklon';                    // klonpenseln: kopierar höjden från kalla (dx, dy) m bort, med styrka 0–1 (drawings.clone)
  type?: string; points?: Pt[];
  width?: number; profil?: string; kurva?: number; vagren?: Vagren; dike?: Dike; vagbank?: Vagbank;
  bredd?: number; djup?: number; meter?: number; kalla?: Pt; styrka?: number; forma?: boolean;
  art?: string; avstand?: number; sidor?: number; forskjutning?: number; jitter?: number;
  blandad?: boolean; seed?: number; kant?: number;
  ersatter?: string; vad?: string;
  vridning?: number;                 // ett utsatt träds vridning, grader (spelets y-vridning)
  ersatter_fler?: string[];          // en ihopslagen väg eller ett vattendrag ersätter också dessa från datan
  halen?: Pt[][];                    // hål i en yta (en övertagen tomt eller gårdsplan)
  grodkod?: number | null; block?: string;   // ett övertaget fält behåller gröda och block
  grashojd?: GrassKind;              // gräsets höjd i spelet (gräs, tomt, gräshöjd)
  terrang?: Terrang;                 // höjden inom ytan (alla ytor, och ytan höjd)
}
export interface Start {             // start.json
  gard: Pt | null; falt: Pt[]; bredd: number; langd: number; vridning: number;
  byggnader: boolean; plana: boolean;
  /** Spannmålsmottagningen: saknas = bygget väljer, false = ingen, annars egen plats (build_map.load_start). */
  mottagning?: false | { x: number; y: number; vridning: number };
  /** Spannmålsmottagningens yta i meter (saknas = millSize från servern), för både byggets och egen plats. */
  mottagning_bredd?: number; mottagning_langd?: number;
  /** Byggnader vid mottagningen (fs25_objects.mill_buildings): spelets grainMill är bara säljfunktionen. */
  mottagning_byggnader?: MillBuilding[];
}
/** En byggnad vid spannmålsmottagningen, i dess ram: dx längs ytans bredd, dy längs längden, rot relativt ytan. */
export interface MillBuilding { file: string; mod: string | null; name: string; w: number; l: number; dx: number; dy: number; rot: number }
export interface Field { nr: number; fruit: string; ha: number; poly: Pt[]; halen?: Pt[][]; start?: boolean; mark_ha?: number; pris?: number }
/** Fält-läget (maps/<namn>/faltandringar.json, scripts/faltandringar.py): punkter inne i fälten och delningslinjer. */
export interface FieldEdits { groda: { punkt: Pt; groda: string }[]; dela: Pt[][]; sla_ihop: Pt[][] }
/** En plats från senaste bygget (build/<namn>/platser.json). */
export interface Site { x: number; y: number; bredd: number; langd: number; vridning: number }
export interface Sites { gard?: Site | null; mottagning?: Site | null; mottagning_vald?: 'bygget' | 'egen' | 'ingen' }
/** Ett objekt från sparfilen (placeringar.json, import_savegame.py), i spelets koordinater (x österut, z söderut). */
export interface SavegamePlacement { filename: string; position: [number, number, number]; rotation?: [number, number, number]; mod?: string | null }
/** Ett borttaget objekt ur placeringar.json (placeringar_bort.json, build_map.load_placements). */
export interface RemovedPlacement { filename: string; x: number; z: number }
/** Vägar och vatten ur kartdatan för varningarna (byggeditor.land_shapes), också före första bygget. */
export interface LandShapes { roads: { cls: string; w: number; pts: Pt[] }[]; water: Pt[][]; streams: Pt[][] }
export interface Vehicle { id: string; file: string; group: string; x: number; y: number; h: number | null; rot: number; ny?: boolean }
export interface VehicleEdits {      // fordon_andringar.json (scripts/fordon.py)
  flytt: Record<string, { a: number; tx: number; ty: number }>;
  bort: string[];
  nya: { id: string; file: string; mod: string | null; name: string; x: number; y: number; rot: number }[];
  lankar: [string, string][];
  lossa: string[];
}
export interface VehicleCatalogItem { file: string; name: string; brand?: string; category?: string; width?: number; length?: number; thumb?: string; mod?: string }
export interface TreeType { art: string; stage: string; label: string; swedish: boolean }
export interface GenRoad { id: string; klass: string; points: Pt[] }
export interface GenWater { id: string; klass: string; linje: boolean; points: Pt[] }
export interface Background { name: string; file: string; half: number }
/** Fält från senaste bygget före ritningarna (falt_bas.json). Delar av samma skifte har samma id. */
export interface BaseField { id: string; block: string; kod: number | null; groda: string; ha: number; poly: Pt[]; halen?: Pt[][] }
/** Tomt eller gårdsplan från datan (markytor.json). */
export interface LandArea { id: string; klass: 'tomt' | 'gårdsplan'; points: Pt[]; halen: Pt[][] }
/** Kanterna för hela kartan (kanter.json), meter. */
export type GrassKind = 'klippt' | 'kort' | 'mellan' | 'högt' | 'örter';
export interface Kanter {
  akerkant: number; vagkant: number; vagren: number;   // m
  gras_mark: GrassKind; gras_tomt: GrassKind;         // gräsets höjd på öppen mark och tomter
  slaget: number; akerren: number;                    // m slaget närmast vägen, örter längs åkerkanterna
}

export interface Data {
  title: string; half: number; buildings: Building[]; backgrounds: Background[]; catalog: CatalogItem[];
  placed: Placed[]; doors: Record<string, number>; drawings: Drawing[]; treeTypes: TreeType[];
  /** Träden från bygget: x, y, storlek och vridning i spelet (fs25_objects.tree_rotation). */
  genTrees: [number, number, string, (number | null)?][]; start: Partial<Start>; fields: Field[];
  vehicles: Vehicle[]; vehicleEdits: Partial<VehicleEdits>; vehicleCatalog: VehicleCatalogItem[]; farmSize: number;
  roads: GenRoad[]; waters: GenWater[]; profiles: Record<string, [string, number]>;
  waterLines: Record<string, [number, number]>; waterAreas: Record<string, number>;
  roadStyle: Record<string, [string, number]>;
  fieldsBase?: BaseField[]; landAreas?: LandArea[]; kanter?: Kanter; broar?: BridgeSettings[];
  fieldEdits?: Partial<FieldEdits>; sites?: Sites; millSize?: number; millFile?: string; fruits?: string[];
  /** Lossningsytans mitt i mottagningens egen ram ([x, z] m), ur spelets grainMill.i3d (byggeditor.mill_trigger). */
  millTrigger?: [number, number] | null;
  /** Spelets gårdshus, maskinhall och silo (fs25_objects.FARM): meter längs gårdens bredd (dx) och längd (dz), vridning. */
  farmBuildings?: { file: string; dx: number; dz: number; ry: number }[];
  placements?: SavegamePlacement[]; placementsRemoved?: RemovedPlacement[]; land?: LandShapes;
  /** Sparfilernas versioner (byggeditor.file_version), som skickas med varje sparning. */
  versions?: Record<string, string>;
}

/** Det du ändrat på en bro (maps/<namn>/broar.json): gäller korsningen närmast (x, y). */
export interface BridgeSettings {
  x: number; y: number;
  typ?: 'bro' | 'trumma' | 'vagbank'; variant?: 'betong' | 'tra' | 'sten' | 'modd' | 'plat'; modell?: string | null; mod?: string | null;
  diameter?: number | null;
  langd?: number | null; bredd?: number | null; hojd?: number; racken?: 'stal' | 'tra' | 'sten' | 'inga';
  skift?: number; vridning?: number; lyft?: number;
}
/** En korsning mellan väg och vatten med sin bro, från förhandsvisningen (broar.for_editor). */
export interface Bridge {
  id: string; x: number; y: number; angle: number; span: number; road: number; water: string; h: number;
  typ: 'bro' | 'trumma' | 'vagbank'; variant: 'betong' | 'tra' | 'sten' | 'modd' | 'plat'; modell: string | null;
  flow: number; wide: number; diameter: number | null;   // vattnets riktning (grader) och bredd, trummans rör
  ror?: number;                      // halva rörets längd när vattnet följer vägen en bit (broar._ends), m
  langd: number; bredd: number; hojd: number; racken: 'stal' | 'tra' | 'sten' | 'inga'; skift: number; vridning: number; lyft: number;
  mesh: [string, [number, number, number][], [number, number, number][], [number, number, number][]][];
}

export interface PreviewMeta {
  ok: boolean; version: number; ms: number; n: number; cell: number; size: number; labelRes: number;
  layers: string[]; water: [string, [number, number, number][], [number, number, number][]][];
  tider?: Record<string, number>;   // ms per del (forhandsvisning.py)
  hojdandring?: [number, number];   // största sänkning och höjning av ritade ytor, höjddrag och kloner, m
  broar?: Bridge[];
}
export interface TextureInfo { files: string[]; unitSize: Record<string, number>; layers: string[]; colors: Record<string, number[]> }

export interface Proposal { id: number; typ: 'ritning' | 'byggnad' | 'bort' | 'start' | 'startfalt'; text: string; data: any }
export interface ClaudeStatus {
  available?: boolean; why?: string; running: boolean; error?: string | null; log: string[]; answer?: string;
  proposals: Proposal[]; usage?: { input: number; output: number; cache_read: number; cache_write: number }; usd?: number;
}

/** Kartans zip-fil från senaste bygget och dess moddberoenden (byggeditor.py /api/karta, kartfil.py). */
export interface MapFile {
  finns: boolean; namn: string; storlek: number; tid: string | null; bygger: boolean;
  beroenden: { namn: string; finns: boolean }[];
}
