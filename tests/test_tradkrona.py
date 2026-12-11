"""Fri höjd under trädkronan (scripts/tradkrona.py), med ett påhittat träd: en stam och en krona med grenar från 1,6 m.
Kör: python -m pytest tests/test_tradkrona.py"""
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import drawings  # noqa: E402
import fs25_objects as obj  # noqa: E402
import modeller  # noqa: E402
import tradkrona  # noqa: E402

REF = "$data/maps/trees/oak/oak_stage04.i3d"
I3D = """<i3D name="oak_stage04" version="1.6"><Files>
<File fileId="1" filename="textures/oak_bark_diffuse.png"/><File fileId="2" filename="$data/shaders/treeBranchShader.xml"/></Files>
<Materials><Material name="bark" materialId="1" customShaderId="2"><Texture fileId="1"/></Material></Materials>
<Shapes externalShapesFile="oak_stage04.i3d.shapes"/>
<Scene><TransformGroup name="oak_stage04" lodDistance="0 60" nodeId="1">
  <Shape name="LOD0" shapeId="1" materialIds="1" static="true" collisionFilterGroup="0x1000" collisionFilterMask="0xff"
         splitType="3" splitMinU="0" density="0.7" nodeId="2">
    <Shape name="col" shapeId="3" nonRenderable="true" compoundChild="true" collisionFilterGroup="0x1000" nodeId="3"/>
  </Shape>
  <Shape name="LOD1" shapeId="2" materialIds="1" nodeId="4"/>
</TransformGroup></Scene>
<UserAttributes><UserAttribute nodeId="1"/></UserAttributes></i3D>"""


def ring(y, r, n=10, cx=0.0, cz=0.0):
    return [[cx + r * math.cos(2 * math.pi * i / n), y, cz + r * math.sin(2 * math.pi * i / n)] for i in range(n)]


def fake_tree():
    """Stammen (radie 0,3 m, 0–7 m) och en krona med grenar från 1,6 m ut till 3 m."""
    trunk = [p for y in np.arange(0, 7.01, 0.25) for p in ring(float(y), 0.3)]
    crown = [p for y in np.arange(1.6, 8.01, 0.4) for p in ring(float(y), 1.0 + 2.0 * math.sin(math.pi * (y - 1.6) / 6.4))]
    pos = np.array(trunk + crown, dtype=np.float32)
    uv = np.zeros((len(pos), 2), dtype=np.float32)
    uv[:, 0] = np.arctan2(pos[:, 2], pos[:, 0]) / (2 * math.pi)
    uv[:, 1] = pos[:, 1] / 2                     # barken: v följer höjden, 2 m per varv
    idx = np.array([i for k in range(0, len(pos) - 2, 3) for i in (k, k + 1, k + 2)], dtype=np.uint32)
    shape = {"name": "LOD0", "pos": pos, "nrm": np.tile([0, 1, 0], (len(pos), 1)).astype(np.float32), "uv": uv,
             "uv1": uv.copy(), "farg": np.ones((len(pos), 4), dtype=np.float32), "idx": idx, "parts": [[0, len(idx)]]}
    low = {**shape, "name": "LOD1", "uv1": None, "farg": None}
    col = {**shape, "name": "col"}
    return {1: shape, 2: low, 3: col}, len(trunk)


def scene_and_shapes():
    root = ET.fromstring(I3D)
    shapes, n_trunk = fake_tree()
    return root, shapes, n_trunk


def test_matningen_hittar_stammen_och_lagsta_gren():
    root, shapes, _ = scene_and_shapes()
    info = tradkrona.measure_scene(root.find("Scene"), shapes)
    assert abs(info["stam"] - 0.3) < 0.05
    assert abs(info["gren"] - 1.6) < 0.2
    assert info["hojd"] == pytest.approx(8.0, abs=0.05) and info["krona"] > 2.5
    assert abs(info["mitt"][0]) < 0.05 and abs(info["mitt"][1]) < 0.05


def test_lyftet_ar_kontinuerligt_och_lyfter_grenen_till_fri_hojd():
    y = np.array([-0.3, 0.0, 0.5, 1.5, 1.6, 3.0, 8.0])
    out = tradkrona.lift_y(y, 1.6, 4.5)
    assert out[0] == -0.3 and out[1] == 0.0                          # under marken och vid marken: som förut
    assert out[4] == pytest.approx(4.5)                               # lägsta gren hamnar på fri höjd
    assert out[5] - out[4] == pytest.approx(1.4) and out[6] - out[5] == pytest.approx(5.0)   # kronan behåller formen
    assert np.all(np.diff(out) > 0)                                   # inget byter ordning
    cut = 1.6 - tradkrona.SKARV
    a, b = tradkrona.lift_y(np.array([cut - 1e-6, cut + 1e-6]), 1.6, 4.5)
    assert abs(a - b) < 1e-4                                          # ingen glipa i skarven
    assert np.array_equal(tradkrona.lift_y(y, 5.0, 4.5), y)           # redan högre: oförändrat


def test_inga_grenar_under_fri_hojd_efter_lyftet():
    root, shapes, n_trunk = scene_and_shapes()
    scene = root.find("Scene")
    info = tradkrona.measure_scene(scene, shapes)
    _, new = tradkrona.apply(scene, shapes, info, 4.5, "nat")
    p = new[1]["pos"].astype(float)
    r = np.hypot(p[:, 0], p[:, 2])
    outside = r > info["stam"] * 1.5 + tradkrona.MARGINAL
    assert p[outside, 1].min() >= 4.5 - 0.05
    crown0, crown1 = shapes[1]["pos"][n_trunk:].astype(float), p[n_trunk:]
    assert np.allclose(crown1 - crown0, [0, 4.5 - info["gren"], 0], atol=1e-4)     # kronan flyttad, inte formad om
    assert np.allclose(new[2]["pos"][n_trunk:, 1], crown1[:, 1], atol=1e-4)          # LOD1 likadant
    again = tradkrona.measure_scene(scene, new)
    assert again["gren"] == pytest.approx(4.5, abs=0.1)


def test_barkens_uv_strecks_inte():
    root, shapes, n_trunk = scene_and_shapes()
    scene = root.find("Scene")
    info = tradkrona.measure_scene(scene, shapes)
    _, new = tradkrona.apply(scene, shapes, info, 4.5, "nat")
    p, uv = new[1]["pos"][:n_trunk].astype(float), new[1]["uv"][:n_trunk]
    low = p[:, 1] < 4.0
    assert np.allclose(uv[low, 1], p[low, 1] / 2, atol=0.02)          # fortfarande 2 m per varv
    assert np.array_equal(new[1]["uv1"], shapes[1]["uv1"])            # vindens kanal orörd


def test_tradfilen_har_bara_stammen_som_kollision():
    root, shapes, _ = scene_and_shapes()
    info = tradkrona.measure_scene(root.find("Scene"), shapes)
    files = tradkrona.build_files("oak_stage04", 4.5, root, shapes, info, REF, "nat")
    assert list(files) == ["oak_stage04_f045.i3d"]
    out = files["oak_stage04_f045.i3d"]
    assert out.find("Shapes").get("externalShapesFile") is None
    names = {f.get("filename") for f in out.iter("File")}
    assert "$data/maps/trees/oak/textures/oak_bark_diffuse.png" in names               # spelets textur
    assert "$data/shaders/treeBranchShader.xml" in names
    shapes_in_scene = list(out.find("Scene").iter("Shape"))
    coll = [s for s in shapes_in_scene if s.get("collisionFilterGroup")]
    assert [s.get("name") for s in coll] == ["stamkollision"]
    assert coll[0].get("nonRenderable") == "true" and coll[0].get("static") == "true"
    for s in shapes_in_scene:
        assert not any(a.startswith("split") for a in s.attrib)                         # går inte att fälla
    assert out.find(".//TransformGroup[@name='col']") is not None                       # spelets kollision: bara noden
    its = {i.get("shapeId"): i for i in out.find("Shapes")}
    assert len(its) == 3                                                                # LOD0, LOD1 och cylindern
    ids = [int(s.get("nodeId")) for s in out.find("Scene").iter() if s.get("nodeId")]
    assert len(ids) == len(set(ids))
    lod0 = next(i for i in out.find("Shapes") if i.get("name") == "LOD0")
    v = lod0.find("Vertices")
    assert v.get("normal") == v.get("uv0") == v.get("uv1") == v.get("color") == "true"
    assert {"p", "n", "t0", "t1", "c"} <= set(v[0].attrib)
    lod1 = next(i for i in out.find("Shapes") if i.get("name") == "LOD1").find("Vertices")
    assert lod1.get("uv1") is None and lod1.get("color") is None
    cyl = next(i for i in out.find("Shapes") if i.get("name") == "stamkollision")
    ys = [float(x.get("p").split()[1]) for x in cyl.find("Vertices")]
    rs = [math.hypot(float(x.get("p").split()[0]), float(x.get("p").split()[2])) for x in cyl.find("Vertices")]
    assert max(ys) == pytest.approx(6.0) and max(rs) == pytest.approx(info["stam"], abs=0.01)
    ET.fromstring(ET.tostring(out))                                                     # giltig XML


def test_reservlaget_stracker_spelets_trad():
    root, shapes, _ = scene_and_shapes()
    info = tradkrona.measure_scene(root.find("Scene"), shapes)
    files = tradkrona.build_files("oak_stage04", 4.5, root, shapes, info, REF, "strack")
    top, bild = files["oak_stage04_f045.i3d"], files["oak_stage04_f045_bild.i3d"]
    assert top.find("Files/File").get("filename") == "oak_stage04_f045_bild.i3d"
    assert top.find("Scene/ReferenceNode").get("referenceId") == "1"
    assert top.find("Scene/Shape").get("name") == "stamkollision"
    assert bild.find("Shapes").get("externalShapesFile") == "$data/maps/trees/oak/oak_stage04.i3d.shapes"
    wrap = bild.find("Scene/TransformGroup")
    assert wrap.get("name") == "kronlyft" and wrap.get("scale") == f"1 {tradkrona.STRACK_MAX:.4f} 1"
    assert not [s for s in bild.iter("Shape") if s.get("collisionFilterGroup") or s.get("splitType")]


def test_fri_hojd_avrundas_och_blir_en_egen_fil():
    assert tradkrona.round_free(4.3) == 4.5 and tradkrona.round_free(20) == tradkrona.MAX_FRI
    assert tradkrona.round_free(1) == tradkrona.MIN_FRI and tradkrona.round_free(0) is None
    assert tradkrona.round_free("x") is None and tradkrona.round_free(None) is None
    f = obj.tree_file("oak", "oak_stage04", 4.4)
    assert f == "trees/kronlyft/oak_stage04_f045.i3d"
    assert tradkrona.parse_file(f) == ("oak_stage04", 4.5)
    assert tradkrona.parse_file(obj.tree_file("beech", "beech_stage06_var01", 6)) == ("beech_stage06_var01", 6.0)
    assert obj.tree_file("oak", "oak_stage04") == REF and obj.tree_file("oak", "oak_stage04", 0) == REF
    assert obj.tree_file("spruce", "spruce_var01_stage03", 4.5).startswith(obj.PREFAB_DIR + "/spruce/")   # granar: aldrig
    assert tradkrona.parse_file(REF) is None


def test_ritningarna_far_kronlyft_filen():
    class World:
        e0, n0 = 1000.0, 2000.0
    from shapely.geometry import Point
    ds = [{"kind": "träd", "type": "oak_stage04", "art": "oak", "geom": Point(1, 2), "fri_hojd": 4.5},
          {"kind": "träd", "type": "oak_stage04", "art": "oak", "geom": Point(3, 4)}]
    out = drawings.trees(ds, obj.tree_file, World())
    assert out[0][3] == "trees/kronlyft/oak_stage04_f045.i3d" and out[1][3] == REF
    row = drawings.parse([{"kind": "trädrad", "type": "tiliaAmurensis_stage04", "art": "tiliaAmurensis",
                           "points": [[0, 0], [40, 0]], "avstand": 10, "fri_hojd": 5}], World())
    files = {t[3] for t in drawings.trees(row, obj.tree_file, World())}
    assert files == {"trees/kronlyft/tiliaAmurensis_stage04_f050.i3d"}


def test_install_faller_tillbaka_pa_spelets_trad(tmp_path, monkeypatch, capsys):
    def fake_build(stage, fri, maps_dir, lage=None):
        if stage == "oak_stage04":
            return obj.tree_file("oak", stage, fri), {"gren": 1.6}
        if stage == "betulaErmanii_stage04":
            return None, {"gren": 5.2}
        raise modeller.ModelError("spelets fil saknas")
    monkeypatch.setattr(tradkrona, "build", fake_build)
    trees = [(1, 2, "oak_stage04", obj.tree_file("oak", "oak_stage04", 4.5)),
             (3, 4, "oak_stage04", obj.tree_file("oak", "oak_stage04", 4.5), 30.0),
             (5, 6, "aspen_stage05", obj.tree_file("aspen", "aspen_stage05", 4.5)),
             (7, 8, "betulaErmanii_stage04", obj.tree_file("betulaErmanii", "betulaErmanii_stage04", 4.5)),
             (9, 9, "oak_stage02", obj.tree_file("oak", "oak_stage02"))]
    out, counts = tradkrona.install(tmp_path, trees)
    assert out[0][3] == "trees/kronlyft/oak_stage04_f045.i3d" and out[1][4] == 30.0
    assert out[2][3] == obj.tree_file("aspen", "aspen_stage05")
    assert out[3][3] == obj.tree_file("betulaErmanii", "betulaErmanii_stage04")
    assert out[4] == trees[4] and counts == {"oak_stage04": 2}
    said = capsys.readouterr().out
    assert "aspen_stage05 går inte att lyfta" in said and "redan grenarna på 5.2 m" in said


def test_bygget_skriver_tradfilen(tmp_path, monkeypatch):
    root, shapes, _ = scene_and_shapes()

    class Src:
        def __init__(self, ref):
            pass

        def read(self, ref):
            if ref.endswith(".i3d"):
                return I3D.encode()
            return b"shapes"
    monkeypatch.setattr(modeller, "Source", type("S", (Src,), {"join": staticmethod(modeller.Source.join)}))
    monkeypatch.setattr(modeller, "decode_shapes", lambda data: (9, shapes, []))
    monkeypatch.setattr(tradkrona, "CACHE", tmp_path / "tradkrona.json")
    path, info = tradkrona.build("oak_stage04", 4.5, tmp_path / "maps")
    assert path == "trees/kronlyft/oak_stage04_f045.i3d" and (tmp_path / "maps" / path).exists()
    assert tradkrona.cached()["oak_stage04"]["gren"] == info["gren"]
    written = ET.parse(tmp_path / "maps" / path).getroot()
    assert written.find("Scene/Shape[@name='stamkollision']") is not None
    data = tradkrona._cache()
    data["oak_stage04"]["gren"] = 5.0
    (tmp_path / "tradkrona.json").write_text(__import__("json").dumps(data))
    assert tradkrona.build("oak_stage04", 4.5, tmp_path / "maps")[0] is None          # grenarna sitter redan högre


def test_kronlyft_i_modellens_referens():
    assert modeller.split_lift(REF + "|kronlyft=4.5") == (REF, 4.5)
    assert modeller.split_lift(REF) == (REF, None)
    assert modeller.split_lift(REF + "|kronlyft=x") == (REF, None)


def test_3d_vyns_modell_ar_lyft_som_i_bygget(tmp_path, monkeypatch):
    shapes, _ = fake_tree()
    game = tmp_path / "spel"
    (game / "data/maps/trees/oak").mkdir(parents=True)
    (game / "data/maps/trees/oak/oak_stage04.i3d").write_text(I3D)
    (game / "data/maps/trees/oak/oak_stage04.i3d.shapes").write_bytes(b"x")
    monkeypatch.setattr(modeller, "GAME", game)
    monkeypatch.setattr(modeller, "decode_shapes", lambda data: (10, shapes, []))
    plain = modeller.convert(REF, tmp_path / "a.glb")
    lifted = modeller.convert(REF + "|kronlyft=4.5", tmp_path / "b.glb")
    assert plain["ok"] and lifted["ok"]
    grow = lifted["bbox"][1][1] - plain["bbox"][1][1]
    info = tradkrona.measure_scene(ET.fromstring(I3D).find("Scene"), shapes)
    assert grow == pytest.approx(4.5 - info["gren"], abs=0.01)
    assert lifted["bbox"][0][1] == pytest.approx(plain["bbox"][0][1])          # står kvar på marken


# Som spelets ek (tradkrona.py --info oak_stage04): stammen (typ 4) med kollisionen och löven (typ 5, generic-data)
# som barn, billboarden och en proxyMesh med grenar under.
I3D_EK = """<i3D name="oak_stage04" version="1.6"><Files>
<File fileId="1" filename="textures/oak_bark_diffuse.png"/><File fileId="2" filename="$data/shaders/treeTrunkShader.xml"/></Files>
<Materials><Material name="bark" materialId="1" customShaderId="2"><Texture fileId="1"/></Material></Materials>
<Shapes externalShapesFile="oak_stage04.i3d.shapes"/>
<Scene><TransformGroup name="oak_stage04" lodDistance="0 65" collision="false" nodeId="1">
  <Shape name="LOD0" shapeId="1" materialIds="1" static="true" density="0.41" collisionFilterGroup="0x830"
         collisionFilterMask="0xfe3ffb83" splitType="7" splitUvs="0 0 0.125 0.125 1" nodeId="2">
    <Shape name="LOD0Attachments" shapeId="2" materialIds="1" nodeId="3"/>
  </Shape>
  <Shape name="LOD1" shapeId="3" materialIds="1" nodeId="4"/>
  <Shape name="proxyMesh" shapeId="4" materialIds="1" clipDistance="66" nodeId="5">
    <Shape name="branches" shapeId="5" materialIds="1" nodeId="6"/>
  </Shape>
</TransformGroup></Scene></i3D>"""


def oak_shapes():
    """Stammen (radie 0,3 m) som typ 4, och löven som typ 5: kronan från 1,6 m och skott tätt kring stammen
    ända ner till 0,55 m (som linden), med generic-data."""
    shapes, n_trunk = fake_tree()
    full = shapes[1]
    trunk = {**full, "pos": full["pos"][:n_trunk], "nrm": full["nrm"][:n_trunk], "uv": full["uv"][:n_trunk],
             "uv1": None, "farg": None, "idx": np.arange(n_trunk - n_trunk % 3, dtype=np.uint32), "typ": 4}
    trunk["parts"] = [[0, len(trunk["idx"])]]
    shoots = [p for y in np.arange(0.55, 4.0, 0.1) for p in ring(float(y), 0.9, 20)]
    pos = np.vstack([full["pos"][n_trunk:], np.array(shoots, dtype=np.float32)])
    idx = np.arange(len(pos) - len(pos) % 3, dtype=np.uint32)
    leaves = {"name": "LOD0Attachments", "pos": pos, "nrm": np.tile([0, 1, 0], (len(pos), 1)).astype(np.float32),
              "uv": np.zeros((len(pos), 2), dtype=np.float32), "idx": idx, "parts": [[0, len(idx)]], "typ": 5,
              "gen": np.linspace(0, 1, len(pos)).astype(np.float32), "fasten": 12}
    billboard = {**shapes[2], "name": "LOD1", "typ": 1}
    return {1: trunk, 2: leaves, 3: billboard, 4: {**trunk, "name": "proxyMesh", "typ": 1},
            5: {**leaves, "name": "branches", "typ": 1, "gen": None}}


def test_stammen_mats_pa_stammens_form():
    shapes = oak_shapes()
    scene = ET.fromstring(I3D_EK).find("Scene")
    info = tradkrona.measure_scene(scene, shapes)
    assert abs(info["stam"] - 0.3) < 0.05                       # skotten kring stammen gör den inte bredare
    assert info["gren"] == pytest.approx(0.55, abs=0.05)          # men de är lägsta gren
    utan_typ = {k: {**s, "typ": 1} for k, s in shapes.items()}
    assert tradkrona.measure_scene(scene, utan_typ)["stam"] > 0.8   # som förut, utan stammens typ


def test_eken_lyfts_med_proxymesh_och_generic_data():
    shapes = oak_shapes()
    root = ET.fromstring(I3D_EK)
    info = tradkrona.measure_scene(root.find("Scene"), shapes)
    out = tradkrona.build_files("oak_stage04", 4.5, root, shapes, info, REF, "nat")["oak_stage04_f045.i3d"]
    its = {i.get("name"): i for i in out.find("Shapes")}
    assert set(its) == {"LOD0", "LOD0Attachments", "LOD1", "proxyMesh", "branches", "stamkollision"}

    def ys(name):
        return np.array([float(v.get("p").split()[1]) for v in its[name].find("Vertices")])
    for name in ("LOD0Attachments", "branches"):                 # löven och proxyMeshens grenar: alla lyfta
        assert ys(name).min() >= 4.5 - 0.05
    v = its["LOD0Attachments"].find("Vertices")
    assert v.get("generic") == "true"
    assert np.allclose([float(x.get("g")) for x in v], shapes[2]["gen"], atol=1e-5)
    assert its["branches"].find("Vertices").get("generic") is None
    coll = [s.get("name") for s in out.find("Scene").iter("Shape")
            if any(a in tradkrona.PHYSICS or a.startswith(("split", "collision")) for a in s.attrib)]
    assert coll == ["stamkollision"]


def test_smal_stam_mats_vid_marken():
    """Som aspen: stammen smalnar av från 0,15 m vid marken till 0,02 m i toppen, grenarna först på 6 m."""
    trunk = [p for y in np.arange(0, 10.01, 0.25) for p in ring(float(y), 0.15 - 0.13 * y / 10)]
    crown = [p for y in np.arange(6.0, 10.01, 0.4) for p in ring(float(y), 1.5)]
    info = tradkrona.measure_points(np.array(trunk + crown), np.array(trunk))
    assert info["stam"] == pytest.approx(0.14, abs=0.015)
    assert info["gren"] == pytest.approx(6.0, abs=0.05)


def test_tangenterna_raknas_fram_av_spelet():
    shapes = oak_shapes()
    shapes[1]["tan"] = True
    el = ET.Element("Shapes")
    v = tradkrona.write_its(el, 1, "LOD0", shapes[1]).find("Vertices")
    assert v.get("tangent") == "true" and "tg" not in v[0].attrib       # bara flaggan, som GIANTS exportör
    assert tradkrona.write_its(el, 2, "x", shapes[2]).find("Vertices").get("tangent") is None
    assert v[0].get("p") == " ".join(f"{float(c):.6g}" for c in shapes[1]["pos"][0])


def test_exportskriptet_hamtar_alla_arter():
    import re
    ps1 = (ROOT / "tools/spel_export.ps1").read_text(encoding="utf-8-sig")
    listed = set(re.findall(r'"(\w+)"', re.search(r"\$arter = @\(([^)]*)\)", ps1).group(1)))
    swedish = {a for a, (_n, _s, sv) in obj.TREE_SPECIES.items() if sv and a not in obj.PREFAB_TREES}
    used = set(re.findall(r'tree\("(\w+)"', (ROOT / "scripts/fs25_objects.py").read_text(encoding="utf-8")))
    assert swedish | (used - set(obj.PREFAB_TREES)) <= listed
