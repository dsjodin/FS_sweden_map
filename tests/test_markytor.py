"""Fält, tomter och kanter som byggeditorn kan ändra (drawings.py, build_map.py, forhandsvisning.py),
med påhittad data. Kör: python tests/test_markytor.py"""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
from PIL import Image
from shapely.geometry import LineString, Polygon, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_map as bm  # noqa: E402
import drawings as drawn  # noqa: E402
import forhandsvisning  # noqa: E402

W = NS(e0=1000.0, n0=2000.0)


def rel(g):
    return [[x - W.e0, y - W.n0] for x, y in g.exterior.coords][:-1]


def test_hal_i_ytor():
    d = drawn.parse([{"kind": "yta", "type": "tomt", "points": [[0, 0], [40, 0], [40, 40], [0, 40]],
                      "halen": [[[10, 10], [20, 10], [20, 20], [10, 20]]]}], W)[0]
    assert abs(d["geom"].area - (1600 - 100)) < 1e-6


def test_tomt_blir_gras_med_grus_vid_husen():
    tomt = box(W.e0, W.n0, W.e0 + 40, W.n0 + 40)
    hus = box(W.e0 + 15, W.n0 + 15, W.e0 + 25, W.n0 + 25)
    d = drawn.parse([{"kind": "yta", "type": "tomt", "points": rel(tomt)}], W)
    ov = drawn.overrides(d, [hus, box(0, 0, 1, 1)])
    assert ov[0][0] == "grass01" and ov[1][0] == "gravelSmall01"
    assert abs(ov[1][1].area - 16 * 16) < 1                       # 3 m grus runt ett hus på 10 × 10 m
    assert not drawn.no_tree_zone(d).intersects(tomt.centroid)   # tomterna behåller sina träd


def test_overtagen_markyta_ersatts():
    tomt = box(W.e0, W.n0, W.e0 + 50, W.n0 + 50)
    gard = box(W.e0 + 100, W.n0, W.e0 + 150, W.n0 + 50)
    osm = ([("residential", tomt), ("farmyard", gard)], [], [], [], [], [])
    ny = [[0, 0], [30, 0], [30, 30], [0, 30]]
    d = drawn.parse([{"kind": "yta", "type": "tomt", "points": ny, "ersatter": drawn.feature_id("residential", tomt)},
                     {"kind": "bort", "ersatter": drawn.feature_id("farmyard", gard)}], W)
    areas = drawn.apply_land(osm, d, {}, None)[0]
    assert [c for c, _ in areas] == ["residential"]
    assert abs(areas[0][1].area - 900) < 1e-6


def test_overtaget_falt_behaller_groda_och_block():
    falt = [(box(W.e0, W.n0, W.e0 + 200, W.n0 + 100), "B1", 4)]
    d = drawn.parse([{"kind": "yta", "type": "åker", "points": [[0, 0], [150, 0], [150, 100], [0, 100]],
                      "ersatter": "skifte:x", "grodkod": 4, "block": "B1"}], W)
    inner = box(W.e0 - 1000, W.n0 - 1000, W.e0 + 1000, W.n0 + 1000)
    out = drawn.apply_fields([], d, Polygon(), inner, 1.5)          # originalet är redan borttaget (load_fields)
    assert len(out) == 1 and out[0][1:] == ("B1", 4)
    assert drawn.apply_fields(falt, [], Polygon(), inner, 1.5) == falt


def test_kanter():
    bm.apply_edges(bm.clean_edges({"akerkant": 2, "vagkant": 3, "vagren": 6}))
    assert (bm.FIELD_GRASS, bm.ROAD_MARGIN, bm.VERGE_WIDTH) == (2, bm.FIELD_SHRINK + 3, 6)
    bm.apply_edges(bm.EDGE_DEFAULTS)
    assert (bm.FIELD_GRASS, bm.ROAD_MARGIN, bm.VERGE_WIDTH) == (0, 1.5, 4)
    with tempfile.TemporaryDirectory() as t:
        p = NS(dir=Path(t))
        assert bm.load_edges(p) == bm.EDGE_DEFAULTS
        (Path(t) / "kanter.json").write_text('{"vagkant": 2}')
        assert bm.load_edges(p) == {**bm.EDGE_DEFAULTS, "vagkant": 2.0}
    e = bm.clean_edges({"gras_mark": "högt", "gras_tomt": "x", "slaget": "-1", "akerren": None})
    assert (e["gras_mark"], e["gras_tomt"], e["slaget"], e["akerren"]) == ("högt", "klippt", 0.0, 2.0), e


def test_grashojd():
    d = drawn.parse([{"kind": "yta", "type": "gräshöjd", "grashojd": "högt", "points": [[0, 0], [10, 0], [10, 10]]},
                     {"kind": "yta", "type": "gräs", "grashojd": "klippt", "points": [[0, 0], [10, 0], [10, 10]]},
                     {"kind": "yta", "type": "gräs", "points": [[0, 0], [10, 0], [10, 10]]}], W)
    assert [k for _, k in drawn.grass_areas(d)] == ["högt", "klippt"]
    assert drawn.overrides(d) and all(layer == "grass01" for layer, _ in drawn.overrides(d))   # gräshöjd ändrar inte marken
    assert not drawn.no_tree_zone(d[:1]).area


def test_grasets_zoner():
    size, res = 256, 256
    with tempfile.TemporaryDirectory() as t:
        world = bm.World(NS(size=size, config={"center": {"lon": 15.0, "lat": 59.2}}, build=Path(t)))
        bm.apply_edges(bm.clean_edges({"gras_mark": "mellan", "slaget": 2, "vagren": 6, "akerren": 3}))
        try:
            e0, n0 = world.e0, world.n0
            road = ("länsväg", LineString([(e0 - 128, n0), (e0 + 128, n0)]))          # 7 m bred, öst–väst
            field = (box(e0 - 60, n0 + 40, e0 + 60, n0 + 100), "A", 4)
            tomt = box(e0 - 100, n0 - 100, e0 - 60, n0 - 60)
            hogt = box(e0 + 60, n0 - 100, e0 + 100, n0 - 60)
            labels = np.zeros((size, size), np.uint8)
            path = Path(t) / "fruits.gdm"
            veg = {}
            orig = bm.binfmt.paint_gdm
            bm.binfmt.paint_gdm = lambda p, r, v, *a, **k: veg.setdefault("v", v.copy())
            try:
                bm.paint_vegetation(path, [field], labels, [tomt], [road], world, res, grass_areas=[(hogt, "högt")])
            finally:
                bm.binfmt.paint_gdm = orig
            v = veg["v"]
            at = lambda x, y: int(v[res // 2 - y, res // 2 + x])
            herbs = {bm.fruit_value("decoFoliage", n) for n, _ in bm.VERGE + bm.VERGE_FLOWERS if n}
            assert at(0, 4) == bm.fruit_value("grass", 2)              # 3,5 m + 2 m slaget: kort
            assert at(0, 8) in herbs                                    # vägrenen ut till 9,5 m: örter
            assert at(-80, 20) == bm.fruit_value("grass", 3)            # öppen mark: mellan
            assert at(0, 37) in herbs                                   # åkerkanten: örter
            assert at(-80, -80) == 0                                    # tomten: klippt, bara marken
            assert at(80, -80) == bm.fruit_value("grass", 4)            # gräshöjd högt
        finally:
            bm.apply_edges(bm.EDGE_DEFAULTS)


def test_vagarnas_bredd():
    """En väg på 3 m blir 4 pixlar i marklagret (1 px/m): rent grus på 3 m, övergången utanför.
    Förut blev den 2 pixlar med Pillows linjer, alltså bara 1 m rent grus."""
    size = 256
    with tempfile.TemporaryDirectory() as t:
        world = bm.World(NS(size=size, config={"center": {"lon": 15.0, "lat": 59.2}}, build=Path(t)))
        bm.ROAD_STYLE["test 3 m"] = ("gravel01", 3.0)
        try:
            line = LineString([(world.e0, world.n0 - 100), (world.e0 + 2, world.n0 + 100)])
            lab = bm.paint_over(np.zeros((size, size), np.uint8), [("test 3 m", line)], world)
            assert (lab[size // 2] == bm.GROUND_NAMES.index("gravel01")).sum() == 4
        finally:
            del bm.ROAD_STYLE["test 3 m"]


def test_forhandsvisningen_malar_falten():
    size = 512
    with tempfile.TemporaryDirectory() as t:
        proj = NS(size=size, config={"center": {"lon": 15.0, "lat": 59.2}}, build=Path(t))
        world = bm.World(proj)
        pv = proj.build / "forhandsvisning"
        pv.mkdir()
        base = np.zeros((size, size), np.uint8)
        Image.fromarray(base).save(pv / "marklager_bas.png")
        Image.fromarray(base).save(pv / "marklager_utan_falt.png")
        Image.fromarray(np.full((size, size), 255, np.uint8)).save(pv / "gardsplaner.png")
        np.save(pv / "hojd_bas.npy", np.full((size // 2 + 1,) * 2, 30, np.float32))
        (pv / "kanter.json").write_text(json.dumps(bm.EDGE_DEFAULTS))
        (proj.build / "vagar.json").write_text(json.dumps([{"id": "v", "klass": "länsväg", "points": [[-200, 0], [200, 0]]}]))
        (proj.build / "falt_bas.json").write_text(json.dumps([
            {"id": "skifte:a", "block": "A", "kod": 4, "groda": "vete", "ha": 1, "poly": [[-100, 10], [-10, 10], [-10, 100], [-100, 100]]},
            {"id": "skifte:b", "block": "B", "kod": 4, "groda": "vete", "ha": 1, "poly": [[10, 10], [100, 10], [100, 100], [10, 100]]}]))
        p = forhandsvisning.Preview(proj, world)
        mud = bm.GROUND_NAMES.index("mudDark01")
        at = lambda x, y: int(np.array(Image.open(pv / "nu_index.png"))[size // 2 - y, size // 2 + x])
        p.compute([])
        assert at(-50, 50) == mud and at(50, 50) == mud
        p.compute([{"kind": "bort", "ersatter": "skifte:b"}])
        assert at(-50, 50) == mud and at(50, 50) != mud               # det borttagna fältet syns inte
        p.compute([], {"akerkant": 8})
        assert at(-50, 50) == mud and at(-96, 50) != mud             # bredare åkerkant
        p.compute([], {"vagkant": 20})
        assert at(-50, 15) != mud and at(-50, 50) == mud             # bredare gräs mot vägen


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)


def test_varje_ytskikt_blir_sitt_marklager():
    """Varje ytskikt för vägarna (drawings.ROAD_LAYER) målas med sitt eget marklager, också där vägen korsar
    en vanlig grusväg (gravel01 målas först, build_map.ROAD_LAYERS)."""
    from shapely.geometry import box as sq_box
    w = NS(e0=1000.0, n0=2000.0, size=400, half=200, square=lambda inset=0: sq_box(800 + inset, 1800 + inset,
                                                                                   1200 - inset, 2200 - inset))
    assert set(drawn.ROAD_LAYER.values()) == set(bm.ROAD_LAYERS) <= set(bm.GROUND_NAMES)
    assert all(t in drawn.ROAD_LAYER for t, _ in drawn.ROAD_PROFILES.values())
    items = [{"kind": "väg", "type": t, "width": 4, "points": [[-150, -150 + 30 * i], [150, -150 + 30 * i]]}
             for i, t in enumerate(drawn.ROAD_LAYER)]
    items.append({"kind": "väg", "type": "grusväg", "width": 4, "points": [[0, -180], [0, 180]]})
    style = dict(bm.ROAD_STYLE)
    _, roads, *_ = drawn.apply_land(([], [], [], [], [], []), drawn.parse(items, w), style)
    saved = dict(bm.ROAD_STYLE)
    bm.ROAD_STYLE.update(style)
    try:
        lab = bm.paint_over(np.zeros((400, 400), np.uint8), roads, w)
    finally:
        bm.ROAD_STYLE.clear()
        bm.ROAD_STYLE.update(saved)
    for i, layer in enumerate(drawn.ROAD_LAYER.values()):
        row = 200 - (-150 + 30 * i)                                  # y norrut, rad 0 överst
        assert lab[row, 100] == bm.GROUND_NAMES.index(layer), layer
        assert lab[row, 200] == bm.GROUND_NAMES.index(layer), layer   # korsningen: grusväg målas först
