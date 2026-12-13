#!/usr/bin/env python3
"""Byggeditorns sparfiler i maps/<namn>/ (och maps/modellriktning.json): formatet för varje fil, på ett ställe.

Modellerna här är det som gäller för filerna:

- byggeditor.py kontrollerar varje sparning mot dem och vägrar (400) det som inte stämmer, till exempel
  ett fält som bytt namn eller en siffra som blivit text. Då skrivs filen inte, och editorn säger vad
  som var fel.
- editorns typer (editor/src/lib/sparfiler.ts) skrivs av det här skriptet, så att editorn och servern
  inte kan glida isär. Ändra här och kör  python scripts/sparfiler.py --ts  (CI kontrollerar att filen
  är aktuell).
- bygget läser filerna som förut (drawings.load, build_map.load_start, broar.load m.fl.), med standardvärden
  för det som saknas.

Kontrollera filerna som finns för en karta (till exempel efter en uppdatering):
    python scripts/sparfiler.py --kontrollera [--map tysslinge]

Koordinater i meter från kartans mitt: x österut, y norrut.
"""
import argparse
import inspect
import json
import sys
import types
import typing
from pathlib import Path
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

ROOT = Path(__file__).resolve().parent.parent
TS_FILE = ROOT / "editor" / "src" / "lib" / "sparfiler.ts"

Pt = tuple[float, float]
GrassKind = Literal["klippt", "kort", "mellan", "högt", "örter"]
TerrainForm = Literal["lyft", "kulle", "plan"]
# Namn i TypeScript för typer som inte är modeller (i den ordning de skrivs ut).
ALIASES = {"Pt": Pt, "GrassKind": GrassKind, "TerrainForm": TerrainForm}


# Ett fält som får saknas och också får vara null, där null betyder något ("ingen", "som standard"):
# Annotated[Optional[X], NULL]. I TypeScript blir det  namn?: X | null. Andra fält som får saknas blir  namn?: X.
NULL = "null"


class Model(BaseModel):
    """Strikt: inga okända fält, och inga tal som text eller 0/1 som sant/falskt."""
    model_config = ConfigDict(strict=True, extra="forbid")


# --- byggnader.json -------------------------------------------------------------------------------------------

class Placed(Model):
    """Placerad moddbyggnad (byggnader.json)."""
    ref: Union[float, str]
    file: str
    mod: Optional[str]
    name: str
    thumb: Annotated[Optional[str], NULL] = None
    w: float
    l: float  # noqa: E741
    x: float
    y: float
    rot: float
    miljo: Optional[bool] = Field(None, description="Miljöbyggnad: fast modell i kartans i3d, utan funktion i "
                                                    "spelet, som kan skalas (miljobyggnader.py).")
    skala: Optional[tuple[float, float, float]] = Field(
        None, description="Skala på bredd, höjd och längd för en miljöbyggnad; w och l är redan skalade.")
    farger: Optional[dict[str, str]] = Field(
        None, description="Egna färger per material för en miljöbyggnad: materialId → \"#rrggbb\" (farger.py).")


# --- ritningar.json -------------------------------------------------------------------------------------------

class Vagren(Model):
    bredd: float
    typ: str


class Dike(Model):
    bredd: float
    djup: float
    torrt: Optional[bool] = Field(None, description="Dikena utan vatten: bara rännan, med gräs i botten.")


class Vagbank(Model):
    utjamning: float
    slant: float


class Terrang(Model):
    """Höjden inom en yta (drawings.terrain): lyft höjer eller sänker, kulle är högst mitt i ytan, plan planar."""
    form: TerrainForm
    meter: float
    kant: float


DrawingKind = Literal["yta", "väg", "vatten", "träd", "trädrad", "plantering", "bort",
                      "delning",     # bara medan en delningslinje ritas i Fält-läget (sparas i faltandringar.json)
                      "höjddrag",    # höjdpenseln: höjer (meter > 0) eller sänker marken längs draget (drawings.stroke)
                      "höjdklon",    # klonpenseln: kopierar höjden från kalla (dx, dy) m bort (drawings.clone)
                      "staket",      # en modell (sektion) upprepad längs linjen, med stolpar i skarvarna (detaljer.py)
                      "dekoration"]  # en modell på en punkt, till exempel en flaggstång eller en bänk (detaljer.py)


class DetailModel(Model):
    """Modellen till ett staket, dess stolpar eller en dekoration (detaljer.py). Måtten läses av byggeditorn ur
    modellen när den väljs (modeller.convert, "bbox"), så att editorn och bygget lägger ut den likadant."""
    fil: str = Field(description="Byggnadens XML eller en i3d-fil, som i katalogen ($moddir$Modd/... eller $data/...).")
    nod: Optional[str] = Field(None, description="En del av modellen: nodens väg i i3d-filens scen, till exempel "
                                                 "\"0>2\" (modeller.split_part). Utan nod: hela modellen.")
    namn: Optional[str] = None
    mod: Annotated[Optional[str], NULL] = None
    matt: Optional[tuple[float, float, float]] = Field(None, description="Modellens (delens) storlek i x, y och z, m.")
    mitt: Optional[tuple[float, float, float]] = Field(None, description="Mitten av modellens utbredning, m.")


class Drawing(Model):
    """En ritning (ritningar.json, scripts/drawings.py)."""
    kind: DrawingKind
    type: Optional[str] = None
    points: Optional[list[Pt]] = None
    width: Optional[float] = None
    profil: Optional[str] = None
    kurva: Optional[float] = None
    vagren: Optional[Vagren] = None
    dike: Optional[Dike] = None
    vagbank: Optional[Vagbank] = None
    bredd: Optional[float] = None
    djup: Optional[float] = None
    meter: Optional[float] = None
    kalla: Optional[Pt] = None
    styrka: Optional[float] = None
    forma: Optional[bool] = None
    art: Optional[str] = None
    avstand: Optional[float] = None
    sidor: Optional[float] = None
    forskjutning: Optional[float] = None
    jitter: Optional[float] = None
    blandad: Optional[bool] = None
    seed: Optional[float] = None
    kant: Optional[float] = None
    ersatter: Optional[str] = None
    vad: Optional[str] = None
    vridning: Optional[float] = Field(None, description="Ett utsatt träds vridning, grader (spelets y-vridning).")
    torrt: Optional[bool] = Field(None, description="Ett ritat dike utan vatten: bara rännan, med gräs i botten.")
    fri_hojd: Optional[float] = Field(None, description="Fri höjd under kronan, m (träd, trädrad, plantering): "
                                                        "prydnadsträd med lyft krona och bara stammen som kollision "
                                                        "(tradkrona.py). Saknas: spelets eget träd.")
    ersatter_fler: Optional[list[str]] = Field(
        None, description="En ihopslagen väg eller ett vattendrag ersätter också dessa från datan.")
    halen: Optional[list[list[Pt]]] = Field(None, description="Hål i en yta (en övertagen tomt eller gårdsplan).")
    grodkod: Annotated[Optional[float], NULL] = Field(None, description="Ett övertaget fält behåller gröda och block.")
    block: Optional[str] = None
    grashojd: Optional[GrassKind] = Field(None, description="Gräsets höjd i spelet (gräs, tomt, gräshöjd).")
    terrang: Optional[Terrang] = Field(None, description="Höjden inom ytan (alla ytor, och ytan höjd).")
    modell: Optional[DetailModel] = Field(None, description="Staketets sektion eller dekorationens modell.")
    stolpe: Optional[DetailModel] = Field(None, description="Staketets stolpe, i varje skarv och i ändarna.")
    luta: Optional[bool] = Field(None, description="Staketets sektioner lutar med marken (annars vågräta).")
    strack: Optional[bool] = Field(None, description="Staketets sektioner sträcks eller krymps så att de möts i "
                                                     "varje skarv (standard), annars står de i sin egen längd.")
    skala: Optional[tuple[float, float, float]] = Field(None, description="Skala i modellens x, y och z.")
    lyft: Optional[float] = Field(None, description="Höjd över marken, m (negativ: ned i marken).")


# --- start.json -----------------------------------------------------------------------------------------------

class MillPlace(Model):
    """Spannmålsmottagningens egen plats i Start-läget."""
    x: float
    y: float
    vridning: float


class MillBuilding(Model):
    """En byggnad vid spannmålsmottagningen, i dess ram: dx längs ytans bredd, dy längs längden, rot relativt ytan."""
    file: str
    mod: Optional[str]
    name: str
    w: float
    l: float  # noqa: E741
    dx: float
    dy: float
    rot: float


class Start(Model):
    """Start-läget (start.json, build_map.load_start)."""
    gard: Optional[Pt]
    falt: list[Pt]
    bredd: float
    langd: float
    vridning: float
    byggnader: bool
    plana: bool
    mottagning: Optional[Union[Literal[False], MillPlace]] = Field(
        None, description="Spannmålsmottagningen: saknas = bygget väljer, false = ingen, annars egen plats "
                          "(build_map.load_start).")
    mottagning_bredd: Optional[float] = Field(
        None, description="Spannmålsmottagningens yta i meter (saknas = millSize från servern), för både byggets "
                          "och egen plats.")
    mottagning_langd: Optional[float] = None
    mottagning_byggnader: Optional[list[MillBuilding]] = Field(
        None, description="Byggnader vid mottagningen (fs25_objects.mill_buildings): spelets grainMill är bara "
                          "säljfunktionen.")


# --- faltandringar.json ---------------------------------------------------------------------------------------

class CropChoice(Model):
    """Vald gröda för fältet som innehåller punkten."""
    punkt: Pt
    groda: str


class FieldEdits(Model):
    """Fält-läget (faltandringar.json, scripts/faltandringar.py): punkter inne i fälten och delningslinjer."""
    groda: list[CropChoice]
    dela: list[list[Pt]]
    sla_ihop: list[list[Pt]]


# --- placeringar_bort.json ------------------------------------------------------------------------------------

class RemovedPlacement(Model):
    """Ett borttaget objekt ur placeringar.json (placeringar_bort.json, build_map.load_placements)."""
    filename: str
    x: float
    z: float


# --- fordon_andringar.json ------------------------------------------------------------------------------------

class VehicleMove(Model):
    """Flytt av en maskin: vridning a (grader moturs) och förskjutning (tx, ty) m."""
    a: float
    tx: float
    ty: float


class NewVehicle(Model):
    id: str
    file: str
    mod: Optional[str]
    name: str
    x: float
    y: float
    rot: float


class VehicleEdits(Model):
    """Maskiner-läget (fordon_andringar.json, scripts/fordon.py)."""
    flytt: dict[str, VehicleMove]
    bort: list[str]
    nya: list[NewVehicle]
    lankar: list[tuple[str, str]]
    lossa: list[str]


# --- broar.json -----------------------------------------------------------------------------------------------

BridgeType = Literal["bro", "trumma", "vagbank"]
BridgeVariant = Literal["betong", "tra", "sten", "modd", "plat"]
Railing = Literal["stal", "tra", "sten", "inga"]


class BridgeSettings(Model):
    """Det du ändrat på en bro (broar.json): gäller korsningen närmast (x, y)."""
    x: float
    y: float
    typ: Optional[BridgeType] = None
    variant: Optional[BridgeVariant] = None
    modell: Annotated[Optional[str], NULL] = None
    mod: Annotated[Optional[str], NULL] = None
    diameter: Annotated[Optional[float], NULL] = None
    langd: Annotated[Optional[float], NULL] = None
    bredd: Annotated[Optional[float], NULL] = None
    hojd: Optional[float] = None
    racken: Optional[Railing] = None
    skift: Optional[float] = None
    vridning: Optional[float] = None
    lyft: Optional[float] = None


# --- kanter.json ----------------------------------------------------------------------------------------------

class Kanter(Model):
    """Kanterna för hela kartan (kanter.json, build_map.load_edges), meter."""
    akerkant: float
    vagkant: float
    vagren: float
    gras_mark: GrassKind = Field(description="Gräsets höjd på öppen mark.")
    gras_tomt: GrassKind = Field(description="Gräsets höjd på tomter.")
    slaget: float = Field(description="Slaget gräs närmast vägen, m.")
    akerren: float = Field(description="Örter längs åkerkanterna, m.")
    hojd_m_per_punkt: Literal[1, 2] = Field(2, description="Höjdkartans avstånd mellan punkterna, m (build_map.height_grid).")


# --- klimat.json ---------------------------------------------------------------------------------------------

ClimateBase = Literal["mapEU", "mapUS", "mapAS"]


class Season(Model):
    """Det du ändrat för en årstid (klimat.json): det som saknas är SMHI:s värde (klimat.resolve)."""
    tmin: Optional[float] = Field(None, description="Typisk lägsta temperatur, °C.")
    tmax: Optional[float] = Field(None, description="Typisk högsta temperatur, °C.")
    sol: Optional[float] = Field(None, description="Vikt för sol (procent av dagarna).")
    moln: Optional[float] = None
    regn: Optional[float] = None
    sno: Optional[float] = None
    hagel: Optional[float] = None
    tromb: Optional[float] = Field(None, description="Vikt för tromber (procent av dagarna).")
    dimma: Optional[float] = Field(None, description="Dimma: markdimmans täthet gånger faktorn (0 ingen, 1 som baskartan, 2 dubbelt).")
    dimma_ofta: Optional[float] = Field(None, description="Hur ofta det är dimma: markdimmans lägsta täthet som andel av den högsta (0-1).")


class Seasons(Model):
    var: Optional[Season] = None
    sommar: Optional[Season] = None
    host: Optional[Season] = None
    vinter: Optional[Season] = None


class Klimat(Model):
    """Kartans klimat (klimat.json, klimat.py): spelets karta som bas, SMHI-stationen, latitud och ändringar
    per årstid ovanpå SMHI:s värden. En tom fil ger SMHI:s värden."""
    bas: Optional[ClimateBase] = None
    station: Optional[int] = Field(None, description="SMHI:s station (id), annars den närmaste.")
    latitud: Optional[float] = Field(None, description="Solens latitud, annars kartans.")
    arstider: Optional[Seasons] = None


# --- Filerna --------------------------------------------------------------------------------------------------

# nyckel (som i byggeditorns 409-svar och versioner) -> (adress för sparning, fil i maps/<namn>/, typ)
# modellriktning.json ligger i maps/ och delas av kartorna.
FILES = {
    "byggnader": ("/api/save", "byggnader.json", list[Placed]),
    "ritningar": ("/api/drawings", "ritningar.json", list[Drawing]),
    "fordon": ("/api/vehicles", "fordon_andringar.json", VehicleEdits),
    "start": ("/api/start", "start.json", Start),
    "doors": ("/api/doors", "../modellriktning.json", dict[str, float]),
    "placeringar_bort": ("/api/placements_removed", "placeringar_bort.json", list[RemovedPlacement]),
    "falt": ("/api/fields", "faltandringar.json", FieldEdits),
    "broar": ("/api/broar", "broar.json", list[BridgeSettings]),
    "kanter": ("/api/kanter", "kanter.json", Kanter),
    "klimat": ("/api/klimat", "klimat.json", Klimat),
}
STRICT = ConfigDict(strict=True)
# Modellerna har sin egen inställning; listor och dict (doors) får samma stränghet här.
ADAPTERS = {key: TypeAdapter(t) if isinstance(t, type) and issubclass(t, BaseModel) else TypeAdapter(t, config=STRICT)
            for key, (_, _, t) in FILES.items()}
KEY_OF_PATH = {path: key for key, (path, _, _) in FILES.items()}
MAX_ERRORS = 5
# Pydantics feltyper på svenska (övriga visas som pydantic skriver dem)
MESSAGES = {"extra_forbidden": "okänt fält", "missing": "saknas", "float_type": "ska vara ett tal",
            "int_type": "ska vara ett heltal", "string_type": "ska vara text", "bool_type": "ska vara true eller false",
            "list_type": "ska vara en lista", "dict_type": "ska vara ett objekt", "model_type": "ska vara ett objekt",
            "tuple_type": "ska vara en lista", "too_short": "för få värden", "too_long": "för många värden",
            "json_invalid": "ogiltig JSON"}


def _message(err):
    if err["type"] == "literal_error":
        return "ska vara " + err["msg"].removeprefix("Input should be ").replace(" or ", " eller ")
    return MESSAGES.get(err["type"], err["msg"])


def problems(key, body):
    """Fel i en sparning (JSON som bytes eller text) av filen key, som en lista med korta rader. Tom lista: rätt."""
    try:
        ADAPTERS[key].validate_json(body)
    except ValidationError as e:
        errs = e.errors(include_url=False)
        rows = [f"{FILES[key][1].removeprefix('../')}{_where(err['loc'])}: {_message(err)}" for err in errs[:MAX_ERRORS]]
        if len(errs) > MAX_ERRORS:
            rows.append(f"... och {len(errs) - MAX_ERRORS} fel till")
        return rows
    return []


def _where(loc):
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else f".{part}"
    return out


# --- TypeScript ------------------------------------------------------------------------------------------------

def ts_type(t, aliases=True):
    """Annoteringen t som TypeScript. Med aliases skrivs typerna i ALIASES med sina namn."""
    for name, alias in ALIASES.items():
        if aliases and t == alias:
            return name
    origin, args = typing.get_origin(t), typing.get_args(t)
    if t is float or t is int:
        return "number"
    if t is str:
        return "string"
    if t is bool:
        return "boolean"
    if t is type(None):
        return "null"
    if isinstance(t, type) and issubclass(t, BaseModel):
        return t.__name__
    if origin is Literal:
        return " | ".join(json.dumps(a, ensure_ascii=False) for a in args)
    if origin in (Union, types.UnionType):
        parts = []
        for a in args:
            s = ts_type(a)
            if s not in parts:
                parts.append(s)
        return " | ".join(parts)
    if origin is list:
        inner = ts_type(args[0])
        return f"({inner})[]" if " | " in inner else f"{inner}[]"
    if origin is tuple:
        return "[" + ", ".join(ts_type(a) for a in args) + "]"
    if origin is dict:
        return f"Record<{ts_type(args[0])}, {ts_type(args[1])}>"
    raise TypeError(f"Ingen TypeScript-typ för {t!r}")


def _models(t, seen):
    """Modellerna som t använder, i den ordning de först förekommer (beroenden först)."""
    if isinstance(t, type) and issubclass(t, BaseModel):
        if t in seen:
            return
        for f in t.model_fields.values():
            _models(f.annotation, seen)
        seen.append(t)
        return
    for a in typing.get_args(t):
        if not isinstance(a, (str, bool, int, float)):
            _models(a, seen)


def _without_none(t):
    """Optional[X] som X."""
    if typing.get_origin(t) in (Union, types.UnionType):
        rest = [a for a in typing.get_args(t) if a is not type(None)]
        return rest[0] if len(rest) == 1 else Union[tuple(rest)]
    return t


def typescript():
    """editor/src/lib/sparfiler.ts: typerna för sparfilerna."""
    seen = []
    for _, _, t in FILES.values():
        _models(t, seen)
    out = ["// Skriven av scripts/sparfiler.py (python scripts/sparfiler.py --ts). Ändra inte här, ändra modellerna där.",
           "// Sparfilerna i maps/<namn>/. Koordinater i meter från kartans mitt: x österut, y norrut.", ""]
    for name, alias in ALIASES.items():
        out.append(f"export type {name} = {ts_type(alias, aliases=False)};")
    out.append("")
    for m in seen:
        doc = inspect.cleandoc(m.__doc__ or "")  # som Python 3.13+, så att filen blir lika i 3.12
        if doc:
            out.append(f"/** {doc} */")
        out.append(f"export interface {m.__name__} {{")
        for name, f in m.model_fields.items():
            if f.description:
                out.append(f"  /** {f.description} */")
            optional = not f.is_required()
            t = f.annotation if (not optional or NULL in f.metadata) else _without_none(f.annotation)
            out.append(f"  {name}{'?' if optional else ''}: {ts_type(t)};")
        out += ["}", ""]
    return "\n".join(out[:-1]) + "\n"


# --- Kommandorad ----------------------------------------------------------------------------------------------

def check_map(name):
    """Kontrollera sparfilerna som finns för kartan name. Returnerar antal filer med fel."""
    bad = 0
    for key, (_, filename, _) in FILES.items():
        path = ROOT / "maps" / name / filename
        if not path.exists():
            continue
        rows = problems(key, path.read_bytes())
        rel = path.resolve().relative_to(ROOT)
        if rows:
            bad += 1
            print(f"FEL  {rel}")
            for r in rows:
                print(f"       {r}")
        else:
            print(f"ok   {rel}")
    return bad


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ts", action="store_true", help=f"skriv {TS_FILE.relative_to(ROOT)}")
    parser.add_argument("--kontrollera", action="store_true", help="kontrollera kartans sparfiler")
    parser.add_argument("--map", help="kartan (standard: alla)")
    args = parser.parse_args()
    if args.ts:
        TS_FILE.write_text(typescript(), encoding="utf-8")
        print(f"Skrev {TS_FILE.relative_to(ROOT)}")
    if args.kontrollera:
        names = [args.map] if args.map else sorted(p.parent.name for p in (ROOT / "maps").glob("*/area.json"))
        bad = sum(check_map(n) for n in names)
        if bad:
            sys.exit(f"{bad} filer stämmer inte med formatet. Editorn kan inte spara dem som de är: skicka utskriften.")
    if not (args.ts or args.kontrollera):
        parser.print_help()


if __name__ == "__main__":
    main()
