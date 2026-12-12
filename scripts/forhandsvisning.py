"""Byggeditorns förhandsvisning: marklager, höjder och vatten med byggeditorns ritningar, utan att
bygga om kartan.

build_map.py sparar underlaget i build/<namn>/forhandsvisning/:
- marklager_bas.png: marklagren före ritningar och vägar (build_map.ground_base)
- marklager_utan_falt.png: samma utan fälten; förhandsvisningen målar fälten ur build/<namn>/falt_bas.json,
  utan dem som byggeditorn tagit över, så att övertagna fält och ändrade kanter syns direkt
- kanter.json: kanterna som bygget använde; byggnader.json: byggnaderna (för tomternas grus)
- gardsplaner.png: det som gårdsplanerna målar ovanpå (255 = inget)
- hojd_bas.npy: höjdkartan (spelets höjder, 1 eller 2 m per pixel) efter planering av gårdar och byggnader,
  före vägbankar och vatten
- hojd.npy: höjdkartan som den blev i bygget

Förhandsvisningen tar vägarna och vattnet från datan ur vagar.json och vatten.json, lägger
ritningarna ovanpå med drawings.apply_land, målar med build_map.paint_over och räknar vägbankar
och vatten med drawings.roadbed och water.build_water, alltså samma kod som bygget. Det som inte
kommer med: nya träd i ritad skog, vägrenens örter, och att fälten växer tillbaka om kanterna görs
smalare än i bygget (de krymper direkt, men växer först vid nästa bygge).
"""
import base64
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

import build_map as bm
import drawings as drawn
import broar
import water
from analyze_area import Land

COARSE_CELL = 4.0         # m mellan punkterna i 3D-vyns grova nät över hela kartan (var annan eller var fjärde
                          # höjdpunkt, beroende på höjdkartans avstånd)


class Busy(RuntimeError):
    """Underlaget går inte att läsa just nu, oftast för att bygget skriver det."""


def delta_image(delta, full=1.0, below=0.05):
    """Höjdändringen som RGBA-bild: sänkning blå, höjning brun, genomskinlig under below m och full färg vid
    full m (norr uppåt, som höjdkartan)."""
    img = np.zeros(delta.shape + (4,), np.uint8)
    mag = np.abs(delta)
    on = mag >= below                            # bara de ändrade punkterna räknas (oftast en liten del)
    if not on.any():
        return img
    d = delta[on]
    a = np.clip((mag[on] - below) / max(full - below, 1e-6), 0, 1)
    img[on] = np.where((d < 0)[:, None], np.array([40, 90, 230, 0], np.uint8), np.array([170, 100, 40, 0], np.uint8))
    img[..., 3][on] = np.round(80 + 175 * a).astype(np.uint8)
    return img


INDEX_MAX = 4096       # punkter i sida för 3D-vyns marklager över hela kartan (prev/index.png)


class Preview:
    def __init__(self, project, world):
        self.project, self.world = project, world
        self.dir = project.build / "forhandsvisning"
        self.lock = threading.Lock()
        self.version = 0
        self._cache = {}
        self._fields_cache = None

    def ready(self):
        return all((self.dir / f).exists() for f in ("marklager_bas.png", "gardsplaner.png", "hojd_bas.npy"))

    def _load(self, name, reader):
        """Läs en fil från senaste bygget, igen bara om den har ändrats."""
        path = self.dir / name
        mtime = path.stat().st_mtime
        hit = self._cache.get(name)
        if not hit or hit[0] != mtime:
            try:
                value = reader(path)
            except Exception as e:                   # bygget skriver filen just nu (äldre byggen skrev inte i ett steg)
                if hit:
                    return hit[1]                    # förra versionen duger tills bygget är klart
                raise Busy(name) from e
            hit = self._cache[name] = (mtime, value)
        return hit[1]

    def _data(self, replaced):
        """Vägarna och vattnet från datan (senaste bygget) som OSM-tupeln i build_map, utan dem som
        ritningarna tar över eller tar bort (replaced: deras id i vagar.json och vatten.json)."""
        w = self.world

        def ab(points):
            return [(w.e0 + x, w.n0 + y) for x, y in points]
        roads = [(f["klass"], LineString(ab(f["points"]))) for f in self._json("vagar.json")
                 if f["klass"] in bm.ROAD_STYLE and len(f["points"]) >= 2 and f["id"] not in replaced]
        water_ = [f for f in self._json("vatten.json") if f["id"] not in replaced]
        lines = [(f["klass"], LineString(ab(f["points"]))) for f in water_ if f.get("linje") and len(f["points"]) >= 2]
        areas = [("water", Polygon(ab(f["points"])).buffer(0)) for f in water_
                 if not f.get("linje") and len(f["points"]) >= 3]
        return Land(areas, roads, lines, [], [], [])

    def _json(self, name):
        path = self.project.build / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def _fields(self, base, replaced, roads, edges):
        """Måla fälten från senaste bygget (falt_bas.json) på marken utan fält, utom de övertagna.
        Ändrade kanter: åkerkanten krymper fälten, och en bredare kant mot vägarna skär bort mer."""
        w, res = self.world, base.shape[0]
        built = self._load("kanter.json", lambda p: json.loads(p.read_text(encoding="utf-8"))) \
            if (self.dir / "kanter.json").exists() else bm.EDGE_DEFAULTS
        fields = self._load("../falt_bas.json", lambda p: json.loads(p.read_text(encoding="utf-8")))
        ids = {f["id"] for f in fields}
        extra = max(0.0, edges["vagkant"] - built.get("vagkant", 0.0))
        # Fälten ändras bara när ett fält tas över eller tas bort, eller kanterna ändras: annars samma bild.
        key = (id(base), tuple(sorted(ids & set(replaced))), edges["akerkant"], edges["vagkant"],
               tuple((c, ln.wkb) for c, ln in roads) if extra > 0 else None)
        if self._fields_cache and self._fields_cache[0] == key:
            return self._fields_cache[1]
        grow = bm.FIELD_SHRINK - max(0.0, edges["akerkant"] - built.get("akerkant", 0.0))
        cut = unary_union([ln.buffer(bm.ROAD_STYLE[c][1] / 2 + bm.FIELD_SHRINK + edges["vagkant"], cap_style="flat")
                           for c, ln in roads]) if extra > 0 else None
        img = Image.fromarray(base)
        d = ImageDraw.Draw(img)
        mud, grass = bm.GROUND_NAMES.index("mudDark01"), bm.GROUND_NAMES.index("grass01")
        for f in self._json("markytor.json"):           # övertagna tomter och gårdsplaner: originalet blir gräs
            if f["id"] in replaced and len(f["points"]) >= 3:
                bm.draw_polygon(d, Polygon([(w.e0 + x, w.n0 + y) for x, y in f["points"]]), w, res, grass, grass)
        for f in fields:
            if f["id"] in replaced or len(f["poly"]) < 3:
                continue
            g = Polygon([(w.e0 + x, w.n0 + y) for x, y in f["poly"]]).buffer(grow, join_style="mitre")
            if cut is not None and g.intersects(cut):
                g = g.difference(cut)
            bm.draw_polygon(d, g, w, res, mud)
        out = np.array(img)
        self._fields_cache = (key, out)
        return out

    def compute(self, items, edges=None, bridges=None):
        """Räkna om med ritningarna items (listan i ritningar.json) och kanterna edges (som kanter.json).
        bridges: brornas inställningar (som maps/<namn>/broar.json). Skriver bilderna och höjderna i
        forhandsvisning/ och returnerar beskrivningen för byggeditorn, med broarna."""
        with self.lock:
            t0 = time.time()
            tider, tp = {}, [t0]

            def lap(name):                       # tiden för varje del, så att man ser vad som tar tid
                now = time.time()
                tider[name] = round((now - tp[0]) * 1000)
                tp[0] = now
            saving = ThreadPoolExecutor(3)       # bilderna sparas medan resten räknas (zlib släpper GIL)
            try:
                return self._compute(items, edges, bridges, t0, tider, lap, saving)
            finally:
                saving.shutdown(wait=True)

    def _compute(self, items, edges, bridges, t0, tider, lap, saving):
            w = self.world
            edges = {**bm.EDGE_DEFAULTS, **(edges or {})}
            own = (self.dir / "marklager_utan_falt.png").exists() and (self.project.build / "falt_bas.json").exists()
            base = self._load("marklager_utan_falt.png" if own else "marklager_bas.png", lambda p: np.array(Image.open(p)))
            yard = self._load("gardsplaner.png", lambda p: np.array(Image.open(p)))
            h0 = self._load("hojd_bas.npy", np.load)
            upp = w.size / (h0.shape[0] - 1)       # underlagets avstånd mellan höjdpunkterna (1 eller 2 m)
            broar.GRID = upp
            lap("läsa underlaget")
            ds = drawn.parse(items, w)
            # Vägar och vatten som tas över målas inte av datans original: samma apply_land som bygget.
            replaced = drawn.replaced_ids(items)
            areas, roads, waterways = drawn.apply_land(self._data(replaced), ds, bm.ROAD_STYLE, bm.WATER_CUT,
                                                       replace=False)[:3]
            found = broar.crossings([(bm.ROAD_STYLE[c][1], ln) for c, ln in roads], waterways,
                                    [p for c, g in areas if c == "water" for p in water._polys(g) if p.area > 50])
            all_bridges = broar.resolve(found, bridges or [], w)
            bro = [b for b in all_bridges if b["typ"] == "bro"]
            trummor = [b for b in all_bridges if b["typ"] == "trumma"]
            holes = [broar.footprint(b) for b in bro]
            lap("vägar och vatten")
            if own:
                base = self._fields(base, replaced, roads, edges)
            lap("fält")
            houses = self._load("byggnader.json", lambda p: [Polygon([(w.e0 + x, w.n0 + y) for x, y in b])
                                                            for b in json.loads(p.read_text(encoding="utf-8"))]) \
                if (self.dir / "byggnader.json").exists() else []
            labels = bm.paint_over(base, roads, w, drawn.overrides(ds, houses), holes)      # base ändras inte
            on_road = np.zeros(256, bool)         # uppslagstabell: snabbare än np.isin på 8192 × 8192
            on_road[[bm.GROUND_NAMES.index(name) for name in bm.ROAD_LAYERS]] = True
            free = ~on_road[labels]
            sel = (yard != 255) & free
            labels[sel] = yard[sel]
            lap("marklager")
            game = h0.copy()
            drawn.terrain(game, w, ds)
            delta = game - h0                     # ritade ytor, höjddrag och kloner (inte vägbankar och vatten)
            saving.submit(lambda img: Image.fromarray(img).save(self.dir / "nu_hojdandring.png", compress_level=1),
                          delta_image(delta))
            change = [round(float(delta.min()), 2), round(float(delta.max()), 2)]
            drawn.roadbed(game, w, ds)
            broar.deck_heights(game, w, bro)
            broar.ramps(game, w, bro)
            lap("vägbankar")
            meshes = water.build_water(game, w, areas, waterways, [(bm.ROAD_STYLE[c][1], ln) for c, ln in roads],
                                       drawn.lake_depths(ds), [broar.opening(b) for b in bro],
                                       [m for b in trummor for m in broar.mouths(b)], broar.culvert_plan(game, w, trummor),
                                       [broar.body(b) for b in trummor])
            broar.culvert_water(trummor, meshes, game, w)
            broar.culvert_road(game, w, trummor)
            bmesh = {b["id"]: broar.mesh(b, lambda e, n: float(water._sample(game, w, e, n))) for b in bro + trummor}
            lap("vattnet")
            # 3D-vyns marklager för hela kartan: högst INDEX_MAX punkter i sida. Nära kameran får den full
            # upplösning ur window().
            ki = max(1, labels.shape[0] // INDEX_MAX)
            index = np.ascontiguousarray(labels[::ki, ::ki].astype(np.uint8))
            done = [saving.submit(lambda im: Image.fromarray(im).save(self.dir / "nu_index.png", compress_level=1), index)]
            # Färgbilden till 2D-kartan: 2 m per pixel på kartor större än 2 km räcker och går fyra gånger fortare.
            k = max(1, labels.shape[0] // 2048)
            done.append(saving.submit(bm.save_ground_image, self.dir / "nu_marklager.png", labels[::k, ::k],
                                      [g for c, g in areas if c == "water"], w, compress_level=1))
            self.game = game                      # full upplösning, för window()
            self.labels = labels
            step = max(1, int(round(COARSE_CELL / upp)))
            h = game[::step, ::step].astype("<f4")
            (self.dir / "nu_hojd.bin").write_bytes(h.tobytes())
            saving.shutdown(wait=True)           # alla bilder sparade innan svaret
            for f in done:
                f.result()                       # ett fel vid sparandet syns som förut
            lap("bilderna")
            self.version += 1
            n = game.shape[0]
            cell = w.size / (n - 1) * step
            rel = [[name, [[round(x - w.e0, 2), round(y - w.n0, 2), round(float(z), 2)] for x, y, z in verts], faces]
                   for name, verts, faces in meshes]
            return {"ok": True, "version": self.version, "ms": round((time.time() - t0) * 1000),
                    "n": int(h.shape[0]), "cell": cell, "size": w.size, "labelRes": int(index.shape[0]),
                    # marklagrens upplösning i underlaget och den som bygget numera ger: lägre = äldre bygge
                    "marklager": [int(labels.shape[0]), bm.weight_res(w.size)],
                    # höjdkartans avstånd i underlaget och i projektets inställning: större = äldre bygge
                    "hojd": [upp, float(bm.height_grid(edges))],
                    "layers": bm.GROUND_NAMES, "water": rel, "tider": tider, "hojdandring": change,
                    "broar": broar.for_editor(all_bridges, [bmesh.get(b["id"], []) for b in all_bridges], w)}

    def window(self, x, y, r):
        """Höjderna med full upplösning (1 eller 2 m) i en kvadrat runt (x, y) (meter från mitten, y norrut), för
        3D-vyns täta nät nära kameran. Kvadraten flyttas in om den hamnar utanför kartan."""
        game = getattr(self, "game", None)
        if game is None:
            return None
        n_all = game.shape[0]
        upp = self.world.size / (n_all - 1)
        k = int(min(2 * r / upp, n_all - 1)) + 1
        c0 = int(round((x + self.world.half) / upp - (k - 1) / 2))
        r0 = int(round((self.world.half - y) / upp - (k - 1) / 2))
        c0, r0 = max(0, min(n_all - k, c0)), max(0, min(n_all - k, r0))
        win = game[r0:r0 + k, c0:c0 + k].astype("<f4")
        x0, y0 = c0 * upp - self.world.half, self.world.half - r0 * upp
        out = {"ok": True, "n": k, "cell": upp, "x0": x0, "y0": y0, "h": base64.b64encode(win.tobytes()).decode("ascii")}
        labels = getattr(self, "labels", None)
        if labels is not None:                   # marklagren med full upplösning för samma ruta (kanterna i pixlar)
            res = labels.shape[0]
            px = self.world.size / res
            m = int(round((k - 1) * upp / px))
            lc0 = max(0, min(res - m, int(round((x0 + self.world.half) / px))))
            lr0 = max(0, min(res - m, int(round((self.world.half - y0) / px))))
            lab = np.ascontiguousarray(labels[lr0:lr0 + m, lc0:lc0 + m].astype(np.uint8))
            out.update({"labN": m, "labX0": lc0 * px - self.world.half, "labY0": self.world.half - lr0 * px,
                        "labSide": m * px, "lab": base64.b64encode(lab.tobytes()).decode("ascii")})
        return out
