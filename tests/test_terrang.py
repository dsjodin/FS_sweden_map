"""Höjd på ritade ytor (drawings.terrain), med påhittad data. Kör: python tests/test_terrang.py"""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_map as bm  # noqa: E402
import drawings as drawn  # noqa: E402
import water  # noqa: E402
from analyze_area import Land  # noqa: E402

SIZE = 256
UPP = (1, 2)             # höjdkartans avstånd mellan punkterna (build_map.height_grid)


def world():
    return bm.World(NS(size=SIZE, config={"center": {"lon": 15.0, "lat": 59.2}}, build=Path(tempfile.mkdtemp())))


def run(terrang, typ="höjd", base=None):
    w = world()
    n = SIZE // 2 + 1
    game = np.full((n, n), 30.0, np.float32) if base is None else base(n)
    sq = [[-20, -20], [20, -20], [20, 20], [-20, 20]]
    ds = drawn.parse([{"kind": "yta", "type": typ, "points": sq, "terrang": terrang}], w)
    drawn.terrain(game, w, ds)
    return lambda x, y: float(water._sample(game, w, w.e0 + x, w.n0 + y)), game


def test_lyft():
    at, _ = run({"form": "lyft", "meter": 2, "kant": 6})
    assert abs(at(0, 0) - 32) < 1e-4                    # hela höjningen inne i ytan
    assert 30 < at(17, 0) < 32                           # tonas in nära kanten
    assert at(25, 0) == 30.0                             # marken utanför ändras inte
    at, _ = run({"form": "lyft", "meter": -1.5, "kant": 0})
    assert abs(at(10, 10) - 28.5) < 1e-4                 # sänkning, utan övergång


def test_kulle():
    at, game = run({"form": "kulle", "meter": 3})
    assert abs(at(0, 0) - 33) < 0.2                      # högst mitt i ytan
    assert 30 < at(10, 0) < at(4, 0) < at(0, 0)          # rundad ned mot kanterna
    assert at(25, 0) == 30.0 and game.max() <= 33.0001


def test_plan():
    at, _ = run({"form": "plan", "meter": 0, "kant": 4}, base=lambda n: np.tile(np.linspace(20, 40, n, dtype=np.float32), (n, 1)))
    mid = at(0, 0)
    assert abs(at(-12, 0) - mid) < 0.2 and abs(at(12, 0) - mid) < 0.2   # plant inne i ytan
    assert at(30, 0) > at(12, 0) + 1                     # lutningen utanför ligger kvar


def test_annan_yta_och_utan_terrang():
    at, _ = run({"form": "lyft", "meter": 1, "kant": 0}, typ="gräs")
    assert abs(at(0, 0) - 31) < 1e-4                     # fungerar på alla ytor
    at, _ = run({})
    assert at(0, 0) == 30.0                              # utan terrang ändras inget
    assert "höjd" not in drawn.GROUND_TYPES               # ytan höjd ändrar inte marken


def test_vagdiken_som_vattendiken():
    """Dikena längs en ritad väg blir vattendiken (drawings.road_ditches): en remsa med dikets bredd på var sida,
    utanför vägrenen, som vägens egen zon inte tar bort. En annan väg som korsar ger trumma (ingen remsa där)."""
    w = world()
    n = SIZE // 2 + 1
    game = np.full((n, n), 30.0, np.float32)
    d = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[-60, -50], [60, 40]],
         "dike": {"bredd": 1.2, "djup": 0.5}, "vagren": {"bredd": 1, "typ": "gräs"}}
    cross = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[-40, 40], [40, -50]]}
    ds = drawn.parse([d, cross], w)
    osm = drawn.apply_land(Land([], [], [], [], [], []), ds, dict(bm.ROAD_STYLE), dict(bm.WATER_CUT))
    ditches = [(k, ln) for k, ln in osm.waterways if k.startswith("vägdike")]
    assert len(ditches) == 2 and all(water.STREAM_PARAMS[k] == (1.2, 0.5) for k, _ in ditches)
    road = ds[0]["geom"]
    for _, ln in ditches:                                    # mitten 2 + 1 + 0,6 m från vägens mitt
        assert abs(road.distance(ln.interpolate(0.5, normalized=True)) - 3.6) < 0.05
    roads = [(4.0, ln) for c, ln in osm.roads]
    drawn.roadbed(game, w, ds)
    meshes = water.build_water(game, w, osm.areas, osm.waterways, roads)
    strips = [m for m in meshes if m[0].startswith("stream")]
    assert len(strips) >= 4                                  # två diken, delade där den andra vägen korsar
    for _, verts, _ in strips:                               # remsan är dikets bredd
        v = np.array(verts)
        assert abs(np.hypot(*(v[0, :2] - v[1, :2])) - 1.2) < 0.01
    at = lambda x, y: float(water._sample(game, w, w.e0 + x, w.n0 + y))   # noqa: E731
    assert min(at(x, y) for x, y in ((-30, -27.5), (30, 17.5), (0, -5))) > 29.99      # vägbanan orörd
    side = np.array([-90.0, 120.0]) / 150 * 3.6
    assert at(*(np.array([-30, -27.5]) + side)) < 29.8                                 # rännan under remsan


def test_klon_bara_formen_ger_ingen_ranna():
    """Källan ligger 2 m lägre än målet: en vanlig klon kopierar höjden och gör en 2 m djup ränna, med "forma"
    kopieras bara formen (en kulle på 1 m) och nivån blir kvar."""
    w = world()
    n = SIZE // 2 + 1
    base = np.full((n, n), 32.0, np.float32)
    at_ = lambda g, x, y: float(water._sample(g, w, w.e0 + x, w.n0 + y))   # noqa: E731
    base[:, : n // 2] = 30.0                                              # västra halvan 2 m lägre
    r, c = n // 2 + 10, n // 4                                            # en kulle i källan
    base[r - 1:r + 2, c - 1:c + 2] += 1.0
    kulle = (c * 2 - SIZE / 2, SIZE / 2 - r * 2)                           # kullens läge i meter
    target = (kulle[0] + 90, kulle[1])                                    # mitt på den höga sidan
    for forma, expect in ((False, 31.0), (True, 33.0)):
        game = base.copy()
        ds = drawn.parse([{"kind": "höjdklon", "points": [list(target)], "bredd": 12, "kalla": [-90, 0], "styrka": 1,
                           "forma": forma}], w)
        drawn.terrain(game, w, ds)
        top = at_(game, *target)
        assert abs(top - expect) < 0.4, (forma, top)
        if forma:
            assert abs(at_(game, target[0] + 5, target[1]) - 32.0) < 0.5      # kanten på målets nivå


def test_hojdandringens_bild():
    import forhandsvisning as fv
    img = fv.delta_image(np.array([[-1.0, 0.0, 0.5]], np.float32))
    assert img[0, 0, 2] > img[0, 0, 0] and img[0, 0, 3] == 255             # sänkt: blått, full färg vid 1 m
    assert img[0, 1, 3] == 0                                                # oförändrat: genomskinligt
    assert img[0, 2, 0] > img[0, 2, 2] and 80 < img[0, 2, 3] < 255           # höjt: brunt, halvstarkt


def test_akerholme_stansar_hal_i_falt():
    """En åkerholme skär ett hål i fältet, och fältets kontur i kartan går runt hålet via en smal skåra
    (spelets kontur kan inte ha hål, och spelet sår grödan inom den vid nytt spel)."""
    import fs25_objects as obj
    from shapely.geometry import Point, box
    w = world()
    field = box(w.e0 - 50, w.n0 - 50, w.e0 + 50, w.n0 + 50)
    holme = {"kind": "yta", "type": "åkerholme", "points": [[-10, -10], [10, -10], [10, 10], [-10, 10]],
             "terrang": {"form": "kulle", "meter": 2, "kant": 4}}
    ds = drawn.parse([holme], w)
    out = drawn.apply_fields([(field, "b1", "1")], ds, field.buffer(0).difference(field), w.square(5), 0.0)
    geom = out[0][0]
    assert len(geom.interiors) == 1 and not geom.contains(Point(w.e0, w.n0))
    outline = obj.field_outline(geom)
    assert outline.geom_type == "Polygon" and not outline.interiors
    assert not outline.contains(Point(w.e0, w.n0)) and abs(outline.area - geom.area) < 0.2 * 45
    assert drawn.no_tree_zone(ds).is_empty                          # träden på holmen står kvar
    import json
    path = Path(tempfile.mkdtemp()) / "falt.json"
    bm.save_fields_for_editor(path, out, w, 0)                      # byggeditorn ritar fältet med hålet
    saved = json.loads(path.read_text(encoding="utf-8"))[0]
    assert len(saved["halen"]) == 1 and all(abs(x) <= 10.5 and abs(y) <= 10.5 for x, y in saved["halen"][0])


def test_akerholme_i_overtaget_falt():
    """Ett övertaget (ritat) fält som ritats efter holmen skärs ändå av holmen, och holmen målas ovanpå åkern."""
    from shapely.geometry import Point, box
    w = world()
    holme = {"kind": "yta", "type": "åkerholme", "points": [[-10, -10], [10, -10], [10, 10], [-10, 10]]}
    aker = {"kind": "yta", "type": "åker", "points": [[-50, -50], [50, -50], [50, 50], [-50, 50]], "block": "b1"}
    ds = drawn.parse([holme, aker], w)
    out = drawn.apply_fields([], ds, box(0, 0, 1, 1).difference(box(0, 0, 1, 1)), w.square(5), 0.0)
    assert len(out) == 1 and len(out[0][0].interiors) == 1 and not out[0][0].contains(Point(w.e0, w.n0))
    layers = [layer for layer, _ in drawn.overrides(ds)]
    assert layers[-1] == "grass01" and layers.index("mudDark01") < len(layers) - 1    # holmen sist
    gras = {"kind": "yta", "type": "gräs", "points": [[20, 20], [30, 20], [30, 30], [20, 30]]}
    out = drawn.apply_fields([], drawn.parse([gras, aker], w), Point(0, 0).buffer(0).difference(Point(0, 0).buffer(1)),
                             w.square(5), 0.0)
    assert not out[0][0].interiors                       # gräs som ritats före åkern skär den inte (som förut)


def test_min_filter_som_pil():
    """water._min_filter ger samma som PIL:s MinFilter, kanterna också."""
    from PIL import Image, ImageFilter
    a = (np.random.default_rng(3).random((37, 41)) * 50).astype(np.float32)
    for r in (1, 3):
        ref = np.array(Image.fromarray(a).filter(ImageFilter.MinFilter(2 * r + 1)))
        assert np.array_equal(water._min_filter(a, r), ref), r


def test_vagkant_halva_trappsteg_med_2_punkter_per_meter():
    """En sned grusväg målad i marklagren (build_map.paint_over): med WEIGHT_PER_M = 2 punkter per meter ligger
    grusets kant högst 0,55 m från vägens verkliga kant (trappsteg på 0,5 m), mot 1 m med en punkt per meter."""
    from shapely.geometry import LineString
    w = world()
    k = 0.39
    road = LineString([(w.e0 - 100, w.n0 - 100 * k), (w.e0 + 100, w.n0 + 100 * k)])
    cls = "grusväg/brukningsväg"
    half = bm.ROAD_STYLE[cls][1] / 2

    def steps(res):
        g = bm.paint_over(np.zeros((res, res), np.uint8), [(cls, road)], w) == bm.GROUND_NAMES.index(bm.ROAD_STYLE[cls][0])
        px = w.size / res
        err = [w.half - np.nonzero(g[:, c])[0].min() * px - (k * ((c + 0.5) * px - w.half) + half * np.hypot(1, k))
               for c in range(int(res * 0.2), int(res * 0.8))]
        return min(err), max(err)
    lo, hi = steps(SIZE * bm.WEIGHT_PER_M)
    assert bm.WEIGHT_PER_M == 2 and lo > -0.05 and hi < 0.55, (lo, hi)
    assert steps(SIZE)[1] > 0.9                                     # en punkt per meter: trappsteg på 1 m


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)


@pytest.mark.parametrize("upp", UPP)
def test_torrt_dike_har_rannan_men_inget_vatten(upp):
    """Ett torrt dike (ritat eller längs en väg) grävs som ett vattendike, men får ingen vattenremsa och ingen
    kaveldun (build_map.dry_ditch)."""
    w = world()
    n = SIZE // upp + 1

    def build(torrt):
        game = np.full((n, n), 30.0, np.float32)
        ditch = {"kind": "vatten", "type": "dike", "bredd": 1.5, "djup": 0.6, "points": [[-60, -40], [60, -40]]}
        road = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[-60, 40], [60, 40]],
                "dike": {"bredd": 1.2, "djup": 0.5}}
        if torrt:
            ditch["torrt"], road["dike"]["torrt"] = True, True
        ds = drawn.parse([ditch, road], w)
        osm = drawn.apply_land(Land([], [], [], [], [], []), ds, dict(bm.ROAD_STYLE), dict(bm.WATER_CUT))
        drawn.roadbed(game, w, ds)
        meshes = water.build_water(game, w, osm.areas, osm.waterways, [(4.0, ln) for c, ln in osm.roads])
        return game, meshes, osm.waterways

    wet, wet_meshes, wet_ways = build(False)
    dry, dry_meshes, dry_ways = build(True)
    assert [m for m in wet_meshes if m[0].startswith("stream")] and not dry_meshes
    assert np.array_equal(wet, dry)                                   # samma ränna
    at = lambda g, x, y: float(water._sample(g, w, w.e0 + x, w.n0 + y))   # noqa: E731
    assert at(dry, 0, -40) < 29.6                                     # rännan finns
    kinds = [k for k, _ in dry_ways]
    assert len(kinds) == 3 and all(bm.dry_ditch(k) for k in kinds)    # dike och två vägdiken: utan kaveldun
    assert not any(bm.dry_ditch(k) for k, _ in wet_ways)
    assert drawn.dry({"kind": "vatten", "type": "bäck", "torrt": True}) is False   # bara diken kan vara torra


@pytest.mark.parametrize("upp", UPP)
def test_dikets_botten_utan_trappsteg_i_slant(upp):
    """I en slänt följer dikets botten lutningen jämnt (water._carve), inte i trappsteg om STREAM_STEP m."""
    w = world()
    n = SIZE // upp + 1
    xs = np.arange(n) * (w.size / (n - 1)) - w.half
    game = np.tile((30 + xs * 0.08).astype(np.float32), (n, 1))      # 8 % lutning
    orig = game.copy()
    ditch = {"kind": "vatten", "type": "dike", "bredd": 1.5, "djup": 0.6, "torrt": True, "points": [[-60, -40], [60, -40]]}
    osm = drawn.apply_land(Land([], [], [], [], [], []), drawn.parse([ditch], w), dict(bm.ROAD_STYLE), dict(bm.WATER_CUT))
    water.build_water(game, w, osm.areas, osm.waterways, [])
    x = np.arange(-50.0, 50.0, 1.0)
    depth = water._sample(orig, w, w.e0 + x, w.n0 - 40 + 0 * x) - water._sample(game, w, w.e0 + x, w.n0 - 40 + 0 * x)
    assert depth.min() > 0.5 and np.ptp(depth) < 0.02                 # samma djup hela vägen
    side = water._sample(orig, w, w.e0 + x, w.n0 - 37.5 + 0 * x) - water._sample(game, w, w.e0 + x, w.n0 - 37.5 + 0 * x)
    assert np.ptp(side) < 0.02 and 0 < side.min() < depth.min()         # slänten: grundare, lika längs diket


def _slope_build(items, upp=2):
    w = world()
    n = SIZE // upp + 1
    xs = np.arange(n) * (w.size / (n - 1)) - w.half
    X, Y = np.meshgrid(xs, -xs)
    game = (30 + X * 0.03 + Y * 0.05).astype(np.float32)
    ds = drawn.parse(items, w)
    style = dict(bm.ROAD_STYLE)
    osm = drawn.apply_land(Land([], [], [], [], [], []), ds, style, dict(bm.WATER_CUT))
    before = game.copy()
    water.build_water(game, w, osm.areas, osm.waterways, [(style[c][1], ln) for c, ln in osm.roads])
    return w, before, game, osm


def _profile(w, before, game, ln, sweref=False):
    s = np.arange(0, ln.length, 1.0)
    p = np.array([ln.interpolate(x).coords[0] for x in s])
    e, n_ = (p[:, 0], p[:, 1]) if sweref else (w.e0 + p[:, 0], w.n0 + p[:, 1])
    bot = drawn.sample(game, w, e, n_)
    return np.diff(bot)[8:-8], (drawn.sample(before, w, e, n_) - bot)[8:-8]


@pytest.mark.parametrize("upp", UPP)
def test_ritat_dike_langs_vag_klipps_inte_av_trummzonen(upp):
    """Ett ritat dike 4 m från vägens mitt (inom ROAD_GAP) grävs hela vägen med jämn botten: bara vägbanan
    spärras för ritade diken (water.EXACT), inte trummzonen runt vägen."""
    from shapely.geometry import LineString
    road = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[-60, -20], [60, 20]]}
    off = 4 * np.hypot(120, 40) / 120
    ditch = {"kind": "vatten", "type": "dike", "bredd": 1.5, "djup": 0.6, "torrt": True,
             "points": [[-50, -50 / 3 + off], [50, 50 / 3 + off]]}
    w, before, game, _osm = _slope_build([road, ditch], upp)
    slope, depth = _profile(w, before, game, LineString(ditch["points"]))
    assert depth.min() > 0.65 and np.ptp(depth) < 0.12                   # samma djup hela vägen
    assert slope.min() > -0.01                                           # botten går inte uppåt i slänten
    at = lambda x, y: float(drawn.sample(game, w, w.e0 + x, w.n0 + y))   # noqa: E731
    assert abs(at(0, 0) - float(drawn.sample(before, w, w.e0, w.n0))) < 1e-6   # vägbanan orörd


@pytest.mark.parametrize("upp", UPP)
def test_vagdike_utan_vagren_gravs_langs_hela_vagen(upp):
    """Vägdiket ligger kant i kant med vägen, inne i vägens trummzon: rännan grävs ändå längs hela diket, eftersom
    bara vägbanan spärras för vägdiken."""
    road = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[-60, -20], [60, 20]],
            "dike": {"bredd": 1.2, "djup": 0.5, "torrt": True}}
    w, before, game, osm = _slope_build([road], upp)
    ditches = [ln for k, ln in osm.waterways if "vägdike" in k]
    assert len(ditches) == 2
    for ln in ditches:
        _slope, depth = _profile(w, before, game, ln, sweref=True)
        assert depth.min() > 0.1


def test_vagdike_med_1_m_vagbanan_orord_och_jamnt_djup():
    """Med 1 m mellan höjdpunkterna: vägbanan och 0,25 m utanför kanten (water.DECK_EDGE) sänks inte av vägdiket,
    och diket intill vägkanten är lika djupt längs hela vägen, också där vägen går snett över rutnätet."""
    from shapely.geometry import LineString, Point
    road = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[-60, -20], [60, 20]],
            "dike": {"bredd": 1.2, "djup": 0.5, "torrt": True}}
    w, before, game, _osm = _slope_build([road], 1)
    line, d = LineString(road["points"]), before - game
    n = game.shape[0]
    deck, ditch = [], []
    for r in range(n):
        for c in range(n):
            x, y = c - w.half, w.half - r
            if -40 < x < 40 and abs(y - x / 3) < 6:
                dist = line.distance(Point(x, y))
                if dist <= 2 + water.DECK_EDGE:
                    deck.append(d[r, c])
                elif 2.5 <= dist <= 3.25:
                    ditch.append(d[r, c])
    assert max(abs(v) for v in deck) < 1e-6
    assert min(ditch) > 0.6 and np.ptp(ditch) < 0.1, (min(ditch), np.ptp(ditch))
