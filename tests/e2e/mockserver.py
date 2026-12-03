"""Testserver för byggeditorn med påhittad data: ingen riktig kartdata, inga spelfiler och ingen
API-nyckel behövs. Förhandsvisningen och geometrin är byggeditorns egna, Claude är låtsad.

    python tests/e2e/mockserver.py [port]      # editorn på /

Panelen Filer tar emot filerna med uppladdning.py, i en tillfällig mapp, och katalogskripten är låtsade.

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
n = size // 2 + 1
ys, xs = np.mgrid[0:n, 0:n]
np.save(pv / "hojd_bas.npy", (30 + 0.02 * xs + 4 * np.sin(ys / 25.0) + 2 * np.cos(xs / 17.0)).astype(np.float32))
(proj.build / "vagar.json").write_text(json.dumps(DATA_ROADS := [{"id": "r1", "klass": "länsväg", "points": [[-400, -50], [0, -40], [400, -60]]},
            {"id": "r2", "klass": "grusväg/brukningsväg", "points": [[0, -40], [10, 150], [20, 260]]}]))
(proj.build / "vatten.json").write_text(json.dumps([{"id": "w1", "klass": "vattendrag", "linje": True, "points": [[-400, 200], [-100, 180], [300, 230]]},
             {"id": "w2", "klass": "vattenyta", "linje": False, "points": [[200, 300], [320, 300], [300, 400], [210, 380]]}]))
PREV = forhandsvisning.Preview(proj, world)
import uppladdning as up                       # panelen Filer: riktig mottagning i en tillfällig mapp
UP = Path(tempfile.mkdtemp())
up.ROOT, up.MODS, up.GAME_BUILDINGS, up.GAME_VEHICLES = UP, UP / "data" / "mods", UP / "data" / "byggnader", UP / "data" / "fordon"
up.TEXTURES_ZIP, up.STAGING = UP / "data" / "FS25_speltexturer.zip", UP / "data" / "uppladdning"
UPROJ = types.SimpleNamespace(name="test", root=UP, dir=UP / "maps" / "test"); UPROJ.dir.mkdir(parents=True)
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
                          T(3, "foresla_vatten", {"typ": "damm", "punkter": [[90, 0], [130, 0], [130, 30], [90, 30]], "bredd": 0, "djup": 1.5, "beskrivning": "damm öster om gården"})]),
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
    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/": return self.send(200, (DIST / "index.html").read_bytes(), "text/html; charset=utf-8")
        if p.startswith("/assets/"):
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
        if p.startswith("/api/modell") or p.startswith("/api/tradmodell"):
            return self.send(200, b'{"ok": false, "fel": "inga modeller i testet", "fil": "x.glb"}')
        if p.startswith("/prev/"):
            f = pv / ("nu_" + Path(p).name)                # samma filer som byggeditor.py serverar under /prev/
            if f.name in ("nu_index.png", "nu_marklager.png", "nu_hojdandring.png", "nu_hojd.bin") and f.exists():
                return self.send(200, f.read_bytes(), "application/octet-stream")
            return self.send(404, b"{}")
        if p == "/api/build": return self.send(200, b'{"running": false, "log": ""}')
        if p == "/api/filer": return self.send(200, json.dumps({**up.inventory(UPROJ), **JOBS.status(), "bygger": False,
                                                                 "karta": "test", "saknas": ["FS25_Saknas"]}).encode())
        self.send(404, b"{}")
    def do_POST(self):
        if self.path.startswith("/api/filer/ladda_upp"):
            from urllib.parse import parse_qs, urlparse
            try:
                res = up.receive(self.rfile, int(self.headers["Content-Length"]), parse_qs(urlparse(self.path).query)["namn"][0], UPROJ)
            except up.UploadError as e:
                return self.send(400, json.dumps({"error": str(e)}).encode())
            return self.send(200, json.dumps({"ok": True, **res}).encode())
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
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
            saved.clear(); save_errors.clear(); return self.send(200, b"{}")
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
