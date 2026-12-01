"""Butiksbilderna i byggnadskatalogen (scripts/mod_katalog.scan), med påhittade byggnader.
Kör: python tests/test_katalog.py"""
import io
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mod_katalog as mk  # noqa: E402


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


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
