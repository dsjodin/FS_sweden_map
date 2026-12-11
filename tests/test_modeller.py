"""Test av scripts/modeller.py utan riktiga FS25-filer: en påhittad modd med i3d-fil och texturer.
Avkodningen av .i3d.shapes (eget GPL-program, provas mot riktiga moddar) byts mot påhittade former.

Kör: python tests/test_modeller.py [UT.glb]
"""
import io
import json
import re
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import modeller  # noqa: E402

I3D = """<?xml version="1.0" encoding="iso-8859-1"?>
<i3D name="lada" version="1.6">
  <Files>
    <File fileId="1" filename="textures/vagg_diffuse.dds"/>
    <File fileId="2" filename="textures/vagg_normal.dds"/>
    <File fileId="3" filename="textures/lov_diffuse.png"/>
    <File fileId="4" filename="$data/shared/saknas_diffuse.png"/>
  </Files>
  <Materials>
    <Material name="vagg" materialId="10"><Texture fileId="1"/><Normalmap fileId="2"/></Material>
    <Material name="lov" materialId="11"><Texture fileId="3"/></Material>
    <Material name="tak" materialId="12" diffuseColor="0.2 0.2 0.2 1"/>
    <Material name="spel" materialId="13"><Texture fileId="4"/></Material>
  </Materials>
  <Shapes externalShapesFile="lada.i3d.shapes"/>
  <Scene>
    <TransformGroup name="lada" nodeId="1">
      <TransformGroup name="lod" lodDistance="0 80" nodeId="2">
        <Shape name="kropp_lod0" shapeId="1" materialIds="10, 12" translation="0 0 0" rotation="0 90 0" nodeId="3"/>
        <Shape name="kropp_lod1" shapeId="2" materialIds="10" nodeId="4"/>
      </TransformGroup>
      <Shape name="kollision" shapeId="3" materialIds="10" nonRenderable="true" nodeId="5"/>
      <Shape name="dold" shapeId="3" materialIds="10" visibility="false" nodeId="6"/>
      <TransformGroup name="trad" translation="10 0 0" scale="2 2 2" nodeId="7">
        <Shape name="lov" shapeId="4" materialIds="11" nodeId="8"/>
        <Shape name="spel" shapeId="4" materialIds="13" translation="0 5 0" nodeId="9"/>
      </TransformGroup>
    </TransformGroup>
  </Scene>
</i3D>"""
PLACEABLE = "<placeable><base><filename>modell/lada.i3d</filename><size width='10' length='20'/></base></placeable>"


def cube():
    p = np.array([[x, y, z] for x in (-5, 5) for y in (0, 6) for z in (-10, 10)], np.float32)
    idx = np.array([0, 1, 3, 0, 3, 2, 4, 6, 7, 4, 7, 5, 0, 4, 5, 0, 5, 1, 2, 3, 7, 2, 7, 6, 0, 2, 6, 0, 6, 4, 1, 5, 7, 1, 7, 3], np.uint32)
    return {"name": "kropp", "pos": p, "nrm": p / np.linalg.norm(p, axis=1, keepdims=True), "uv": (p[:, [0, 2]] / 10).astype(np.float32),
            "idx": idx, "parts": [[0, 24], [24, 12]]}


def plane():
    p = np.array([[-2, 0, 0], [2, 0, 0], [2, 4, 0], [-2, 4, 0]], np.float32)
    return {"name": "lov", "pos": p, "nrm": np.tile([0, 0, 1], (4, 1)).astype(np.float32),
            "uv": np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32), "idx": np.array([0, 1, 2, 0, 2, 3], np.uint32), "parts": []}


def glb_json(path):
    glb = Path(path).read_bytes()
    jl = struct.unpack("<I", glb[12:16])[0]
    return json.loads(glb[20:20 + jl])


def tex(img, fmt):
    b = io.BytesIO()
    img.save(b, fmt)
    return b.getvalue()


def main(out=None):
    tmp = Path(tempfile.mkdtemp())
    mods = tmp / "mods"
    mods.mkdir()
    leaf = Image.new("RGBA", (64, 64), (40, 120, 30, 255))
    leaf.paste((0, 0, 0, 0), (0, 0, 64, 20))                   # genomskinlig del: alphaMode MASK
    with zipfile.ZipFile(mods / "FS25_TestLada.zip", "w") as z:
        z.writestr("placeable/lada.xml", PLACEABLE)
        z.writestr("modell/lada.i3d", I3D)
        z.writestr("modell/lada.i3d.shapes", b"x")
        z.writestr("modell/textures/vagg_diffuse.dds", tex(Image.new("RGB", (1024, 1024), (150, 40, 30)), "DDS"))
        z.writestr("modell/textures/vagg_normal.dds", tex(Image.new("RGB", (64, 64), (128, 128, 255)), "DDS"))
        z.writestr("modell/textures/lov_diffuse.png", tex(leaf, "PNG"))
        z.writestr("modell/varianter.i3d", I3D.replace('<Scene>', '<Scene><TransformGroup name="v" visibility="false">')
                   .replace('</Scene>', '</TransformGroup></Scene>'))
        z.writestr("modell/kollisionsrot.i3d", I3D.replace('<Scene>', '<Scene><Shape name="rot" shapeId="3" materialIds="10" nonRenderable="true">')
                   .replace('</Scene>', '</Shape></Scene>').replace('<Shape name="kropp_lod1" shapeId="2" materialIds="10" nodeId="4"/>', '')
                   .replace('<Shape name="spel" shapeId="4" materialIds="13" translation="0 5 0" nodeId="9"/>', ''))
        z.writestr("modell/farger.i3d", I3D.replace(
            '<Material name="vagg" materialId="10"><Texture fileId="1"/><Normalmap fileId="2"/></Material>',
            '<Material name="vagg" materialId="10"><Texture fileId="1"/><CustomParameter name="colorScale" value="0.5 0.1 0.05 1"/></Material>')
            .replace('<Material name="tak" materialId="12" diffuseColor="0.2 0.2 0.2 1"/>',
                     '<Material name="tak" materialId="12"><CustomParameter name="colorMat0" value="0.2 0.3 0.4 7"/></Material>')
            .replace('<Material name="spel" materialId="13"><Texture fileId="4"/></Material>',
                     '<Material name="spel" materialId="13" materialTemplateName="fendtRod"/>'))
        z.writestr("modell/trasig.i3d", re.sub(r'shapeId="(\d)"', r'shapeId="9\1"', I3D))
        z.writestr("modell/sno.i3d", I3D.replace(                  # snö på taket: bara på vintern i spelet
            '<File fileId="4" filename="$data/shared/saknas_diffuse.png"/>',
            '<File fileId="4" filename="$data/shared/saknas_diffuse.png"/><File fileId="9" filename="$data/shaders/snowHeapShader.xml"/>')
            .replace('<Material name="lov" materialId="11"><Texture fileId="3"/></Material>',
                     '<Material name="sno" materialId="11" customShaderId="9"><Texture fileId="3"/></Material>'))
        mask = Image.new("RGBA", (32, 32), (0, 128, 200, 255))      # som spelets träd: utskärningen i R
        mask.paste((255, 128, 200, 255), (0, 10, 32, 32))
        z.writestr("modell/textures/lov_mask.dds", tex(mask, "DDS"))
        z.writestr("modell/textures/lov_rgb.png", tex(Image.new("RGB", (64, 64), (40, 120, 30)), "PNG"))
        z.writestr("modell/mask.i3d", I3D.replace('<File fileId="4" filename="$data/shared/saknas_diffuse.png"/>',
            '<File fileId="4" filename="$data/shared/saknas_diffuse.png"/><File fileId="5" filename="textures/lov_rgb.png"/>'
            '<File fileId="6" filename="textures/lov_mask.dds"/>').replace(
            '<Material name="lov" materialId="11"><Texture fileId="3"/></Material>',
            '<Material name="lov" materialId="11" customShaderVariation="SEASONAL"><Custommap name="mMaskMap" fileId="6"/>'
            '<Texture fileId="5"/></Material>'))
    modeller.MODS, modeller.OUT = mods, tmp / "ut"
    modeller.GAME = tmp / "spel"
    (modeller.GAME / "data/shared/detailLibrary").mkdir(parents=True)
    (modeller.GAME / "data/shared/detailLibrary/materialTemplates.xml").write_text(
        '<templates><template name="rod" colorScale="0.05 0.01 0.003"/><template name="fendtRod" parentTemplate="rod"/></templates>')
    modeller.decode_shapes = lambda data: (10, {1: cube(), 2: cube(), 3: cube(), 4: plane()}, [])
    rep = modeller.ensure("$moddir$FS25_TestLada/placeable/lada.xml")
    assert rep["ok"], rep
    assert rep["i3d"] == "$moddir$FS25_TestLada/modell/lada.i3d", rep["i3d"]
    assert rep["former"] == 3, rep                               # LOD1, kollision och dold delen hoppas över
    assert any("saknas_diffuse" in t for t in rep["saknade_texturer"]), rep
    glb = (modeller.OUT / rep["fil"]).read_bytes()
    magic, ver, total = struct.unpack("<III", glb[:12])
    assert magic == 0x46546C67 and ver == 2 and total == len(glb)
    jl = struct.unpack("<I", glb[12:16])[0]
    g = json.loads(glb[20:20 + jl])
    names = [n["name"] for n in g["nodes"]]
    assert names == ["kropp", "lov", "lov"], names
    m0 = np.array(g["nodes"][0]["matrix"]).reshape(4, 4).T     # rotation 90° kring Y: x -> -z
    assert np.allclose(m0[:3, :3] @ [1, 0, 0], [0, 0, -1], atol=1e-6), m0
    m1 = np.array(g["nodes"][2]["matrix"]).reshape(4, 4).T     # förälderns skala 2 och flytt 10 m
    assert np.allclose(m1[:3, 3], [10, 10, 0]), m1[:3, 3]
    assert [p.get("alphaMode") for p in g["materials"]].count("MASK") == 1
    assert g["images"][0]["mimeType"] == "image/jpeg" and len(g["meshes"][0]["primitives"]) == 2
    w, h = Image.open(io.BytesIO(glb[20 + jl + 8:][g["bufferViews"][g["images"][0]["bufferView"]]["byteOffset"]:][:g["bufferViews"][g["images"][0]["bufferView"]]["byteLength"]])).size
    assert max(w, h) == modeller.TEX_MAX, (w, h)
    spel = g["materials"][-1]                                   # material 13, texturen finns inte (spelets fil)
    assert spel["pbrMetallicRoughness"]["baseColorFactor"] == [0.7, 0.7, 0.7, 1.0], spel   # saknad textur: inte vitt
    need = (modeller.OUT / modeller.NEED).read_text(encoding="utf-8").split()
    assert need == ["$data/shared/saknas_diffuse.dds", "$data/shared/saknas_diffuse.png"], need
                                                                # .dds-filen kommer: .png-raden räknas som klar
    (modeller.GAME / "data/shared").mkdir(parents=True, exist_ok=True)
    (modeller.GAME / "data/shared/saknas_diffuse.dds").write_bytes(b"x")
    assert modeller.needed() == set(), modeller.needed()
    var = modeller.ensure("$moddir$FS25_TestLada/modell/varianter.i3d")    # bara dolda delar
    assert var["ok"] and var["varianter"] and var["former"] == 4, var        # alla dolda delar, men inte kollisionen
    rot = modeller.ensure("$moddir$FS25_TestLada/modell/kollisionsrot.i3d")  # synliga delar under en kollisionsrot
    assert rot["ok"] and not rot["varianter"] and rot["former"] == 2, rot
    trasig = modeller.ensure("$moddir$FS25_TestLada/modell/trasig.i3d")    # former som inte finns i .shapes
    assert not trasig["ok"] and "6 av 6 saknas" in trasig["fel"], trasig
    farg = modeller.ensure("$moddir$FS25_TestLada/modell/farger.i3d")       # shaderns färger
    fg = glb_json(modeller.OUT / farg["fil"])
    cols = [m["pbrMetallicRoughness"]["baseColorFactor"][:3] for m in fg["materials"]]
    assert [0.5, 0.1, 0.05] in cols, cols                       # colorScale, gånger texturen
    assert [0.2, 0.3, 0.4] in cols, cols                        # colorMat0
    assert [0.05, 0.01, 0.003] in cols, cols                    # mall via parentTemplate
    text = modeller.describe_materials("$moddir$FS25_TestLada/modell/farger.i3d")
    assert "parameter colorScale = 0.5 0.1 0.05 1" in text and "färg i 3D-vyn: textur × [0.5, 0.1, 0.05]" in text, text
    lada = modeller.describe_materials("$moddir$FS25_TestLada/modell/lada.i3d")   # texturernas format
    assert "lov_diffuse.png: 64×64, läses som RGBA, 31% genomskinligt" in lada, lada
    assert "vagg_diffuse.dds: DDS" in lada and "1024×1024" in lada, lada
    assert modeller.tree_ref("oak_stage04") == "$data/maps/trees/oak/oak_stage04.i3d"
    hdr = bytearray(148); hdr[:4] = b"DDS "; struct.pack_into("<I", hdr, 4, 124); struct.pack_into("<II", hdr, 12, 2, 2)   # spelets B4G4R4A4 (lövtexturer)
    hdr[84:88] = b"DX10"; struct.pack_into("<I", hdr, 128, 115)
    b4 = modeller.open_image(bytes(hdr) + np.array([[0xF0F0, 0x0F81], [0x0F81, 0x0F81]], "<u2").tobytes())
    assert b4.mode == "RGBA" and b4.getpixel((0, 0)) == (0, 255, 0, 255) and b4.getpixel((1, 1)) == (255, 136, 17, 0)
    edge = Image.new("RGBA", (8, 8), (0, 0, 0, 0))              # genomskinligt får grannens färg, alfan kvar
    edge.paste((40, 120, 30, 255), (0, 0, 4, 8))
    b = np.array(modeller.bleed(edge))
    assert tuple(b[3, 6]) == (40, 120, 30, 0), b[3, 6]
    sno = modeller.ensure("$moddir$FS25_TestLada/modell/sno.i3d")           # snön på taket hoppas över
    assert sno["ok"], sno
    assert sno["former"] == 2 and len(glb_json(modeller.OUT / sno["fil"])["nodes"]) == 2, sno   # tre utan snön: kropp, löv, spel
    assert "visas inte i 3D-vyn: snö" in modeller.describe_materials("$moddir$FS25_TestLada/modell/sno.i3d")
    lm = modeller.ensure("$moddir$FS25_TestLada/modell/mask.i3d")           # löv: alfa ur mMaskMap
    assert lm["ok"], lm
    assert [x.get("alphaMode") for x in glb_json(modeller.OUT / lm["fil"])["materials"]].count("MASK") == 1
    big = np.zeros((2048, 1024, 4), np.uint8); big[..., 3] = 255           # stor mask: skalas ned först, alfan finns kvar
    big[:300, :, 0] = 255; big[600:900, 200:800, 0] = 255

    class Big:
        def read(self, ref):
            return tex(Image.new("RGB", (2048, 4096), (40, 160, 30)) if "diffuse" in ref else Image.fromarray(big, "RGBA"), "PNG")
    t = modeller.Textures(Big(), "x/a.i3d", {1: "d_diffuse.png", 2: "m_mask.png"}).get(1, "diffuse", 2)
    assert t[2] and max(Image.open(io.BytesIO(t[0])).size) == modeller.TEX_MAX, t[1:]
    big[600:900, :, 1] = 255                                                # löv i G: lövträden tar både R och G
    one = (np.array(Image.open(io.BytesIO(modeller.Textures(Big(), "x/a.i3d", {1: "d_diffuse.png", 2: "m_mask.png"})
                                          .get(1, "diffuse", 2)[0])).getchannel("A")) > 128).mean()
    both = (np.array(Image.open(io.BytesIO(modeller.Textures(Big(), "x/a.i3d", {1: "d_diffuse.png", 2: "m_mask.png"})
                                           .get(1, "diffuse", 2, tree=True)[0])).getchannel("A")) > 128).mean()
    assert both > one + 0.04, (one, both)
    leafy = modeller.Textures(Big(), "x/a.i3d", {1: "d_diffuse.png", 2: "m_mask.png"}).get(1, "diffuse", 2, tree=True)
    assert Image.open(io.BytesIO(leafy[0])).size == (2048, 2048)          # lövträden: sommarhalvan, större textur
    assert any("löv (G)" in ln for ln in modeller.season_stats(Big(), "d_diffuse.png", "m_mask.png"))
    two = Image.new("RGB", (8, 16), (40, 160, 30)); two.paste((200, 120, 20), (0, 8, 8, 16))   # sommar över, höst under
    assert modeller.summer(two).size == (8, 8) and modeller.summer(two).getpixel((4, 4)) == (40, 160, 30)                                    # G täcker mer än R ensam
    mtext = modeller.describe_materials("$moddir$FS25_TestLada/modell/mask.i3d")
    assert "utskärning: R" in mtext, mtext
    again = modeller.ensure("$moddir$FS25_TestLada/placeable/lada.xml")     # ur cachen
    assert again["fil"] == rep["fil"]
    # Egna färger (farger.py): egen GLB-fil, väggens textur omfärgad och takets färg ändrad
    mats = {m["namn"]: m for m in modeller.material_list("$moddir$FS25_TestLada/placeable/lada.xml")}
    assert mats["tak"]["textur"] is None and mats["vagg"]["textur"] == "vagg_diffuse", mats
    assert mats["vagg"]["farg"] == "#96281e", mats["vagg"]                 # texturens medelfärg (150, 40, 30)
    order = list(modeller.material_list("$moddir$FS25_TestLada/placeable/lada.xml"))
    assert order[0]["namn"] == "vagg" and order[0]["andel"] > order[-1]["andel"] > 0, order   # störst yta först
    col = modeller.ensure("$moddir$FS25_TestLada/placeable/lada.xml", {"10": "#f0f0e6", "12": "#202020"})
    assert col["ok"] and col["fil"] != rep["fil"], col
    gc = glb_json(modeller.OUT / col["fil"])
    assert any(abs(m["pbrMetallicRoughness"]["baseColorFactor"][0] - 0.0144) < 1e-3 for m in gc["materials"]), gc["materials"]
    bin_ = (modeller.OUT / col["fil"]).read_bytes()
    view = gc["bufferViews"][gc["images"][0]["bufferView"]]
    start = 20 + struct.unpack("<I", bin_[12:16])[0] + 8 + view["byteOffset"]
    wall = Image.open(io.BytesIO(bin_[start:start + view["byteLength"]])).convert("RGB")
    assert min(wall.getpixel((5, 5))) > 200, wall.getpixel((5, 5))          # vit vägg i stället för röd
    # En ny version av modden med samma namn (uppladdad i byggeditorn): ny GLB-fil, den gamla tas bort
    import os
    zpath = mods / "FS25_TestLada.zip"
    st = zpath.stat()
    os.utime(zpath, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    ny = modeller.ensure("$moddir$FS25_TestLada/placeable/lada.xml")
    assert ny["ok"] and ny["fil"] != rep["fil"], ny
    assert not (modeller.OUT / rep["fil"]).exists() and not (modeller.OUT / col["fil"]).exists()
    assert rep["fil"][:-4] not in modeller.index() and ny["fil"][:-4] in modeller.index()
    zpath.rename(mods / "borta.bin")                                        # modden borttagen: ingen gammal modell
    gone = modeller.ensure("$moddir$FS25_TestLada/placeable/lada.xml")
    assert not gone["ok"] and "saknas" in gone["fel"], gone
    (mods / "borta.bin").rename(zpath)
    bad = modeller.ensure("$moddir$FS25_Saknas/a.xml")
    assert not bad["ok"] and "saknas" in bad["fel"], bad
    if out:
        Path(out).write_bytes(glb)
    print(f"modeller: ok ({rep['former']} former, {rep['texturer']} texturer, {rep['kb']} kB)")


def test_index_lases_bara_om_nar_filen_andras():
    """modeller.index() tolkar index.json en gång och läser om den först när filen ändras (byggeditorn frågar en
    gång per modell). Kopian som returneras kan ändras utan att det sparade ändras."""
    old = modeller.OUT
    modeller.OUT = Path(tempfile.mkdtemp())
    try:
        modeller.save_index({"a": {"fil": "a.glb"}})
        calls = []
        real = json.loads
        modeller.json.loads = lambda *a, **k: calls.append(1) or real(*a, **k)
        try:
            modeller._index_cache[:] = [None, None]
            first = modeller.index()
            first["b"] = {}                                           # ändrar bara kopian
            assert modeller.index() == {"a": {"fil": "a.glb"}} and len(calls) == 1
            (modeller.OUT / "index.json").write_text(json.dumps({"c": {}}), encoding="utf-8")
            assert modeller.index() == {"c": {}} and len(calls) == 2  # filen ändrades: läses om
            modeller.save_index({"d": {}})
            assert modeller.index() == {"d": {}} and len(calls) == 2  # det sparade gäller direkt
        finally:
            modeller.json.loads = real
    finally:
        modeller.OUT = old


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
