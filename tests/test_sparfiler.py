"""Formaten för byggeditorns sparfiler (scripts/sparfiler.py): giltiga filer godtas, fel stoppas med en
begriplig rad, och editorns typer (editor/src/lib/sparfiler.ts) är skrivna från de senaste modellerna.
Kör: python tests/test_sparfiler.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import sparfiler  # noqa: E402

ROAD = {"kind": "väg", "type": "grusväg", "profil": "grusväg", "width": 4, "kurva": 0.5,
        "points": [[-600, -100], [-620, -500]], "dike": {"bredd": 1.2, "djup": 0.5},
        "vagren": {"bredd": 1, "typ": "gräs"}, "vagbank": {"utjamning": 30, "slant": 6}}
GOOD = {
    "byggnader": [{"ref": 12, "file": "$moddir$FS25_Lada/lada.xml", "mod": "FS25_Lada", "name": "Lada", "thumb": None,
                   "w": 12, "l": 20.5, "x": 10, "y": -4, "rot": 90},
                  {"ref": "fri-1", "file": "x.xml", "mod": None, "name": "Hus", "w": 8, "l": 10, "x": 0, "y": 0, "rot": 0,
                   "miljo": True, "skala": [1, 1.2, 1], "farger": {"10": "#f0f0e6"}}],
    "ritningar": [
        ROAD,
        {"kind": "yta", "type": "gräs", "points": [[0, 0], [10, 0], [10, 10]], "halen": [[[2, 2], [3, 2], [3, 3]]],
         "grashojd": "högt", "terrang": {"form": "kulle", "meter": 2, "kant": 5}},
        {"kind": "yta", "type": "åker", "points": [[0, 0], [10, 0], [10, 10]], "ersatter": "skifte:a", "grodkod": None,
         "block": "B1"},
        {"kind": "vatten", "type": "bäck", "bredd": 2.4, "djup": 0.7, "kurva": 0.5, "points": [[0, 0], [5, 5]],
         "ersatter": "vatten:3", "ersatter_fler": ["vatten:4"]},
        {"kind": "träd", "type": "oak_stage04", "art": "oak", "points": [[50, -120]], "vridning": 45},
        {"kind": "trädrad", "type": "oak_stage04", "art": "oak", "points": [[0, 0], [30, 0]], "avstand": 8, "sidor": 2,
         "forskjutning": 4, "jitter": 0.3, "blandad": True, "seed": 3},
        {"kind": "plantering", "type": "spruce_stage03", "art": "spruce", "points": [[0, 0], [30, 0], [30, 30]],
         "avstand": 3, "jitter": 0.5, "kant": 2, "seed": 9},
        {"kind": "bort", "ersatter": "väg:17", "vad": "väg"},
        {"kind": "höjddrag", "points": [[600, 600], [700, 650]], "bredd": 20, "meter": -1.5},
        {"kind": "höjdklon", "points": [[0, 0], [10, 0]], "bredd": 20, "kalla": [100, 50], "styrka": 0.8, "forma": False},
    ],
    "fordon": {"flytt": {"3": {"a": 90, "tx": 4, "ty": -2}}, "bort": ["5"],
               "nya": [{"id": "ny-1", "file": "$data/vehicles/x.xml", "mod": None, "name": "Traktor", "x": 1, "y": 2,
                        "rot": 0}],
               "lankar": [["3", "ny-1"]], "lossa": []},
    "start": {"gard": [120, -250], "falt": [[-200, 250]], "bredd": 90, "langd": 110, "vridning": 15,
              "byggnader": False, "plana": False, "mottagning": {"x": 800, "y": -80, "vridning": 10},
              "mottagning_bredd": 110, "mottagning_langd": 110,
              "mottagning_byggnader": [{"file": "silo.xml", "mod": None, "name": "Silo", "w": 10, "l": 10, "dx": 20,
                                        "dy": 0, "rot": 0}]},
    "doors": {"$moddir$FS25_Lada/lada.xml": 180},
    "placeringar_bort": [{"filename": "$data/x.xml", "x": 10.5, "z": -3}],
    "falt": {"groda": [{"punkt": [600, 250], "groda": "OAT"}], "dela": [[[340, 750], [810, 760]]],
             "sla_ihop": [[[0, 0], [100, 0]]]},
    "broar": [{"x": 300, "y": 500, "typ": "trumma", "variant": "plat", "diameter": None, "langd": None},
              {"x": 1, "y": 2, "typ": "bro", "variant": "modd", "modell": "bro.xml", "mod": "FS25_Bro", "langd": 20,
               "bredd": 6, "hojd": 2.5, "racken": "tra", "skift": 1, "vridning": 3, "lyft": 0.2}],
    "kanter": {"akerkant": 2, "vagkant": 1, "vagren": 3, "gras_mark": "kort", "gras_tomt": "klippt", "slaget": 1.5,
               "akerren": 2},
    "klimat": {"bas": "mapEU", "station": 95130, "latitud": 59.3,
               "arstider": {"vinter": {"tmin": -14.5, "tmax": 2, "sno": 30, "dimma": 0}, "sommar": {"sol": 50}}},
}


def problems(key, value):
    return sparfiler.problems(key, json.dumps(value, ensure_ascii=False))


def test_giltiga_filer_godtas():
    assert set(GOOD) == set(sparfiler.FILES)
    for key, value in GOOD.items():
        assert problems(key, value) == [], (key, problems(key, value))


def test_klimat_fel_stoppas():
    assert problems("klimat", {}) == []
    assert problems("klimat", {"bas": "mapXX"})
    assert problems("klimat", {"arstider": {"jul": {"tmin": 1}}})
    assert problems("klimat", {"arstider": {"vinter": {"tmin": "kallt"}}})


def test_start_utan_mottagning_och_utan_egen_plats():
    start = {k: v for k, v in GOOD["start"].items() if not k.startswith("mottagning")}
    assert problems("start", start) == []
    assert problems("start", {**start, "gard": None, "mottagning": False}) == []


def test_fel_stoppas_med_var_och_vad():
    road = dict(ROAD, bredd_dike=2)                                       # okänt fält (felstavat)
    rows = problems("ritningar", [GOOD["ritningar"][1], road])
    assert len(rows) == 1 and rows[0].startswith("ritningar.json[1].bredd_dike:"), rows
    rows = problems("ritningar", [dict(ROAD, dike={"bredd": "1,2", "djup": 0.5})])   # tal som text
    assert rows and rows[0].startswith("ritningar.json[0].dike.bredd:"), rows
    assert problems("ritningar", [dict(ROAD, kind="damm")])                # okänd sort
    assert problems("start", dict(GOOD["start"], plana=1))                 # 1 i stället för true
    assert problems("kanter", dict(GOOD["kanter"], gras_mark="lång"))      # okänd gräshöjd
    assert problems("doors", {"lada.xml": "180"})
    assert problems("byggnader", "inte en lista")
    rows = problems("broar", [{"x": i, "y": "?"} for i in range(9)])       # högst MAX_ERRORS rader och en summa
    assert len(rows) == sparfiler.MAX_ERRORS + 1 and rows[-1].startswith("... och 4 fel till"), rows


def test_ogiltig_json():
    assert sparfiler.problems("kanter", b"{inte json")


def test_editorns_typer_ar_aktuella():
    """editor/src/lib/sparfiler.ts ska vara skriven från modellerna: python scripts/sparfiler.py --ts"""
    assert sparfiler.TS_FILE.read_text(encoding="utf-8") == sparfiler.typescript(), \
        "editor/src/lib/sparfiler.ts är inte aktuell: kör  python scripts/sparfiler.py --ts"


def test_typescript_for_null_och_valfria_falt():
    ts = sparfiler.typescript()
    assert "  thumb?: string | null;" in ts and "  mod: string | null;" in ts
    assert "  miljo?: boolean;" in ts and "  gard: Pt | null;" in ts
    assert "  mottagning?: false | MillPlace;" in ts and "  grashojd?: GrassKind;" in ts
    assert "  lankar: [string, string][];" in ts and "  flytt: Record<string, VehicleMove>;" in ts


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("sparfiler: ok")
