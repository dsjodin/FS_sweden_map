"""Testserver för byggeditorn med påhittad data: ingen riktig kartdata, inga spelfiler och ingen
API-nyckel behövs. Förhandsvisningen och geometrin är byggeditorns egna, Claude är låtsad.

    python tests/e2e/mockserver.py [port]      # startsidan på /, editorn för kartan test på /k/test/

Panelen Filer tar emot filerna med uppladdning.py, i en tillfällig mapp, och katalogskripten är låtsade.
Startsidan och guiden använder kartor.py i samma tillfälliga mapp. Guidens steg är låtsade: de skriver
bara filerna som stegen skulle ha skrivit, och områdesväljaren är en liten sida med knappen Använd området.
Alla kartor får samma påhittade editordata.

Det som editorn sparar går att läsa på /api/saved. Sparningarna kontrolleras mot formaten i
scripts/sparfiler.py som i byggeditor.py, och de som inte stämmer listas på /api/sparfel."""
import json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import byggeditor, drawings as drawn, sparfiler
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
DIST = REPO / "tools" / "editor_dist"
saved = {}
save_errors = []     # sparningar med fel format (sparfiler.problems)
import types, tempfile, numpy as np
from PIL import Image
import build_map as bm, forhandsvisning, speltexturer
size = 1024
proj = types.SimpleNamespace(size=size, config={"center": {"lon": 15.0, "lat": 59.2}}, build=Path(tempfile.mkdtemp()))
world = bm.World(proj)
pv = proj.build / "forhandsvisning"; pv.mkdir()
rng = np.random.default_rng(1)
base = np.zeros((size, size), np.uint8); base[:, : size // 2] = 3; base[: size // 3, :] = 1
Image.fromarray(base).save(pv / "marklager_bas.png")
Image.fromarray(np.where(base == 3, 0, base).astype(np.uint8)).save(pv / "marklager_utan_falt.png")   # fälten målas av förhandsvisningen
(pv / "kanter.json").write_text(json.dumps(bm.EDGE_DEFAULTS))
(pv / "byggnader.json").write_text(json.dumps([[[50, 50], [62, 50], [62, 58], [50, 58], [50, 50]]]))
FIELDS_BASE = [{"id": "skifte:a", "block": "A1", "kod": 4, "groda": "vete", "ha": 1.0,
                "poly": [[-200, -200], [-100, -200], [-100, -100], [-200, -100]]},
               {"id": "skifte:b", "block": "B1", "kod": 5, "groda": "korn", "ha": 0.6,
                "poly": [[-300, -30], [-200, -30], [-200, 30], [-300, 30]]}]
LAND = [{"id": "tomt1", "klass": "tomt", "points": [[35, 35], [80, 35], [80, 75], [35, 75]], "halen": []}]
(proj.build / "falt_bas.json").write_text(json.dumps(FIELDS_BASE))
(proj.build / "markytor.json").write_text(json.dumps(LAND))
yard = np.full((size, size), 255, np.uint8); yard[size//2-60:size//2+20, size//2+20:size//2+120] = 2
Image.fromarray(yard).save(pv / "gardsplaner.png")
n = size + 1                                   # höjdkartan med 1 m mellan punkterna (build_map.height_grid)
ys, xs = np.mgrid[0:n, 0:n] / 2.0              # samma terräng som med 2 m
np.save(pv / "hojd_bas.npy", (30 + 0.02 * xs + 4 * np.sin(ys / 25.0) + 2 * np.cos(xs / 17.0)).astype(np.float32))
(proj.build / "vagar.json").write_text(json.dumps(DATA_ROADS := [{"id": "r1", "klass": "länsväg", "points": [[-400, -50], [0, -40], [400, -60]]},
            {"id": "r2", "klass": "grusväg/brukningsväg", "points": [[0, -40], [10, 150], [20, 260]]}]))
(proj.build / "vatten.json").write_text(json.dumps([{"id": "w1", "klass": "vattendrag", "linje": True, "points": [[-400, 200], [-100, 180], [300, 230]]},
             {"id": "w2", "klass": "vattenyta", "linje": False, "points": [[200, 300], [320, 300], [300, 400], [210, 380]]}]))
PREV = forhandsvisning.Preview(proj, world)
import klimat                                  # läget Klimat: påhittade SMHI-filer och en liten klimatfil som spelets
sys.path.insert(0, str(REPO / "tests"))
import test_klimat
klimat.GAME = Path(tempfile.mkdtemp())
(klimat.GAME / "data/maps/mapEU/config").mkdir(parents=True)
(klimat.GAME / "data/maps/mapEU/config/environment.xml").write_text(test_klimat.BASE_XML, encoding="utf-8")
klimat._cached = test_klimat.fake_fetch(*test_klimat.climate())
import uppladdning as up                       # panelen Filer: riktig mottagning i en tillfällig mapp
import area, kartor, new_map, pipeline
UP = Path(tempfile.mkdtemp())
up.ROOT, up.MODS, up.GAME_BUILDINGS, up.GAME_VEHICLES = UP, UP / "data" / "mods", UP / "data" / "byggnader", UP / "data" / "fordon"
up.TEXTURES_ZIP, up.STAGING, up.TOPO = UP / "data" / "FS25_speltexturer.zip", UP / "data" / "uppladdning", UP / "data" / "topografi10"
area.ROOT, area.MAPS = UP, UP / "maps"         # startsidan och guiden (kartor.py) i samma mapp
new_map._nominatim = lambda path, params: {"address": {"ISO3166-2-lvl4": "SE-T"}}     # Örebro län, utan nätet
PLACES = [{"namn": "Vreta kloster, Linköpings kommun, Östergötlands län", "lat": 58.4898, "lon": 15.5129},
          {"namn": "Vreta, Uppsala kommun", "lat": 59.98, "lon": 17.55}]
UPROJ = kartor.create("test", 59.2, 15.0, 2048, "test")
OUTPUTS = {"osm": "raw/osm.json", "valjare": "omradesval.html", "falt": "raw/jbv_skiften.geojson", "hojd": "lm/hojd/dtm_area.tif",
           "marktacke": "lm/vektor/marktacke_test", "trad": "lm/trad.json", "ortofoto": "lm/ortofoto/ortofoto.tif",
           "karta": "build/zip", "kontroll": "build/kontrollkarta/index.html"}
PICKER = ("<!doctype html><meta charset='utf-8'><title>Områdesväljaren</title><p>Områdesväljaren (test)</p>"
          "<button id='use' onclick=\"parent.postMessage({typ: 'omradesval', lat: 58.5, lon: 15.52, size: 2048}, location.origin)\">"
          "Använd området</button>")
def output(project, step):
    """Filen som ett steg i guiden skriver (kartor.sources och kartor.phase läser dem)."""
    rel = OUTPUTS[step]
    if rel == "build/zip": return project.build / f"{project.config['mod_name']}.zip"
    if rel.startswith("build/"): return project.build / rel[6:]
    if rel.startswith(("raw/", "lm/")): return (project.raw if rel.startswith("raw/") else project.lm) / rel.split("/", 1)[1]
    return project.dir / rel
import io, zipfile
def _zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in files.items(): z.writestr(n, d)
    return buf.getvalue()
up.TOPO.mkdir(parents=True, exist_ok=True)     # ett uttag för Östergötland som kopierats till data/topografi10/
(up.TOPO / "topografi10_uttag.zip").write_bytes(_zip({"mark_ln05.zip": _zip({"mark_ln05.gpkg": b"x"}), "uttag_ln05.json": b"{}"}))
for step in ("osm", "valjare", "falt", "hojd", "karta", "kontroll"):          # kartan test är byggd
    f = output(UPROJ, step); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(PICKER if step == "valjare" else "x")
FAILED = set()
SCRIPT_STEP = {tuple(cmd): name for name, cmd, _ in pipeline.STEPS}       # samma skript kan vara flera steg (--total)
def fake_step(argv, write):
    import time; time.sleep(0.25)
    if Path(argv[2]).name == "uppladdning.py":   # Topografi 10 ur data/topografi10/
        return up.unpack_topo_folder(write=write)
    if Path(argv[2]).name == "fetch_fastigheter.py":   # utan nätet: en fastighet mitt i kartan
        project = kartor.project(argv[argv.index("--map") + 1])
        lon, lat = project.config["center"]["lon"], project.config["center"]["lat"]
        f = project.root / "data" / project.name / "fastigheter.geojson"; f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature",
            "properties": {"TITEL": "TEST 1:1", "BESKRIVNING": "Fastighetsområde"}, "geometry": {"type": "Polygon",
            "coordinates": [[[lon - .01, lat - .01], [lon + .01, lat - .01], [lon + .01, lat + .01], [lon - .01, lat - .01]]]}}]}))
        write("Skrev data/.../fastigheter.geojson: 1 fastigheter (1 ytor).\n"); return 0
    i = argv.index("--map")
    step, project = SCRIPT_STEP[(Path(argv[2]).name, *argv[3:i])], kartor.project(argv[i + 1])
    if step == "karta" and project.name not in FAILED:  # första bygget faller som när startgården inte får plats
        FAILED.add(project.name)
        write("Gård, spannmålsmottagning och planering ...\nHittade ingen ledig plats på 100 × 100 m för startgården.\n"); return 1
    if step in OUTPUTS:                        # analys skriver bara statistik till områdesväljaren
        f = output(project, step); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(PICKER if step == "valjare" else "x")
    write(f"körde {Path(argv[2]).name} för {project.name}\n"); return 0
PREP, LM = {}, kartor.LmKonto({})
def prep(name):
    return PREP.setdefault(name, up.Jobs(runner=fake_step, stop_on_error=True))
def map_status(p):
    j = PREP.get(p.name)
    return {**kartor.status(p), "steg": j.status() if j else None, "arbetar": bool(j and j.running), "bygger": False, "lm": LM.status()}
def fake_script(argv, write):
    import time; time.sleep(0.3); write(f"körde {Path(argv[2]).name}\n"); return 0
def after_upload(sorts):                       # en ny modd blir en ny byggnad i katalogen, som efter mod_katalog.py
    for m in up.inventory(UPROJ)["moddar"]:
        if not any(c["mod"] == m["namn"] for c in DATA["catalog"]):
            DATA["catalog"].append({"path": f"$moddir${m['namn']}/a.i3d", "mod": m["namn"], "name": m["namn"], "category": "uppladdad",
                                    "file": "a.xml", "width": 10, "length": 10, "thumb": None})
JOBS = up.Jobs(after_upload, runner=fake_script)
import threading, claude_editor
from types import SimpleNamespace as NS
U = NS(input_tokens=12000, output_tokens=900, cache_read_input_tokens=0, cache_creation_input_tokens=0)
def T(i, n, a): return NS(type="tool_use", id=f"t{i}", name=n, input=a)
class Fake:
    def __init__(self): self.beta = NS(messages=NS(create=self.create, count_tokens=lambda **k: NS(input_tokens=2500))); self.q = []
    def create(self, **kw):
        import time; time.sleep(0.6)
        if "format" in (kw.get("output_config") or {}):
            return NS(stop_reason="end_turn", usage=U, content=[NS(type="text", text=json.dumps({"val": [
                {"byggnad": 1, "kandidat": 0, "vand": False, "motivering": "lada på ekonomibyggnaden"},
                {"byggnad": 2, "kandidat": 1, "vand": False, "motivering": "bostadshus på huvudbyggnaden"}]}))])
        if not self.q:
            self.q = [NS(stop_reason="tool_use", usage=U, content=[T(1, "narmaste_vag", {"objekt": "byggnad 2"})]),
                      NS(stop_reason="tool_use", usage=U, content=[T(2, "foresla_tradrad", {"stage": "oak_stage04",
                          "punkter": [[56, 50], [40, -38]], "avstand": 8, "sidor": 2, "forskjutning": 4, "beskrivning": "allé av ek från länsvägen till gården"}),
                          T(3, "foresla_vatten", {"typ": "damm", "punkter": [[90, 0], [130, 0], [130, 30], [90, 30]], "bredd": 0, "djup": 1.5, "torrt": False, "beskrivning": "damm öster om gården"})]),
                      NS(stop_reason="end_turn", usage=U, content=[NS(type="text", text="Jag föreslog en allé av ek och en damm.")])]
        return self.q.pop(0)

TEX = Path(tempfile.mkdtemp())
for name, col in [("grass01", (90, 130, 60)), ("mudDark01", (110, 85, 60)), ("asphalt01", (60, 60, 62))]:
    a = (np.array(col)[None, None, :] + rng.normal(0, 14, (256, 256, 3))).clip(0, 255).astype(np.uint8)
    Image.fromarray(a).save(TEX / f"{name}_diffuse.png")
DATA = {"title": "test", "half": 500, "backgrounds": [], "catalog": [
    {"path": "mods/lada.i3d", "mod": "FS25_Lador", "name": "Röd lada", "category": "lada", "file": "lada.xml", "width": 10, "length": 20, "thumb": None},
    {"path": "mods/hus.i3d", "mod": "FS25_Hus", "name": "Bostadshus", "category": "hus", "file": "hus.xml", "width": 8, "length": 12, "thumb": None}],
  "buildings": [{"id": 1, "type": "Ekonomibyggnad", "purpose": "", "main": False, "area": 200,
                 "poly": [[0,0],[20,0],[20,10],[0,10],[0,0]], "cx": 10, "cy": 5, "length": 20, "width": 10, "angle": 0},
                {"id": 2, "type": "Bostad", "purpose": "", "main": True, "area": 96,
                 "poly": [[50,50],[62,50],[62,58],[50,58],[50,50]], "cx": 56, "cy": 54, "length": 12, "width": 8, "angle": 0}],
  "placed": [], "doors": {}, "drawings": [], "treeTypes": drawn.tree_types(),
  "genTrees": [[100, 100, "oak_stage04"]], "start": {}, "fields": [{"nr": 1, "fruit": "vete", "ha": 3.2, "start": True,
  "poly": [[-200,-200],[-100,-200],[-100,-100],[-200,-100]]}], "vehicles": [], "vehicleEdits": {}, "vehicleCatalog": [], "farmSize": 100,
  "roads": [{"id": "r1", "klass": "länsväg", "points": [[-400, -50], [0, -40], [400, -60]]},
            {"id": "r2", "klass": "grusväg/brukningsväg", "points": [[0, -40], [10, 150], [20, 260]]}],
  "waters": [{"id": "w1", "klass": "vattendrag", "linje": True, "points": [[-400, 200], [-100, 180], [300, 230]]},
             {"id": "w2", "klass": "vattenyta", "linje": False, "points": [[200, 300], [320, 300], [300, 400], [210, 380]]}],
  "profiles": {"riksväg": ["asfaltväg", 7.0], "småväg": ["asfaltväg", 5.0], "grusväg": ["grusväg", 3.5], "brukningsväg": ["grusväg", 3.0], "gårdsväg": ["grusväg", 3.0]},
  "waterLines": {"å": [6.0, 1.2], "bäck": [2.4, 0.7], "dike": [1.5, 0.5]}, "waterAreas": {"sjö": 2.0, "damm": 1.5},
  "roadStyle": {"länsväg": ["asphalt01", 7], "grusväg/brukningsväg": ["gravel01", 3.5]},
  "fieldsBase": FIELDS_BASE, "landAreas": LAND, "kanter": bm.EDGE_DEFAULTS, "broar": []}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ct="application/json"):
        self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def json(self, value, code=200): return self.send(code, json.dumps(value, ensure_ascii=False).encode())
    def strip(self):
        """Kartans adress /k/<namn>/... som byggeditor.py: (namn, resten). Resten blir self.path för anropen nedan."""
        name, rest = byggeditor.split_map_path(self.path.split("?")[0])
        if name: self.path = rest + ("?" + self.path.split("?", 1)[1] if "?" in self.path else "")
        return name, rest
    def guide_get(self, name, p):
        if p == "/api/kartor":
            out = [{**map_status(kartor.project(k["namn"])), "oppen": False} for k in kartor.overview()]
            return self.json({"kartor": out, "lm": LM.status(), "storlekar": list(new_map.SIZES), "uppladdning": False})
        if p == "/api/plats":
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query).get("q", [""])[0].lower()
            return self.json([x for x in PLACES if q and q in x["namn"].lower()])
        if not name: return False
        try: project = kartor.project(name)
        except kartor.MapError as e: return self.json({"error": str(e)}, 404)
        if p == "/api/forbered": return self.json(map_status(project))
        if p == "/omradesval.html": return self.send(200, (project.dir / "omradesval.html").read_bytes(), "text/html; charset=utf-8")
        if p.startswith("/kontrollkarta/"): return self.send(200, b"<!doctype html><p>Kontrollkartan</p>", "text/html; charset=utf-8")
        return False
    def guide_post(self, name, p, req):
        if p == "/api/lm": LM.set(req.get("anvandare"), req.get("losenord")); return self.json(LM.status())
        if p == "/api/kartor/ny":
            try: project = kartor.create(req.get("namn"), req.get("lat"), req.get("lon"), req.get("storlek", 4096), req.get("titel"))
            except kartor.MapError as e: return self.json({"error": str(e)}, 400)
            todo, skipped = kartor.steps(project, kartor.AREA_STEPS, LM.ok())
            prep(project.name).add(todo, skipped=skipped, order=kartor.order(kartor.AREA_STEPS))
            return self.json(map_status(project))
        if p == "/api/kartor/ta_bort":
            if req.get("bekrafta") != req.get("namn"): return self.json({"error": "Skriv kartans namn"}, 400)
            return self.json({"ok": True, "borttaget": kartor.remove(req["namn"])})
        if not name: return False
        project = kartor.project(name)
        if p == "/api/omrade":
            refetch = kartor.set_area(project, req["lat"], req["lon"], req["size"])
            todo, skipped = kartor.steps(project, kartor.AREA_STEPS if refetch else kartor.AREA_STEPS[1:], LM.ok())
            prep(name).add(todo, skipped=skipped, order=kartor.order(kartor.DATA_STEPS)); return self.json(map_status(project))
        if p == "/api/forbered/hamta":
            todo, skipped = kartor.steps(project, kartor.DATA_STEPS, LM.ok(), bool(req.get("ortofoto")))
            prep(name).add(todo, skipped=skipped, order=kartor.order(kartor.DATA_STEPS)); return self.json(map_status(project))
        if p == "/api/forbered/fastigheter":
            prep(name).add([("Fastighetsgränser (kommunernas kartor)", [sys.executable, "-u",
                             str(REPO / "scripts" / "fetch_fastigheter.py"), "--map", name])])
            return self.json(map_status(project))
        if p == "/api/forbered/topografi":           # som byggeditor.py: uppladdning.py --packa-upp-topografi
            prep(name).add([("Topografi 10 ur zip-filen", [sys.executable, "-u", str(REPO / "scripts" / "uppladdning.py"),
                                                           "--packa-upp-topografi"])])
            return self.json(map_status(project))
        return False
    def do_GET(self):
        name, rest = self.strip()
        p = self.path.split("?")[0]
        if p in ("/", "/forbered"): return self.send(200, (DIST / "index.html").read_bytes(), "text/html; charset=utf-8")
        if self.guide_get(name, p) is not False: return
        if "/assets/" in p:
            f = DIST / "assets" / Path(p).name
            ct = {".js": "text/javascript", ".css": "text/css"}.get(f.suffix, "application/octet-stream")
            if f.exists(): return self.send(200, f.read_bytes(), ct)
        if p == "/api/data": return self.send(200, json.dumps(DATA).encode())
        if p == "/api/saved": return self.send(200, json.dumps(saved).encode())
        if p == "/api/sparfel": return self.send(200, json.dumps(save_errors, ensure_ascii=False).encode())
        if p == "/api/claude": return self.send(200, json.dumps({"available": True, "why": "", **SESS.status()}).encode())
        if p == "/api/texturer": return self.send(200, json.dumps({"files": ["grass01_diffuse", "mudDark01_diffuse", "asphalt01_diffuse"],
            "unitSize": speltexturer.unit_sizes(), "layers": bm.GROUND_NAMES, "colors": {k: list(v) for k, v in bm.OVERVIEW_COLORS.items()}}).encode())
        if p.startswith("/tex/"): return self.send(200, (TEX / Path(p).name).read_bytes(), "image/png")
        if p == "/prev/ruta":
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            return self.send(200, json.dumps(PREV.window(float(q["x"][0]), float(q["y"][0]), float(q["r"][0])) or {"ok": False}).encode())
        if p.startswith("/api/delar"):                     # modellens noder (modeller.list_parts)
            return self.send(200, json.dumps({"ok": True, "delar": [{"nod": "0", "namn": "staket", "djup": 0, "former": 2},
                {"nod": "0>0", "namn": "stolpe", "djup": 1, "former": 1}, {"nod": "0>1", "namn": "sektion", "djup": 1, "former": 1}]}).encode())
        if p == "/api/tradkrona":                          # som om spelets träd var mätta: grenverket på 1,6 m
            return self.send(200, json.dumps({"ok": True, "stage": self.path.partition("stage=")[2], "gren": 1.6, "stam": 0.3,
                                              "hojd": 14.0, "krona": 4.0}).encode())
        if p.startswith("/api/modell") or p.startswith("/api/tradmodell"):
            return self.send(200, b'{"ok": false, "fel": "inga modeller i testet", "fil": "x.glb"}')
        if p.startswith("/prev/"):
            f = pv / ("nu_" + Path(p).name)                # samma filer som byggeditor.py serverar under /prev/
            if f.name in ("nu_index.png", "nu_marklager.png", "nu_hojdandring.png", "nu_hojd.bin") and f.exists():
                return self.send(200, f.read_bytes(), "application/octet-stream")
            return self.send(404, b"{}")
        if p == "/api/build": return self.send(200, b'{"running": false, "log": ""}')
        if p == "/api/klimat/info":
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            st = q.get("station", [""])[0]
            return self.json(klimat.smhi_info(proj, int(st) if st.isdigit() else None, q.get("bas", [""])[0] or None))
        if p == "/api/filer": return self.send(200, json.dumps({**up.inventory(UPROJ), **JOBS.status(), "bygger": False,
                                                                 "karta": "test", "saknas": ["FS25_Saknas"]}).encode())
        self.send(404, b"{}")
    def do_POST(self):
        name, rest = self.strip()
        if self.path.startswith("/api/filer/ladda_upp"):
            from urllib.parse import parse_qs, urlparse
            try:
                res = up.receive(self.rfile, int(self.headers["Content-Length"]), parse_qs(urlparse(self.path).query)["namn"][0],
                                 kartor.project(name) if name else None)
            except up.UploadError as e:
                return self.send(400, json.dumps({"error": str(e)}).encode())
            return self.send(200, json.dumps({"ok": True, **res}).encode())
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
        if self.guide_post(name, self.path, json.loads(body or b"{}") if body[:1] in (b"{", b"") else {}) is not False: return
        if self.path == "/api/filer/klart":
            req = json.loads(body); JOBS.add(up.steps(req["sorter"], UPROJ, req.get("sparfil")), req["sorter"])
            return self.send(200, json.dumps(JOBS.status()).encode())
        if self.path == "/api/filer/ta_bort":
            up.remove_mod(json.loads(body)["fil"]); JOBS.add(up.steps(["modd"], UPROJ), ["modd"])
            return self.send(200, json.dumps(JOBS.status()).encode())
        if self.path.startswith("/api/claude"):
            req = json.loads(body or b"{}")
            if self.path == "/api/claude/rensa":
                SESS.proposals = [q for q in SESS.proposals if q["id"] not in req["ids"]]; return self.send(200, b"{}")
            if self.path == "/api/claude/byggnader" and req.get("uppskatta"):
                return self.send(200, json.dumps(SESS.estimate(req["state"])).encode())
            job = (SESS.auto_buildings, (req["state"],)) if self.path == "/api/claude/byggnader" else (SESS.ask, (req["text"], req["state"]))
            SESS.running = True; threading.Thread(target=job[0], args=job[1], daemon=True).start()
            return self.send(200, b'{"started": true}')
        if self.path == "/api/preview":
            req = json.loads(body)
            return self.send(200, json.dumps(PREV.compute(req.get("drawings", []), req.get("kanter"), req.get("broar"))).encode())
        if self.path == "/api/geom":
            return self.send(200, json.dumps(byggeditor.geom_op(json.loads(body))).encode())
        if self.path == "/api/reset":                 # nytt test: glöm det som sparats
            saved.clear(); save_errors.clear(); LM.set(None, None); return self.send(200, b"{}")
        if self.path in sparfiler.KEY_OF_PATH:
            wrong = sparfiler.problems(sparfiler.KEY_OF_PATH[self.path], body or b"null")
            if wrong:
                save_errors.extend(wrong)
                return self.send(400, json.dumps({"error": "Sparades inte, fel format: " + "; ".join(wrong)}).encode())
        saved[self.path] = json.loads(body or b"null")
        self.send(200, b'{"ok": true}')
CD = {**{k: DATA[k] for k in ("half", "buildings", "catalog", "treeTypes", "fields")}, "roads": json.loads((proj.build / "vagar.json").read_text()),
      "waters": json.loads((proj.build / "vatten.json").read_text()), "profiles": DATA["profiles"], "waterLines": DATA["waterLines"], "waterAreas": DATA["waterAreas"]}
SESS = claude_editor.Session(CD, Fake())
ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8790), H).serve_forever()
