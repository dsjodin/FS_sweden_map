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
import klimat  # noqa: E402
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
    # Två byggnader ur samma modd: en med kryss för miljöbyggnad (läggs in i kartan) och en utan (vanlig
    # byggnad). Och en ur en annan modd med kryss: bara den utan kryss gör FS25_Lador till ett beroende.
    lada = "$moddir$FS25_Lador/lada/lada.xml"
    (root / "maps" / NAME / "byggnader.json").write_text(json.dumps([
        {"x": 600, "y": -600, "w": 8, "l": 10, "rot": 30, "file": lada, "mod": "FS25_Lador", "miljo": True,
         "skala": [1.2, 1, 1]},
        {"x": 700, "y": -700, "w": 8, "l": 10, "rot": 0, "file": lada, "mod": "FS25_Lador"},
        {"x": -600, "y": -600, "w": 8, "l": 10, "rot": 0, "file": "$moddir$FS25_Egen/bod.xml", "mod": "FS25_Egen",
         "miljo": True}]), encoding="utf-8")
    # Ett staket (sektionen är hela ladan, 4 sektioner på 40 m) och en dekoration: fasta modeller, inga beroenden.
    (root / "maps" / NAME / "ritningar.json").write_text(json.dumps([
        {"kind": "staket", "modell": {"fil": lada, "matt": [10, 2, 0.2], "mitt": [0, 1, 0]}, "luta": True,
         "points": [[-300, -300], [-260, -300]]},
        {"kind": "dekoration", "modell": {"fil": "$moddir$FS25_Egen/bod.xml"}, "points": [[-250, -320]], "vridning": 45}]),
        encoding="utf-8")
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
ISOLATE = [(landcover, "TOPO_DIR"), (prefab_trees, "MODS"), (miljobyggnader, "GAME_EXPORT"), (klimat, "GAME")]


def write_mods(mods):
    """Moddarna för byggnaderna i write_map, i en undermapp till data/mods som katalogen också läser."""
    (mods / "egna").mkdir(parents=True, exist_ok=True)
    for name, xml, i3d in (("FS25_Lador", "lada/lada.xml", "lada/lada.i3d"), ("FS25_Egen", "bod.xml", "bod.i3d")):
        with zipfile.ZipFile(mods / "egna" / f"{name}.zip", "w") as z:
            z.writestr("modDesc.xml", "<modDesc/>")
            z.writestr(xml, f"<placeable><base><filename>{i3d}</filename></base></placeable>")
            z.writestr(i3d, '<i3D><Files><File fileId="1" filename="vagg.dds"/></Files>'
                            f'<Shapes externalShapesFile="{Path(i3d).name}.shapes"/><Scene/></i3D>')
            z.writestr(i3d + ".shapes", b"former")
            z.writestr(str(Path(i3d).parent / "vagg.dds").lstrip("./"), b"dds")


def run(root, mods=True, hojd=None, game=None):
    """Bygg den påhittade kartan under root, med hojd m mellan höjdkartans punkter (kanter.json) om den är
    given, och spelets klimatfiler i game (annars inga). Returnerar projektet."""
    root = Path(root)
    project = write_map(root)
    if hojd is not None:
        (project.dir / "kanter.json").write_text(json.dumps({"hojd_m_per_punkt": hojd}))
    empty = root / "tomt"
    empty.mkdir(exist_ok=True)
    saved = [getattr(m, a) for m, a in ISOLATE]
    saved_mods = modeller.MODS
    for m, a in ISOLATE:
        setattr(m, a, empty)
    if game is not None:
        klimat.GAME = Path(game)
    modeller.MODS = root / "data" / "mods"
    try:
        if mods:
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


def test_hela_bygget_med_1_m_mellan_hojdpunkterna():
    """Med 1 m (kanter.json) blir höjdkartan SIZE + 1 punkter i sida och terrängen unitsPerPixel 1."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        project = run(tmp, hojd=1)
        check(project)
        with zipfile.ZipFile(project.build / "FS25_Syntet.zip") as z:
            dem = Image.open(z.open("maps/data/map_dem.png"))
            i3d = z.read("maps/syntet.i3d").decode("utf-8")
        assert dem.size == (SIZE + 1, SIZE + 1), dem.size
        terrain = next(ET.fromstring(i3d).iter("TerrainTransformGroup"))
        assert terrain.get("unitsPerPixel") == "1"
        assert np.load(project.build / "forhandsvisning" / "hojd_bas.npy").shape == (SIZE + 1, SIZE + 1)


def test_hela_bygget_med_eget_klimat():
    """Med spelets klimatfil (här en liten i samma uppbyggnad) och SMHI:s värden (påhittade) får modden en egen
    environment.xml, och map.xml pekar på den. Utan klimatfilen pekar map.xml på spelets (test_hela_bygget)."""
    import test_klimat
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "spel"
        (game / "data/maps/mapEU/config").mkdir(parents=True)
        (game / "data/maps/mapEU/config/environment.xml").write_text(test_klimat.BASE_XML, encoding="utf-8")
        saved = klimat._cached
        klimat._cached = test_klimat.fake_fetch(*test_klimat.climate())
        try:
            project = run(tmp, game=game)
        finally:
            klimat._cached = saved
        with zipfile.ZipFile(project.build / "FS25_Syntet.zip") as z:
            map_xml = z.read("maps/map.xml").decode("utf-8")
            env = ET.fromstring(z.read("maps/config/environment.xml"))
    assert 'environment filename="maps/config/environment.xml"' in map_xml
    assert abs(float(env.find("latitude").text) - CENTER["lat"]) < 0.01


def test_miljobyggnad_utan_modd_stoppar_bygget():
    """En byggnad med kryss för miljöbyggnad vars modd saknas blir inget beroende: bygget stoppas med orsaken."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            run(tmp, mods=False)
            raise AssertionError("bygget gick igenom")
        except SystemExit as e:
            assert "FS25_Egen/bod.xml: modden FS25_Egen saknas" in str(e.code), e.code
            assert not (Path(tmp) / "build" / NAME / "FS25_Syntet.zip").exists()


def z_map_xml(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        return z.read("maps/map.xml").decode("utf-8")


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
        moddesc = z.read("modDesc.xml")
    assert len(fields.findall(".//field")) == N_FIELDS, ET.tostring(fields)[:500]
    assert "grainMill.xml" in placeables, "ingen spannmålsmottagning längs länsvägen"
    assert "farmBuilding" in placeables and "farmShed" in placeables, "startgårdens byggnader saknas"
    assert "<TerrainTransformGroup" in i3d
    if "maps/config/environment.xml" not in names:                 # utan spelets klimatfil: spelets klimat
        assert "$data/maps/mapUS/config/environment.xml" in z_map_xml(zip_path)
    # Miljöbyggnaderna ligger i kartan, och bara modden med en byggnad utan kryss är ett beroende.
    assert [d.text for d in ET.fromstring(moddesc).findall(".//dependency")] == ["FS25_Lador"]
    assert placeables.count("FS25_Lador/lada/lada.xml") == 1 and "FS25_Egen" not in placeables
    assert 'name="lada"' in i3d and 'name="bod"' in i3d
    group = next(g for g in ET.fromstring(i3d).iter("TransformGroup") if g.get("name") == "detaljer")
    assert len(group) == 5 and len(group.findall(".//ReferenceNode")) == 5        # staketets 4 sektioner, dekorationen
    for f in ("maps/miljo/FS25_Lador/lada/lada.i3d", "maps/miljo/FS25_Lador/lada/vagg.dds",
              "maps/miljo/FS25_Egen/bod.i3d", "maps/miljo/FS25_Egen/bod.i3d.shapes", "maps/miljo/FS25_Egen/vagg.dds"):
        assert f in names, f"{f} saknas i modden"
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
