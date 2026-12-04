"""Miljöbyggnader som fasta modeller i kartans i3d (scripts/miljobyggnader.py), med en påhittad modd.
Kör: python tests/test_miljobyggnader.py"""
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import farger  # noqa: E402
import miljobyggnader as mb  # noqa: E402
import modeller  # noqa: E402

I3D = """<i3D><Files>
  <File fileId="1" filename="textures/wall_diffuse.png"/>
  <File fileId="2" filename="../shared/roof.dds"/>
  <File fileId="3" filename="$data/shaders/buildingShader.xml"/>
  <File fileId="4" filename="textures/saknas.png"/>
</Files><Shapes externalShapesFile="hus.i3d.shapes"/><Scene/></i3D>"""


def test_modd_kopieras_in_och_skalas():
    with tempfile.TemporaryDirectory() as d:
        old = modeller.MODS
        modeller.MODS = Path(d) / "mods"
        try:
            modeller.MODS.mkdir()
            with zipfile.ZipFile(modeller.MODS / "FS25_Hus.zip", "w") as z:
                z.writestr("hus/hus.xml", "<placeable><base><filename>hus/hus.i3d</filename></base></placeable>")
                z.writestr("hus/hus.i3d", I3D)
                z.writestr("hus/hus.i3d.shapes", b"former")
                z.writestr("hus/textures/wall_diffuse.dds", b"dds")      # spelet har .dds där i3d skriver .png
                z.writestr("shared/roof.dds", b"tak")
            maps = Path(d) / "maps"
            item = {"filename": "$moddir$FS25_Hus/hus/hus.xml", "position": [10.0, 31.5, -20.0],
                    "rotation": [0.0, 45.0, 0.0], "skala": [1.2, 1.0, 0.8]}
            refs = mb.install(maps, [item, {"filename": "$moddir$FS25_Saknas/x.xml"}])
            assert refs == {"$moddir$FS25_Hus/hus/hus.xml": "miljo/FS25_Hus/hus/hus.i3d"}
            base = maps / "miljo" / "FS25_Hus"
            for f in ("hus/hus.i3d", "hus/hus.i3d.shapes", "hus/textures/wall_diffuse.dds", "shared/roof.dds"):
                assert (base / f).exists(), f
            root = ET.fromstring("<i3D><Files><File fileId='1' filename='x.dds'/></Files><Scene/></i3D>")
            ids = iter(range(100, 200))
            files = {}

            def add_file(f):
                files.setdefault(f, str(len(files) + 2))
                return files[f]
            mb.add_to_i3d(root, [item], refs, None, lambda: str(next(ids)), add_file)
            node = root.find("Scene/TransformGroup/ReferenceNode")
            assert node.get("scale") == "1.2 1 0.8" and node.get("rotation") == "0 45 0"
            assert node.get("translation") == "10.00 31.500 -20.00"
            assert files == {"miljo/FS25_Hus/hus/hus.i3d": node.get("referenceId")}
        finally:
            modeller.MODS = old


def test_egna_moddar(tmp_path):
    assert mb.own_mods(tmp_path) == set()
    assert mb.set_own("FS25_Lada", True, tmp_path) == {"fs25_lada"}
    assert mb.set_own("FS25_Hus", True, tmp_path) == {"fs25_lada", "fs25_hus"}
    assert mb.set_own("fs25_lada", False, tmp_path) == {"fs25_hus"}
    own = mb.own_mods(tmp_path)
    assert mb.is_own({"filename": "$moddir$FS25_Hus/a.xml"}, own)                  # modden ur sökvägen
    assert mb.is_own({"filename": "x.xml", "mod": "fs25_HUS"}, own)
    assert not mb.is_own({"filename": "$moddir$FS25_Lada/a.xml", "mod": "FS25_Lada"}, own)
    assert not mb.is_own({"filename": "$data/placeables/a.xml"}, own)

def test_spelets_byggnad_pekar_pa_spelets_fil():
    with tempfile.TemporaryDirectory() as d:
        old = modeller.GAME
        modeller.GAME = Path(d) / "spel"
        try:
            x = modeller.GAME / "data/placeables/x/hus.xml"
            x.parent.mkdir(parents=True)
            x.write_text("<placeable><base><filename>$data/placeables/x/hus.i3d</filename></base></placeable>")
            refs = mb.install(Path(d) / "maps", [{"filename": "$data/placeables/x/hus.xml"}])
            assert refs == {"$data/placeables/x/hus.xml": "$data/placeables/x/hus.i3d"}
        finally:
            modeller.GAME = old


def test_omfargning_behaller_monstret():
    """Texturen får den valda färgen som medelfärg, och ljusa och mörka partier (brädor, fogar) blir kvar."""
    import io
    import numpy as np
    from PIL import Image
    a = np.zeros((64, 64, 3), np.uint8)
    a[:, :] = (150, 40, 30)                                  # falurött
    a[:, ::8] = (60, 15, 10)                                 # mörka springor
    out = farger.recolor(Image.fromarray(a), (230, 225, 210))
    o = np.asarray(out, dtype=float)
    assert abs(o[..., :3].mean(axis=(0, 1)) - (230, 225, 210)).max() < 8
    assert o[0, 0, :3].mean() < o[0, 1, :3].mean() - 40       # springan är fortfarande mörkare
    img = Image.open(io.BytesIO(farger.dds(out)))             # DDS:en går att läsa, med rätt storlek
    img.load()
    assert img.size == (64, 64) and abs(np.asarray(img.convert("RGB"), float).mean() - o[..., :3].mean()) < 2


def test_farger_i_i3d():
    root = ET.fromstring("""<i3D><Files><File fileId="1" filename="textures/boardh.dds"/></Files>
      <Materials><Material name="boardH" materialId="4"><Texture fileId="1"/></Material>
      <Material name="panel" materialId="5" diffuseColor="0.8 0.6 0.1 1"/>
      <Material name="glass" materialId="6" diffuseColor="0.1 0.1 0.1 0.3"/></Materials></i3D>""")
    from PIL import Image
    out = farger.apply(root, {"4": "#ffffff", "5": "#7f2a1d", "6": "nej"},
                       lambda fn: Image.new("RGB", (8, 8), (120, 30, 20)), farger.copy_name)
    assert [n for n, _ in out] == ["textures/boardh_ffffff.dds"]
    mats = {m.get("name"): m for m in root.iter("Material")}
    new = mats["boardH"].find("Texture").get("fileId")
    assert root.find(f"Files/File[@fileId='{new}']").get("filename") == "textures/boardh_ffffff.dds"
    r, g, b, a = (float(x) for x in mats["panel"].get("diffuseColor").split())
    assert abs(r - farger.srgb_to_linear(0x7f)) < 1e-3 and a == 1.0
    assert mats["glass"].get("diffuseColor") == "0.1 0.1 0.1 0.3"             # felaktig färg: orörd
    assert farger.key({"5": "#7f2a1d"}) == farger.key({"5": "#7F2A1D", "x": "fel"}) != farger.key({})


def test_fargad_variant_i_bygget():
    with tempfile.TemporaryDirectory() as d:
        old = modeller.MODS
        modeller.MODS = Path(d) / "mods"
        try:
            modeller.MODS.mkdir()
            import io
            from PIL import Image
            buf = io.BytesIO()
            Image.new("RGB", (16, 16), (150, 40, 30)).save(buf, "PNG")
            with zipfile.ZipFile(modeller.MODS / "FS25_Villa.zip", "w") as z:
                z.writestr("villa.i3d", '<i3D><Files><File fileId="1" filename="boardh.png"/></Files><Materials>'
                           '<Material name="boardH" materialId="4"><Texture fileId="1"/></Material></Materials>'
                           '<Shapes externalShapesFile="villa.i3d.shapes"/><Scene/></i3D>')
                z.writestr("villa.i3d.shapes", b"former")
                z.writestr("boardh.png", buf.getvalue())
            maps = Path(d) / "maps"
            plain = {"filename": "$moddir$FS25_Villa/villa.i3d"}
            white = {**plain, "farger": {"4": "#f0f0f0"}}
            refs = mb.install(maps, [plain, white])
            assert refs[mb.item_key(plain)] == "miljo/FS25_Villa/villa.i3d"
            variant = refs[mb.item_key(white)]
            assert variant.startswith("miljo/FS25_Villa/villa_f") and (maps / variant).exists()
            assert (maps / "miljo/FS25_Villa/boardh_f0f0f0.dds").exists()
            text = (maps / variant).read_text(encoding="iso-8859-1")
            assert "boardh_f0f0f0.dds" in text and "villa.i3d.shapes" in text
        finally:
            modeller.MODS = old


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
