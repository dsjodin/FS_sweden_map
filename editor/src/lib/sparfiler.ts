// Skriven av scripts/sparfiler.py (python scripts/sparfiler.py --ts). Ändra inte här, ändra modellerna där.
// Sparfilerna i maps/<namn>/. Koordinater i meter från kartans mitt: x österut, y norrut.

export type Pt = [number, number];
export type GrassKind = "klippt" | "kort" | "mellan" | "högt" | "örter";
export type TerrainForm = "lyft" | "kulle" | "plan";

/** Placerad moddbyggnad (byggnader.json). */
export interface Placed {
  ref: number | string;
  file: string;
  mod: string | null;
  name: string;
  thumb?: string | null;
  w: number;
  l: number;
  x: number;
  y: number;
  rot: number;
  /** Miljöbyggnad: fast modell i kartans i3d, utan funktion i spelet, som kan skalas (miljobyggnader.py). */
  miljo?: boolean;
  /** Skala på bredd, höjd och längd för en miljöbyggnad; w och l är redan skalade. */
  skala?: [number, number, number];
  /** Egna färger per material för en miljöbyggnad: materialId → "#rrggbb" (farger.py). */
  farger?: Record<string, string>;
}

export interface Vagren {
  bredd: number;
  typ: string;
}

export interface Dike {
  bredd: number;
  djup: number;
}

export interface Vagbank {
  utjamning: number;
  slant: number;
}

/** Höjden inom en yta (drawings.terrain): lyft höjer eller sänker, kulle är högst mitt i ytan, plan planar. */
export interface Terrang {
  form: TerrainForm;
  meter: number;
  kant: number;
}

/** En ritning (ritningar.json, scripts/drawings.py). */
export interface Drawing {
  kind: "yta" | "väg" | "vatten" | "träd" | "trädrad" | "plantering" | "bort" | "delning" | "höjddrag" | "höjdklon";
  type?: string;
  points?: Pt[];
  width?: number;
  profil?: string;
  kurva?: number;
  vagren?: Vagren;
  dike?: Dike;
  vagbank?: Vagbank;
  linjer?: "inga" | "mitt" | "kant" | "mitt och kant";
  bredd?: number;
  djup?: number;
  meter?: number;
  kalla?: Pt;
  styrka?: number;
  forma?: boolean;
  art?: string;
  avstand?: number;
  sidor?: number;
  forskjutning?: number;
  jitter?: number;
  blandad?: boolean;
  seed?: number;
  kant?: number;
  ersatter?: string;
  vad?: string;
  /** Ett utsatt träds vridning, grader (spelets y-vridning). */
  vridning?: number;
  /** En ihopslagen väg eller ett vattendrag ersätter också dessa från datan. */
  ersatter_fler?: string[];
  /** Hål i en yta (en övertagen tomt eller gårdsplan). */
  halen?: Pt[][];
  /** Ett övertaget fält behåller gröda och block. */
  grodkod?: number | null;
  block?: string;
  /** Gräsets höjd i spelet (gräs, tomt, gräshöjd). */
  grashojd?: GrassKind;
  /** Höjden inom ytan (alla ytor, och ytan höjd). */
  terrang?: Terrang;
}

/** Flytt av en maskin: vridning a (grader moturs) och förskjutning (tx, ty) m. */
export interface VehicleMove {
  a: number;
  tx: number;
  ty: number;
}

export interface NewVehicle {
  id: string;
  file: string;
  mod: string | null;
  name: string;
  x: number;
  y: number;
  rot: number;
}

/** Maskiner-läget (fordon_andringar.json, scripts/fordon.py). */
export interface VehicleEdits {
  flytt: Record<string, VehicleMove>;
  bort: string[];
  nya: NewVehicle[];
  lankar: [string, string][];
  lossa: string[];
}

/** Spannmålsmottagningens egen plats i Start-läget. */
export interface MillPlace {
  x: number;
  y: number;
  vridning: number;
}

/** En byggnad vid spannmålsmottagningen, i dess ram: dx längs ytans bredd, dy längs längden, rot relativt ytan. */
export interface MillBuilding {
  file: string;
  mod: string | null;
  name: string;
  w: number;
  l: number;
  dx: number;
  dy: number;
  rot: number;
}

/** Start-läget (start.json, build_map.load_start). */
export interface Start {
  gard: Pt | null;
  falt: Pt[];
  bredd: number;
  langd: number;
  vridning: number;
  byggnader: boolean;
  plana: boolean;
  /** Spannmålsmottagningen: saknas = bygget väljer, false = ingen, annars egen plats (build_map.load_start). */
  mottagning?: false | MillPlace;
  /** Spannmålsmottagningens yta i meter (saknas = millSize från servern), för både byggets och egen plats. */
  mottagning_bredd?: number;
  mottagning_langd?: number;
  /** Byggnader vid mottagningen (fs25_objects.mill_buildings): spelets grainMill är bara säljfunktionen. */
  mottagning_byggnader?: MillBuilding[];
}

/** Ett borttaget objekt ur placeringar.json (placeringar_bort.json, build_map.load_placements). */
export interface RemovedPlacement {
  filename: string;
  x: number;
  z: number;
}

/** Vald gröda för fältet som innehåller punkten. */
export interface CropChoice {
  punkt: Pt;
  groda: string;
}

/** Fält-läget (faltandringar.json, scripts/faltandringar.py): punkter inne i fälten och delningslinjer. */
export interface FieldEdits {
  groda: CropChoice[];
  dela: Pt[][];
  sla_ihop: Pt[][];
}

/** Det du ändrat på en bro (broar.json): gäller korsningen närmast (x, y). */
export interface BridgeSettings {
  x: number;
  y: number;
  typ?: "bro" | "trumma" | "vagbank";
  variant?: "betong" | "tra" | "sten" | "modd" | "plat";
  modell?: string | null;
  mod?: string | null;
  diameter?: number | null;
  langd?: number | null;
  bredd?: number | null;
  hojd?: number;
  racken?: "stal" | "tra" | "sten" | "inga";
  skift?: number;
  vridning?: number;
  lyft?: number;
}

/** Kanterna för hela kartan (kanter.json, build_map.load_edges), meter. */
export interface Kanter {
  akerkant: number;
  vagkant: number;
  vagren: number;
  /** Gräsets höjd på öppen mark. */
  gras_mark: GrassKind;
  /** Gräsets höjd på tomter. */
  gras_tomt: GrassKind;
  /** Slaget gräs närmast vägen, m. */
  slaget: number;
  /** Örter längs åkerkanterna, m. */
  akerren: number;
}
