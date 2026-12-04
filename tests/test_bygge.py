"""Hela bygget (build_map.build) på en påhittad karta på 2048 m: höjdmodell, OSM-data och skiften
skrivs i en tillfällig mapp, och bygget ska ge en komplett modd. Ingen riktig kartdata behövs.

Kartan: en länsväg i öst-västlig riktning genom mitten, en grusväg norrut, en bäck som korsar
grusvägen (en bro eller trumma), en skog, en tomt och en gårdsplan med byggnader, ett ortnamn och fem
skiften (ett av dem betesmark, som inte blir fält).

Kör: python tests/test_bygge.py [mapp]    (med mapp sparas bygget där, annars i en tillfällig mapp)
"""
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import area  # noqa: E402
import build_map as bm  # noqa: E402
import landcover  # noqa: E402
import miljobyggnader  # noqa: E402
import modeller  # noqa: E402
import prefab_trees  # noqa: E402

NAME = "syntet"
SIZE = 2048
CENTER = {"lat": 59.26756, "lon": 15.01856}          # Tysslinge
to_wgs = Transformer.from_crs("EPSG:3006", "EPSG:4326", always_xy=True).transform
E0, N0 = area.to_sweref(CENTER["lon"], CENTER["lat"])

# Skiften: (x0, y0, x1, y1) i meter från kartans mitt (x österut, y norrut), block och grödkod.
SKIFTEN = [((-400, 50, -50, 450), "B1", 4),            # vete
           ((350, 50, 800, 450), "B1", 1),             # korn
           ((350, 550, 800, 950), "B2", 20),           # raps
           ((-400, -700, -50, -350), "B3", 3),         # havre
           ((0, -700, 200, -450), "B4", 52)]           # betesmark: blir inget fält
N_FIELDS = 4


def ll(x, y):
    lon, lat = to_wgs(E0 + x, N0 + y)
    return {"lat": lat, "lon": lon}


def way(i, pts, **tags):
    return {"type": "way", "id": i, "tags": tags, "geometry": [ll(x, y) for x, y in pts]}


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def write_map(root):
    """Skriv kartans indata under root (maps/, data/) och returnera projektet."""
    config = {"name": NAME, "title": "Syntet", "mod_name": "FS25_Syntet", "center": CENTER, "size_m": SIZE,
              "crs": "EPSG:3006", "description": "Påhittad karta för testerna"}
    (root / "maps" / NAME).mkdir(parents=True)
    (root / "maps" / NAME / "area.json").write_text(json.dumps(config), encoding="utf-8")
    project = area.MapProject(NAME, config, root)
    project.raw.mkdir(parents=True)
    elements = [
        way(1, [(-1100, 0), (1100, 0)], highway="secondary"),
        way(2, [(300, 0), (300, 1000)], highway="track"),
        way(3, [(-1100, 500), (-200, 520), (1100, 480)], waterway="stream"),
        way(4, rect(-900, 200, -500, 800), landuse="forest"),
        way(5, rect(500, -300, 650, -150), landuse="residential"),
        way(6, rect(560, -240, 580, -220), building="house"),
        way(7, rect(-200, -250, -100, -150), landuse="farmyard"),
        way(8, rect(-170, -220, -140, -200), building="barn"),
        {"type": "node", "id": 9, "tags": {"place": "hamlet", "name": "Syntetby"}, **ll(0, -200)},
    ]
    (project.raw / "osm.json").write_text(json.dumps({"elements": elements}), encoding="utf-8")
    # En egen modd (miljömodell) utan kryss för miljöbyggnad i byggeditorn, och en riktig modd i sparfilen.
    (root / "maps" / NAME / "byggnader.json").write_text(json.dumps([
        {"x": 600, "y": -600, "w": 8, "l": 10, "rot": 30, "file": "$moddir$FS25_Egen/lada/lada.xml",
         "mod": "FS25_Egen"}]), encoding="utf-8")
    (root / "maps" / NAME / "placeringar.json").write_text(json.dumps([
        {"filename": "$moddir$FS25_Riktig/silo/silo.xml", "position": [-600, 45, 600], "rotation": [0, 0, 0],
         "mod": "FS25_Riktig"},
        {"filename": "$moddir$FS25_Egen/lada/lada.xml", "position": [-650, 45, 650], "rotation": [0, 90, 0],
         "mod": "FS25_Egen"}]), encoding="utf-8")
    features = [{"type": "Feature", "properties": {"blockid": block, "grdkod_mar": code},
                 "geometry": {"type": "Polygon", "coordinates": [[[E0 + x, N0 + y] for x, y in rect(*r)]]}}
                for r, block, code in SKIFTEN]
    (project.raw / "jbv_skiften.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}),
                                                     encoding="utf-8")
    # Höjdmodell: svag lutning mot öster och mjuka kullar, 2 m per pixel med 200 m marginal.
    res, half = 2.0, SIZE / 2 + 200
    n = int(2 * half / res)
    xs = (np.arange(n) + 0.5) * res - half
    x, y = np.meshgrid(xs, -xs)
    dtm = (40 + 0.004 * x + 3 * np.sin(x / 150) * np.cos(y / 210)).astype(np.float32)
    path = project.lm / "hojd" / "dtm_area.tif"
    path.parent.mkdir(parents=True)
    with rasterio.open(path, "w", driver="GTiff", width=n, height=n, count=1, dtype="float32", crs="EPSG:3006",
                       transform=from_origin(E0 - half, N0 + half, res, res), nodata=-9999) as dst:
        dst.write(dtm, 1)
    return project


# Lokala data (Topografi 10, moddar, spelets byggnader) ska inte påverka testet.
ISOLATE = [(landcover, "TOPO_DIR"), (prefab_trees, "MODS"), (miljobyggnader, "GAME_EXPORT")]


def write_mods(mods):
    """Den egna modden FS25_Egen (markerad som egen) i mods. FS25_Riktig finns inte: den blir ett beroende."""
    mods.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(mods / "FS25_Egen.zip", "w") as z:
        z.writestr("modDesc.xml", "<modDesc/>")
        z.writestr("lada/lada.xml", "<placeable><base><filename>lada/lada.i3d</filename></base></placeable>")
        z.writestr("lada/lada.i3d", '<i3D><Files><File fileId="1" filename="$moddir$FS25_Egen/lada/vagg.dds"/>'
                                    '</Files><Shapes externalShapesFile="lada.i3d.shapes"/><Scene/></i3D>')
        z.writestr("lada/lada.i3d.shapes", b"former")
        z.writestr("lada/vagg.dds", b"dds")
    miljobyggnader.set_own("FS25_Egen", True)


def run(root):
    """Bygg den påhittade kartan under root. Returnerar projektet."""
    root = Path(root)
    project = write_map(root)
    empty = root / "tomt"
    empty.mkdir(exist_ok=True)
    saved = [getattr(m, a) for m, a in ISOLATE]
    saved_mods = modeller.MODS
    for m, a in ISOLATE:
        setattr(m, a, empty)
    modeller.MODS = root / "data" / "mods"
    try:
        write_mods(modeller.MODS)
        bm.build(project, NS(floor=10.0))
    finally:
        for (m, a), v in zip(ISOLATE, saved):
            setattr(m, a, v)
        modeller.MODS = saved_mods
    return project


def test_hela_bygget():
    with tempfile.TemporaryDirectory() as tmp:
        check(run(tmp))


def check(project):
    out = project.build
    zip_path = out / "FS25_Syntet.zip"
    assert zip_path.exists()
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        for f in ("modDesc.xml", "maps/syntet.i3d", "maps/map.xml", "maps/fields.xml", "maps/farmlands.xml",
                  "maps/placeables.xml", "maps/data/map_dem.png", "maps/data/densityMap_ground.gdm",
                  "maps/data/infoLayer_farmland.grle", "maps/overview.png"):
            assert f in names, f"{f} saknas i modden"
        fields = ET.fromstring(z.read("maps/fields.xml"))
        placeables = z.read("maps/placeables.xml").decode("utf-8")
        i3d = z.read("maps/syntet.i3d").decode("utf-8")
        z_moddesc = z.read("modDesc.xml")
        lada_i3d = z.read("maps/miljo/FS25_Egen/lada/lada.i3d").decode("iso-8859-1")
    assert len(fields.findall(".//field")) == N_FIELDS, ET.tostring(fields)[:500]
    assert "grainMill.xml" in placeables, "ingen spannmålsmottagning längs länsvägen"
    assert "farmBuilding" in placeables and "farmShed" in placeables, "startgårdens byggnader saknas"
    assert "<TerrainTransformGroup" in i3d
    # Den egna modden ligger i kartan och är inget beroende, den riktiga är ett beroende.
    deps = ET.fromstring(z_moddesc).findall(".//dependency")
    assert [d.text for d in deps] == ["FS25_Riktig"], [d.text for d in deps]
    assert "FS25_Riktig/silo/silo.xml" in placeables and "FS25_Egen" not in placeables
    assert i3d.count('name="lada"') == 2, "den egna modellen ska ligga två gånger i kartans i3d"
    for f in ("maps/miljo/FS25_Egen/lada/lada.i3d", "maps/miljo/FS25_Egen/lada/lada.i3d.shapes",
              "maps/miljo/FS25_Egen/lada/vagg.dds"):
        assert f in names, f
    assert 'filename="vagg.dds"' in lada_i3d, "sökvägen till modden själv ska bli relativ"
    # Underlaget till byggeditorn
    for f in ("falt.json", "falt_bas.json", "vagar.json", "vatten.json", "platser.json", "broar.json",
              "marklager.png", "markomraden.png", "trad_placerade.json"):
        assert (out / f).exists(), f
    for f in ("hojd.npy", "hojd_bas.npy", "marklager_bas.png", "marklager_utan_falt.png", "kanter.json"):
        assert (out / "forhandsvisning" / f).exists(), f
    falt = json.loads((out / "falt.json").read_text(encoding="utf-8"))
    assert len(falt) == N_FIELDS
    broar = json.loads((out / "broar.json").read_text(encoding="utf-8"))
    assert len(broar) == 1 and broar[0]["typ"] in ("bro", "trumma"), broar   # bäcken under grusvägen
    trees = json.loads((out / "trad_placerade.json").read_text(encoding="utf-8"))
    assert trees["skog"], "inga träd i skogen"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        target = Path(sys.argv[1])
        target.mkdir(parents=True, exist_ok=True)
        check(run(target))
    else:
        test_hela_bygget()
    print("bygge: ok")
