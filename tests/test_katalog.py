"""Butiksbilderna i byggnadskatalogen (scripts/mod_katalog.scan), med påhittade byggnader.
Kör: python tests/test_katalog.py"""
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mod_katalog as mk  # noqa: E402
import modeller  # noqa: E402


def xml(image):
    img = f"<image>{image}</image>" if image else ""
    return f'<placeable type="x"><storeData><name>B</name><category>c</category>{img}</storeData></placeable>'.encode()


def test_varfor_bilden_saknas():
    png = io.BytesIO()
    Image.new("RGB", (8, 8)).save(png, "PNG")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("a/a.xml", xml("$data/a/store_a.png"))
        z.writestr("a/store_a.dds", png.getvalue())          # spelet har .dds där xml-filen skriver .png
        z.writestr("b/b.xml", xml(""))
        z.writestr("e/e.xml", xml("$data/store/store_empty.png"))
        z.writestr("c/c.xml", xml("$data/store/store_c.png"))
        z.writestr("d/d.xml", xml("d/store_d.png"))
        z.writestr("d/store_d.png", b"inte en bild")
    with tempfile.TemporaryDirectory() as d:
        mk.OUT = Path(d)
        (mk.OUT / "img").mkdir()
        items = []
        with zipfile.ZipFile(buf) as z:
            mk.scan(z, None, lambda n: "$" + n, items)
    got = {i["file"]: (i["thumb"], i["no_image"]) for i in items}
    assert got["a/a.xml"][0] and got["a/a.xml"][1] is None
    assert got["b/b.xml"] == (None, "ingen <image> i xml-filen")
    assert got["c/c.xml"][0] is None and got["c/c.xml"][1].endswith("finns inte i arkivet")
    assert got["e/e.xml"][0] is None and "store_empty" in got["e/e.xml"][1]
    assert got["d/d.xml"][0] is None and "kunde inte läsas" in got["d/d.xml"][1]


def test_kartans_spelbyggnader_till_saknas():
    """/api/saknas tar med spelets byggnader som kartan använder (modeller.map_game_files)."""
    with tempfile.TemporaryDirectory() as d:
        assert modeller.map_game_files(d) == []                       # inga filer
        (Path(d) / "start.json").write_text(json.dumps({"mottagning_byggnader": [
            {"file": "$data/placeables/shared/sellingStationGeneric/sellingStationGeneric.xml"}]}))
        (Path(d) / "byggnader.json").write_text(json.dumps([
            {"file": "$data/placeables/a/a.xml", "mod": None},
            {"file": "$moddir$Silo/silo.xml", "mod": "Silo"}]))
        (Path(d) / "placeringar.json").write_text(json.dumps([{"filename": "data/placeables/b/b.xml"}]))
        assert modeller.map_game_files(d) == ["$data/placeables/a/a.xml", "$data/placeables/b/b.xml",
                                              "$data/placeables/shared/sellingStationGeneric/sellingStationGeneric.xml"]
        (Path(d) / "byggnader.json").write_text("{trasig")
        assert len(modeller.map_game_files(d)) == 2
        (Path(d) / "fordon.xml").write_text('<vehicles><vehicle filename="data/vehicles/fendt/v700/v700.xml"/>'
                                            '<vehicle filename="$moddir$Mod/x.xml"/></vehicles>')
        (Path(d) / "fordon_andringar.json").write_text(json.dumps({"nya": [{"file": "data/vehicles/claas/c/c.xml"}]}))
        got = modeller.map_game_files(d)
        assert "$data/vehicles/fendt/v700/v700.xml" in got and "$data/vehicles/claas/c/c.xml" in got and len(got) == 4


def test_hjulen_till_saknas():
    """Hjulfilerna som maskinerna pekar på kommer med i /api/saknas (modeller.vehicle_wheel_files)."""
    vehicle = """<vehicle><base><filename>x.i3d</filename></base><wheels><wheelConfigurations>
      <wheelConfiguration name="a"><wheels>
        <wheel filename="$data/shared/wheels/tires/bkt/s/27x11R14.xml" isLeft="true" configId="jd"/>
      </wheels></wheelConfiguration>
      <wheelConfiguration name="b"><wheels><wheel filename="$data/shared/wheels/tires/annan/x.xml"/></wheels>
      </wheelConfiguration></wheelConfigurations></wheels></vehicle>"""
    with tempfile.TemporaryDirectory() as d:
        old = modeller.MODS, modeller.GAME
        modeller.MODS, modeller.GAME = Path(d) / "mods", Path(d) / "spel"
        try:
            modeller.MODS.mkdir()
            with zipfile.ZipFile(modeller.MODS / "FS25_Gator.zip", "w") as z:
                z.writestr("gator.xml", vehicle)
            (Path(d) / "fordon.xml").write_text('<vehicles><vehicle filename="$moddir$FS25_Gator/gator.xml"/></vehicles>')
            tire = "$data/shared/wheels/tires/bkt/s/27x11R14.xml"
            assert modeller.map_game_files(d) == [tire]                   # bara första konfigurationen
            w = modeller.GAME / tire[1:]
            w.parent.mkdir(parents=True)
            w.write_text('<wheel><default><tire filename="$data/shared/wheels/tires/bkt/s/tires.i3d"/></default>'
                         '<configurations><configuration id="jd"><outerRim><filename>$data/shared/wheels/rims/r.i3d'
                         '</filename></outerRim></configuration></configurations></wheel>')
            assert modeller.map_game_files(d) == sorted([tire, "$data/shared/wheels/rims/r.i3d",
                                                         "$data/shared/wheels/tires/bkt/s/tires.i3d"])
            assert modeller.vehicle_wheel_files("$moddir$FS25_Saknas/x.xml") == []
        finally:
            modeller.MODS, modeller.GAME = old


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
