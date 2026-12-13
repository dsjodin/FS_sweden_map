#!/usr/bin/env python3
"""Byggeditor i webbläsaren: placera moddbyggnader på de verkliga byggnaderna.

Startar en liten webbserver på servern. Öppna den från Windows-datorn i
webbläsaren (http://ClaudeVM:8080). Där syns:

- ortofotot eller spelets kartbild som bakgrund
- Topografi 10:s byggnader som konturer (röda = utan byggnad, gröna = klara)
- byggnader ur modd-katalogen (mod_katalog.py), sorterade efter hur bra de
  passar i storlek för den kontur du klickat på
- läget Start: var startgården står och vilka fält du äger från start
  (maps/<namn>/start.json, fälten från senaste bygget)
- läget Fält: gröda, delning och sammanslagning av fälten (maps/<namn>/faltandringar.json, se
  faltandringar.py), med markområdenas storlek och pris från senaste bygget
- objekten från sparfilen (import_savegame.py, placeringar.json), som kan tas bort
  (maps/<namn>/placeringar_bort.json)
- varningar för byggnader och maskiner på vägar, i vatten, utanför kartan eller ovanpå varandra

Välj en byggnad så hamnar den mitt i konturen, vriden efter långsidan. Dra den
med musen, vrid med knapparna eller Q/E, ta bort med Delete. Ctrl+Z ångrar och
Ctrl+Shift+Z gör om. Allt sparas direkt i maps/<namn>/byggnader.json, och "Bygg
kartan" kör build_map.py.

Varje fil har en version (början av en SHA-1). Webbsidan skickar versionen den
läste med varje sparning, och servern vägrar (409) om filen har ändrats sedan
dess, till exempel från en annan flik. Då skrivs inget över. En sparning som inte
stämmer med filens format (sparfiler.py) vägras också (400), med vad som var fel.

Ortofotot visas bara här, på dina egna datorer. Servern lyssnar på hela
hemnätverket men inte utanför det, om routern inte vidarebefordrar porten. Med
--host väljs ett nätverkskort (t.ex. 127.0.0.1 för bara den här datorn).

Panelen Filer tar emot moddar, exporterna av spelets filer och sparfiler från Windows-datorn,
lägger dem rätt och gör om katalogerna (uppladdning.py), så att scp och ssh inte behövs.

Servern har alla kartor i maps/. Startsidan (/) listar dem och skapar nya, editorn för en karta ligger på
/k/<namn>/ och guiden som hämtar dess data på /k/<namn>/forbered (kartor.py). Editorns anrop är relativa,
så de hamnar under kartans adress. En karta förbereds (open_session) första gången den öppnas, och högst
Maps.MAX_OPEN hålls i minnet. --map förbereder en karta direkt vid start.

Servern har ingen inloggning, men vägrar sparningar och andra POST som kommer från en
annan webbsida i webbläsaren (cross_site). Därmed kan en sida du besöker medan editorn
är igång inte skriva över filerna, ladda upp filer, skapa eller ta bort kartor, starta byggen
eller anrop till Claude.

Användning:
    python scripts/byggeditor.py [--map tysslinge] [--port 8080] [--host 0.0.0.0]

LM_USER och LM_PASSWORD i miljön är Lantmäteriets konto för guiden (annars formuläret i guiden).
"""
import argparse
import errno
import hashlib
import importlib
import json
import re
import subprocess
import sys
import threading
import time
import types
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np
import rasterio
from PIL import Image
from rasterio.windows import from_bounds

import kartor
import modeller
import new_map
import tradkrona
import uppladdning
from area import ROOT, add_map_argument

EDITOR = ROOT / "tools" / "editor_dist"                   # editorn (editor/, byggs med npm run build)
CATALOG = ROOT / "build" / "mod_katalog"
MIN_AREA = 12.0          # m², mindre byggnader visas inte
ORTHO_RES = 1.0          # m per pixel för bakgrunden
DEFAULT_SIZE = 10.0      # m, för byggnader utan mått i moddens XML
DOORS = ROOT / "maps" / "modellriktning.json"   # dörrens sida per modell (grader från lokal +z), gemensam för kartorna


def cross_site(headers):
    """Kommer frågan från en annan webbsida i webbläsaren? Webbläsaren sätter Sec-Fetch-Site och Origin
    själv, och en sida kan inte ändra dem. Frågor utan dem (curl, PowerShell, äldre webbläsare) släpps
    igenom: de kommer inte från en webbsida."""
    if (headers.get("Sec-Fetch-Site") or "").lower() == "cross-site":
        return True
    origin = headers.get("Origin")
    if not origin:
        return False
    if origin == "null":                                 # sandlådor, filer och omdirigeringar mellan sajter
        return True
    return urlparse(origin).netloc.lower() != (headers.get("Host") or "").lower()


def file_version(path):
    """Kort kontrollsumma för en sparfil, tom sträng om filen saknas."""
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12] if path.exists() else ""


def land_shapes(project, world):
    """Vägar, vattenytor och diken inom kartan till varningarna, i meter från kartans mitt.
    Samma data som bygget använder (build_map.load_land), före byggeditorns ritningar."""
    import build_map as bm
    from shapely.geometry import LineString, Polygon
    try:
        osm, _ = bm.load_land(project, world)
    except SystemExit as e:                  # osm.json saknas: editorn fungerar ändå, utan dessa varningar
        print(f"  Vägar och vatten saknas, så de varningarna blir inte av: {e}", file=sys.stderr)
        return {"roads": [], "water": [], "streams": []}
    areas, roads, waterways = osm.areas, osm.roads, osm.waterways
    sq = world.square(-20)

    def rel(coords):
        return [[round(x - world.e0, 1), round(y - world.n0, 1)] for x, y in coords]

    def lines(g):
        g = g.intersection(sq)
        parts = [g] if isinstance(g, LineString) else list(getattr(g, "geoms", []))
        return [rel(p.simplify(0.5).coords) for p in parts if isinstance(p, LineString) and p.length > 1]

    def polys(g):
        g = g.intersection(sq)
        parts = [g] if isinstance(g, Polygon) else list(getattr(g, "geoms", []))
        return [rel(p.simplify(1).exterior.coords) for p in parts if isinstance(p, Polygon) and p.area > 4]

    out = {"roads": [], "water": [], "streams": []}
    for cls, line in roads:
        if line.intersects(sq):
            width = bm.ROAD_STYLE.get(cls, (None, 4))[1]
            out["roads"] += [{"cls": cls, "w": width, "pts": pts} for pts in lines(line)]
    for cls, g in areas:
        if cls == "water" and g.intersects(sq):
            out["water"] += polys(g)
    for _, line in waterways:
        if line.intersects(sq):
            out["streams"] += lines(line)
    print(f"  Till varningarna: {len(out['roads'])} vägar, {len(out['water'])} vattenytor, "
          f"{len(out['streams'])} diken och bäckar")
    return out


def mill_trigger():
    """Lossningsytans mitt i spannmålsmottagningens egen ram ([x, z], meter), ur spelets grainMill.i3d i
    data/spel (spel_export.ps1). Spelets grainMill.xml är bara säljfunktionen, så editorn visar var man lossar.
    None om filen inte finns eller saknar noden unloadTrigger."""
    import xml.etree.ElementTree as ET
    import fs25_objects as obj
    import modeller
    xml_path = modeller.GAME / obj.GRAIN_MILL[1:]
    if not xml_path.exists():
        return None
    m = re.search(r"<filename>\s*([^<]+?\.i3d)\s*</filename>", xml_path.read_text(encoding="utf-8", errors="replace"))
    if not m:
        return None
    ref = m.group(1).strip()
    i3d = modeller.GAME / ref[1:] if ref.startswith("$") else xml_path.parent / ref
    try:
        scene = ET.parse(i3d).getroot().find("Scene")
    except (OSError, ET.ParseError):
        return None

    def find(node, parent):
        mat = parent @ modeller._matrix(node)
        if node.get("name") == "unloadTrigger":
            return mat
        for k in node:
            if k.tag in ("TransformGroup", "Shape"):
                hit = find(k, mat)
                if hit is not None:
                    return hit
        return None
    for top in scene if scene is not None else []:
        mat = find(top, np.eye(4))
        if mat is not None:
            return [round(float(mat[0, 3]), 2), round(float(mat[2, 3]), 2)]
    return None


def footprint(poly):
    """Mitt, längd, bredd och långsidans vinkel (grader moturs från öster) för en byggnadskontur."""
    rect = poly.minimum_rotated_rectangle
    xs, ys = rect.exterior.coords.xy
    sides = [(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(2)]
    lens = [float(np.hypot(*s)) for s in sides]
    k = int(np.argmax(lens))
    angle = float(np.degrees(np.arctan2(sides[k][1], sides[k][0]))) % 180
    c = rect.centroid
    return c.x, c.y, max(lens), min(lens), angle


def prepare(project, world, out):
    """Byggnader, bakgrunder och katalog för editorn. Koordinater i meter från kartans mitt
    (x österut, y norrut)."""
    import landcover
    area = world.square(-50)
    blds = []
    for i, (poly, attrs) in enumerate(landcover.load_buildings(area)):
        if poly.area < MIN_AREA or not poly.intersects(world.square()):
            continue
        cx, cy, length, width, angle = footprint(poly)
        blds.append({
            "id": i, "type": attrs.get("objekttyp") or "", "purpose": (attrs.get("andamal1") or "").strip(";"),
            "main": attrs.get("huvudbyggnad") == "Ja", "area": round(poly.area),
            "poly": [[round(x - world.e0, 1), round(y - world.n0, 1)] for x, y in poly.simplify(0.3).exterior.coords],
            "cx": round(cx - world.e0, 1), "cy": round(cy - world.n0, 1),
            "length": round(length, 1), "width": round(width, 1), "angle": round(angle, 1)})
    out.mkdir(parents=True, exist_ok=True)
    backgrounds = []
    ortho = project.lm / "ortofoto" / "ortofoto.tif"
    if ortho.exists():
        h = world.half + 100
        with rasterio.open(ortho) as src:
            size = int(2 * h / ORTHO_RES)
            rgb = src.read([1, 2, 3], window=from_bounds(world.e0 - h, world.n0 - h, world.e0 + h, world.n0 + h,
                                                         src.transform),
                           out_shape=(3, size, size), boundless=True, fill_value=0)
        Image.fromarray(rgb.transpose(1, 2, 0)).save(out / "ortofoto.jpg", quality=82)
        backgrounds.append({"name": "Ortofoto", "file": "bg/ortofoto.jpg", "half": h})
    mod_name = project.config.get("mod_name") or f"FS25_{project.name.capitalize()}"
    overview = project.build / mod_name / "maps" / "overview.png"
    if overview.exists():
        backgrounds.append({"name": "Spelets kartbild", "file": "bg/overview.png", "half": world.size})
    if (project.build / "marklager.png").exists():              # build_map.py: marktyperna med tydliga kanter
        backgrounds.append({"name": "Marklager", "file": "bg/marklager.png", "half": world.half})
    if (project.build / "markomraden.png").exists():            # build_map.py: markområdena i olika färger
        backgrounds.append({"name": "Markområden", "file": "bg/markomraden.png", "half": world.half})
    return {"title": project.config.get("title", project.name), "half": world.half,
            "buildings": blds, "backgrounds": backgrounds, "catalog": load_catalog(),
            "land": land_shapes(project, world)}, overview


def load_catalog():
    """Moddkatalogen (mod_katalog.py). Läses om när en modd har laddats upp."""
    path = CATALOG / "katalog.json"
    catalog = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    for c in catalog:              # mått saknas i XML-filen: anta 10 × 10 m, kan ändras i editorn
        c["guess"] = not (c.get("width") and c.get("length"))
        if c["guess"]:
            c["width"] = c["length"] = DEFAULT_SIZE
    return catalog


def _rings(geom, simplify=0.3):
    """Polygonerna i en geometri som [[x, y], ...] utan sista (upprepade) punkten."""
    polys = [geom] if geom.geom_type == "Polygon" else [g for g in getattr(geom, "geoms", []) if g.geom_type == "Polygon"]
    return [[[round(x, 1), round(y, 1)] for x, y in p.simplify(simplify).exterior.coords][:-1]
            for p in polys if not p.is_empty and p.area > 1]


def geom_op(req):
    """Geometri åt editorn (pensel och lasso), med shapely så att editorn och bygget räknar lika.
    op "stroke": ett penseldrag (linje + radie) som yta, sammanslagen med eller bortdragen från
    "with" (lista med polygoner). Svarar med polygonerna."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    if req.get("op") != "stroke":
        raise ValueError("okänd op")
    pts, r = req["points"], float(req["radius"])
    if not 0.5 <= r <= 100:
        raise ValueError("radien ska vara 0,5–100 m")
    stroke = Point(pts[0]).buffer(r) if len(pts) == 1 else LineString(pts).buffer(r)
    base = unary_union([Polygon(p).buffer(0) for p in req.get("with", []) if len(p) >= 3])
    out = base.difference(stroke) if req.get("erase") else base.union(stroke)
    return {"polygons": _rings(out, float(req.get("simplify", 0.3)))}


def open_session(project, shared):
    """Allt som hör till en karta i editorn: datan (prepare), förhandsvisningen, bygget, Claude och sparfilerna.
    get(handler, path) och post(handler, path, body) svarar på kartans adresser utan /k/<namn> (path som
    '/api/data'). get returnerar False för en adress som inte finns. shared är Maps (kön och spärrarna)."""
    import build_map as bm
    import broar
    import klimat
    world = bm.World(project)
    out = project.build / "editor"
    print("Förbereder byggnader och bakgrunder ...")
    data, overview = prepare(project, world, out)
    n_game = sum(1 for c in data["catalog"] if not c.get("mod"))
    print(f"  {len(data['buildings'])} byggnader, {len(data['catalog']) - n_game} moddbyggnader och {n_game} av "
          "spelets byggnader i katalogen")
    if not data["catalog"]:
        print("  Katalogen saknas eller är tom: kör först python scripts/mod_katalog.py", file=sys.stderr)
    store = project.dir / "byggnader.json"
    drawings = project.dir / "ritningar.json"
    start = project.dir / "start.json"                    # Start-läget: gårdens plats och startfälten
    edges = project.dir / "kanter.json"                   # kanterna för hela kartan (build_map.load_edges)
    vehicle_edits = project.dir / "fordon_andringar.json"  # Maskiner-läget (se fordon.py)
    vehicle_catalog = ROOT / "build" / "fordon_katalog"   # fordon_katalog.py
    imported = project.dir / "placeringar.json"            # import_savegame.py, bara läses här
    removed = project.dir / "placeringar_bort.json"        # objekt ur placeringar.json som ska bort vid bygget
    field_edits = project.dir / "faltandringar.json"       # Fält-läget (faltandringar.py)
    # Sparfilerna: adress -> (nyckel, fil, tomt värde, json.dumps-inställningar)
    stores = {"/api/save": ("byggnader", store, "[]", {"ensure_ascii": False}),
              "/api/drawings": ("ritningar", drawings, "[]", {"ensure_ascii": False}),
              "/api/vehicles": ("fordon", vehicle_edits, "{}", {"ensure_ascii": False}),
              "/api/start": ("start", start, "{}", {}),
              "/api/doors": ("doors", DOORS, "{}", {"ensure_ascii": False, "sort_keys": True}),
              "/api/placements_removed": ("placeringar_bort", removed, "[]", {"ensure_ascii": False}),
              "/api/fields": ("falt", field_edits, "{}", {"ensure_ascii": False}),
              "/api/broar": ("broar", project.dir / "broar.json", "[]", {"ensure_ascii": False}),
              "/api/kanter": ("kanter", edges, "{}", {}, bm.clean_edges),
              "/api/klimat": ("klimat", project.dir / "klimat.json", "{}", {"ensure_ascii": False}, klimat.clean)}
    # Formatet för varje fil står i sparfiler.py, som också skriver editorns typer.
    import sparfiler
    assert {p: k for p, (k, *_) in stores.items()} == sparfiler.KEY_OF_PATH, "sparfiler.FILES och stores skiljer sig"
    lock = threading.Lock()
    import fordon
    import drawings as drawn

    def vehicles():
        """Startgårdens maskiner, ändringarna och katalogen (mått, namn och bild per fil)."""
        cat = json.loads((vehicle_catalog / "katalog.json").read_text(encoding="utf-8")) \
            if (vehicle_catalog / "katalog.json").exists() else []
        edits = json.loads(vehicle_edits.read_text(encoding="utf-8")) if vehicle_edits.exists() else {}
        vs = fordon.read(project.dir / "fordon.xml")
        return {"vehicles": vs, "vehicleEdits": fordon.normalize(edits, vs), "vehicleCatalog": cat}
    import fs25_objects as obj

    def build_fields():
        """Fälten från senaste bygget (build_map.py skriver build/<namn>/falt.json)."""
        path = project.build / "falt.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def build_sites():
        """Gårdens och spannmålsmottagningens plats i senaste bygget (build_map.save_sites_for_editor)."""
        path = project.build / "platser.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def generated_trees():
        """Träden från senaste bygget (build_map.py), i meter från kartans mitt, med art och storlek
        (t.ex. "spruce_var01_stage03") och vridning, för att visa i editorn."""
        path = project.build / "trad_placerade.json"
        if not path.exists():
            return []
        t = json.loads(path.read_text(encoding="utf-8"))
        return [[round(t_[0] - world.e0, 1), round(t_[1] - world.n0, 1), t_[2] if len(t_) > 2 else "",
                 t_[3] if len(t_) > 3 else None]          # vridningen i spelet (fs25_objects.tree_rotation)
                for t_ in t["skog"] + t["utanfor"]]
    def build_json(name):
        """build/<namn>/<name> från senaste bygget (vagar.json, vatten.json), annars en tom lista."""
        path = project.build / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    build = {"running": False, "log": ""}
    import kartfil
    map_name = kartfil.mod_name(project)

    def run_build():
        proc = subprocess.Popen([sys.executable, "-u", str(ROOT / "scripts" / "build_map.py"), "--map", project.name],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            build["log"] += line
        build["log"] += f"\nKlart (kod {proc.wait()})."
        build["running"] = False

    import forhandsvisning
    import speltexturer
    preview = forhandsvisning.Preview(project, world)
    tex_dir = ROOT / "build" / "speltexturer"

    def textures():
        """Spelets marktexturer (speltexturer.py), meter per upprepning och färger att falla tillbaka på."""
        path = tex_dir / "texturer.json"
        info = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"files": []}
        info["unitSize"] = info.get("unitSize") or speltexturer.unit_sizes()
        info["layers"] = bm.GROUND_NAMES
        info["roadLayers"] = list(bm.ROAD_LAYERS)
        info["colors"] = {k: list(v) for k, v in bm.OVERVIEW_COLORS.items()}
        info["version"] = int(path.stat().st_mtime) if path.exists() else 0     # i texturernas URL: webbläsaren sparar dem
        return info

    def scaled_texture(f, size):
        """Marktexturen f skalad till size px (3D-vyns storlek), gjord en gång och sparad bredvid originalet."""
        dst = tex_dir / f"s{size}" / f.name
        if not dst.exists() or dst.stat().st_mtime < f.stat().st_mtime:
            dst.parent.mkdir(exist_ok=True)
            with Image.open(f) as img:
                small = img if max(img.size) <= size else img.resize((size, size), Image.LANCZOS)
                tmp = dst.with_name(f"{dst.stem}.{threading.get_ident()}.tmp")   # två trådar kan göra samma fil
                small.save(tmp, format="PNG")
                tmp.replace(dst)
        return dst

    import claude_editor
    claude = {"session": None}

    def claude_available():
        """Finns Anthropic-SDK:n och en nyckel (ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN eller ant auth login)?"""
        import importlib.util
        import os
        if importlib.util.find_spec("anthropic") is None:
            return False, "Python-paketet anthropic saknas: pip install -r requirements.lock"
        if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") \
                or (Path.home() / ".config" / "anthropic").exists():
            return True, ""
        return False, "Ingen nyckel: sätt ANTHROPIC_API_KEY innan byggeditor.py startas (eller kör ant auth login)"

    def claude_session(reset=False):
        """Samma konversation tills den nollställs. Datan läses om vid varje ny konversation (nya fält efter bygget)."""
        if reset or claude["session"] is None:
            claude["session"] = claude_editor.Session({
                "half": data["half"], "buildings": data["buildings"], "catalog": data["catalog"],
                "fields": build_fields(), "roads": build_json("vagar.json"), "waters": build_json("vatten.json"),
                "treeTypes": drawn.tree_types(), "profiles": drawn.ROAD_PROFILES, "waterLines": drawn.WATER_LINES,
                "waterAreas": drawn.WATER_AREAS})
        return claude["session"]

    import modeller
    mod_name = project.config.get("mod_name") or f"FS25_{project.name.capitalize()}"

    def tree_ref(stage):
        """Modellen för en trädstorlek (t.ex. 'oak_stage04'): granarna ur prefab-paketet finns i den
        byggda modden, spelets egna träd i data/spel (spel_export.ps1)."""
        art = stage.split("_")[0]
        if not re.fullmatch(r"[A-Za-z]+_[A-Za-z0-9_]+", stage):
            return ""
        if art in obj.PREFAB_TREES:
            return str(project.build / mod_name / "maps" / "trees" / art / f"{stage}.i3d")
        return f"{obj.TREE_DIR}/{art}/{stage}.i3d"

    def tree_types():
        """Trädarterna och storlekarna, med höjden till lägsta gren ("gren", m) för dem som är mätta (tradkrona.py)."""
        measured = tradkrona.cached()
        return [{**t, **({"gren": measured[t["stage"]]["gren"]} if t["stage"] in measured else {})}
                for t in drawn.tree_types()]

    files = {"/prev/index.png": (preview.dir / "nu_index.png", "image/png"),
             "/prev/marklager.png": (preview.dir / "nu_marklager.png", "image/png"),
             "/prev/hojdandring.png": (preview.dir / "nu_hojdandring.png", "image/png"),
             "/prev/hojd.bin": (preview.dir / "nu_hojd.bin", "application/octet-stream"),
             "/bg/ortofoto.jpg": (out / "ortofoto.jpg", "image/jpeg"),
             "/bg/overview.png": (overview, "image/png"),
             "/bg/marklager.png": (project.build / "marklager.png", "image/png"),
             "/bg/markomraden.png": (project.build / "markomraden.png", "image/png")}

    def get(self, path):
        if path == "/api/karta":                     # kartans zip-fil och moddberoenden (kartfil.py)
            return self.send(200, json.dumps({**kartfil.info(project.build, map_name, modeller.MODS),
                                              "bygger": build["running"]}, ensure_ascii=False).encode())
        if path.startswith("/karta/"):
            if build["running"]:
                return self.send(409, json.dumps({"error": "Kartan byggs just nu, vänta tills bygget är klart."},
                                                 ensure_ascii=False).encode())
            rest = path[len("/karta/"):]
            if rest == f"{map_name}.zip":
                f = project.build / rest
            elif rest.startswith("moddar/") and rest.endswith(".zip"):
                f = kartfil.dependency_zip(project.build, map_name, rest[len("moddar/"):-4], modeller.MODS)
            else:
                f = None
            if f and f.is_file():
                return self.send_file(f, "application/zip", f.name)
            return self.send(404, json.dumps({"error": "Filen finns inte. Bygg kartan först."}, ensure_ascii=False).encode())
        if path == "/api/data":
            placed = json.loads(store.read_text(encoding="utf-8")) if store.exists() else []
            doors = json.loads(DOORS.read_text(encoding="utf-8")) if DOORS.exists() else {}
            saved = json.loads(drawings.read_text(encoding="utf-8")) if drawings.exists() else []
            chosen = json.loads(start.read_text(encoding="utf-8")) if start.exists() else {}
            pls = json.loads(imported.read_text(encoding="utf-8")) if imported.exists() else []
            gone = json.loads(removed.read_text(encoding="utf-8")) if removed.exists() else []
            fedits = json.loads(field_edits.read_text(encoding="utf-8")) if field_edits.exists() else {}
            versions = {key: file_version(path) for key, path, *_ in stores.values()}
            return self.send(200, json.dumps({**data, "placed": placed, "doors": doors, "drawings": saved,
                                              "treeTypes": tree_types(), "genTrees": generated_trees(),
                                              "start": chosen, "fields": build_fields(), **vehicles(),
                                              "roads": build_json("vagar.json"), "waters": build_json("vatten.json"),
                                              "fieldsBase": build_json("falt_bas.json"),
                                              "landAreas": build_json("markytor.json"),
                                              "kanter": bm.load_edges(project),
                                              "klimat": klimat.clean(klimat.load(project)),
                                              "broar": broar.load(project),
                                              "profiles": drawn.ROAD_PROFILES, "waterLines": drawn.WATER_LINES,
                                              "waterAreas": drawn.WATER_AREAS,
                                              "roadStyle": {k: v for k, v in bm.ROAD_STYLE.items()},
                                              "placements": pls, "placementsRemoved": gone,
                                              "fieldEdits": fedits, "sites": build_sites(),
                                              "millSize": obj.MILL_SIZE, "millFile": obj.GRAIN_MILL, "fruits": obj.EDITOR_FRUITS,
                                              "millTrigger": mill_trigger(),
                                              # spelets gårdsbyggnader (obj.FARM) för 3D-vyn
                                              "farmBuildings": [{"file": b["file"], "dx": b["dx"], "dz": b["dz"],
                                                                 "ry": float(b["rot"].split()[1])} for b in obj.FARM],
                                              "versions": versions, "farmSize": obj.FARM_SIZE}).encode())
        if path == "/api/build":
            return self.send(200, json.dumps(build).encode())
        if path == "/api/klimat/info":               # läget Klimat: SMHI:s och spelets värden (klimat.smhi_info)
            q = parse_qs(urlparse(self.path).query)
            st = q.get("station", [""])[0]
            try:
                info = klimat.smhi_info(project, int(st) if st.isdigit() else None, q.get("bas", [""])[0] or None)
            except (OSError, ValueError, RuntimeError, KeyError) as e:
                return self.send(502, json.dumps({"error": f"SMHI svarade inte ({e}). Försök igen om en stund."},
                                                 ensure_ascii=False).encode())
            return self.send(200, json.dumps(info, ensure_ascii=False).encode())
        if path == "/api/claude":
            ok, why = claude_available()
            st = claude["session"].status() if claude["session"] else {"running": False, "proposals": [], "log": []}
            return self.send(200, json.dumps({"available": ok, "why": why, **st}, ensure_ascii=False).encode())
        if path == "/prev/ruta":
            q = parse_qs(urlparse(self.path).query)
            try:
                win = preview.window(float(q["x"][0]), float(q["y"][0]), min(float(q["r"][0]), 400))
            except (KeyError, ValueError):
                win = None
            return self.send(200, json.dumps(win or {"ok": False}).encode())
        if path == "/api/tradkrona":                 # en trädstorleks mått: höjden till lägsta gren (tradkrona.measure)
            stage = parse_qs(urlparse(self.path).query).get("stage", [""])[0]
            try:
                if not re.fullmatch(r"[A-Za-z]+_[A-Za-z0-9_]+", stage):
                    raise modeller.ModelError("okänd trädstorlek")
                return self.send(200, json.dumps({"ok": True, **tradkrona.measure(stage)}).encode())
            except (modeller.ModelError, OSError, SyntaxError) as e:      # SyntaxError: trasig XML
                return self.send(200, json.dumps({"ok": False, "fel": str(e)}, ensure_ascii=False).encode())
        if path in ("/api/modell", "/api/tradmodell"):
            q = parse_qs(urlparse(self.path).query)
            ref = q.get("ref", [""])[0] if path == "/api/modell" else tree_ref(q.get("stage", [""])[0])
            if not ref:
                return self.send(400, b'{"ok": false, "fel": "ingen modell"}')
            fri = tradkrona.round_free(q.get("fri_hojd", [""])[0]) if path == "/api/tradmodell" else None
            if fri and not ref.startswith("/"):      # fri höjd under kronan: samma träd som bygget (tradkrona.apply)
                ref += f"{modeller.LIFT_SEP}{fri:g}"
            try:                                     # egna färger på en miljöbyggnad (farger.py): {"id": "#rrggbb"}
                colors = json.loads(q.get("farger", ["{}"])[0]) if path == "/api/modell" else None
            except ValueError:
                colors = None
            t0 = time.time()
            rep = modeller.ensure(ref, colors if isinstance(colors, dict) else None)
            rep = {**rep, "ms": round((time.time() - t0) * 1000)}            # 3D-vyn räknar de som gjordes nu
            glb = modeller.OUT / rep["fil"]
            version = int(glb.stat().st_mtime) if glb.exists() else 0      # ny URL när filen görs om
            return self.send(200, json.dumps({**rep, "url": f"modell/{rep['fil']}?v={version}"},
                                             ensure_ascii=False).encode())
        if path == "/api/delar":                     # modellens noder, för att välja en del (modeller.list_parts)
            ref = parse_qs(urlparse(self.path).query).get("ref", [""])[0]
            try:
                return self.send(200, json.dumps({"ok": True, "delar": modeller.list_parts(ref)},
                                                 ensure_ascii=False).encode())
            except (modeller.ModelError, ValueError, OSError, SyntaxError) as e:      # SyntaxError: trasig XML
                return self.send(200, json.dumps({"ok": False, "fel": str(e)}, ensure_ascii=False).encode())
        if path == "/api/material":                  # modellens material för färgvalet (modeller.material_list)
            ref = parse_qs(urlparse(self.path).query).get("ref", [""])[0]
            try:
                return self.send(200, json.dumps({"ok": True, "material": modeller.material_list(ref)},
                                                 ensure_ascii=False).encode())
            except (modeller.ModelError, ValueError, OSError, SyntaxError) as e:      # SyntaxError: trasig XML
                return self.send(200, json.dumps({"ok": False, "fel": str(e)}, ensure_ascii=False).encode())
        if path.startswith("/modell/"):
            f = modeller.OUT / Path(path).name
            if f.suffix == ".glb" and f.exists():
                return self.send(200, f.read_bytes(), "model/gltf-binary", "public, max-age=31536000, immutable")
        if path == "/api/texturer":
            return self.send(200, json.dumps(textures()).encode())
        if path.startswith("/tex/"):
            f = tex_dir / Path(path).name
            if f.suffix == ".png" and f.exists():
                q = parse_qs(urlparse(self.path).query)
                size = q.get("s", [""])[0]
                if size in ("256", "512", "1024"):
                    f = scaled_texture(f, int(size))
                cache = "public, max-age=31536000, immutable" if q.get("v") else "no-store"
                return self.send(200, f.read_bytes(), "image/png", cache)
        if path in files and files[path][0].exists():
            return self.send(200, files[path][0].read_bytes(), files[path][1])
        if path.startswith("/fimg/"):
            f = vehicle_catalog / "img" / Path(path).name
            if f.exists():
                return self.send(200, f.read_bytes(), "image/png")
        if path.startswith("/img/"):
            f = (CATALOG / "img" / Path(path).name)
            if f.exists():
                return self.send(200, f.read_bytes(), "image/png")
        return False

    def post(self, path, body):
        if path in stores:
            key, fpath, empty, opts, *clean = stores[path]
            wrong = sparfiler.problems(key, body or empty)   # fel format: sparas inte (sparfiler.py)
            if wrong:
                print(f"  Sparades inte ({key}): " + "; ".join(wrong), file=sys.stderr)
                return self.send(400, json.dumps({"error": "Sparades inte, fel format: " + "; ".join(wrong),
                                                  "fel": wrong}, ensure_ascii=False).encode())
            try:
                value = json.loads(body or empty)
                if clean:
                    value = clean[0](value)              # kanter: rensas som bygget läser dem
            except ValueError:
                return self.send(400, b'{"error": "ogiltig JSON"}')
            expected = self.headers.get("X-Version")   # saknas från sidor som inte skickar den: ingen kontroll
            with lock:                                   # jämför och skriv i ett svep
                if expected is not None and expected != file_version(fpath):
                    return self.send(409, json.dumps({"conflict": key, "version": file_version(fpath)}).encode())
                fpath.write_text(json.dumps(value, indent=1, **opts) + "\n", encoding="utf-8")
                version = file_version(fpath)
            count = len(value) if isinstance(value, list) else None
            return self.send(200, json.dumps({"ok": True, "version": version, "count": count}).encode())
        if path.startswith("/api/claude"):
            req = json.loads(body or b"{}")
            ok, why = claude_available()
            if not ok:
                return self.send(409, json.dumps({"error": why}, ensure_ascii=False).encode())
            sess = claude_session(reset=path == "/api/claude/ny")
            if path == "/api/claude/ny":
                return self.send(200, b'{"ok": true}')
            if path == "/api/claude/rensa":
                with sess.lock:
                    sess.proposals = [p for p in sess.proposals if p["id"] not in set(req.get("ids", []))]
                return self.send(200, b'{"ok": true}')
            if sess.running:
                return self.send(409, json.dumps({"error": "Claude arbetar redan"}, ensure_ascii=False).encode())
            state = req.get("state") or {}
            if path == "/api/claude/byggnader" and req.get("uppskatta"):
                try:
                    est = sess.estimate(state, req.get("endast_utan", True), req.get("mod") or None)
                except Exception as e:
                    return self.send(502, json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False).encode())
                return self.send(200, json.dumps(est).encode())
            if path == "/api/claude/byggnader":
                job = (sess.auto_buildings, (state, req.get("endast_utan", True), req.get("mod") or None))
            elif path == "/api/claude" and (req.get("text") or "").strip():
                job = (sess.ask, (req["text"].strip(), state))
            else:
                return self.send(400, b'{"error": "tom fraga"}')
            sess.running = True                  # innan tråden startar, så att editorn ser att det pågår
            threading.Thread(target=job[0], args=job[1], daemon=True).start()
            return self.send(200, b'{"started": true}')
        if path == "/api/preview":
            if not preview.ready():
                return self.send(409, json.dumps({"error": "Bygg kartan en gång (med den här versionen av "
                                                           "build_map.py) så finns underlaget."}).encode())
            req = json.loads(body or b"{}")
            try:
                result = preview.compute(req.get("drawings", []), req.get("kanter"), req.get("broar"))
            except forhandsvisning.Busy as e:
                return self.send(409, json.dumps({"error": f"Bygget skriver underlaget ({e}), försök igen om "
                                                           "en stund."}).encode())
            return self.send(200, json.dumps(result).encode())
        if path == "/api/geom":
            try:
                return self.send(200, json.dumps(geom_op(json.loads(body or b"{}"))).encode())
            except (ValueError, KeyError, TypeError) as e:
                return self.send(400, json.dumps({"error": str(e)}).encode())
        if path == "/api/build" and not build["running"] and (why := shared.blocked(project.name)):
            return self.error(409, why)
        if path == "/api/build" and not build["running"]:
            build.update(running=True, log="")       # innan tråden startar, så att webbsidan ser bygget direkt
            threading.Thread(target=run_build, daemon=True).start()
            return self.send(200, b'{"started": true}')
        return self.send(409, b"{}")

    def reload_catalog():
        """Efter katalogskripten: den nya katalogen, och Claude en ny konversation med den."""
        data["catalog"] = load_catalog()
        claude["session"] = None

    def busy():
        return build["running"] or bool(claude["session"] and claude["session"].running)

    return types.SimpleNamespace(project=project, get=get, post=post, build=build, busy=busy,
                                 reload_catalog=reload_catalog)


def split_map_path(path):
    """'/k/tysslinge/api/data' -> ('tysslinge', '/api/data'). Utan kartprefix: (None, path). Ett ogiltigt namn
    ger också (None, path), så att frågan inte når någon karta."""
    m = re.match(r"^/k/([^/]+)(/.*)?$", path)
    if not m or not kartor.NAME.match(m.group(1)):
        return None, path
    return m.group(1), m.group(2) or ""


class Maps:
    """Kartorna som servern har öppna. En karta förbereds (open_session) första gången den efterfrågas, vilket
    tar några sekunder, och högst MAX_OPEN hålls i minnet. En karta som byggs eller där Claude arbetar stängs
    inte. Här finns också det som är gemensamt: uppladdningarnas kö, guidens kö per karta och LM-kontot."""
    MAX_OPEN = 2

    def __init__(self):
        self.lock = threading.Lock()
        self.open = OrderedDict()                  # namn -> session, senast använd sist
        self.opening = {}                          # namn -> lås medan kartan förbereds
        self.prep = {}                             # namn -> uppladdning.Jobs för guidens steg
        self.lm = kartor.LmKonto()
        self.jobs = uppladdning.Jobs(self.after_upload)

    def session(self, name):
        with self.lock:
            if name in self.open:
                self.open.move_to_end(name)
                return self.open[name]
            lock = self.opening.setdefault(name, threading.Lock())
        with lock:
            with self.lock:
                if name in self.open:
                    return self.open[name]
            project = kartor.project(name)
            if self.preparing(name):
                raise kartor.MapError(f"Datan för {name} hämtas just nu. Öppna editorn när guiden är klar.")
            print(f"Förbereder kartan {name} ...")
            try:
                sess = open_session(project, self)
            except Exception as e:                     # t.ex. en karta vars data inte är hämtad
                raise kartor.MapError(f"Kartan {name} kunde inte öppnas ({type(e).__name__}: {e}). "
                                      "Hämta datan i guiden först.") from None
            with self.lock:
                self.open[name] = sess
                for old in list(self.open)[:-1]:
                    if len(self.open) <= self.MAX_OPEN:
                        break
                    if not self.open[old].busy():
                        del self.open[old]
                        print(f"  Stängde {old} (högst {self.MAX_OPEN} kartor öppna)")
            return sess

    def get_open(self, name):
        with self.lock:
            return self.open.get(name)

    def drop(self, name):
        """Glöm kartans session: nästa fråga förbereder den på nytt (ny data, nytt område, borttagen)."""
        with self.lock:
            self.open.pop(name, None)

    def building(self, name=None):
        with self.lock:
            return [n for n, s in self.open.items() if s.build["running"] and name in (None, n)]

    def preparing(self, name):
        jobs = self.prep.get(name)
        return bool(jobs and jobs.running)

    def prep_jobs(self, name):
        with self.lock:
            if name not in self.prep:
                self.prep[name] = uppladdning.Jobs(lambda sorts, n=name: self.drop(n), stop_on_error=True,
                                                   env=self.lm.env)
            return self.prep[name]

    def blocked(self, name, building_ok=False):
        """Varför kartan inte kan byggas eller få ny data just nu, annars None."""
        if self.jobs.running:
            return "Katalogerna görs om efter uppladdningen. Försök igen när det är klart."
        if self.preparing(name):
            return "Guiden hämtar data till kartan. Försök igen när den är klar."
        if not building_ok and self.building(name):
            return "Kartan byggs just nu. Försök igen när bygget är klart."
        return None

    def after_upload(self, sorts):
        """Efter katalogskripten: de öppna kartorna får den nya katalogen, och modellerna som saknade spelets
        texturer görs om när de visas nästa gång."""
        with self.lock:
            sessions = list(self.open.values())
        for s in sessions:
            s.reload_catalog()
        modeller.forget_stamps()
        if "speltexturer" in sorts:
            n = modeller.forget_incomplete()
            if n:
                print(f"  {n} modeller görs om med spelets texturer när de visas")

    def upload_info(self, project=None):
        import kartfil
        deps = []
        if project:
            deps = kartfil.dependencies(project.build / kartfil.mod_name(project) / "modDesc.xml")
        return {**uppladdning.inventory(project, deps), **self.jobs.status(), "bygger": bool(self.building()),
                "karta": project.name if project else None,
                "saknas": [d for d in deps if not kartfil.mod_zip(d, modeller.MODS)]}

    def map_status(self, project):
        jobs = self.prep.get(project.name)
        return {**kartor.status(project), "steg": jobs.status() if jobs else None,
                "arbetar": self.preparing(project.name), "bygger": bool(self.building(project.name)),
                "lm": self.lm.status()}

    def overview(self):
        out = []
        for st in kartor.overview():
            out.append({**st, "arbetar": self.preparing(st["namn"]), "bygger": bool(self.building(st["namn"])),
                        "oppen": self.get_open(st["namn"]) is not None})
        return {"kartor": out, "lm": self.lm.status(), "storlekar": list(new_map.SIZES),
                "uppladdning": self.jobs.running}

    def game_files(self):
        """Spelets filer som modellerna i alla kartor behöver (spel_export.ps1 -Server hämtar listan)."""
        import fs25_objects as obj
        own = [obj.GRAIN_MILL] + [("$" + b["file"]) if b["file"].startswith("data/") else b["file"] for b in obj.FARM]
        for f in sorted(kartor.maps_dir().glob("*/area.json")):
            own += modeller.map_game_files(f.parent)
        return sorted(modeller.needed(own))


ASSET_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
               ".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
CHECK_TYPES = {".html": "text/html; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg", ".js": "text/javascript",
               ".css": "text/css", ".json": "application/json"}


# Modulerna som anropen importerar först när de behövs. De läses in en gång vid start, innan servern får trådar:
# två anrop som importerar shapely samtidigt (kartan som förbereds och panelen Filer) kan annars få en halvinläst
# modul ("cannot import name 'BaseGeometry' from partially initialized module shapely.geometry.base").
PRELOAD = ("shapely", "shapely.geometry", "shapely.ops", "fs25_objects", "build_map", "landcover", "broar",
           "drawings", "fordon", "kartfil", "speltexturer", "forhandsvisning", "sparfiler", "claude_editor")


def main():
    for name in PRELOAD:
        importlib.import_module(name)
    parser = argparse.ArgumentParser()
    add_map_argument(parser)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="0.0.0.0",
                        help="nätverkskortets adress. Standard 0.0.0.0: alla, så att Windows-datorn når servern")
    args = parser.parse_args()
    if not (EDITOR / "index.html").exists():
        sys.exit("tools/editor_dist/index.html saknas: bygg editorn med  cd editor && npm install && npm run build")
    maps = Maps()
    if args.map:                                       # förbered kartan direkt, så att editorn öppnas snabbt
        try:
            maps.session(args.map)
        except kartor.MapError as e:
            print(f"  {e}", file=sys.stderr)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json", cache="no-store"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass                                    # webbläsaren avbröt frågan (t.ex. en ny förhandsvisning)

        def send_json(self, value, code=200):
            return self.send(code, json.dumps(value, ensure_ascii=False).encode())

        def send_file(self, f, ctype, filename):
            """Skicka en stor fil i bitar (kartan kan vara hundratals MB), som nedladdning."""
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(f.stat().st_size))
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                with f.open("rb") as fh:
                    while chunk := fh.read(1 << 20):
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass                                    # nedladdningen avbröts i webbläsaren

        def error(self, code, text):
            return self.send(code, json.dumps({"error": text}, ensure_ascii=False).encode())

        def upload(self, project):
            """POST [/k/<karta>]/api/filer/ladda_upp?namn=<fil>[&klart=1]: filen som den är i kroppen (webbläsaren
            och exportskripten med -Server). Med klart=1 körs katalogskripten direkt efteråt. Sparfiler och
            fastighetsgränser hör till en karta och laddas upp under kartans adress."""
            q = parse_qs(urlparse(self.path).query)
            name = q.get("namn", [""])[0]
            try:
                length = int(self.headers.get("Content-Length") or -1)
            except ValueError:
                length = -1
            if length < 0:
                self.close_connection = True
                return self.error(411, "Content-Length saknas.")
            if maps.building():
                self.close_connection = True
                return self.error(409, f"Kartan {maps.building()[0]} byggs just nu. Ladda upp när bygget är klart.")
            try:
                res = uppladdning.receive(self.rfile, length, name, project)
            except uppladdning.UploadError as e:
                self.close_connection = True
                print(f"  Uppladdningen togs inte emot: {e}", file=sys.stderr)
                return self.error(400, str(e))
            print(f"  Tog emot {res['fil']} ({uppladdning.LABELS[res['sort']]}"
                  + (", ersatte den förra" if res["ersatte"] else "") + ")")
            if res["sort"] == "fastigheter":
                maps.drop(project.name)                   # editorn läser fastighetsgränserna när kartan öppnas
            if q.get("klart", [""])[0] in ("1", "ja", "true"):
                maps.jobs.add(uppladdning.steps([res["sort"]], project), [res["sort"]])
            return self.send_json({"ok": True, **res})

        def project(self, name):
            try:
                return kartor.project(name)
            except kartor.MapError as e:
                self.error(404, str(e))
                return None

        def do_GET(self):
            path = unquote(self.path.split("?")[0])
            name, rest = split_map_path(path)
            if name is not None and rest == "":
                self.send_response(301)                   # editorns anrop är relativa: adressen ska sluta med /
                self.send_header("Location", f"/k/{name}/")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            if "/assets/" in rest:                        # editorns filer (namnen ändras vid varje bygge)
                f = EDITOR / "assets" / Path(rest).name
                if f.suffix in ASSET_TYPES and f.exists():
                    return self.send(200, f.read_bytes(), ASSET_TYPES[f.suffix], "public, max-age=31536000, immutable")
                return self.send(404, b"{}")
            if rest in ("/", "/forbered", "/index.html"):  # startsidan, editorn och guiden är samma sida
                return self.send(200, (EDITOR / "index.html").read_bytes(), "text/html; charset=utf-8")
            if rest.startswith("/verktyg/") and Path(rest).name in uppladdning.EXPORT_SCRIPTS:
                # exportskripten till Windows-datorn, så att repot inte behöver finnas där (panelen Filer)
                return self.send(200, (ROOT / "tools" / Path(rest).name).read_bytes(), "text/plain; charset=utf-8")
            if rest == "/api/kartor":
                return self.send_json(maps.overview())
            if rest == "/api/plats":                      # ortsökning för Ny karta (Nominatim)
                q = parse_qs(urlparse(self.path).query).get("q", [""])[0].strip()
                if not q:
                    return self.send_json([])
                try:
                    return self.send_json(new_map.search(q))
                except (OSError, ValueError) as e:
                    return self.error(502, f"Sökningen svarade inte ({e}). Klicka i kartan i stället.")
            if rest == "/api/saknas":                    # spelets filer som modellerna saknar (spel_export.ps1 -Server)
                return self.send(200, "".join(f"{n}\n" for n in maps.game_files()).encode(), "text/plain; charset=utf-8")
            if name is None:
                if rest == "/api/filer":
                    return self.send_json(maps.upload_info())
                return self.send(404, b"{}")
            # Kartans adresser
            project = self.project(name)
            if project is None:
                return
            if rest == "/api/forbered":
                return self.send_json(maps.map_status(project))
            if rest == "/api/filer":                     # panelen Filer (uppladdning.py)
                return self.send_json(maps.upload_info(project))
            if rest == "/omradesval.html":              # områdesväljaren (omradesval.py) i guiden
                f = project.dir / "omradesval.html"
                if f.exists():
                    return self.send(200, f.read_bytes(), "text/html; charset=utf-8")
                return self.error(404, "Områdesväljaren finns inte ännu: hämta OpenStreetMap först.")
            if rest.startswith("/kontrollkarta/"):
                base = (project.build / "kontrollkarta").resolve()
                f = (base / rest[len("/kontrollkarta/"):]).resolve()
                if base in f.parents and f.suffix in CHECK_TYPES and f.is_file():
                    return self.send(200, f.read_bytes(), CHECK_TYPES[f.suffix])
                return self.send(404, b"{}")
            try:
                sess = maps.session(name)
            except kartor.MapError as e:
                return self.send_json({"error": str(e), "forbered": True}, 409)
            if sess.get(self, rest) is False:
                self.send(404, b"{}")

        def do_POST(self):
            if cross_site(self.headers):
                self.close_connection = True              # kroppen läses inte
                return self.error(403, "Frågan kom från en annan webbsida och stoppades. Öppna editorn direkt på "
                                       "serverns adress.")
            name, rest = split_map_path(urlparse(self.path).path)
            project = None
            if name is not None:
                project = self.project(name)
                if project is None:
                    self.close_connection = True
                    return
            if rest == "/api/filer/ladda_upp":
                return self.upload(project)              # läses i bitar, kan vara flera GB
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
            try:
                req = json.loads(body or b"{}")
            except ValueError:
                req = None
            if rest == "/api/filer/klart":              # efter uppladdningen: katalogerna och sparfilens import
                req = req or {}
                sorts = [s for s in req.get("sorter", []) if s in uppladdning.SORTS]
                if maps.building():
                    return self.error(409, "En karta byggs just nu. Försök igen när bygget är klart.")
                choice = req.get("sparfil") if isinstance(req.get("sparfil"), dict) else None
                maps.jobs.add(uppladdning.steps(sorts, project, choice), sorts)
                return self.send_json(maps.jobs.status())
            if rest == "/api/filer/ta_bort":
                if maps.building() or maps.jobs.running:
                    return self.error(409, "Vänta tills bygget eller katalogerna är klara.")
                try:
                    removed = uppladdning.remove_mod((req or {}).get("fil", ""))
                except uppladdning.UploadError as e:
                    return self.error(404, str(e))
                print(f"  Moddfilen {removed} togs bort ur data/mods")
                maps.jobs.add(uppladdning.steps(["modd"], project), ["modd"])
                return self.send_json(maps.jobs.status())
            if rest == "/api/lm":                        # LM-kontot från guidens formulär, bara i minnet
                req = req or {}
                maps.lm.set(req.get("anvandare"), req.get("losenord"))
                return self.send_json(maps.lm.status())
            if rest == "/api/kartor/ny":
                req = req or {}
                try:
                    p = kartor.create(req.get("namn"), req.get("lat"), req.get("lon"), req.get("storlek", 4096),
                                      req.get("titel"), req.get("beskrivning", ""))
                except kartor.MapError as e:
                    return self.error(400, str(e))
                print(f"  Ny karta {p.name}: {p.config['center']}, {p.config['size_m']} m")
                todo, skipped = kartor.steps(p, kartor.AREA_STEPS, maps.lm.ok())
                maps.prep_jobs(p.name).add(todo, skipped=skipped, order=kartor.order(kartor.AREA_STEPS))
                return self.send_json(maps.map_status(p))
            if rest == "/api/kartor/ta_bort":
                req = req or {}
                target = req.get("namn")
                if req.get("bekrafta") != target:
                    return self.error(400, "Skriv kartans namn för att ta bort den.")
                try:
                    kartor.project(target)
                except kartor.MapError as e:
                    return self.error(404, str(e))
                if (why := maps.blocked(target)) or (maps.get_open(target) and maps.get_open(target).busy()):
                    return self.error(409, why or "Kartan används just nu (Claude arbetar). Försök igen strax.")
                maps.drop(target)
                gone = kartor.remove(target)
                maps.prep.pop(target, None)
                print(f"  Kartan {target} togs bort: {', '.join(gone)}")
                return self.send_json({"ok": True, "borttaget": gone})
            if project is None:
                return self.send(404, b"{}")
            if rest == "/api/omrade":                    # området från områdesväljaren i guiden
                req = req or {}
                if why := maps.blocked(name):
                    return self.error(409, why)
                try:
                    refetch = kartor.set_area(project, req.get("lat"), req.get("lon"), req.get("size"))
                except (kartor.MapError, TypeError, ValueError) as e:
                    return self.error(400, str(e))
                maps.drop(name)
                which = kartor.AREA_STEPS if refetch or not kartor.sources(project)["osm"] else kartor.AREA_STEPS[1:]
                todo, skipped = kartor.steps(project, which, maps.lm.ok())
                maps.prep_jobs(name).add(todo, skipped=skipped, order=kartor.order(which))
                print(f"  Nytt område för {name}: {project.config['center']}, {project.config['size_m']} m"
                      + (" (OSM hämtas om)" if refetch else ""))
                return self.send_json(maps.map_status(project))
            if rest == "/api/forbered/topografi":        # Topografi 10 som ligger som zip-fil i data/topografi10/
                if why := maps.blocked(name):
                    return self.error(409, why)
                if all(z["uppackad"] for z in uppladdning.topo_zips()):
                    return self.error(400, "Det finns ingen zip-fil att packa upp i data/topografi10/.")
                script = str(Path(uppladdning.__file__).resolve())
                maps.prep_jobs(name).add([("Topografi 10 ur zip-filen", [sys.executable, "-u", script,
                                                                         "--packa-upp-topografi"])])
                return self.send_json(maps.map_status(project))
            if rest == "/api/forbered/fastigheter":      # fastighetsgränserna ur kommunernas webbkartor
                if why := maps.blocked(name):
                    return self.error(409, why)
                script = str(Path(uppladdning.__file__).resolve().parent / "fetch_fastigheter.py")
                maps.prep_jobs(name).add([("Fastighetsgränser (kommunernas kartor)",
                                           [sys.executable, "-u", script, "--map", name])])
                return self.send_json(maps.map_status(project))
            if rest == "/api/forbered/hamta":            # guidens steg: datan, kartan och kontrollkartan
                req = req or {}
                if why := maps.blocked(name):
                    return self.error(409, why)
                st = kartor.status(project)
                todo, skipped = kartor.steps(project, kartor.DATA_STEPS, maps.lm.ok(), bool(req.get("ortofoto")),
                                             refetch=bool(st["inaktuell"]))
                if not todo:
                    return self.error(400, "Inget steg kan köras: " + "; ".join(f"{t} ({w})" for t, w in skipped))
                maps.drop(name)
                maps.prep_jobs(name).add(todo, skipped=skipped, order=kartor.order(kartor.DATA_STEPS))
                return self.send_json(maps.map_status(project))
            try:
                sess = maps.session(name)
            except kartor.MapError as e:
                return self.send_json({"error": str(e), "forbered": True}, 409)
            return sess.post(self, rest, body)

    ThreadingHTTPServer.allow_reuse_address = True
    try:
        server = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as e:
        if e.errno != errno.EADDRINUSE:
            sys.exit(f"Kan inte lyssna på {args.host}:{args.port} ({e.strerror}). Stämmer adressen i --host?")
        sys.exit(f"Port {args.port} används redan, troligen av en editor som fortfarande körs. Stoppa den med "
                 f"Ctrl+C i dess terminal eller med: pkill -f byggeditor.py  (eller välj en annan port med --port).")
    where = "<serverns namn eller IP>" if args.host in ("0.0.0.0", "::", "") else args.host
    print(f"Byggeditorn körs på {args.host}:{args.port}. Öppna http://{where}:{args.port} i webbläsaren. "
          "Avsluta med Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
