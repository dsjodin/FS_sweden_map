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
dess, till exempel från en annan flik. Då skrivs inget över.

Ortofotot visas bara här, på dina egna datorer. Servern lyssnar på hela
hemnätverket men inte utanför det, om routern inte vidarebefordrar porten.

Användning:
    python scripts/byggeditor.py [--map tysslinge] [--port 8080]
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.windows import from_bounds

from area import ROOT, add_map_argument, open_map

TEMPLATE = ROOT / "tools" / "byggeditor.html"
CATALOG = ROOT / "build" / "mod_katalog"
MIN_AREA = 12.0          # m², mindre byggnader visas inte
ORTHO_RES = 1.0          # m per pixel för bakgrunden
DEFAULT_SIZE = 10.0      # m, för byggnader utan mått i moddens XML
DOORS = ROOT / "maps" / "modellriktning.json"   # dörrens sida per modell (grader från lokal +z), gemensam för kartorna


def tree_types():
    """Alla trädarter och storlekar i spelet, svenska arter först."""
    import fs25_objects as obj
    out = []
    for art, (name, stages, swedish) in obj.TREE_SPECIES.items():
        for stage in stages:
            num = re.search(r"stage(\d+)", stage)
            var = re.search(r"(?i)var_?(\d+)", stage)
            label = f"{name}, storlek {int(num.group(1))}" + (f" (variant {int(var.group(1))})" if var else "")
            out.append({"art": art, "stage": f"{art}_{stage}", "label": label if swedish else label + " – utländsk",
                        "swedish": swedish})
    return sorted(out, key=lambda t: (not t["swedish"], t["label"]))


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
    areas, roads, waterways = osm[0], osm[1], osm[2]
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
    catalog = json.loads((CATALOG / "katalog.json").read_text(encoding="utf-8")) if (CATALOG / "katalog.json").exists() else []
    for c in catalog:              # mått saknas i XML-filen: anta 10 × 10 m, kan ändras i editorn
        c["guess"] = not (c.get("width") and c.get("length"))
        if c["guess"]:
            c["width"] = c["length"] = DEFAULT_SIZE
    return {"title": project.config.get("title", project.name), "half": world.half,
            "buildings": blds, "backgrounds": backgrounds, "catalog": catalog, "land": land_shapes(project, world)}, overview


def main():
    parser = argparse.ArgumentParser()
    add_map_argument(parser)
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    project = open_map(args.map)

    import build_map as bm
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
              "/api/fields": ("falt", field_edits, "{}", {"ensure_ascii": False})}
    lock = threading.Lock()
    import fordon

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
        (t.ex. "spruce_var01_stage03"), för att visa i editorn."""
        path = project.build / "trad_placerade.json"
        if not path.exists():
            return []
        t = json.loads(path.read_text(encoding="utf-8"))
        return [[round(t_[0] - world.e0, 1), round(t_[1] - world.n0, 1), t_[2] if len(t_) > 2 else ""]
                for t_ in t["skog"] + t["utanfor"]]
    build = {"running": False, "log": ""}

    def run_build():
        proc = subprocess.Popen([sys.executable, "-u", str(ROOT / "scripts" / "build_map.py"), "--map", project.name],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            build["log"] += line
        build["log"] += f"\nKlart (kod {proc.wait()})."
        build["running"] = False

    files = {"/": (TEMPLATE, "text/html; charset=utf-8"),
             "/bg/ortofoto.jpg": (out / "ortofoto.jpg", "image/jpeg"),
             "/bg/overview.png": (overview, "image/png"),
             "/bg/marklager.png": (project.build / "marklager.png", "image/png"),
             "/bg/markomraden.png": (project.build / "markomraden.png", "image/png")}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/api/data":
                placed = json.loads(store.read_text(encoding="utf-8")) if store.exists() else []
                doors = json.loads(DOORS.read_text(encoding="utf-8")) if DOORS.exists() else {}
                drawn = json.loads(drawings.read_text(encoding="utf-8")) if drawings.exists() else []
                chosen = json.loads(start.read_text(encoding="utf-8")) if start.exists() else {}
                pls = json.loads(imported.read_text(encoding="utf-8")) if imported.exists() else []
                gone = json.loads(removed.read_text(encoding="utf-8")) if removed.exists() else []
                fedits = json.loads(field_edits.read_text(encoding="utf-8")) if field_edits.exists() else {}
                versions = {key: file_version(path) for key, path, _, _ in stores.values()}
                return self.send(200, json.dumps({**data, "placed": placed, "doors": doors, "drawings": drawn,
                                                  "treeTypes": tree_types(), "genTrees": generated_trees(),
                                                  "start": chosen, "fields": build_fields(), **vehicles(),
                                                  "placements": pls, "placementsRemoved": gone,
                                                  "fieldEdits": fedits, "sites": build_sites(),
                                                  "millSize": obj.MILL_SIZE, "fruits": obj.EDITOR_FRUITS,
                                                  "versions": versions, "farmSize": obj.FARM_SIZE}).encode())
            if path == "/api/build":
                return self.send(200, json.dumps(build).encode())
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
            self.send(404, b"{}")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
            if self.path in stores:
                key, path, empty, opts = stores[self.path]
                try:
                    value = json.loads(body or empty)
                except ValueError:
                    return self.send(400, b'{"error": "ogiltig JSON"}')
                expected = self.headers.get("X-Version")   # saknas för äldre webbsidor: ingen kontroll
                with lock:                                   # jämför och skriv i ett svep
                    if expected is not None and expected != file_version(path):
                        return self.send(409, json.dumps({"conflict": key, "version": file_version(path)}).encode())
                    path.write_text(json.dumps(value, indent=1, **opts) + "\n", encoding="utf-8")
                    version = file_version(path)
                count = len(value) if isinstance(value, list) else None
                return self.send(200, json.dumps({"ok": True, "version": version, "count": count}).encode())
            if self.path == "/api/build" and not build["running"]:
                build.update(running=True, log="")       # innan tråden startar, så att webbsidan ser bygget direkt
                threading.Thread(target=run_build, daemon=True).start()
                return self.send(200, b'{"started": true}')
            self.send(409, b"{}")

    ThreadingHTTPServer.allow_reuse_address = True
    try:
        server = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    except OSError:
        sys.exit(f"Port {args.port} används redan, troligen av en editor som fortfarande körs. Stoppa den med "
                 f"Ctrl+C i dess terminal eller med: pkill -f byggeditor.py  (eller välj en annan port med --port).")
    print(f"Byggeditorn körs. Öppna http://<serverns namn eller IP>:{args.port} i webbläsaren. Avsluta med Ctrl+C.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
