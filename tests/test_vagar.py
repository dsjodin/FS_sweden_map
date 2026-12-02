"""Vägarna från datan slås ihop till hela vägar mellan korsningarna (scripts/drawings.merge_roads), med påhittad
data. Kör: python tests/test_vagar.py"""
import sys
from pathlib import Path

from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import drawings as dr  # noqa: E402

L = LineString


def test_bitar_i_rad_blir_en_vag():
    roads = [("småväg", L([(0, 0), (10, 0)])), ("småväg", L([(10, 0), (20, 5)])), ("småväg", L([(20, 5), (30, 5)]))]
    out = dr.merge_roads(roads)
    assert len(out) == 1 and out[0][0] == "småväg"
    assert abs(out[0][1].length - sum(ln.length for _, ln in roads)) < 1e-6


def test_bit_at_fel_hall_vands():
    out = dr.merge_roads([("länsväg", L([(0, 0), (10, 0)])), ("länsväg", L([(20, 0), (10, 0)]))])
    assert len(out) == 1
    xs = sorted(c[0] for c in out[0][1].coords)
    assert xs[0] == 0 and xs[-1] == 20


def test_ändpunkter_som_nästan_möts():
    out = dr.merge_roads([("småväg", L([(0, 0), (10.02, 0)])), ("småväg", L([(10.0, 0.01), (20, 0)]))])
    assert len(out) == 1


def test_t_korsning_delar_vagen():
    roads = [("småväg", L([(0, 0), (10, 0)])), ("småväg", L([(10, 0), (20, 0)])), ("småväg", L([(10, 0), (10, 10)]))]
    assert len(dr.merge_roads(roads)) == 3


def test_klassbyte_slas_inte_ihop():
    out = dr.merge_roads([("länsväg", L([(0, 0), (10, 0)])), ("grusväg/brukningsväg", L([(10, 0), (20, 0)]))])
    assert sorted(c for c, _ in out) == ["grusväg/brukningsväg", "länsväg"]


def test_overtagen_bit_behaller_sitt_id():
    a, b, c = L([(0, 0), (10, 0)]), L([(10, 0), (20, 0)]), L([(20, 0), (30, 0)])
    keep = dr.feature_id("småväg", b)
    out = dr.merge_roads([("småväg", a), ("småväg", b), ("småväg", c)], {keep})
    assert len(out) == 3
    assert keep in {dr.feature_id(cls, ln) for cls, ln in out}


def test_ring_blir_sluten():
    roads = [("småväg", L([(0, 0), (10, 0)])), ("småväg", L([(10, 0), (10, 10)])), ("småväg", L([(10, 10), (0, 0)]))]
    out = dr.merge_roads(roads)
    assert len(out) == 1 and out[0][1].is_ring


def test_ensam_bit_och_ordning():
    roads = [("småväg", L([(100, 0), (110, 0)])), ("länsväg", L([(0, 0), (10, 0)])), ("länsväg", L([(10, 0), (20, 0)]))]
    out = dr.merge_roads(roads)
    assert [c for c, _ in out] == ["småväg", "länsväg"]
    assert out[0][1].equals(roads[0][1])


def test_ihopslagen_ersatter_alla_original():
    """En väg som slagits ihop i byggeditorn ("ersatter" och "ersatter_fler") tar bort alla original i bygget."""
    a, b, c = L([(0, 0), (10, 0)]), L([(20, 0), (30, 0)]), L([(0, 50), (30, 50)])
    ida, idb = dr.feature_id("småväg", a), dr.feature_id("småväg", b)
    ritad = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[0, 0], [30, 0]], "ersatter": ida, "ersatter_fler": [idb]}
    assert dr.replaced_ids([ritad, {"kind": "bort", "ersatter": "x"}]) == {ida, idb, "x"}
    osm = ([], [("småväg", a), ("småväg", b), ("småväg", c)], [], [], [], [])
    ritad_geom = {**ritad, "geom": L([(0, 0), (30, 0)])}
    out = dr.apply_land(osm, [ritad_geom], {})
    kvar = [cls for cls, _ in out[1]]
    assert kvar.count("småväg") == 1 and any(cls.startswith("ritad grusväg") for cls in kvar)


def test_ritad_vag_ersatter_vagar_pa_samma_stalle():
    """En ritad väg tar bort datans vägar som ligger på samma ställe även om "ersatter" pekar på ett id som inte
    finns längre (som på användarens karta: länsvägen delad i tre bitar, och en väg två gånger med olika klass).
    En väg som bara korsar den ritade vägen ligger kvar."""
    from types import SimpleNamespace as NS
    w = NS(e0=0.0, n0=0.0)
    raw = [("länsväg", L([(-302.8, -606.2), (-293.7, -582.9)])), ("länsväg", L([(-293.7, -582.9), (-289.8, -574.3)])),
           ("länsväg", L([(-289.8, -574.3), (-273.8, -538.2)])),
           ("gårdsväg/infart", L([(-273.8, -538.2), (-302.8, -606.2)])),            # samma väg baklänges
           ("småväg", L([(-320, -570), (-260, -580)]))]                            # korsar bara
    ritad = {"kind": "väg", "type": "grusväg", "width": 3.5, "ersatter": "finns-inte",
             "geom": L([(-302.8, -606.2), (-293.7, -582.9), (-293.3, -582.0), (-273.8, -538.2)])}
    osm = ([], raw, [], [], [], [])
    out = dr.apply_land(osm, [ritad], {})
    kvar = [c for c, _ in out[1]]
    assert kvar.count("länsväg") == 0 and "gårdsväg/infart" not in kvar and "småväg" in kvar, kvar
    assert sum(c.startswith("ritad grusväg") for c in kvar) == 1


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
