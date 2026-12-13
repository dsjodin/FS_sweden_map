// Datan från byggeditor.py (/api/data). Koordinater i meter från kartans mitt: x österut, y norrut.
// Det som editorn sparar (sparfilerna) står i sparfiler.ts, som skrivs av scripts/sparfiler.py.
import type {
  BridgeSettings, Drawing, FieldEdits, Kanter, Klimat, Placed, Pt, RemovedPlacement, Start, VehicleEdits,
} from './sparfiler';
export type {
  BridgeSettings, CropChoice, DetailModel, Dike, Drawing, FieldEdits, GrassKind, Kanter, Klimat, MillBuilding, MillPlace, NewVehicle, Placed, Pt,
  RemovedPlacement, Season, Start, TerrainForm, Terrang, Vagbank, Vagren, VehicleEdits, VehicleMove,
} from './sparfiler';

export interface Building {          // Topografi 10:s byggnadskontur
  id: number; type: string; purpose: string; main: boolean; area: number;
  poly: Pt[]; cx: number; cy: number; length: number; width: number; angle: number;
}
export interface CatalogItem {       // moddbyggnad, eller spelets byggnad med mod null (mod_katalog.py)
  path: string; mod: string | null; name: string; category?: string; file: string;
  width: number; length: number; guess?: boolean; thumb?: string | null;
  no_image?: string | null;          // varför butiksbilden saknas (mod_katalog.py)
}
export interface Field { nr: number; fruit: string; ha: number; poly: Pt[]; halen?: Pt[][]; start?: boolean; mark_ha?: number; pris?: number }
/** En plats från senaste bygget (build/<namn>/platser.json). */
export interface Site { x: number; y: number; bredd: number; langd: number; vridning: number }
export interface Sites { gard?: Site | null; mottagning?: Site | null; mottagning_vald?: 'bygget' | 'egen' | 'ingen' }
/** Ett objekt från sparfilen (placeringar.json, import_savegame.py), i spelets koordinater (x österut, z söderut). */
export interface SavegamePlacement { filename: string; position: [number, number, number]; rotation?: [number, number, number]; mod?: string | null }
/** Vägar och vatten ur kartdatan för varningarna (byggeditor.land_shapes), också före första bygget. */
export interface LandShapes { roads: { cls: string; w: number; pts: Pt[] }[]; water: Pt[][]; streams: Pt[][] }
export interface Vehicle { id: string; file: string; group: string; x: number; y: number; h: number | null; rot: number; ny?: boolean }
export interface VehicleCatalogItem { file: string; name: string; brand?: string; category?: string; width?: number; length?: number; thumb?: string; mod?: string }
/** gren: höjden till lägsta gren i meter, för storlekar som servern har mätt (tradkrona.py). */
export interface TreeType { art: string; stage: string; label: string; swedish: boolean; gren?: number }
export interface GenRoad { id: string; klass: string; points: Pt[] }
export interface GenWater { id: string; klass: string; linje: boolean; points: Pt[] }
export interface Background { name: string; file: string; half: number }
/** Fält från senaste bygget före ritningarna (falt_bas.json). Delar av samma skifte har samma id. */
export interface BaseField { id: string; block: string; kod: number | null; groda: string; ha: number; poly: Pt[]; halen?: Pt[][] }
/** Tomt eller gårdsplan från datan (markytor.json). */
export interface LandArea { id: string; klass: 'tomt' | 'gårdsplan'; points: Pt[]; halen: Pt[][] }
export interface Data {
  title: string; half: number; buildings: Building[]; backgrounds: Background[]; catalog: CatalogItem[];
  placed: Placed[]; doors: Record<string, number>; drawings: Drawing[]; treeTypes: TreeType[];
  /** Träden från bygget: x, y, storlek och vridning i spelet (fs25_objects.tree_rotation). */
  genTrees: [number, number, string, (number | null)?][]; start: Partial<Start>; fields: Field[];
  vehicles: Vehicle[]; vehicleEdits: Partial<VehicleEdits>; vehicleCatalog: VehicleCatalogItem[]; farmSize: number;
  roads: GenRoad[]; waters: GenWater[]; profiles: Record<string, [string, number]>;
  waterLines: Record<string, [number, number]>; waterAreas: Record<string, number>;
  roadStyle: Record<string, [string, number]>;
  fieldsBase?: BaseField[]; landAreas?: LandArea[]; kanter?: Kanter; broar?: BridgeSettings[]; klimat?: Klimat;
  fieldEdits?: Partial<FieldEdits>; sites?: Sites; millSize?: number; millFile?: string; fruits?: string[];
  /** Lossningsytans mitt i mottagningens egen ram ([x, z] m), ur spelets grainMill.i3d (byggeditor.mill_trigger). */
  millTrigger?: [number, number] | null;
  /** Spelets gårdshus, maskinhall och silo (fs25_objects.FARM): meter längs gårdens bredd (dx) och längd (dz), vridning. */
  farmBuildings?: { file: string; dx: number; dz: number; ry: number }[];
  placements?: SavegamePlacement[]; placementsRemoved?: RemovedPlacement[]; land?: LandShapes;
  /** Sparfilernas versioner (byggeditor.file_version), som skickas med varje sparning. */
  versions?: Record<string, string>;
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
  marklager?: [number, number];     // marklagrens sida i punkter: underlaget och det som ett nytt bygge ger
  hojd?: [number, number];          // höjdkartans avstånd i m: underlaget och kartans inställning
}
export interface TextureInfo {
  files: string[]; unitSize: Record<string, number>; layers: string[]; colors: Record<string, number[]>;
  /** Vägarnas marklager (build_map.ROAD_LAYERS). */
  roadLayers?: string[];
  /** Texturernas version (ändras när spelets filer packas upp igen): i URL:en, så att webbläsaren sparar dem. */
  version?: number;
}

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

/** Vad en uppladdad fil kändes igen som (scripts/uppladdning.py). */
export type UploadSort = 'modd' | 'byggnader' | 'fordon' | 'speltexturer' | 'sparfil' | 'topografi10' | 'fastigheter';
export interface ServerFile { fil: string; storlek: number; tid: string }
/** Panelen Filer (byggeditor.py /api/filer): filerna på servern och katalogskripten efter uppladdningen. */
export interface FilesInfo {
  moddar: { namn: string; fil: string; storlek: number | null; tid: string | null; anvands: boolean; prefab: boolean; mapp?: boolean }[];
  spel: { byggnader: ServerFile[]; fordon: ServerFile[]; speltexturer: ServerFile[] };
  sparfil: ServerFile[];
  /** Moddar som kartan beror på men som inte finns i data/mods. */
  saknas: string[];
  arbetar: boolean; logg: string; omgang: number; fel: boolean; bygger: boolean; karta: string | null;
}

/** Startsidan och guiden för en ny karta (byggeditor.py /api/kartor, /k/<namn>/api/forbered, scripts/kartor.py). */
export type Phase = 'ny' | 'omrade' | 'data' | 'byggd';
export type SourceKey = 'osm' | 'omradesval' | 'falt' | 'hojd' | 'marktacke' | 'trad' | 'ortofoto' | 'fastigheter';
export type StepStatus = 'väntar' | 'kör' | 'klar' | 'fel' | 'hoppad' | 'avbruten';
export interface StepState { titel: string; status: StepStatus; orsak?: string }
export interface JobsStatus { arbetar: boolean; logg: string; omgang: number; fel: boolean; steg: StepState[] }
/** Lantmäteriets konto: från serverns miljö (.env) eller guidens formulär. Lösenordet skickas aldrig hit. */
export interface LmStatus { finns: boolean; kalla: 'miljo' | 'formular' | null; anvandare: string | null }
export interface MapStatus {
  namn: string; titel: string; storlek: number; mitt: { lat: number; lon: number }; beskrivning: string;
  lan: string | null; lan_namn: string | null; fas: Phase;
  /** När varje källa hämtades (ISO-tid), null om den saknas. */
  kallor: Record<SourceKey, string | null>;
  /** Källor som hämtades innan området ändrades. */
  inaktuell: string[];
  /** Länen (länskoder) som Topografi 10 finns för på servern, och om kartans län är ett av dem. */
  topografi: string[]; topografi_finns: boolean;
  /** Zip-filerna med Topografi 10 i data/topografi10/ på servern, och om de är uppackade. */
  topografi_zip?: { fil: string; storlek: number; uppackad: boolean }[];
  byggd: string | null; kontrollkarta: boolean;
  /** Guiden kör steg, eller kartan byggs. */
  arbetar: boolean; bygger: boolean; oppen?: boolean;
  steg?: JobsStatus | null; lm?: LmStatus;
}
export interface MapsOverview { kartor: MapStatus[]; lm: LmStatus; storlekar: number[]; uppladdning: boolean }
export interface Place { namn: string; lat: number; lon: number }

/** Årstiderna i klimat.json, i ordning. */
export type SeasonKey = 'var' | 'sommar' | 'host' | 'vinter';
/** Värdena för en årstid när allt är ifyllt (SMHI:s, eller med ändringarna ovanpå). */
export interface SeasonValues { tmin: number; tmax: number; sol: number; moln: number; regn: number; sno: number; hagel: number; tromb: number; dimma: number; dimma_ofta: number }
/** En av spelets klimatfiler (klimat.summary): per årstid vädertypernas vikter, temperaturspannet och markdimmans högsta täthet. */
export interface GameClimate {
  latitud: number | null;
  arstider: Partial<Record<SeasonKey, { vikter: Record<string, number>; tmin: number | null; tmax: number | null; dimma: number | null; dimma_min: number | null }>>;
}
export interface SmhiStation { id: number; namn: string; lat: number; lon: number; fran: number; km?: number }
/** /api/klimat/info (klimat.smhi_info). */
export interface KlimatInfo {
  stationer: SmhiStation[]; station: SmhiStation; nederbord_station: SmhiStation;
  smhi: { ar: [number, number]; arstider: Record<SeasonKey, { tmin: number | null; tmax: number | null; medel_min: number | null;
    medel_max: number | null; regn: number | null; sno: number | null; torrt: number | null }> };
  bas: 'mapEU' | 'mapUS' | 'mapAS'; standard: Record<SeasonKey, SeasonValues>; latitud_karta: number;
  spelkartor: Partial<Record<'mapEU' | 'mapUS' | 'mapAS', GameClimate>>; arstider: Record<SeasonKey, string>;
}
