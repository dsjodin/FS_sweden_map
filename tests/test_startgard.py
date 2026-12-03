"""Startgårdens plats (scripts/fs25_objects.farm_site): omgångarna när det är trångt runt startpunkten.
Kör: python tests/test_startgard.py"""
import sys
from pathlib import Path

from shapely.geometry import GeometryCollection, Point, box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fs25_objects as obj  # noqa: E402

INNER = box(0, 0, 4000, 4000)
START = Point(2000, 2000)
EMPTY = GeometryCollection()


def test_ledig_mark_nara_startpunkten():
    site = obj.farm_site(START, [], EMPTY, INNER, box(0, 0, 1000, 1000))
    assert site.round == 1 and START.distance(Point(site.e, site.n)) < 1


def test_skog_runt_startpunkten_ger_plats_i_skog():
    forest = box(1000, 1000, 3000, 3000)                 # all mark inom ±800 m är skog
    site = obj.farm_site(START, [], EMPTY, INNER, forest)
    assert site.round == 2 and START.distance(Point(site.e, site.n)) < 1


def test_falt_runt_startpunkten_ger_narmaste_lediga_plats():
    fields = box(1000, 1000, 3000, 3000)                 # fält spärrar alltid, även i omgång 3
    site = obj.farm_site(START, [], fields, INNER, EMPTY)
    assert site.round == 3
    assert not site.box.intersects(fields) and INNER.contains(site.box)
    assert START.distance(Point(site.e, site.n)) < 1100  # närmast först: strax utanför fälten


def test_ingen_ledig_plats():
    assert obj.farm_site(START, [], INNER.buffer(10), INNER, EMPTY) is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
