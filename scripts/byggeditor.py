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

Servern har ingen inloggning, men vägrar sparningar och andra POST som kommer från en
annan webbsida i webbläsaren (cross_site). Därmed kan en sida du besöker medan editorn
är igång inte skriva över filerna, ladda upp filer, starta byggen eller anrop till Claude.

Användning:
    python scripts/byggeditor.py [--map tysslinge] [--port 8080] [--host 0.0.0.0]
"""
import argparse
import errno
import hashlib
import json
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np
import rasterio
from PIL import Image
from rasterio.windows import from_bounds

from area import ROOT, add_map_argument, open_map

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


def main():
    parser = argparse.ArgumentParser()
    add_map_argument(parser)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="0.0.0.0",
                        help="nätverkskortets adress. Standard 0.0.0.0: alla, så att Windows-datorn når servern")
    args = parser.parse_args()
    project = open_map(args.map)
    if not (EDITOR / "index.html").exists():
        sys.exit("tools/editor_dist/index.html saknas: bygg editorn med  cd editor && npm install && npm run build")

    import build_map as bm
    import broar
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
              "/api/kanter": ("kanter", edges, "{}", {}, bm.clean_edges)}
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

    import uppladdning

    def after_upload(sorts):
        """Efter katalogskripten: editorn får den nya katalogen, Claude en ny konversation med den, och
        modellerna som saknade spelets texturer görs om när de visas nästa gång."""
        data["catalog"] = load_catalog()
        claude["session"] = None
        if "speltexturer" in sorts:
            n = modeller.forget_incomplete()
            if n:
                print(f"  {n} modeller görs om med spelets texturer när de visas")
    jobs = uppladdning.Jobs(after_upload)

    def upload_info():
        deps = kartfil.dependencies(project.build / map_name / "modDesc.xml")
        return {**uppladdning.inventory(project, deps), **jobs.status(), "bygger": build["running"],
                "karta": project.name,
                "saknas": [d for d in deps if not kartfil.mod_zip(d, modeller.MODS)]}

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
        info["colors"] = {k: list(v) for k, v in bm.OVERVIEW_COLORS.items()}
        return info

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

    files = {"/": (EDITOR / "index.html", "text/html; charset=utf-8"),
             "/prev/index.png": (preview.dir / "nu_index.png", "image/png"),
             "/prev/marklager.png": (preview.dir / "nu_marklager.png", "image/png"),
             "/prev/hojdandring.png": (preview.dir / "nu_hojdandring.png", "image/png"),
             "/prev/hojd.bin": (preview.dir / "nu_hojd.bin", "application/octet-stream"),
             "/bg/ortofoto.jpg": (out / "ortofoto.jpg", "image/jpeg"),
             "/bg/overview.png": (overview, "image/png"),
             "/bg/marklager.png": (project.build / "marklager.png", "image/png"),
             "/bg/markomraden.png": (project.build / "markomraden.png", "image/png")}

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

        def upload(self):
            """POST /api/filer/ladda_upp?namn=<fil>[&klart=1]: filen som den är i kroppen (webbläsaren och
            exportskripten med -Server). Med klart=1 körs katalogskripten direkt efteråt."""
            q = parse_qs(urlparse(self.path).query)
            name = q.get("namn", [""])[0]
            try:
                length = int(self.headers.get("Content-Length") or -1)
            except ValueError:
                length = -1
            if length < 0:
                self.close_connection = True
                return self.error(411, "Content-Length saknas.")
            if build["running"]:
                self.close_connection = True
                return self.error(409, "Kartan byggs just nu. Ladda upp när bygget är klart.")
            try:
                res = uppladdning.receive(self.rfile, length, name, project)
            except uppladdning.UploadError as e:
                self.close_connection = True
                print(f"  Uppladdningen togs inte emot: {e}", file=sys.stderr)
                return self.error(400, str(e))
            print(f"  Tog emot {res['fil']} ({uppladdning.LABELS[res['sort']]}"
                  + (", ersatte den förra" if res["ersatte"] else "") + ")")
            if q.get("klart", [""])[0] in ("1", "ja", "true"):
                jobs.add(uppladdning.steps([res["sort"]], project), [res["sort"]])
            return self.send(200, json.dumps({"ok": True, **res}, ensure_ascii=False).encode())

        def do_GET(self):
            path = unquote(self.path.split("?")[0])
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
                                                  "treeTypes": drawn.tree_types(), "genTrees": generated_trees(),
                                                  "start": chosen, "fields": build_fields(), **vehicles(),
                                                  "roads": build_json("vagar.json"), "waters": build_json("vatten.json"),
                                                  "fieldsBase": build_json("falt_bas.json"),
                                                  "landAreas": build_json("markytor.json"),
                                                  "kanter": bm.load_edges(project),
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
            if path == "/api/filer":                     # panelen Filer (uppladdning.py)
                return self.send(200, json.dumps(upload_info(), ensure_ascii=False).encode())
            if path.startswith("/verktyg/") and Path(path).name in uppladdning.EXPORT_SCRIPTS:
                # exportskripten till Windows-datorn, så att repot inte behöver finnas där (panelen Filer)
                return self.send(200, (ROOT / "tools" / Path(path).name).read_bytes(), "text/plain; charset=utf-8")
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
            if path in ("/api/modell", "/api/tradmodell"):
                q = parse_qs(urlparse(self.path).query)
                ref = q.get("ref", [""])[0] if path == "/api/modell" else tree_ref(q.get("stage", [""])[0])
                if not ref:
                    return self.send(400, b'{"ok": false, "fel": "ingen modell"}')
                try:                                     # egna färger på en miljöbyggnad (farger.py): {"id": "#rrggbb"}
                    colors = json.loads(q.get("farger", ["{}"])[0]) if path == "/api/modell" else None
                except ValueError:
                    colors = None
                rep = modeller.ensure(ref, colors if isinstance(colors, dict) else None)
                glb = modeller.OUT / rep["fil"]
                version = int(glb.stat().st_mtime) if glb.exists() else 0      # ny URL när filen görs om
                return self.send(200, json.dumps({**rep, "url": f"modell/{rep['fil']}?v={version}"},
                                                 ensure_ascii=False).encode())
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
            if path == "/api/saknas":                    # spelets filer som modellerna saknar (spel_export.ps1 -Server)
                own = [obj.GRAIN_MILL] + [("$" + b["file"]) if b["file"].startswith("data/") else b["file"] for b in obj.FARM]
                own += modeller.map_game_files(project.dir)      # byggnaderna som kartan använder, även osedda i 3D
                return self.send(200, "".join(f"{n}\n" for n in sorted(modeller.needed(own))).encode(),   # + modellernas texturer
                                 "text/plain; charset=utf-8")
            if path == "/api/texturer":
                return self.send(200, json.dumps(textures()).encode())
            if path.startswith("/tex/"):
                f = tex_dir / Path(path).name
                if f.suffix == ".png" and f.exists():
                    return self.send(200, f.read_bytes(), "image/png")
            if path in files and files[path][0].exists():
                return self.send(200, files[path][0].read_bytes(), files[path][1])
            if path.startswith("/assets/"):              # editorns filer (namnen ändras vid varje bygge)
                f = EDITOR / "assets" / Path(path).name
                types = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                         ".png": "image/png", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
                if f.suffix in types and f.exists():
                    return self.send(200, f.read_bytes(), types[f.suffix], "public, max-age=31536000, immutable")
            if path.startswith("/fimg/"):
                f = vehicle_catalog / "img" / Path(path).name
                if f.exists():
                    return self.send(200, f.read_bytes(), "image/png")
            if path.startswith("/img/"):
                f = (CATALOG / "img" / Path(path).name)
                if f.exists():
                    return self.send(200, f.read_bytes(), "image/png")
            self.send(404, b"{}")

        def error(self, code, text):
            return self.send(code, json.dumps({"error": text}, ensure_ascii=False).encode())

        def do_POST(self):
            if cross_site(self.headers):
                self.close_connection = True              # kroppen läses inte
                return self.error(403, "Frågan kom från en annan webbsida och stoppades. Öppna editorn direkt på "
                                       "serverns adress.")
            if self.path.startswith("/api/filer/ladda_upp"):
                return self.upload()                     # läses i bitar, kan vara flera GB
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
            if self.path == "/api/filer/klart":          # efter uppladdningen: katalogerna och sparfilens import
                req = json.loads(body or b"{}")
                sorts = [s for s in req.get("sorter", []) if s in uppladdning.SORTS]
                if build["running"]:
                    return self.error(409, "Kartan byggs just nu. Försök igen när bygget är klart.")
                choice = req.get("sparfil") if isinstance(req.get("sparfil"), dict) else None
                jobs.add(uppladdning.steps(sorts, project, choice), sorts)
                return self.send(200, json.dumps(jobs.status(), ensure_ascii=False).encode())
            if self.path == "/api/filer/ta_bort":
                if build["running"] or jobs.running:
                    return self.error(409, "Vänta tills bygget eller katalogerna är klara.")
                try:
                    name = uppladdning.remove_mod(json.loads(body or b"{}").get("fil", ""))
                except uppladdning.UploadError as e:
                    return self.error(404, str(e))
                print(f"  Moddfilen {name} togs bort ur data/mods")
                jobs.add(uppladdning.steps(["modd"], project), ["modd"])
                return self.send(200, json.dumps(jobs.status(), ensure_ascii=False).encode())
            if self.path in stores:
                key, path, empty, opts, *clean = stores[self.path]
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
                    if expected is not None and expected != file_version(path):
                        return self.send(409, json.dumps({"conflict": key, "version": file_version(path)}).encode())
                    path.write_text(json.dumps(value, indent=1, **opts) + "\n", encoding="utf-8")
                    version = file_version(path)
                count = len(value) if isinstance(value, list) else None
                return self.send(200, json.dumps({"ok": True, "version": version, "count": count}).encode())
            if self.path.startswith("/api/claude"):
                req = json.loads(body or b"{}")
                ok, why = claude_available()
                if not ok:
                    return self.send(409, json.dumps({"error": why}, ensure_ascii=False).encode())
                sess = claude_session(reset=self.path == "/api/claude/ny")
                if self.path == "/api/claude/ny":
                    return self.send(200, b'{"ok": true}')
                if self.path == "/api/claude/rensa":
                    with sess.lock:
                        sess.proposals = [p for p in sess.proposals if p["id"] not in set(req.get("ids", []))]
                    return self.send(200, b'{"ok": true}')
                if sess.running:
                    return self.send(409, json.dumps({"error": "Claude arbetar redan"}, ensure_ascii=False).encode())
                state = req.get("state") or {}
                if self.path == "/api/claude/byggnader" and req.get("uppskatta"):
                    try:
                        est = sess.estimate(state, req.get("endast_utan", True), req.get("mod") or None)
                    except Exception as e:
                        return self.send(502, json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False).encode())
                    return self.send(200, json.dumps(est).encode())
                if self.path == "/api/claude/byggnader":
                    job = (sess.auto_buildings, (state, req.get("endast_utan", True), req.get("mod") or None))
                elif self.path == "/api/claude" and (req.get("text") or "").strip():
                    job = (sess.ask, (req["text"].strip(), state))
                else:
                    return self.send(400, b'{"error": "tom fraga"}')
                sess.running = True                  # innan tråden startar, så att editorn ser att det pågår
                threading.Thread(target=job[0], args=job[1], daemon=True).start()
                return self.send(200, b'{"started": true}')
            if self.path == "/api/preview":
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
            if self.path == "/api/geom":
                try:
                    return self.send(200, json.dumps(geom_op(json.loads(body or b"{}"))).encode())
                except (ValueError, KeyError, TypeError) as e:
                    return self.send(400, json.dumps({"error": str(e)}).encode())
            if self.path == "/api/build" and jobs.running:
                return self.error(409, "Katalogerna görs om efter uppladdningen. Bygg när det är klart.")
            if self.path == "/api/build" and not build["running"]:
                build.update(running=True, log="")       # innan tråden startar, så att webbsidan ser bygget direkt
                threading.Thread(target=run_build, daemon=True).start()
                return self.send(200, b'{"started": true}')
            self.send(409, b"{}")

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
