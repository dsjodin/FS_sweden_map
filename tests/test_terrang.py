"""Höjd på ritade ytor (drawings.terrain), med påhittad data. Kör: python tests/test_terrang.py"""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_map as bm  # noqa: E402
import drawings as drawn  # noqa: E402
import water  # noqa: E402

SIZE = 256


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


def test_dike_langs_vag_ar_sammanhangande():
    """Ett dike på 1,5 m längs en diagonal väg blir en ränna med hela djupet, inte gropar (höjdkartan har 2 m
    rutor), och vägbanan ligger kvar plan ut till kanten."""
    for verge in (0, 1, 3):
        w = world()
        n = SIZE // 2 + 1
        game = np.full((n, n), 30.0, np.float32)
        d = {"kind": "väg", "type": "grusväg", "width": 4, "points": [[-60, -50], [60, 40]],
             "dike": {"bredd": 1.5, "djup": 0.5}, "vagren": {"bredd": verge, "typ": "gräs"}}
        ds = drawn.parse([d], w)
        drawn.roadbed(game, w, ds)
        mid, floor, outer = drawn.ditch_profile(ds[0])
        assert mid - outer >= 2 + 1 - 1e-9 and mid - 0.75 >= 2 + verge      # utanför vägen och vägrenen
        at = lambda x, y: float(water._sample(game, w, w.e0 + x, w.n0 + y))   # noqa: E731
        dirn = np.array([120.0, 90.0]) / 150                                  # vägens riktning
        nrm = np.array([-dirn[1], dirn[0]])
        for s in np.arange(-40, 40, 0.7):                                      # tvärsnitt längs vägen
            c = np.array([0.0, -5.0]) + s * dirn                               # vägens mitt ligger i (0, -5)
            for side in (1, -1):
                bottom = min(at(*(c + side * k * nrm)) for k in np.arange(mid - floor, mid + floor + 0.01, 0.25))
                assert bottom < 29.55, f"diket för grunt vid {s:.1f} m ({30 - bottom:.2f} m)"
                assert min(at(*(c + side * k * nrm)) for k in np.arange(0, 2.01, 0.25)) > 29.98, "vägbanan sänkt"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
