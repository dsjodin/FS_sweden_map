"""Väglinjer på asfaltvägarna (vaglinjer.py), med påhittade vägar. Kör: python tests/test_vaglinjer.py"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
from shapely.geometry import LineString as L, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import drawings as dr  # noqa: E402
import vaglinjer as vl  # noqa: E402

W = NS(e0=0.0, n0=0.0, half=500.0, size=1000.0, square=lambda inset=0.0: box(-500 + inset, -500 + inset, 500 - inset, 500 - inset))
STYLE = {"länsväg": ("asphalt01", 7), "småväg": ("asphalt01", 5), "grusväg": ("gravel01", 3.5)}


def at(lines, y, x=None, tol=0.05):
    """Linjebitarna som ligger på y (och går förbi x om x anges)."""
    return [g for g in lines if all(abs(c[1] - y) < tol for c in g.coords)
            and (x is None or min(c[0] for c in g.coords) <= x <= max(c[0] for c in g.coords))]


def test_forval():
    assert vl.default_kind("asphalt01", 7) == "mitt och kant"
    assert vl.default_kind("asphaltCracks01", 6) == "mitt och kant"
    assert vl.default_kind("asphalt01", 5) == "inga"          # småväg
    assert vl.default_kind("gravel01", 8) == "inga"
    assert vl.lines([("småväg", L([(0, 0), (100, 0)])), ("grusväg", L([(0, 10), (100, 10)]))], STYLE, W) == []


def test_mitt_och_kant_pa_lansvag():
    lines = vl.lines([("länsväg", L([(-120, 0), (120, 0)]))], STYLE, W)
    kant = 3.5 - vl.EDGE_IN
    assert len(at(lines, kant)) == 1 and len(at(lines, -kant)) == 1
    assert abs(at(lines, kant)[0].length - 240) < 0.01
    mitt = at(lines, 0)
    assert len(mitt) == 20 and all(abs(g.length - vl.DASH) < 0.01 for g in mitt)   # 3 m streck var 12:e meter


def test_t_korsning_bryter_bara_kantlinjen_pa_den_sidan():
    """En väg som slutar vid länsvägens mitt bryter kantlinjen på sin sida, inte mittlinjen eller andra sidan."""
    lan = L([(-120, 0), (120, 0)])
    sido = L([(1.5, 0), (1.5, 80)])     # grusväg norrut från mittlinjen, mitt för ett av mittlinjens streck
    lines = vl.lines([("länsväg", lan), ("grusväg", sido)], STYLE, W)
    kant = 3.5 - vl.EDGE_IN
    assert at(lines, kant, 1.5) == [] and len(at(lines, kant)) == 2           # bruten där grusvägen ansluter
    assert len(at(lines, -kant)) == 1                                          # andra sidan hel
    assert at(lines, 0, 1.5) and abs(at(lines, 0, 1.5)[0].length - vl.DASH) < 0.01   # mittlinjens streck helt
    luckan = at(lines, kant)
    gap = max(g.coords[0][0] for g in luckan) - min(g.coords[-1][0] for g in luckan)
    assert abs(gap - (3.5 + 2 * vl.EDGE_GAP)) < 0.1


def test_korsande_vag_bryter_mittlinjen():
    lan = L([(-120, 0), (120, 0)])
    tvars = L([(1.5, -80), (1.5, 80)])
    lines = vl.lines([("länsväg", lan), ("grusväg", tvars)], STYLE, W)
    assert at(lines, 0, 1.5) == []
    # tvärvägen är grus och får inga egna linjer
    assert not [g for g in lines if abs(g.coords[0][0] - g.coords[-1][0]) < 1e-6 and g.length > 1]


def test_fortsattning_bryter_inte_linjerna():
    """Två bitar av samma väg (delad där en tredje ansluter) får hela kantlinjer på andra sidan."""
    a, b = L([(-120, 0), (0, 0)]), L([(0, 0), (120, 0)])
    lines = vl.lines([("länsväg", a), ("länsväg", b)], STYLE, W)
    kant = 3.5 - vl.EDGE_IN
    assert abs(sum(g.length for g in at(lines, kant)) - 240) < 0.05
    assert abs(sum(g.length for g in at(lines, -kant)) - 240) < 0.05


def test_inga_linjer_pa_bron():
    lines = vl.lines([("länsväg", L([(-120, 0), (120, 0)]))], STYLE, W, [box(-10, -6, 10, 6)])
    assert not [g for g in lines if g.intersects(box(-9.9, -5, 9.9, 5))]


def test_ritad_vag_med_eget_val():
    vl.KIND.clear()
    ritad = {"kind": "väg", "type": "asfaltväg", "width": 5, "linjer": "kant", "geom": L([(-100, 0), (100, 0)])}
    style = {}
    osm = dr.apply_land(([], [], [], [], [], []), [ritad], style)
    (cls, ln), = osm[1]
    assert cls == "ritad asfaltväg 5 m, linjer kant" and vl.kind_for(cls, *style[cls]) == "kant"
    lines = vl.lines(osm[1], style, W)
    assert len(lines) == 2 and not at(lines, 0)
    # utan "linjer": förvalet efter ytskikt och bredd
    utan = dr.apply_land(([], [], [], [], [], []), [{**ritad, "linjer": None, "width": 7}], style)[1]
    assert utan[0][0] == "ritad asfaltväg 7 m" and len(vl.lines(utan, style, W)) > 2


def test_sparfilen_har_samma_val():
    import typing
    import sparfiler
    assert typing.get_args(sparfiler.LineKind) == vl.KINDS


def test_remsor_och_i3d():
    game = np.zeros((501, 501), dtype=np.float32) + 10.0
    lines = vl.lines([("länsväg", L([(-50, 0), (50, 0)]))], STYLE, W)
    strips = vl.strips(lines, game, W, dr.sample)
    assert all(abs(z - 10.0 - vl.LIFT) < 1e-6 for s in strips for _, _, z in s)
    assert all(np.hypot(s[i + 1][0] - s[i][0], s[i + 1][1] - s[i][1]) <= vl.STEP + 1e-6 for s in strips for i in range(len(s) - 1))
    verts, tris = vl.quads(strips[0])
    assert abs(np.hypot(verts[0][0] - verts[1][0], verts[0][1] - verts[1][1]) - vl.LINE_WIDTH) < 1e-6
    root = ET.fromstring('<i3D><Materials><Material materialId="1"/></Materials><Shapes/><Scene/></i3D>')
    ids = iter(range(100, 10000))
    vl.add_to_i3d(root, strips, W, lambda: str(next(ids)))
    shapes = root.find("Scene").find("TransformGroup").findall("Shape")
    assert shapes and all(s.get("materialIds") == "2" and s.get("castsShadows") == "false" for s in shapes)
    assert "static" not in shapes[0].attrib                       # ingen kollision
    its = root.find("Shapes").find("IndexedTriangleSet")
    v = [list(map(float, e.get("p").split())) for e in its.find("Vertices")]
    for t in its.find("Triangles"):
        a, b, c = (v[int(i)] for i in t.get("vi").split())
        ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
        assert ny > 0                                             # uppåt i spelet, som vattnet
    assert vl.for_editor(strips, W)[0][0] == [round(strips[0][0][0], 2), round(strips[0][0][1], 2), round(strips[0][0][2], 2)]


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
