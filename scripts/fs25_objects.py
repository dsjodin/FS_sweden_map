"""Objekt i FS25-kartan: träd, byggnader (placeables), plats för köpta fordon,
planad mark under byggnader och fältens startgrödor (fields.xml).

Formaten är avlästa från spelets egen karta Zielonka (mapEU):
- träd är <ReferenceNode> i scenen som pekar på $data/maps/trees/<art>/<art>_stageNN.i3d
- byggnader och försäljningsställen står i config/placeables.xml och pekar på $data/placeables/...
- köpta fordon dyker upp vid storeSpawnPlace (onCreate BaseMission.onCreateStoreSpawnPlace)
- fältens gröda vid nytt spel står i config/fields.xml
Vi refererar bara spelets egna filer, inget kopieras från deras karta.
"""
import math
import xml.etree.ElementTree as ET

import numpy as np
import shapely
from shapely.geometry import Point, box
from shapely.ops import unary_union

# --- Träd --------------------------------------------------------------------------------------
# Trädarter i spelets data/maps/trees (avläst ur spelets installation). Ask och riktig lönn finns
# inte i FS25; närmaste ersättare: askbladig lönn (boxelder), asiatisk björk och lind. Gran finns inte
# heller, men kommer ur ett prefab-paket i data/mods som kopieras in i kartan (prefab_trees.py).
TREE_DIR = "$data/maps/trees"
PREFAB_DIR = "trees"     # i kartans maps-mapp, bredvid kartans i3d-fil
KRONLYFT_DIR = "trees/kronlyft"   # prydnadsträd med lyft krona (tradkrona.py), i kartans maps-mapp
PREFAB_TREES = {         # art: paketet i data/mods och ersättare (per storlek) om paketet saknas
    "spruce": {"zip": "FS25_sprucepack_prefab.zip",
               "stages": ["var01_stage01", "var01_stage02", "var01_stage03",
                          "var02_stage01", "var02_stage02", "var02_stage03"],
               "fallback": {1: ("pinusSylvestris", "stage02"), 2: ("pinusSylvestris", "stage03"),
                            3: ("pinusSylvestris", "stage05")}},
}
TREE_SPECIES = {   # art: (svenskt namn, filnamn per storlek, passar i svensk natur)
    "spruce": ("Gran", PREFAB_TREES["spruce"]["stages"], True),
    "pinusSylvestris": ("Tall", ["stage01", "stage02", "stage03", "stage04", "stage05"], True),
    "lodgepolePine": ("Contortatall", ["stage01", "stage02", "stage02Var2", "stage03", "stage03Var2"], True),
    "betulaErmanii": ("Björk", ["stage01", "stage02", "stage03", "stage04"], True),
    "aspen": ("Asp", ["stage01", "stage02", "stage03", "stage04", "stage05", "stage06_var01", "stage06_var02"], True),
    "oak": ("Ek", ["stage01", "stage02", "stage03", "stage04", "stage05"], True),
    "tiliaAmurensis": ("Lind", ["stage01", "stage02", "stage03", "stage04"], True),
    "americanElm": ("Alm", ["stage01", "stage02", "stage03", "stage04", "stage05"], True),
    "boxelder": ("Lönn (askbladig)", ["stage01", "stage02", "stage03"], True),
    "beech": ("Bok", ["stage01", "stage02", "stage02_var02", "stage02_var03", "stage03", "stage04", "stage05",
                      "stage06_var01", "stage06_var02"], True),
    "cherry": ("Körsbär", ["stage01", "stage02", "stage03", "stage04"], True),
    "apple": ("Äpple", ["stage03"], True),
    "downyServiceBerry": ("Häggmispel (buske)", ["stage01", "stage02", "stage03"], True),
    "goldenRain": ("Gullregn", ["stage01", "stage02", "stage03", "stage04"], False),
    "chineseElm": ("Kinesisk alm", ["stage01", "stage02", "stage03", "stage04"], False),
    "japaneseZelkova": ("Japansk zelkova", ["stage01", "stage02", "stage03", "stage04"], False),
    "northernCatalpa": ("Trumpetträd", ["stage01", "stage02", "stage03", "stage04"], False),
    "shagbarkHickory": ("Hickory", ["stage01", "stage02", "stage03", "stage04"], False),
    "pinusTabuliformis": ("Kinesisk tall", ["stage01", "stage02", "stage03", "stage04", "stage05"], False),
}


def tree(art, stage, weight):
    return (art, f"{art}_{stage}", weight)


def tree_file(art, stage, fri_hojd=None):
    """i3d-filen för ett träd, stage som 'oak_stage04'. Med fri_hojd (meter under kronan) ett prydnadsträd med lyft
    krona i kartans KRONLYFT_DIR, som tradkrona.install gör vid bygget (bara spelets egna träd, inte granarna)."""
    if fri_hojd and art not in PREFAB_TREES:
        import tradkrona                     # här, inte överst: tradkrona läser in modeller och numpy
        fri = tradkrona.round_free(fri_hojd)
        if fri:
            return f"{KRONLYFT_DIR}/{stage}_f{int(round(fri * 10)):03d}.i3d"
    return f"{PREFAB_DIR if art in PREFAB_TREES else TREE_DIR}/{art}/{stage}.i3d"


def without_missing_prefabs(trees, installed):
    """Träd [(e, n, steg, fil[, vridning])] med arter ur prefab-paket som inte kom med utbytta mot ersättaren."""
    out = []
    for e, n, stage, filename, *rest in trees:
        art = filename.split("/")[-2]
        if art in PREFAB_TREES and art not in installed:
            num = int(stage.rsplit("stage", 1)[1])
            fart, fstage = PREFAB_TREES[art]["fallback"][num]
            stage, filename = f"{fart}_{fstage}", tree_file(fart, f"{fart}_{fstage}")
        out.append((e, n, stage, filename, *rest))
    return out


def tree_turn(x, y):
    """Ett träds vridning i grader (spelets y-vridning) ur läget, x och y i meter från kartans mitt avrundade
    till 0,1 m. Samma formel som byggeditorns 3D-vy (editor/src/lib/geo.ts treeTurn), så att träden står likadant
    där och i spelet. math.fmod behåller tecknet som JavaScripts %."""
    return math.fmod(math.sin(x * 12.9898 + y * 78.233) * 43758.5453, 1.0) * 360.0


def tree_rotation(tree, world):
    """Vridningen för ett träd (e, n, steg, fil[, vridning]): den givna, annars tree_turn ur läget."""
    if len(tree) > 4 and tree[4] is not None:
        return float(tree[4])
    return tree_turn(round(round(tree[0], 1) - world.e0, 1), round(round(tree[1], 1) - world.n0, 1))


# Urval (art, fil, vikt) för den automatiska skogen och träden utanför skogen.
CONIFER_MATURE = [tree("spruce", "var01_stage03", 3), tree("spruce", "var02_stage03", 3),
                  tree("spruce", "var01_stage02", 1), tree("spruce", "var02_stage02", 1),
                  tree("pinusSylvestris", "stage04", 2), tree("pinusSylvestris", "stage05", 3),
                  tree("lodgepolePine", "stage03", 1), tree("betulaErmanii", "stage04", 1)]
CONIFER_EDGE = [tree("spruce", "var01_stage01", 1), tree("spruce", "var02_stage01", 1),
                tree("spruce", "var01_stage02", 1), tree("spruce", "var02_stage02", 1),
                tree("pinusSylvestris", "stage02", 1), tree("pinusSylvestris", "stage03", 2),
                tree("betulaErmanii", "stage02", 1), tree("betulaErmanii", "stage03", 2),
                tree("downyServiceBerry", "stage02", 1)]
MATURE = [tree("betulaErmanii", "stage04", 4), tree("aspen", "stage05", 2), tree("aspen", "stage06_var01", 1),
          tree("oak", "stage04", 2), tree("oak", "stage05", 1), tree("tiliaAmurensis", "stage04", 1),
          tree("americanElm", "stage05", 1), tree("boxelder", "stage03", 1)]
EDGE = [tree("betulaErmanii", "stage02", 2), tree("betulaErmanii", "stage03", 3), tree("aspen", "stage03", 2),
        tree("aspen", "stage04", 2), tree("oak", "stage02", 1), tree("oak", "stage03", 1),
        tree("downyServiceBerry", "stage01", 1), tree("downyServiceBerry", "stage02", 2), tree("cherry", "stage02", 1)]
LOOSE_MATURE = [tree("oak", "stage04", 3), tree("oak", "stage05", 2), tree("tiliaAmurensis", "stage04", 2),
                tree("betulaErmanii", "stage04", 3), tree("americanElm", "stage05", 1), tree("boxelder", "stage03", 2),
                tree("aspen", "stage05", 1), tree("spruce", "var01_stage03", 1)]
LOOSE_YOUNG = [tree("betulaErmanii", "stage02", 2), tree("betulaErmanii", "stage03", 2), tree("boxelder", "stage02", 2),
               tree("cherry", "stage03", 1), tree("downyServiceBerry", "stage02", 2), tree("downyServiceBerry", "stage03", 2),
               tree("oak", "stage02", 1), tree("spruce", "var02_stage01", 1)]
TREE_SPACING = 10.0     # m mellan träd i skogen (med slumpad förskjutning)
EDGE_WIDTH = 15.0       # m in från skogskanten där yngre träd och buskar står
YOUNG_HEIGHT = 8.0      # m: lägre träd utanför skogen blir unga träd och buskar
MAX_TREES = 15000

# --- Byggnader ---------------------------------------------------------------------------------
# Startgård: inbördes placering som en gård i spelets egen karta (meter relativt gårdens mitt).
FARM = [
    {"file": "$data/placeables/mapEU/brandless/buildings/farmBuildings/farmBuilding03/farmBuilding03Preplaced.xml",
     "dx": -15, "dz": 15, "rot": "0 0 0", "farmhouse": True},
    {"file": "$data/placeables/mapEU/brandless/buildings/farmSheds/farmShed04.xml", "dx": -15, "dz": -16.5,
     "rot": "0 0 0"},
    {"file": "data/placeables/unia/farma/farma400/farma400.xml", "dx": 15, "dz": 3, "rot": "0 -90 0"},
]
FARM_SIZE = 100         # m, planad yta för startgården
GRAIN_MILL = "$data/placeables/mapEU/sellingPoints/grainMill/grainMill.xml"
MILL_SIZE = 110         # m, planad yta för spannmålsmottagningen om inget annat valts (byggeditorns Start-läge)
FLATTEN_BLEND = 20      # m övergång mellan planad yta och terräng


class Site:
    """En planad plats i SWEREF: mitt, bredd, längd, vridning (grader moturs från öster, bredden längs
    vridningen) och planad höjd (sätts av flatten). Utan längd en kvadrat med sidan size."""

    def __init__(self, name, e, n, size, length=None, rot=0.0):
        self.name, self.e, self.n = name, e, n
        self.width, self.length, self.rot = size, length or size, rot
        self.height = None

    @property
    def size(self):
        return max(self.width, self.length)

    def at(self, dx, dn):
        """Punkt (e, n) dx meter längs bredden och dn meter längs längden från mitten."""
        r = math.radians(self.rot)
        return self.e + dx * math.cos(r) - dn * math.sin(r), self.n + dx * math.sin(r) + dn * math.cos(r)

    @property
    def box(self):
        from shapely import affinity
        w, h = self.width / 2, self.length / 2
        return affinity.translate(affinity.rotate(box(-w, -h, w, h), self.rot, origin=(0, 0)), self.e, self.n)


def find_site(name, candidates, size, blocked, inner, prefer):
    """Första/bästa kandidat (e, n) där en ruta med sidan size inte krockar med blocked."""
    best = None
    for e, n in candidates:
        b = box(e - size / 2, n - size / 2, e + size / 2, n + size / 2)
        if not inner.contains(b) or b.intersects(blocked):
            continue
        score = prefer(e, n)
        if best is None or score < best[0]:
            best = (score, e, n)
    if best is None:
        return None
    return Site(name, best[1], best[2], size)


def farm_site(start_pt, farmyards, blocked, inner, forests=None):
    """Startgården: gårdsplanen närmast startpunkten, annars närmaste lediga yta runt den. Platsen får aldrig
    ligga på fält, vägar eller vatten (blocked). Sökningen går i omgångar, och site.round säger vilken som
    gav platsen:
      1. gårdsplaner inom 1 500 m och ett rutnät ±800 m runt startpunkten, utanför skogen (forests);
      2. samma, men i skog: build_map.place_trees sätter inga träd i gårdens ruta;
      3. hela kartan innanför inner, närmast startpunkten först.
    None om kartan inte har någon ledig ruta alls."""
    dist = lambda e, n: Point(e, n).distance(start_pt)   # noqa: E731
    near = [(g.centroid.x, g.centroid.y) for g in farmyards if g.centroid.distance(start_pt) < 1500]
    near += [(start_pt.x + dx, start_pt.y + dy) for dx in range(-800, 801, 20) for dy in range(-800, 801, 20)]
    shapely.prepare(blocked)
    rounds = [(1, near, unary_union([blocked, forests]) if forests is not None else blocked), (2, near, blocked)]
    for nr, cands, stop in rounds:
        shapely.prepare(stop)
        site = find_site("gård", cands, FARM_SIZE, stop, inner, dist)
        if site is not None:
            site.round = nr
            return site
    x0, y0, x1, y1 = inner.bounds
    grid = [(e, n) for e in np.arange(x0 + FARM_SIZE / 2, x1, 40) for n in np.arange(y0 + FARM_SIZE / 2, y1, 40)]
    for e, n in sorted(grid, key=lambda p: dist(*p)):           # närmast först: första lediga räcker
        b = box(e - FARM_SIZE / 2, n - FARM_SIZE / 2, e + FARM_SIZE / 2, n + FARM_SIZE / 2)
        if inner.contains(b) and not b.intersects(blocked):
            site = Site("gård", float(e), float(n), FARM_SIZE)
            site.round = 3
            return site
    return None


def mill_site(roads, farm, blocked, inner, width=MILL_SIZE, length=MILL_SIZE):
    """Spannmålsmottagningen: ledig yta (width × length m) intill en länsväg, helst cirka 2 km från gården.
    Finns ingen plats längs länsvägarna provas småvägarna."""
    for classes in (("länsväg",), ("länsväg", "småväg")):
        site = _mill_site(roads, farm, blocked, inner, classes, max(width, length))
        if site is not None:
            site.width, site.length = width, length
            return site
    return None


def _mill_site(roads, farm, blocked, inner, classes, size=MILL_SIZE):
    cands = []
    for cls, line in roads:
        if cls not in classes or not line.intersects(inner):
            continue
        for d in np.arange(0, line.length, 40):
            p = line.interpolate(d)
            q = line.interpolate(min(d + 1, line.length))
            dx, dy = q.x - p.x, q.y - p.y
            ln = math.hypot(dx, dy) or 1
            for side in (-1, 1):
                off = size / 2 + 12
                cands.append((p.x - dy / ln * off * side, p.y + dx / ln * off * side))
    return find_site("spannmålsmottagning", cands, size, blocked, inner,
                     lambda e, n: abs(Point(e, n).distance(Point(farm.e, farm.n)) - 2000))


def flatten(game, world, sites):
    """Planar höjdkartan (spelets höjder, upp m per pixel) under varje plats, med mjuk övergång. Bara rutan runt
    platsen räknas (en hel höjdkarta per plats tar för lång tid med 1 m mellan punkterna)."""
    n = game.shape[0]
    upp = world.size / (n - 1)
    for s in sites:
        reach = math.hypot(s.width, s.length) / 2 + FLATTEN_BLEND + upp
        c0 = max(int((s.e - reach - world.e0 + world.half) / upp), 0)
        c1 = min(int((s.e + reach - world.e0 + world.half) / upp) + 2, n)
        r0 = max(int((world.n0 + world.half - s.n - reach) / upp), 0)
        r1 = min(int((world.n0 + world.half - s.n + reach) / upp) + 2, n)
        if c0 >= c1 or r0 >= r1:
            continue
        ys, xs = np.mgrid[r0:r1, c0:c1]
        ex = world.e0 - world.half + xs * upp
        ny = world.n0 + world.half - ys * upp
        r = math.radians(s.rot)
        u = (ex - s.e) * math.cos(r) + (ny - s.n) * math.sin(r)           # längs bredden
        v = -(ex - s.e) * math.sin(r) + (ny - s.n) * math.cos(r)          # längs längden
        dist = np.maximum(np.abs(u) - s.width / 2, np.abs(v) - s.length / 2)   # 0 eller mindre inne i rutan
        part = game[r0:r1, c0:c1]
        inner = dist <= 0
        s.height = float(np.median(part[inner])) if inner.any() else float(part[np.unravel_index(dist.argmin(), dist.shape)])
        w = np.clip(1 - dist / FLATTEN_BLEND, 0, 1)
        w = w * w * (3 - 2 * w)                                        # mjuk kurva
        game[r0:r1, c0:c1] = part * (1 - w) + s.height * w


# --- Träd i skogen -----------------------------------------------------------------------------
def tree_points(forests, cut, inner, seed=7, mature=MATURE, edge=EDGE, max_trees=MAX_TREES):
    """Träd i skogsytorna: jitterat rutnät, fullvuxna inne i skogen och yngre i kanten.
    Returnerar [(e, n, art, filnamn)]."""
    rng = np.random.default_rng(seed)
    forest = unary_union([g for g in forests if g.intersects(inner)]).intersection(inner)
    if forest.is_empty:
        return []
    forest = forest.difference(cut)
    core = forest.buffer(-EDGE_WIDTH)
    minx, miny, maxx, maxy = forest.bounds
    xs = np.arange(minx, maxx, TREE_SPACING)
    ys = np.arange(miny, maxy, TREE_SPACING)
    gx, gy = np.meshgrid(xs, ys)
    gx = gx.ravel() + rng.uniform(-0.4, 0.4, gx.size) * TREE_SPACING
    gy = gy.ravel() + rng.uniform(-0.4, 0.4, gy.size) * TREE_SPACING
    shapely.prepare(forest)
    keep = shapely.contains_xy(forest, gx, gy)
    gx, gy = gx[keep], gy[keep]
    if len(gx) > max_trees:
        idx = rng.choice(len(gx), max_trees, replace=False)
        gx, gy = gx[idx], gy[idx]
    shapely.prepare(core)
    in_core = shapely.contains_xy(core, gx, gy)

    def pick(pool, k):
        weights = np.array([w for *_, w in pool], dtype=float)
        return rng.choice(len(pool), k, p=weights / weights.sum())

    out = []
    pm, pe = pick(mature, len(gx)), pick(edge, len(gx))
    for i, (e, n) in enumerate(zip(gx, gy)):
        art, stage, _ = mature[pm[i]] if in_core[i] else edge[pe[i]]
        out.append((float(e), float(n), stage, tree_file(art, stage)))
    return out


def loose_trees(points, cut, inner, seed=9):
    """Träd utanför skogen på givna platser [[e, n] eller [e, n, höjd], ...] (laser_trees.py).
    Låga träd (under YOUNG_HEIGHT m) blir unga träd och buskar, övriga fullvuxna lövträd
    (ek, lind, björk, alm, lönn och asp, en del gran)."""
    rng = np.random.default_rng(seed)
    if not points:
        return []
    pts = np.array([list(p) + [99.0] * (3 - len(p)) for p in points], dtype=float)
    shapely.prepare(inner)
    keep = shapely.contains_xy(inner, pts[:, 0], pts[:, 1])
    if not cut.is_empty:
        shapely.prepare(cut)
        keep &= ~shapely.contains_xy(cut, pts[:, 0], pts[:, 1])
    out = []
    for pool, sel in ((LOOSE_YOUNG, pts[keep][pts[keep][:, 2] < YOUNG_HEIGHT]),
                      (LOOSE_MATURE, pts[keep][pts[keep][:, 2] >= YOUNG_HEIGHT])):
        weights = np.array([w for *_, w in pool], dtype=float)
        pick = rng.choice(len(pool), len(sel), p=weights / weights.sum())
        out += [(float(e), float(n), pool[k][1], tree_file(*pool[k][:2]))
                for (e, n, _h), k in zip(sel, pick)]
    return out


def has_canopy(trees, chm_path, radius_cells=1):
    """Behåll bara träd där laserns krontak har en krona (inom radius_cells celler)."""
    import rasterio
    from PIL import Image, ImageFilter

    if not trees:
        return trees
    with rasterio.open(chm_path) as src:
        chm, inv = src.read(1), ~src.transform
    near = np.array(Image.fromarray(chm).filter(ImageFilter.MaxFilter(2 * radius_cells + 1))) > 0
    xy = np.array([(e, n) for e, n, *_ in trees])
    c, r = inv * (xy[:, 0], xy[:, 1])
    r, c = r.astype(int), c.astype(int)
    inside = (r >= 0) & (r < chm.shape[0]) & (c >= 0) & (c < chm.shape[1])
    ok = np.ones(len(trees), bool)            # utanför krontaket: behåll
    ok[inside] = near[r[inside], c[inside]]
    return [t for t, k in zip(trees, ok) if k]


# --- i3d-tillägg -------------------------------------------------------------------------------
def add_file(root, filename, cache):
    if filename in cache:
        return cache[filename]
    files = root.find("Files")
    fid = str(max(int(f.get("fileId")) for f in files) + 1)
    ET.SubElement(files, "File", {"fileId": fid, "filename": filename})
    cache[filename] = fid
    return fid


def add_trees(root, trees, world, height_at, nid):
    """Träden som ReferenceNodes, vridna med tree_rotation (samma som i byggeditorns 3D-vy)."""
    scene = root.find("Scene")
    group = ET.SubElement(scene, "TransformGroup", {"name": "trees", "nodeId": nid()})
    cache = {}
    for t in trees:
        e, n, stage, filename = t[:4]
        x, z = world.xz(e, n)
        ET.SubElement(group, "ReferenceNode", {
            "name": stage, "translation": f"{x:.2f} {height_at(e, n):.3f} {z:.2f}",
            "rotation": f"0 {tree_rotation(t, world):.1f} 0", "referenceId": add_file(root, filename, cache),
            "nodeId": nid()})


def add_store_spawn(root, farm, world, nid, height_at=None):
    """Plats där köpta fordon dyker upp: en 40 m lång linje i gårdens östra del (vriden med gården).
    På en mindre gårdsplan än 100 m hamnar den närmare mitten."""
    scene = root.find("Scene")
    uas = root.find("UserAttributes")
    e, n = farm.at(min(38, farm.width / 2 - 6), min(20, farm.length / 2 - 2))
    x, z = world.xz(e, n)
    y = height_at(e, n) if height_at else farm.height          # gårdsplanen är inte alltid planad
    start_id = nid()
    start = ET.SubElement(scene, "TransformGroup", {"name": "storeSpawnPlace1Start",
                                                    "translation": f"{x:.1f} {y:.2f} {z:.1f}",
                                                    "rotation": f"0 {farm.rot:g} 0", "nodeId": start_id})
    ET.SubElement(start, "TransformGroup", {"name": "storeSpawnPlace1End", "translation": "0 0 40", "nodeId": nid()})
    ua = ET.SubElement(uas, "UserAttribute", {"nodeId": start_id})
    ET.SubElement(ua, "Attribute", {"name": "onCreate", "type": "scriptCallback",
                                    "value": "BaseMission.onCreateStoreSpawnPlace"})
    ET.SubElement(ua, "Attribute", {"name": "yOffset", "type": "float", "value": "0.1"})


# --- Konfigurationsfiler -----------------------------------------------------------------------
def mill_buildings(mill, items, world):
    """Byggnaderna vid spannmålsmottagningen (byggeditorns Start-läge, start.json "mottagning_byggnader") som
    placeringar till placeables.xml. Spelets grainMill.xml är bara säljfunktionen (lossningsyta, markör och
    AI-väg), så byggnaderna sätts ut för sig. items: [{file, mod, dx, dy, rot}] i mottagningens ram: dx längs
    ytans bredd, dy längs längden (som Site.at), rot spelets vridning relativt ytan. Höjden är den planade ytans."""
    if mill is None:
        return []
    out = []
    for b in items or []:
        if not b.get("file"):
            continue
        x, z = world.xz(*mill.at(float(b.get("dx") or 0), float(b.get("dy") or 0)))
        ry = (float(b.get("rot") or 0) + mill.rot + 180) % 360 - 180
        out.append({"filename": b["file"], "position": [round(x, 3), mill.height, round(z, 3)],
                    "rotation": [0.0, round(ry, 3), 0.0], "mod": b.get("mod")})
    return out


def write_placeables(path, farm, mill, world, placements=(), farm_buildings=True):
    """placeables.xml: startgårdens byggnader (om farm_buildings, vridna med gården), spannmåls-
    mottagningen och byggnader från byggeditorn och sparfiler."""
    rows = ['<?xml version="1.0" encoding="utf-8" standalone="no" ?>', "<placeables>"]
    for b in FARM if farm_buildings else []:
        x, z = world.xz(*farm.at(b["dx"], b["dz"]))
        rx, ry, rz = (float(v) for v in b["rot"].split())
        attrs = (f'filename="{b["file"]}" position="{x:.2f} {farm.height:.3f} {z:.2f}" '
                 f'rotation="{rx:g} {(ry + farm.rot + 180) % 360 - 180:g} {rz:g}"')
        if b.get("farmhouse"):
            rows += [f"    <placeable {attrs}>", '        <farmhouse isFreeForAll="true"/>',
                     '        <wardrobe isFreeForAll="true"/>', "    </placeable>"]
        else:
            rows.append(f'    <placeable {attrs} boughtWithFarmlandOverwrite="true"/>')
    if mill is not None:
        x, z = world.xz(mill.e, mill.n)
        ry = (-90 + mill.rot + 180) % 360 - 180        # som gårdens byggnader: följer platsens vridning
        rows.append(f'    <placeable filename="{GRAIN_MILL}" position="{x:.2f} {mill.height:.3f} {z:.2f}" '
                    f'rotation="0 {ry:g} 0"/>')
    for p in placements:   # från import_savegame.py, med spelets egna koordinater
        pos = " ".join(f"{v:.3f}" for v in p["position"])
        rot = " ".join(f"{v:g}" for v in p["rotation"])
        rows.append(f'    <placeable filename="{p["filename"]}" position="{pos}" rotation="{rot}" '
                    'boughtWithFarmlandOverwrite="true"/>')
    rows.append("</placeables>")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


# Grödkod (Jordbruksverket) -> FS25-gröda. 4, 1, 20 och 50 är antagna (se fetch_fields.py).
CROP_FRUIT = {1: "BARLEY", 2: "BARLEY", 3: "OAT", 4: "WHEAT", 5: "WHEAT", 12: "BARLEY",
              20: "CANOLA", 21: "CANOLA", 49: "GRASS", 50: "GRASS"}
# Grödor som kan väljas i byggeditorns Fält-läge (faltandringar.py): de vars tillstånd i växtlagren är
# avlästa (build_map.CROP_STATE), och PLOWED för plöjt.
EDITOR_FRUITS = ("WHEAT", "BARLEY", "OAT", "CANOLA", "GRASS")
PLOWED = "PLOWED"


def fruit_of(code):
    """FS25-grödan för ett fält: Jordbruksverkets grödkod, eller ett grödnamn valt i byggeditorn.
    None betyder plöjt (okänd gröda eller PLOWED)."""
    if isinstance(code, str) and code in EDITOR_FRUITS:
        return code
    if code == PLOWED:
        return None
    return CROP_FRUIT.get(code)


SLIT = 0.2          # m, skåran från fältets kant in till ett hål (field_outline)


def field_outline(geom):
    """Fältets kontur som en enkel polygon utan hål, för kartans polygonPoints. Spelets fältkontur kan inte ha
    hål, och spelet sår grödan ur fields.xml inom konturen vid nytt spel: ett hål (en åkerholme) får därför en
    smal skåra från närmaste punkt på kanten, så att konturen går in, runt hålet och ut igen. Fält i flera delar:
    den största."""
    from shapely.geometry import LineString
    from shapely.ops import nearest_points
    poly = max(geom.geoms, key=lambda g: g.area) if geom.geom_type == "MultiPolygon" else geom
    for _ in range(50):                          # ett hål i taget, tills inga är kvar
        if poly.geom_type != "Polygon" or not poly.interiors:
            break
        hole = LineString(poly.interiors[0].coords)
        a, b = nearest_points(LineString(poly.exterior.coords), hole)
        d = math.hypot(b.x - a.x, b.y - a.y) or 1e-6
        ux, uy = (b.x - a.x) / d, (b.y - a.y) / d
        slit = LineString([(a.x - ux, a.y - uy), (b.x + ux, b.y + uy)]).buffer(SLIT / 2, cap_style="flat")
        rest = poly.difference(slit)
        poly = max(rest.geoms, key=lambda g: g.area) if rest.geom_type == "MultiPolygon" else rest
    return poly


def write_fields_xml(path, fields):
    """Grödor vid nytt spel: verklig gröda skördeklar, övrigt plöjt."""
    rows = ['<?xml version="1.0" encoding="utf-8" standalone="no" ?>', "<map>", "    <fields>"]
    for i, (_geom, _block, code) in enumerate(fields, 1):
        fruit = fruit_of(code)
        rows.append(f'        <field fieldId="{i}" weedState="0">')
        if fruit is None:
            rows += ['            <fruit type="UNKNOWN" />', '            <ground type="PLOWED" angle="0" />']
        elif fruit == "GRASS":
            rows += ['            <fruit type="GRASS" growthState="HARVESTREADY"/>',
                     '            <ground type="GRASS" angle="0" />']
        else:
            rows += [f'            <fruit type="{fruit}" growthState="HARVESTREADY"/>',
                     '            <ground type="HARVEST_READY" angle="0" />']
        rows += ['            <spray type="NONE" level="0" />', "        </field>"]
    rows += ["    </fields>", "</map>"]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def patch_map_xml(path):
    """Lägg till fältens startgrödor, butik, trädgräns, kartans byggnader och djuren i map.xml.
    Byggnaderna och djuren som i spelets egen karta (mapEU.xml): utan storeItems laddas inte
    gårdshuset och spannmålsmottagningen ("not defined in store items"), och utan animals
    laddas inga djurbyggnader ("Animal type 'COW' not found")."""
    s = path.read_text(encoding="utf-8")
    extra = ('    <fields filename="maps/fields.xml" />\n'
             '    <shop filename="$data/store/ui/shop.xml" />\n'
             '    <treeTypes maxNumTrees="25000" />\n'
             '    <storeItems filename="$data/maps/mapEU/config/storeItems.xml" />\n'
             '    <animals filename="$dataS/character/animals.xml">\n'
             '        <names filename="$dataS/character/animalNames.xml" />\n'
             '        <food filename="$dataS/character/animalFood.xml" />\n'
             '    </animals>\n')
    anchor = '    <farmlands filename="maps/farmlands.xml" />\n'
    if anchor not in s:
        raise ValueError("Hittar inte farmlands-raden i map.xml")
    path.write_text(s.replace(anchor, anchor + extra), encoding="utf-8")
