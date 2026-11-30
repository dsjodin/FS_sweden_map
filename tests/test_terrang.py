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


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
