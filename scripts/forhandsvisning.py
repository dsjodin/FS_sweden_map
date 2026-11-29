"""Byggeditorns förhandsvisning: marklager, höjder och vatten med byggeditorns ritningar, utan att
bygga om kartan.

build_map.py sparar underlaget i build/<namn>/forhandsvisning/:
- marklager_bas.png: marklagren före ritningar och vägar (build_map.ground_base)
- gardsplaner.png: det som gårdsplanerna målar ovanpå (255 = inget)
- hojd_bas.npy: höjdkartan (spelets höjder, 2 m per pixel) efter planering av gårdar och byggnader,
  före vägbankar och vatten
- hojd.npy: höjdkartan som den blev i bygget

Förhandsvisningen tar vägarna och vattnet från datan ur vagar.json och vatten.json, lägger
ritningarna ovanpå med drawings.apply_land, målar med build_map.paint_over och räknar vägbankar
och vatten med drawings.roadbed och water.build_water, alltså samma kod som bygget. Det som inte
kommer med: fälten och skogen som ritade ytor tar bort (marken målas om men fältgränserna räknas
inte om) och nya träd i ritad skog.
"""
import base64
import json
import threading
import time

import numpy as np
from PIL import Image
from shapely.geometry import LineString, Polygon

import build_map as bm
import drawings as drawn
import water

HEIGHT_STEP = 2           # var annan höjdpunkt: 4 m mellan punkterna i 3D-vyn


class Preview:
    def __init__(self, project, world):
        self.project, self.world = project, world
        self.dir = project.build / "forhandsvisning"
        self.lock = threading.Lock()
        self.version = 0
        self._cache = {}

    def ready(self):
        return all((self.dir / f).exists() for f in ("marklager_bas.png", "gardsplaner.png", "hojd_bas.npy"))

    def _load(self, name, reader):
        """Läs en fil från senaste bygget, igen bara om den har ändrats."""
        path = self.dir / name
        mtime = path.stat().st_mtime
        hit = self._cache.get(name)
        if not hit or hit[0] != mtime:
            hit = self._cache[name] = (mtime, reader(path))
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
        return areas, roads, lines, [], [], []

    def _json(self, name):
        path = self.project.build / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def compute(self, items):
        """Räkna om med ritningarna items (listan i ritningar.json). Skriver bilderna och höjderna i
        forhandsvisning/ och returnerar beskrivningen för byggeditorn."""
        with self.lock:
            t0 = time.time()
            w = self.world
            base = self._load("marklager_bas.png", lambda p: np.array(Image.open(p)))
            yard = self._load("gardsplaner.png", lambda p: np.array(Image.open(p)))
            h0 = self._load("hojd_bas.npy", np.load)
            ds = drawn.parse(items, w)
            # Vägar och vatten som tas över målas inte av datans original: samma apply_land som bygget.
            replaced = {d["ersatter"] for d in items if d.get("ersatter")}
            areas, roads, waterways = drawn.apply_land(self._data(replaced), ds, bm.ROAD_STYLE, bm.WATER_CUT,
                                                       replace=False)[:3]
            labels = bm.paint_over(base.copy(), roads, w, drawn.overrides(ds))
            free = ~np.isin(labels, [bm.GROUND_NAMES.index("gravel01"), bm.GROUND_NAMES.index("asphalt01")])
            sel = (yard != 255) & free
            labels[sel] = yard[sel]
            game = h0.copy()
            drawn.roadbed(game, w, ds)
            meshes = water.build_water(game, w, areas, waterways, [(bm.ROAD_STYLE[c][1], ln) for c, ln in roads],
                                       drawn.lake_depths(ds))
            Image.fromarray(labels.astype(np.uint8)).save(self.dir / "nu_index.png", compress_level=1)
            # Färgbilden till 2D-kartan: 2 m per pixel på kartor större än 2 km räcker och går fyra gånger fortare.
            k = 2 if labels.shape[0] > 2048 else 1
            bm.save_ground_image(self.dir / "nu_marklager.png", labels[::k, ::k], [g for c, g in areas if c == "water"], w,
                                 compress_level=1)
            self.game = game                      # full upplösning, för window()
            h = game[::HEIGHT_STEP, ::HEIGHT_STEP].astype("<f4")
            (self.dir / "nu_hojd.bin").write_bytes(h.tobytes())
            self.version += 1
            n = game.shape[0]
            cell = w.size / (n - 1) * HEIGHT_STEP
            rel = [[name, [[round(x - w.e0, 2), round(y - w.n0, 2), round(float(z), 2)] for x, y, z in verts], faces]
                   for name, verts, faces in meshes]
            return {"ok": True, "version": self.version, "ms": round((time.time() - t0) * 1000),
                    "n": int(h.shape[0]), "cell": cell, "size": w.size, "labelRes": int(labels.shape[0]),
                    "layers": bm.GROUND_NAMES, "water": rel}

    def window(self, x, y, r):
        """Höjderna med full upplösning (2 m) i en kvadrat runt (x, y) (meter från mitten, y norrut), för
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
        return {"ok": True, "n": k, "cell": upp, "x0": c0 * upp - self.world.half, "y0": self.world.half - r0 * upp,
                "h": base64.b64encode(win.tobytes()).decode("ascii")}
