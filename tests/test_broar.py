"""Broar där vägar korsar vatten (scripts/broar.py och water.build_water), med påhittad data.
Kör: python tests/test_broar.py"""
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
from shapely.geometry import Point, LineString, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import broar  # noqa: E402
import build_map as bm  # noqa: E402
import water  # noqa: E402

SIZE = 256


def world():
    return bm.World(NS(size=SIZE, config={"center": {"lon": 15.0, "lat": 59.2}}, build=Path(tempfile.mkdtemp())))


def scene(w):
    road = LineString([(w.e0 - 100, w.n0), (w.e0 + 100, w.n0)])                 # öst–väst genom mitten
    stream = LineString([(w.e0 + 30, w.n0 - 100), (w.e0 + 30, w.n0 + 100)])     # bäck nord–syd vid x = 30
    lake = box(w.e0 - 60, w.n0 - 50, w.e0 - 40, w.n0 + 50)                     # å som yta, 20 m bred
    return road, stream, lake


def test_korsningar():
    w = world()
    road, stream, lake = scene(w)
    found = broar.crossings([(5.0, road)], [("vattendrag", stream)], [lake])
    assert len(found) == 2, found
    by_x = sorted(found, key=lambda c: c["e"])
    yta, back = by_x
    assert abs(yta["e"] - (w.e0 - 50)) < 0.5 and abs(yta["span"] - 20) < 0.5 and yta["water"] == "vattenyta"
    assert abs(back["e"] - (w.e0 + 30)) < 0.5 and abs(back["angle"]) < 1
    assert 5 < back["span"] < 10                                   # rännans bredd för en bäck
    again = broar.crossings([(5.0, road)], [("vattendrag", stream)], [lake])
    assert [c["id"] for c in again] == [c["id"] for c in found]    # samma id varje gång


def test_sicksack_vid_vagen_blir_en_korsning():
    """Ett vattendrag som sicksackar över vägen, eller följer vägen en bit innan det går under den, ger en
    trumma, och röret når från där vattnet kommer fram till vägkanten till där det lämnar den (annars fyller
    vägbanken glappet och diket når aldrig röret)."""
    import numpy as np
    w = world()
    road = LineString([(w.e0 - 100, w.n0), (w.e0 + 100, w.n0)])
    e, n = w.e0, w.n0
    zigzag = LineString([(e, n - 60), (e, n - 3), (e + 4, n + 1.5), (e - 2, n - 1.5), (e + 3, n + 3), (e + 1, n + 60)])
    # som på användarens karta: kommer söderifrån, korsar, följer vägen 18 m, korsar tillbaka och igen, norrut
    hug = LineString([(e - 10, n - 60), (e - 10, n - 2), (e - 6, n + 2), (e + 12, n + 2.5), (e + 14, n - 2),
                      (e + 17, n - 2), (e + 19, n + 3), (e + 19, n + 60)])
    for stream in (zigzag, hug):
        found = found_hug = broar.crossings([(5.0, road)], [("vattendrag", stream)], [])
        assert len(found) == 1, found
        b = broar.resolve(found, [{"x": found[0]["e"] - w.e0, "y": found[0]["n"] - w.n0, "typ": "trumma"}], w)[0]
        c, axis, half, _sin = broar._pipe_axis(b)
        for end in (c - axis * half, c + axis * half):                       # båda ändarna vid vattnet
            assert stream.distance(Point(*end)) < 1.0 and road.distance(Point(*end)) > 2.5, (end - c, half)
        for m in broar.mouths(b):                                             # dikena når fram till ändarna
            assert any(m.distance(Point(*end)) < 1.0 for end in (c - axis * half, c + axis * half)), m
    twice = LineString([(e - 30, n - 50), (e - 30, n + 10), (e + 30, n + 10), (e + 30, n - 50)])
    assert len(broar.crossings([(5.0, road)], [("vattendrag", twice)], [])) == 2     # 60 m isär: två
    # Kartdatan delar bäcken vid vägen: två linjer som möts (1 m glapp) mitt i sicksacken. En trumma ändå.
    split_a = LineString([(e - 10, n - 60), (e - 10, n - 2), (e - 6, n + 2), (e + 4, n + 2.3)])
    split_b = LineString([(e + 4.8, n + 2.4), (e + 12, n + 2.5), (e + 14, n - 2), (e + 17, n - 2), (e + 19, n + 3),
                          (e + 19, n + 60)])
    parts = broar.crossings([(5.0, road)], [("vattendrag", split_a), ("vattendrag", split_b)], [])
    assert len(parts) == 1 and abs(parts[0]["ror"] - found_hug[0]["ror"]) < 1.0, parts
    # Hela kedjan för hug-fallet: vattnet når fram till rörets båda ändar, och vägen täcker röret
    size = SIZE // 2 + 1
    game = np.full((size, size), 30.0, np.float32)
    found = broar.crossings([(5.0, road)], [("vattendrag", hug)], [])
    tr = broar.culverts(found, [{"x": found[0]["e"] - e, "y": found[0]["n"] - n, "typ": "trumma"}], w)
    plan = broar.culvert_plan(game, w, tr)
    meshes = water.build_water(game, w, [], [("vattendrag", hug)], [(5.0, road)], mouths=broar.mouths(tr[0]),
                               levels=plan, closed=[broar.body(tr[0])])
    c, axis, half, _sin = broar._pipe_axis(tr[0])
    verts = np.array([p[:2] for _nm, vv, _f in meshes for p in vv])
    for end in (c - axis * half, c + axis * half):
        assert np.hypot(*(verts - end).T).min() < 2.0, end - c         # vattenremsan fram till röret
    broar.culvert_water(tr, meshes, game, w)
    broar.culvert_road(game, w, tr)
    D = tr[0]["diameter"]
    for k in np.linspace(-0.8, 0.8, 9):                                  # vägen täcker röret längs hela vägen
        q = c + axis * half * k
        if road.distance(Point(*q)) < 2.5:
            assert float(water._sample(game, w, *q)) >= tr[0]["z"] + D / 2 + broar.PIPE_COVER - 0.15, k


def test_installningar():
    w = world()
    road, stream, lake = scene(w)
    found = broar.crossings([(5.0, road)], [("vattendrag", stream)], [lake])
    items = broar.resolve(found, [{"x": 31, "y": 2, "typ": "trumma"},
                                  {"x": -50, "y": 0, "variant": "tra", "langd": 30, "skift": 3}], w)
    by_x = sorted(items, key=lambda b: b["e"])
    assert by_x[1]["typ"] == "trumma"                              # närmaste korsningen får inställningen
    assert by_x[0]["variant"] == "tra" and by_x[0]["langd"] == 30 and abs(by_x[0]["e"] - (w.e0 - 47)) < 0.01
    assert by_x[0]["bredd"] == 6.0                                 # vägens bredd + 1 m
    assert [b["typ"] for b in broar.bridges(found, [{"x": 200, "y": 200, "typ": "trumma"}], w)] == ["bro", "bro"]


def test_vattnet_gar_under_bron():
    w = world()
    road, stream, _ = scene(w)
    n = SIZE // 2 + 1
    at = lambda g, x, y: float(water._sample(g, w, w.e0 + x, w.n0 + y))
    flat = np.full((n, n), 30.0, np.float32)
    culvert = flat.copy()
    meshes = water.build_water(culvert, w, [], [("vattendrag", stream)], [(5.0, road)])
    assert at(culvert, 30, 0) == 30.0                              # trumma: ingen ränna under vägen
    bro = broar.bridges(broar.crossings([(5.0, road)], [("vattendrag", stream)], []), [], w)
    open_ = flat.copy()
    broar.deck_heights(open_, w, bro)
    broar.ramps(open_, w, bro)
    meshes_bro = water.build_water(open_, w, [], [("vattendrag", stream)], [(5.0, road)],
                                   bridges=[broar.opening(b) for b in bro])
    assert at(open_, 30, 0) < 30.0                                 # bro: rännan fortsätter under vägen
    assert len(meshes_bro) < len(meshes)                           # vattnet är en remsa, inte två delar
    assert abs(bro[0]["h"] - (30 + water.WATER_ABOVE_BOTTOM + 0.8 + broar.DECK["betong"])) < 0.01
    assert at(open_, 30 - bro[0]["langd"] / 2 - 2, 0) > 30.5       # rampen upp mot däcket
    assert at(open_, 30 - bro[0]["langd"] / 2 - broar.RAMP - 4, 0) == 30.0   # och ned till terrängen


def test_trumma():
    w = world()
    road, stream, _ = scene(w)
    n = SIZE // 2 + 1
    at = lambda g, x, y: float(water._sample(g, w, w.e0 + x, w.n0 + y))
    found = broar.crossings([(5.0, road)], [("vattendrag", stream)], [])
    tr = broar.culverts(found, [{"x": 30, "y": 0, "typ": "trumma"}], w)
    assert len(tr) == 1 and tr[0]["variant"] == "betong" and abs(tr[0]["diameter"] - 0.7) < 0.01
    assert abs(abs(tr[0]["flow"]) - 90) < 1                          # röret längs bäcken
    plain, game = np.full((n, n), 30.0, np.float32), np.full((n, n), 30.0, np.float32)
    near = lambda ms: min(abs(p[1] - w.n0) for _nm, v, _f in ms for p in v)
    m0 = water.build_water(plain, w, [], [("vattendrag", stream)], [(5.0, road)])
    m1 = water.build_water(game, w, [], [("vattendrag", stream)], [(5.0, road)], mouths=broar.mouths(tr[0]))
    assert near(m0) >= 2.5 + water.ROAD_GAP - 0.01                   # utan mynningar: vattnet slutar före vägen
    assert abs(near(m1) - (2.5 + broar.MOUTH)) < 0.05                # med: fram till vägkanten
    assert at(game, 30, 0) == 30.0                                  # men inte under vägen
    ground = lambda e, nn: float(water._sample(game, w, e, nn))
    broar.culvert_water(tr, m1, game, w)
    D = tr[0]["diameter"]
    level = min(p[2] for _nm, vv, _f in m1 for p in vv if abs(p[1] - w.n0) < 4)
    assert abs(tr[0]["z"] - (level - broar.PIPE_FILL * D + D / 2)) < 0.05    # vattnet i rörets nedre del
    before = game.copy()
    broar.culvert_road(game, w, tr)
    assert abs(at(game, 30, 0) - tr[0]["h"]) < 0.1 and tr[0]["h"] >= tr[0]["z"] + D / 2 + broar.PIPE_COVER
    assert at(game, 30 + 40, 0) == 30.0                                          # vägen ned till terrängen
    assert at(game, 30, 6) == at(before, 30, 6)                                  # diket höjs inte
    parts = broar.mesh(tr[0], ground)
    assert {m for m, *_ in parts} == {"betong", "inne", "morker"}             # röret, insidan, mörkret längre in
    v = np.array(dict((m, vv) for m, vv, *_ in parts)["betong"])
    assert np.ptp(v[:, 1]) > 6 and np.ptp(v[:, 0]) < 1.1                       # längs bäcken, ut i diket
    assert v[:, 2].min() < level < v[:, 2].max()                                 # vattnet når in i röret
    for _m, verts, normals, _uv, tris in parts:
        vv = np.array(verts)
        for a, bb, c in tris[::7]:
            assert np.dot(np.cross(vv[bb] - vv[a], vv[c] - vv[a]), normals[a]) > 0
    big = broar.culverts(found, [{"x": 30, "y": 0, "typ": "trumma", "diameter": 3.0}], w)   # en stor trumma
    g3 = np.full((n, n), 30.0, np.float32)
    plan = broar.culvert_plan(g3, w, big)
    m3 = water.build_water(g3, w, [], [("vattendrag", stream)], [(5.0, road)], mouths=broar.mouths(big[0]), levels=plan)
    broar.culvert_water(big, m3, g3, w)
    broar.culvert_road(g3, w, big)
    assert abs(big[0]["z"] + 1.5 + broar.PIPE_COVER + broar._wall(big[0]) - 30) < 0.05    # under vägen, ingen bula
    assert at(g3, 30, 0) == 30.0 and at(g3, 30 + 20, 0) == 30.0
    lv = min(p[2] for _nm, vv, _f in m3 for p in vv if abs(p[1] - w.n0) < 5)
    assert abs(lv - (big[0]["z"] - 1.5 + broar.PIPE_FILL * 3)) < 0.05                    # vattnet sänkt till röret
    assert max(p[2] for _nm, vv, _f in m3 for p in vv if abs(p[1] - w.n0) > 60) > 29.8   # och vanligt längre bort
    plat = broar.culverts(found, [{"x": 30, "y": 0, "typ": "trumma", "variant": "plat", "diameter": 1.6}], w)[0]
    assert "plat" in {m for m, *_ in broar.mesh(plat, ground)} and plat["diameter"] == 1.6


def test_trummans_mynningar_ar_fria():
    """Höjdkartan har en punkt var 2:a meter: slutar röret strax utanför vägkanten kan sista punkten innanför
    mynningen ligga kvar på vägbankens höjd och täcka den. Röret når därför minst PIPE_CLEAR + D/2 ut, och
    marken strax innanför båda mynningarna ligger under rörets topp, var rutnätet än hamnar, medan vägen
    över röret har minst PIPE_COVER."""
    w = world()
    e, n = w.e0, w.n0
    road = LineString([(e - 100, n), (e + 100, n)])
    size = SIZE // 2 + 1
    for D in (0.6, 1.0, 2.0, 3.0):
        for dx in (0.0, 0.35, 0.7, 1.05, 1.4, 1.75):
            # snett över vägen (som vid x -289, y -572 på tysslinge), med terrängen 0,6 m över vägen bredvid
            stream = LineString([(e + 30 + dx - 65, n - 100), (e + 30 + dx + 65, n + 100)])
            game = np.full((size, size), 30.6, np.float32)
            ys = w.n0 + w.half - np.arange(size) * w.size / (size - 1)
            game[np.abs(ys - n) < 4.0, :] = 30.0                         # vägen i en skärning
            found = broar.crossings([(6.0, road)], [("vattendrag", stream)], [])
            tr = broar.culverts(found, [{"x": found[0]["e"] - e, "y": 0, "typ": "trumma", "diameter": D}], w)
            plan = broar.culvert_plan(game, w, tr)
            meshes = water.build_water(game, w, [], [("vattendrag", stream)], [(6.0, road)],
                                       mouths=broar.mouths(tr[0]), levels=plan, closed=[broar.body(tr[0])])
            broar.culvert_water(tr, meshes, game, w)
            broar.culvert_road(game, w, tr)
            b = tr[0]
            c, axis, half, sin = broar._pipe_axis(b)
            assert half - b["road"] / 2 / sin >= broar.PIPE_CLEAR + D / 2 - 0.01, (D, half)
            top = b["z"] + D / 2
            ground = lambda t: float(water._sample(game, w, *(c + axis * t)))
            for sgn, end in ((-1, b["ends"][0][0]), (1, b["ends"][0][1])):
                inside = max(ground(sgn * t) for t in np.arange(end - 1.0, end + 0.01, 0.25))
                assert inside < top, (D, dx, sgn, inside, top)
            edge = (b["road"] / 2 - 0.5) / sin
            cover = min(ground(t) for t in np.linspace(-edge, edge, 15)) - (top + broar._wall(b))
            assert cover >= broar.PIPE_COVER - 0.05, (D, dx, cover)


def test_modellen():
    w = world()
    road, stream, _ = scene(w)
    b = broar.bridges(broar.crossings([(5.0, road)], [("vattendrag", stream)], []), [], w)[0]
    b["h"] = 32.0
    parts = dict((m, (v, nn, uv, t)) for m, v, nn, uv, t in broar.mesh(b, lambda e, n: 30.0))
    assert set(parts) == {"betong", "stal"}
    top = max(p[2] for p in parts["betong"][0])
    assert abs(top - 32.0) < 1e-6                                  # däckets översida i däckshöjd
    assert min(p[2] for p in parts["betong"][0]) < 30.0           # landfästena ned i marken
    for verts, normals, _uv, tris in parts.values():               # trianglarna vänder utåt
        v = np.array(verts)
        for a, bb, c in tris[:12]:
            nrm = np.cross(v[bb] - v[a], v[c] - v[a])
            assert np.dot(nrm, normals[a]) > 0
    b2 = dict(b, racken="sten", variant="sten")
    assert {m for m, *_ in broar.mesh(b2)} == {"sten", "mur"}
    assert broar.mesh(dict(b, variant="modd")) == []
    root = ET.fromstring("<i3D><Files/><Materials><Material materialId='1'/></Materials><Shapes/><Scene/></i3D>")
    ids = iter(range(100, 200))
    broar.add_to_i3d(root, [b], [broar.mesh(b, lambda e, n: 30.0)], w, lambda: str(next(ids)), lambda f: "9")
    shapes = root.findall("Scene/TransformGroup/Shape")
    assert shapes and all(s.get("static") == "true" and s.get("collisionFilterGroup") for s in shapes)
    ed = broar.for_editor([b], [broar.mesh(b)], w)[0]
    assert abs(ed["x"] - 30) < 0.5 and ed["mesh"] and ed["typ"] == "bro"
    pl = broar.placements([dict(b, variant="modd", modell="$moddir$Bro/bro.xml")], w)
    assert pl[0]["position"][1] == 32.0 and pl[0]["filename"] == "$moddir$Bro/bro.xml"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
