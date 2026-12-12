#!/usr/bin/env python3
"""Spelets och moddarnas 3D-modeller som GLB-filer för byggeditorns 3D-vy.

Läser en modell (.i3d med .i3d.shapes och texturer) ur en modd i data/mods eller ur spelets filer
(exporterade med tools/spel_export.ps1 till data/spel/), och skriver en GLB-fil (glTF 2.0) som
three.js kan visa: build/modeller/<nyckel>.glb. Bara det som syns i spelet kommer med: osynliga
delar, kollisioner och lägre LOD-nivåer hoppas över. Texturerna blir högst TEX_MAX pixlar stora.

Själva avkodningen av .i3d.shapes (GIANTS binära format) görs av tools/i3d_gpl/i3d_avkoda.py, ett
eget program under GPL-3 som körs i en egen process. Se tools/i3d_gpl/README.md för hur avkodaren
hämtas. Filerna stannar på servern och visas bara i byggeditorn på dina egna datorer.

Modeller anges som i spelets XML-filer:
    $moddir$FS25_Modd/placeable/lada.xml     en byggnad ur en modd (som i mod_katalog.py)
    $moddir$FS25_Modd/modell/lada.i3d        en i3d-fil ur en modd
    $data/maps/trees/oak/oak_stage04.i3d     spelets egna filer (data/spel/)
    $moddir$FS25_Staket/staket.xml#0>2       en del av modellen: noden 0>2 i i3d-filens scen (split_part)

Användning:
    python scripts/modeller.py --katalog              alla byggnader i moddkatalogen
    python scripts/modeller.py '$moddir$FS25_X/a.xml' en modell, med en rapport om vad som gick
"""
import argparse
import hashlib
import io
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

import numpy as np
from PIL import Image

import farger
from area import ROOT

OUT = ROOT / "build" / "modeller"
MODS = ROOT / "data" / "mods"
GAME = ROOT / "data" / "spel"                    # spelets filer från spel_export.ps1
DECODER = ROOT / "tools" / "i3d_gpl" / "i3d_avkoda.py"
IMPORTER = Path(os.environ.get("I3D_IMPORTER") or ROOT / "data" / "verktyg" / "blender-i3d-importer")   # containern: /opt
TEX_MAX = 512                                    # pixlar, största sidan på en textur i 3D-vyn
TEX_MAX_LEAVES = 2048                            # lövträdens texturer: atlasen med alla löv behöver mer
FLIP_V = True                                    # i3d har UV med origo nere till vänster, glTF uppe
VERSION = 11                                      # höj när GLB-filerna ska byggas om
NEED = "saknas.txt"                              # spelets filer som modellerna behöver (spel_export.ps1 -Lista)


class ModelError(Exception):
    pass


class MissingGameFile(ModelError):
    """En av spelets filer ($data/...) saknas i data/spel. Den förs upp i saknas.txt, så att
    spel_export.ps1 -Server hämtar den (och för en byggnad hela dess mapp)."""

    def __init__(self, ref):
        super().__init__(f"spelets fil {ref} saknas i data/spel (kör tools/spel_export.ps1 -Server)")
        self.ref = ref


# --- Filer ur moddar och spelet -------------------------------------------------------------------
class FolderMod:
    """Uppackad modd (mapp med modDesc.xml) med samma gränssnitt som ZipFile (namelist, read)."""

    def __init__(self, root):
        self.root = Path(root)

    def namelist(self):
        return [p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()]

    def read(self, name):
        return (self.root / name).read_bytes()


def find_mod(mod, folder=None):
    """Moddens zip-fil eller uppackade mapp (med modDesc.xml) i data/mods, även i undermappar och
    skiftlägesokänsligt, som mod_katalog.find_mods hittar dem. None om den saknas."""
    folder = Path(folder or MODS)
    exact = folder / f"{mod}.zip"
    if exact.is_file():
        return exact
    if not folder.is_dir():
        return None
    low = mod.lower()
    for p in sorted(folder.rglob("*.zip")):
        if p.stem.lower() == low:
            return p
    for d in sorted({q.parent for q in folder.rglob("modDesc.xml")}):
        if d.name.lower() == low:
            return d
    return None


class Source:
    """Läser filer relativt en modell, ur en moddzip eller spelets exporterade filer."""

    def __init__(self, ref):
        self.ref = ref
        self.zips = {}
        self.overlay = {}                         # filer som bara finns i minnet (omfärgade texturer, farger.py)

    def _zip(self, mod):
        if mod not in self.zips:
            path = find_mod(mod)
            if path is None:
                raise ModelError(f"modden {mod} saknas i data/mods")
            self.zips[mod] = FolderMod(path) if path.is_dir() else zipfile.ZipFile(path)
        return self.zips[mod]

    def read(self, ref):
        """Bytes för en fil: '$moddir$Modd/sökväg', '$data/sökväg' eller en vanlig sökväg."""
        if ref in self.overlay:
            return self.overlay[ref]
        if ref.startswith("$moddir$"):
            mod, _, rel = ref[len("$moddir$"):].partition("/")
            z = self._zip(mod)
            names = {n.lower(): n for n in z.namelist()}
            name = names.get(rel.lower())
            if name is None:
                raise ModelError(f"{rel} saknas i {mod}.zip")
            return z.read(name)
        if ref.startswith("$data/") or ref.startswith("$dataS/"):
            path = GAME / ref[1:]
            alt = [path, path.with_suffix(".dds")]
            for p in alt:
                if p.exists():
                    return p.read_bytes()
            raise MissingGameFile(ref)
        p = Path(ref)
        if not p.exists():
            raise ModelError(f"{ref} saknas")
        return p.read_bytes()

    @staticmethod
    def join(base, rel):
        """Sökväg till rel sett från filen base (samma prefix som base)."""
        if rel.startswith("$"):
            return rel
        parent = PurePosixPath(base).parent
        parts = []
        for part in (parent / rel).parts:
            if part == "..":
                if parts:
                    parts.pop()
            elif part not in (".", "/"):
                parts.append(part)
        return ("/" if base.startswith("/") else "") + "/".join(parts).replace("$moddir$/", "$moddir$")


def i3d_of(src, ref):
    """i3d-filen för en referens: en placeable-XML pekar ut den med <filename>."""
    if ref.lower().endswith(".i3d"):
        return ref
    text = src.read(ref).decode("utf-8", "replace")
    m = re.search(r"<filename>\s*([^<]+?\.i3d)\s*</filename>", text) or \
        re.search(r'filename="([^"]+?\.i3d)"', text)
    if not m:
        raise ModelError(f"{ref} pekar inte ut någon i3d-fil")
    rel = m.group(1).strip()
    if rel.startswith("$moddir$") or rel.startswith("$data"):
        return rel
    mod = ref[len("$moddir$"):].split("/")[0] if ref.startswith("$moddir$") else None
    # Placeable-XML:er anger i3d-filen relativt moddens rot, inte relativt XML-filen.
    return f"$moddir${mod}/{rel}" if mod else Source.join(ref, rel)


# --- Delar av en modell ---------------------------------------------------------------------------
# En del är en nod i i3d-filens <Scene> med sina barn, till exempel en stolpe eller en staketsektion ur en modell
# som har alla delar i samma fil. Noden anges som en väg av index bland barnen, räknat från 0: "0>2" är tredje
# barnet till scenens första nod. Referensen till delen är modellens referens och vägen: "$moddir$Modd/a.xml#0>2".
PART_SEP = "#"
MAX_PARTS = 400                                  # högst så många noder i listan över delar


def split_part(ref):
    """(modellens referens, nodens väg eller None) ur en referens med eller utan del."""
    base, sep, path = ref.partition(PART_SEP)
    return base, (path if sep and path else None)


# Ett träd med lyft krona (tradkrona.py): trädets referens och "|kronlyft=" med den fria höjden i meter, till
# exempel "$data/maps/trees/oak/oak_stage04.i3d|kronlyft=4.5". 3D-vyn visar då samma träd som bygget lägger i kartan.
LIFT_SEP = "|kronlyft="


def split_lift(ref):
    """(referensen utan kronlyft, fri höjd i meter eller None)."""
    base, sep, value = ref.partition(LIFT_SEP)
    try:
        return base, (float(value) if sep else None)
    except ValueError:
        return base, None


def find_node(scene, path):
    """Noden på vägen "0>2>1" under <Scene>, eller ModelError."""
    node = scene
    for part in path.split(">"):
        kids = list(node)
        try:
            node = kids[int(part)]
        except (ValueError, IndexError):
            raise ModelError(f"delen {path} finns inte i modellen") from None
    return node


def part_root(node):
    """Delen som egen rot: en kopia av noden utan förflyttning (vridning och skala står kvar) och synlig, så att
    den ligger i origo med samma ram i 3D-vyn (convert) och i kartan (detaljer.py)."""
    import copy
    root = copy.deepcopy(node)
    root.attrib.pop("translation", None)
    root.attrib.pop("visibility", None)
    return root


def list_parts(ref):
    """Noderna i modellens scen, för byggeditorns val av del: [{nod, namn, djup, former}], former = antal synliga
    former under noden (0 för tomma noder och kollisioner)."""
    base, _ = split_part(ref)
    src = Source(base)
    root = ET.fromstring(src.read(i3d_of(src, base)))
    scene = root.find("Scene")
    if scene is None:
        raise ModelError("i3d-filen saknar <Scene>")
    out = []

    def walk(node, path, depth):
        for i, k in enumerate(node):
            if len(out) >= MAX_PARTS:
                return
            p = f"{path}>{i}" if path else str(i)
            out.append({"nod": p, "namn": k.get("name") or k.tag, "djup": depth,
                        "former": len(visible_shapes_of(k, show_hidden=True))})
            if depth < 3:
                walk(k, p, depth + 1)
    walk(scene, "", 0)
    return out


# --- Avkodning (eget program under GPL-3) ---------------------------------------------------------
def decode_shapes(data):
    """Formerna i en .i3d.shapes-fil, avkodade av tools/i3d_gpl/i3d_avkoda.py i en egen process."""
    if not (IMPORTER / "blender_i3d_importer" / "i3d_shapes_reader.py").exists():
        raise ModelError("avkodaren saknas: se tools/i3d_gpl/README.md (git clone till data/verktyg)")
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "a.i3d.shapes", Path(tmp) / "a.json"
        src.write_bytes(data)
        r = subprocess.run([sys.executable, str(DECODER), str(IMPORTER), str(src), str(dst)],
                           capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not dst.exists():
            raise ModelError("avkodningen misslyckades: " + (r.stderr.strip().splitlines() or ["okänt fel"])[-1])
        out = json.loads(dst.read_text(encoding="utf-8"))
    import base64
    shapes = {}
    for s in out["shapes"]:
        arr = lambda k, t: np.frombuffer(base64.b64decode(s[k]), dtype=t) if k in s else None   # noqa: E731
        shapes[s["id"]] = {"name": s["namn"], "pos": arr("pos", "<f4").reshape(-1, 3),
                           "nrm": None if "nrm" not in s else arr("nrm", "<f4").reshape(-1, 3),
                           "uv": None if "uv" not in s else arr("uv", "<f4").reshape(-1, 2),
                           "idx": arr("idx", "<u4"), "parts": s["delar"]}
        for k in ("uv1", "uv2", "uv3"):            # fler uv-kanaler och hörnfärgen, om avkodaren gav dem
            if k in s:
                shapes[s["id"]][k] = arr(k, "<f4").reshape(-1, 2)
        if "farg" in s:
            shapes[s["id"]]["farg"] = arr("farg", "<f4").reshape(-1, 4)
        if "gen" in s:                             # generic-data per hörn (trädens löv, typ 5)
            shapes[s["id"]]["gen"] = arr("gen", "<f4")
        shapes[s["id"]].update(typ=s.get("typ", 1), tan=bool(s.get("tan")), fasten=s.get("fasten", 0))
    return out["version"], shapes, out.get("fel", [])


# --- Scenen i i3d-filen ---------------------------------------------------------------------------
def _vec(text, default):
    try:
        v = [float(x) for x in (text or "").split()]
        return v if len(v) == 3 else default
    except ValueError:
        return default


def _matrix(node):
    """Lokal 4×4-matris ur translation, rotation (grader, X först, sedan Y och Z) och scale."""
    t = _vec(node.get("translation"), [0, 0, 0])
    rx, ry, rz = (math.radians(a) for a in _vec(node.get("rotation"), [0, 0, 0]))
    s = _vec(node.get("scale"), [1, 1, 1])
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = Rz @ Ry @ Rx @ np.diag(s)
    m[:3, 3] = t
    return m


def _hidden(node, show_hidden=False):
    """Noden och allt under den syns inte (visibility="false")."""
    return node.get("visibility") == "false" and not show_hidden


def _no_render(node):
    """Bara noden själv ritas inte (kollisioner): barnen kan ändå synas, t.ex. under en kollisionsrot."""
    return node.get("nonRenderable") == "true" and node.get("terrainDecal") != "true"


def visible_shapes(scene, show_hidden=False):
    """[(shapeId, [materialId], världsmatris)] för det som syns: LOD-grupper ger bara första barnet.
    show_hidden: ta med delar med visibility="false" (varianter som spelet tänder via placeable-XML:en)."""
    out = []

    def walk(node, parent):
        if _hidden(node, show_hidden):
            return
        m = parent @ _matrix(node)
        if node.tag == "Shape" and node.get("shapeId") and not _no_render(node):
            mats = [int(x) for x in re.split(r"[ ,]+", node.get("materialIds", "").strip()) if x.isdigit()]
            out.append((int(node.get("shapeId")), mats, m))
        kids = [k for k in node if k.tag in ("TransformGroup", "Shape", "Light", "Camera")]
        if node.get("lodDistance"):              # LOD-grupp: barn nummer två och framåt är sämre nivåer
            kids = kids[:1]
        for k in kids:
            walk(k, m)
    for top in scene:
        walk(top, np.eye(4))
    return out


def visible_shapes_of(node, show_hidden=False):
    """Som visible_shapes, för en enda nod och det under den."""
    holder = ET.Element("Scene")
    holder.append(node)
    return visible_shapes(holder, show_hidden)


# --- Materialens färg ------------------------------------------------------------------------------
# FS25 färgar byggnader och fordon med parametrar på materialet i stället för i texturen: colorScale
# (eller colorScale0..7 i byggnadsshadern), colorMat0 ("r g b materialnummer", äldre format) eller en
# materialmall ur spelets detaljbibliotek. Färgen multipliceras med texturen (glTF baseColorFactor).
TEMPLATE_FILES = ("data/shared/detailLibrary/materialTemplates.xml", "data/shared/brandMaterialTemplates.xml")
TEMPLATE_KEYS = ("materialTemplateName", "materialTemplate", "templateName", "template")


def _params(m):
    return {cp.get("name"): (cp.get("value") or "").strip() for cp in m.iter("CustomParameter") if cp.get("name")}


def _rgb(text):
    try:
        v = [float(x) for x in text.replace(",", " ").split()]
    except ValueError:
        return None
    return v[:3] if len(v) >= 3 else None


def _template_name(m):
    p = _params(m)
    for k in TEMPLATE_KEYS:
        if m.get(k):
            return m.get(k)
        if p.get(k):
            return p[k]
    return None


def needs_templates(m):
    return _template_name(m) is not None


def load_templates():
    """{namn: attribut} ur spelets mallfiler i data/spel (spel_export.ps1 tar alltid med dem)."""
    out = {}
    for rel in TEMPLATE_FILES:
        path = GAME / rel
        if not path.exists():
            continue
        try:
            for el in ET.parse(path).getroot().iter("template"):
                if el.get("name") and el.get("name") not in out:
                    out[el.get("name")] = dict(el.attrib)
        except ET.ParseError:
            continue
    return out


def template_color(name, templates, seen=()):
    """colorScale för en mall, med arv via parentTemplate."""
    t = templates.get(name)
    if not t or name in seen:
        return None
    rgb = _rgb(t.get("colorScale", ""))
    return rgb if rgb else (template_color(t.get("parentTemplate"), templates, seen + (name,))
                            if t.get("parentTemplate") else None)


def material_tint(m, templates):
    """Shaderns grundfärg (RGB, linjär) för ett material, eller None."""
    p = _params(m)
    for key in ("colorScale", "colorScale0", "colorMat0"):
        rgb = _rgb(p.get(key, ""))
        if rgb:
            return rgb
    name = _template_name(m)
    return template_color(name, templates) if name else None


def open_image(data):
    """En textur som PIL-bild. Pillow läser png, jpg och de vanliga DDS-formaten. Spelets okomprimerade
    16-bitars DDS (B4G4R4A4, B5G6R5, B5G5R5A1, till exempel lövtexturer) avkodas här. Bara den största
    nivån läses."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        return img
    except (NotImplementedError, OSError) as e:
        if data[:4] != b"DDS " or data[84:88] != b"DX10":
            raise ValueError(str(e)) from e
    h, w = struct.unpack("<II", data[12:20])
    fmt = struct.unpack("<I", data[128:132])[0]
    px = np.frombuffer(data, "<u2", w * h, 148).reshape(h, w).astype(np.uint32)
    if fmt == 115:                                    # B4G4R4A4: bitar 0–3 blått, 4–7 grönt, 8–11 rött, 12–15 alfa
        ch = [(px >> 8) & 15, (px >> 4) & 15, px & 15, (px >> 12) & 15]
        return Image.fromarray(np.stack([c * 17 for c in ch], -1).astype(np.uint8), "RGBA")
    if fmt == 85:                                     # B5G6R5
        r, g, b = (px >> 11) & 31, (px >> 5) & 63, px & 31
        return Image.fromarray(np.stack([r * 255 // 31, g * 255 // 63, b * 255 // 31], -1).astype(np.uint8), "RGB")
    if fmt == 86:                                     # B5G5R5A1
        r, g, b, a = (px >> 10) & 31, (px >> 5) & 31, px & 31, px >> 15
        return Image.fromarray(np.stack([r * 255 // 31, g * 255 // 31, b * 255 // 31, a * 255], -1).astype(np.uint8), "RGBA")
    raise ValueError(f"DDS-formatet {DXGI.get(fmt, fmt)} kan inte läsas")


def cutout_channel(img):
    """Kanalen i en masktextur (spelets mMaskMap) som är lövens utskärning: mest bara mörkt och ljust,
    lite mellanting. None om ingen kanal ser ut så."""
    a = np.array(img.convert("RGBA"))
    best, score = None, 0.12                     # högst 12 % mellanting
    for c in range(4):
        v = a[..., c]
        low, high = (v < 64).mean(), (v > 192).mean()
        mid = 1 - low - high
        if low > 0.05 and high > 0.05 and mid < score:
            best, score = c, mid
    return best


# Spelets lövträd (treeBranchShader, SEASONAL): i masken är R grenarna (året runt) och G löven (som
# spelet tar bort på vintern). Sommarens utskärning är den största av dem.
LEAVES = "RG"


def summer(img):
    """Lövträdens texturer har en årstid per halva: den övre är sommar (grönt), den nedre höst (orange
    och gult), och spelets shader väljer halva efter årstid. Formernas UV täcker hela texturen, så
    sommarhalvan används som hel textur. Uppmätt på eken: övre halvan 0 % orange, nedre 34–51 %."""
    return img.crop((0, 0, img.width, img.height // 2))


def mask_alpha(mask, c):
    """Alfan ur masken: en kanal (index), eller den största av flera kanaler (t.ex. "RG")."""
    a = np.array(mask.convert("RGBA"))
    if isinstance(c, str):
        return Image.fromarray(np.max(np.stack([a[..., "RGBA".index(k)] for k in c]), axis=0).astype(np.uint8), "L")
    return Image.fromarray(a[..., c], "L")


def channel_stats(img):
    """Andelen mörkt och ljust i varje kanal, för --material."""
    a = np.array(img.convert("RGBA"))
    return ", ".join(f"{n} {(a[..., c] < 64).mean():.0%}/{(a[..., c] > 192).mean():.0%}" for c, n in enumerate("RGBA"))


DXGI = {115: "B4G4R4A4", 85: "B5G6R5", 86: "B5G5R5A1", 71: "BC1", 72: "BC1 sRGB", 74: "BC2", 77: "BC3", 78: "BC3 sRGB", 80: "BC4", 83: "BC5", 95: "BC6H",
        98: "BC7", 99: "BC7 sRGB", 28: "RGBA8", 29: "RGBA8 sRGB", 87: "BGRA8", 91: "BGRA8 sRGB"}


def texture_info(src, ref, mask=False):
    """Kort text om en textur: filen som hittades, DDS-formatet, hur Pillow läser den och hur stor del
    som är genomskinlig (alfa under 128)."""
    for cand in (ref, re.sub(r"\.(png|tga|jpg)$", ".dds", ref, flags=re.I)):
        try:
            data = src.read(cand)
        except ModelError:
            continue
        fmt = ""
        if data[:4] == b"DDS ":
            four = data[84:88]
            code = struct.unpack("<I", four)[0]
            fmt = DXGI.get(struct.unpack("<I", data[128:132])[0], "DX10 ?") if four == b"DX10" else \
                four.decode("latin-1").strip("\0") if four.isalnum() or not code else f"D3DFMT {code}"
            fmt = f"DDS {fmt or 'okomprimerad'}, "
        try:
            img = open_image(data)
        except (OSError, ValueError) as e:
            return f"{cand.rsplit('/', 1)[-1]}: {fmt}går inte att läsa ({e})"
        a = ""
        if img.mode in ("RGBA", "LA"):
            a = f", {(np.array(img.getchannel('A')) < 128).mean():.0%} genomskinligt"
        if mask:
            c = LEAVES if mask == "tree" else cutout_channel(img)
            used = c if isinstance(c, str) else "RGBA"[c] if c is not None else "ingen"
            a += f"\n      kanaler (mörkt/ljust): {channel_stats(img)}; utskärning: {used}"
        return f"{cand.rsplit('/', 1)[-1]}: {fmt}{img.width}×{img.height}, läses som {img.mode}{a}"
    return "saknas"


def season_stats(src, tex_ref, mask_ref):
    """Färgen i diffustexturen där masken har grenar (R) och löv (G), löven uppdelade på maskens B-kanal
    och på texturens övre och nedre halva. För att se hur spelet väljer årstid (--material)."""
    def load(ref):
        for cand in (ref, re.sub(r"\.(png|tga|jpg)$", ".dds", ref, flags=re.I)):
            try:
                return open_image(src.read(cand))
            except (ModelError, OSError, ValueError):
                pass
        return None
    d, m = load(tex_ref), load(mask_ref)
    if d is None or m is None:
        return ["  årstider: diffus- eller masktexturen går inte att läsa"]
    size = (256, 256 * d.height // max(1, d.width))
    rgb = np.array(d.convert("RGB").resize(size, Image.BILINEAR)).reshape(-1, 3).astype(float)
    mk = np.array(m.convert("RGBA").resize(size, Image.NEAREST)).reshape(-1, 4).astype(float)
    top = (np.arange(size[0] * size[1]) // size[0]) < size[1] // 2

    def col(sel):
        if sel.sum() < 20:
            return "–"
        r, g, b = rgb[sel].mean(axis=0)
        orange = ((rgb[sel][:, 0] > rgb[sel][:, 1] * 1.05) & (rgb[sel][:, 0] > 90)).mean()
        return f"rgb {r:.0f} {g:.0f} {b:.0f}, {orange:.0%} orange/gult ({sel.sum()} px)"
    leaf, branch = mk[:, 1] > 128, (mk[:, 0] > 128) & (mk[:, 1] <= 128)
    out = [f"  årstider (diffus {d.width}×{d.height}, mask {m.width}×{m.height}):",
           f"      grenar (R utan G): {col(branch)}", f"      löv (G): {col(leaf)}"]
    for lo, hi in ((0, 64), (64, 128), (128, 192), (192, 256)):
        out.append(f"      löv med B {lo}–{hi - 1}: {col(leaf & (mk[:, 2] >= lo) & (mk[:, 2] < hi))}")
    out += [f"      löv i övre halvan: {col(leaf & top)}", f"      löv i nedre halvan: {col(leaf & ~top)}"]
    return out


def is_winter(shader):
    """Material som spelet bara visar på vintern: snölager på tak och snöhögar (snowHeapShader)."""
    return "snowheap" in (shader or "").lower()


def tree_ref(name):
    """En trädstorlek (t.ex. 'oak_stage04') blir spelets i3d-fil, en byggnads namn i moddkatalogen
    (t.ex. 'Machine Hall with workshop') dess sökväg, annars som den är."""
    if re.fullmatch(r"[A-Za-z]+_stage\d+", name):
        import fs25_objects as obj
        return f"{obj.TREE_DIR}/{name.split('_')[0]}/{name}.i3d"
    cat = ROOT / "build" / "mod_katalog" / "katalog.json"
    if not name.startswith("$") and not Path(name).exists() and cat.exists():
        hits = [c["path"] for c in json.loads(cat.read_text(encoding="utf-8")) if c.get("name", "").lower() == name.lower()]
        if hits:
            return hits[0]
    return name


def describe_materials(ref):
    """Text om varje material i modellen: shader, texturer och parametrar (python modeller.py --material)."""
    src = Source(ref)
    i3d_ref = i3d_of(src, ref)
    root = ET.fromstring(src.read(i3d_ref))
    files = {f.get("fileId"): f.get("filename") for f in root.iter("File")}
    templates = load_templates()
    used = {}
    for node in root.iter("Shape"):
        for mid in re.split(r"[ ,]+", node.get("materialIds", "").strip()):
            used[mid] = used.get(mid, 0) + 1
    lines = [f"{ref}\n  i3d: {i3d_ref}, {len(templates)} mallar i data/spel"]
    for m in root.iter("Material"):
        mid = m.get("materialId")
        attrs = {k: v for k, v in m.attrib.items() if k not in ("name", "materialId", "customShaderId")}
        lines.append(f"\nmaterial {mid} \"{m.get('name')}\" ({used.get(mid, 0)} former)")
        if m.get("customShaderId"):
            lines.append(f"  shader: {files.get(m.get('customShaderId'), m.get('customShaderId'))}")
        if attrs:
            lines.append("  attribut: " + ", ".join(f"{k}={v}" for k, v in attrs.items()))
        for el in m:
            if el.tag == "CustomParameter":
                lines.append(f"  parameter {el.get('name')} = {el.get('value')}")
            elif el.get("fileId"):
                extra = f" ({el.get('name')})" if el.get("name") else ""
                fname = files.get(el.get("fileId"), el.get("fileId"))
                lines.append(f"  {el.tag}{extra}: {fname}")
                tree = "treeBranchShader" in (files.get(m.get("customShaderId")) or "")
                kind = ("tree" if tree else True) if el.get("name") == "mMaskMap" else False
                lines.append(f"      {texture_info(src, Source.join(i3d_ref, fname), kind)}")
            else:
                lines.append(f"  {el.tag}: {dict(el.attrib)}")
        mask_el = next((c for c in m.findall("Custommap") if c.get("name") == "mMaskMap"), None)
        tex_el = m.find("Texture")
        shader = files.get(m.get("customShaderId")) or ""
        if is_winter(shader):
            lines.append("  -> visas inte i 3D-vyn: snö, som spelet bara visar på vintern")
            continue
        if mask_el is not None and tex_el is not None and "treeBranchShader" in shader:
            lines += season_stats(src, Source.join(i3d_ref, files.get(tex_el.get("fileId"), "")),
                                  Source.join(i3d_ref, files.get(mask_el.get("fileId"), "")))
        tint = material_tint(m, templates)
        lines.append(f"  -> färg i 3D-vyn: {'textur × ' + str([round(c, 3) for c in tint]) if tint else 'textur eller diffuseColor'}")
    return "\n".join(lines)


# --- Texturer --------------------------------------------------------------------------------------
class Textures:
    def __init__(self, src, i3d_ref, files):
        self.src, self.base, self.files, self.cache, self.missing = src, i3d_ref, files, {}, set()
        self.game = set()                        # saknade filer ur spelet ($data/...), för saknas.txt

    def image(self, file_id):
        """Texturen som PIL-bild, eller None (saknas eller går inte att läsa)."""
        if file_id is None or file_id not in self.files:
            return None
        ref = Source.join(self.base, self.files[file_id])
        for cand in (ref, re.sub(r"\.(png|tga|jpg)$", ".dds", ref, flags=re.I)):
            try:
                return open_image(self.src.read(cand))
            except (ModelError, OSError, ValueError):
                pass
        return None

    def get(self, file_id, kind, mask_id=None, tree=False):
        """(png- eller jpeg-bytes, mime, har genomskinlighet) eller None. mask_id: spelets masktextur
        (mMaskMap) där lövens utskärning ligger när diffustexturen saknar alfa (träden)."""
        if file_id is None or file_id not in self.files:
            return None
        ref = Source.join(self.base, self.files[file_id])
        if (ref, kind, mask_id, tree) in self.cache:
            return self.cache[(ref, kind, mask_id, tree)]
        res = None
        for cand in (ref, re.sub(r"\.(png|tga|jpg)$", ".dds", ref, flags=re.I)):
            try:
                img = open_image(self.src.read(cand))
                break
            except (ModelError, OSError, ValueError) as e:
                img, err = None, e
        if img is None:
            self.missing.add(f"{ref} ({err})")
            if ref.startswith("$data"):
                self.game.add(ref)
                self.game.add(re.sub(r"\.(png|tga|jpg)$", ".dds", ref, flags=re.I))
        else:
            # Först ned till TEX_MAX: resten (mask, kanter) blir då snabbt och tar lite minne. Pillow
            # skalar RGBA med förmultiplicerad alfa, så genomskinliga kanter blir inte mörka.
            if tree:
                img = summer(img)
            img = small(img, size=TEX_MAX_LEAVES if tree else TEX_MAX)
            mask = self.image(mask_id) if kind == "diffuse" and mask_id is not None else None
            mask = summer(mask) if tree and mask is not None else mask
            # Kanalen väljs på en nedskalning med närmaste pixel (skarpa värden), alfan skalas mjukt.
            c = (LEAVES if tree else cutout_channel(small(mask, Image.NEAREST))) if mask is not None else None
            mask = small(mask, size=max(img.size)) if mask is not None else None
            if c is not None and (img.mode not in ("RGBA", "LA") or (np.array(img.getchannel("A")) < 128).mean() < 0.01):
                cut = mask_alpha(mask, c).resize(img.size, Image.BILINEAR)
                img = img.convert("RGB")
                img.putalpha(cut)
            if kind == "diffuse" and img.mode in ("RGBA", "LA"):
                img = bleed(img.convert("RGBA"))
            alpha = img.mode in ("RGBA", "LA") and kind == "diffuse" and \
                bool((np.array(img.getchannel("A")) < 128).mean() > 0.01)
            buf = io.BytesIO()
            if alpha or kind == "normal":
                img.convert("RGBA" if alpha else "RGB").save(buf, "PNG", optimize=False, compress_level=6)
                res = (buf.getvalue(), "image/png", alpha)
            else:
                img.convert("RGB").save(buf, "JPEG", quality=85)
                res = (buf.getvalue(), "image/jpeg", False)
        self.cache[(ref, kind, mask_id, tree)] = res
        return res


def small(img, method=Image.LANCZOS, size=TEX_MAX):
    """Bilden nedskalad så att största sidan är högst size (TEX_MAX)."""
    if max(img.size) <= size:
        return img
    if img.mode not in ("RGB", "RGBA", "L", "LA"):
        img = img.convert("RGBA")
    f = size / max(img.size)
    return img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))), method)


def bleed(img, steps=16):
    """Genomskinliga pixlar får färgen från närmaste synliga pixel (i högst steps steg), så att
    kanterna inte blir mörka när texturen skalas ned och mipmappas. Alfan ändras inte."""
    a = np.array(img)
    rgb, seen = a[..., :3].astype(np.float32), a[..., 3] >= 128
    if seen.all() or not seen.any():
        return img
    for _ in range(steps):
        if seen.all():
            break
        acc, n = np.zeros_like(rgb), np.zeros(seen.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            m = np.roll(seen, (dy, dx), (0, 1))
            acc += np.roll(rgb, (dy, dx), (0, 1)) * m[..., None]
            n += m
        new = ~seen & (n > 0)
        rgb[new] = acc[new] / n[new][:, None]
        seen = seen | new
    a[..., :3] = rgb.round().clip(0, 255).astype(np.uint8)
    return Image.fromarray(a, "RGBA")


# --- GLB --------------------------------------------------------------------------------------------
class GLB:
    """En minimal glTF 2.0-skrivare: noder med matris, en mesh per form, material och bilder."""

    def __init__(self):
        self.bin = bytearray()
        self.g = {"asset": {"version": "2.0", "generator": "FS_sweden_map modeller.py"}, "scene": 0,
                  "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "accessors": [], "bufferViews": [],
                  "materials": [], "textures": [], "images": [], "samplers": [{"wrapS": 10497, "wrapT": 10497}]}
        self.images = {}

    def _view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            view["target"] = target
        self.bin += data
        self.g["bufferViews"].append(view)
        return len(self.g["bufferViews"]) - 1

    def accessor(self, arr, kind, target=34962):
        arr = np.ascontiguousarray(arr)
        comp = {np.dtype("float32"): 5126, np.dtype("uint32"): 5125}[arr.dtype]
        acc = {"bufferView": self._view(arr.tobytes(), target), "componentType": comp, "count": int(arr.shape[0]),
               "type": kind}
        if kind == "VEC3" and arr.dtype == np.float32:
            acc["min"], acc["max"] = arr.min(axis=0).tolist(), arr.max(axis=0).tolist()
        self.g["accessors"].append(acc)
        return len(self.g["accessors"]) - 1

    def image(self, tex):
        key = hashlib.sha1(tex[0]).hexdigest()
        if key not in self.images:
            self.g["images"].append({"bufferView": self._view(tex[0]), "mimeType": tex[1]})
            self.g["textures"].append({"source": len(self.g["images"]) - 1, "sampler": 0})
            self.images[key] = len(self.g["textures"]) - 1
        return self.images[key]

    def material(self, color, diffuse, normal):
        m = {"pbrMetallicRoughness": {"baseColorFactor": color, "metallicFactor": 0.0, "roughnessFactor": 0.85}}
        if diffuse:
            m["pbrMetallicRoughness"]["baseColorTexture"] = {"index": self.image(diffuse)}
            if diffuse[2]:
                m["alphaMode"], m["alphaCutoff"], m["doubleSided"] = "MASK", 0.5, True
        if normal:
            m["normalTexture"] = {"index": self.image(normal)}
        self.g["materials"].append(m)
        return len(self.g["materials"]) - 1

    def write(self, path):
        self.g["buffers"] = [{"byteLength": len(self.bin)}]
        js = json.dumps(self.g, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        while len(self.bin) % 4:
            self.bin.append(0)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
            f.write(struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin))


def read_texture(src, i3d_ref, filename):
    """En textur som i3d-filen pekar på, som PIL-bild (spelets .dds där filen skriver .png), eller None."""
    joined = Source.join(i3d_ref, filename)
    for cand in (joined, re.sub(r"\.(png|tga|jpg)$", ".dds", joined, flags=re.I)):
        try:
            return open_image(src.read(cand))
        except (ModelError, OSError, ValueError):
            pass
    return None


def convert(ref, dst, colors=None):
    """Gör om modellen ref till GLB-filen dst, med egna färger på materialen (farger.py). Returnerar en
    rapport (dict)."""
    ref, lift = split_lift(ref)
    ref, part = split_part(ref)
    src = Source(ref)
    i3d_ref = i3d_of(src, ref)
    root = ET.fromstring(src.read(i3d_ref))
    if colors:                                   # samma omfärgning som bygget (miljobyggnader.install)
        for name, img in farger.apply(root, colors, lambda fn: read_texture(src, i3d_ref, fn), farger.copy_name):
            src.overlay[Source.join(i3d_ref, name)] = farger.png(img)
    files = {int(f.get("fileId")): f.get("filename") for f in root.iter("File") if f.get("fileId")}
    mats = {}
    templates = None
    for m in root.iter("Material"):
        tex = m.find("Texture")
        nrm = m.find("Normalmap")
        mask = next((c for c in m.findall("Custommap") if c.get("name") == "mMaskMap"), None)
        color = [float(x) for x in (m.get("diffuseColor") or "0.7 0.7 0.7 1").split()][:4]
        tint = None
        if needs_templates(m) and templates is None:
            templates = load_templates()
        tint = material_tint(m, templates or {})
        mats[int(m.get("materialId"))] = {"color": (color + [1.0] * 4)[:4], "tint": tint,
                                         "tex": int(tex.get("fileId")) if tex is not None else None,
                                         "nrm": int(nrm.get("fileId")) if nrm is not None else None,
                                         "mask": int(mask.get("fileId")) if mask is not None else None,
                                         "tree": "treeBranchShader" in (files.get(int(m.get("customShaderId") or -1)) or ""),
                                         "winter": is_winter(files.get(int(m.get("customShaderId") or -1)))}
    shapes_el = root.find("Shapes")
    ext = shapes_el.get("externalShapesFile") if shapes_el is not None else None
    if not ext:
        raise ModelError("i3d-filen har inga externa former (.i3d.shapes)")
    version, shapes, decode_errors = decode_shapes(src.read(Source.join(i3d_ref, ext)))
    scene = root.find("Scene")
    if scene is None:
        raise ModelError("i3d-filen saknar <Scene>")
    if part:                                     # bara delen, i origo (part_root)
        one = ET.Element("Scene")
        one.append(part_root(find_node(scene, part)))
        scene = one
    if lift:                                     # trädet med lyft krona, som bygget gör det (tradkrona.apply)
        import tradkrona
        fri = tradkrona.round_free(lift)
        info = tradkrona.measure_scene(scene, shapes)
        if fri and info["gren"] < fri:
            scene, shapes = tradkrona.apply(scene, shapes, info, fri)
    tex = Textures(src, i3d_ref, files)
    glb = GLB()
    mat_index = {}
    n_tris = 0
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)       # modellens utbredning (bbox) i dess egen ram
    found = visible_shapes(scene)
    variants = not any(sid in shapes for sid, _, _ in found)
    if variants:                                 # allt dolt: spelet tänder en variant, visa alla
        found = visible_shapes(scene, show_hidden=True)
    for sid, mat_ids, m in found:
        s = shapes.get(sid)
        if s is None:
            continue
        prims = []
        parts = s["parts"] or [[0, len(s["idx"])]]
        attrs = {"POSITION": glb.accessor(s["pos"].astype(np.float32), "VEC3")}
        if s["nrm"] is not None and len(s["nrm"]) == len(s["pos"]):
            attrs["NORMAL"] = glb.accessor(s["nrm"].astype(np.float32), "VEC3")
        if s["uv"] is not None and len(s["uv"]) == len(s["pos"]):
            uv = s["uv"].astype(np.float32).copy()
            if FLIP_V:
                uv[:, 1] = 1.0 - uv[:, 1]
            attrs["TEXCOORD_0"] = glb.accessor(uv, "VEC2")
        for k, (first, count) in enumerate(parts):
            idx = s["idx"][first:first + count]
            if not len(idx):
                continue
            mid = mat_ids[k] if k < len(mat_ids) else (mat_ids[-1] if mat_ids else None)
            if mats.get(mid, {}).get("winter"):              # snö på taket: spelet visar den bara på vintern
                continue
            if mid not in mat_index:
                info = mats.get(mid, {"color": [0.7, 0.7, 0.7, 1], "tex": None, "nrm": None})
                diffuse = tex.get(info["tex"], "diffuse", info.get("mask"), info.get("tree", False))   # saknas: egen färg
                color = info["color"] if diffuse is None else [1, 1, 1, 1]
                if info.get("tint"):                         # shaderns färg (colorScale m.fl.) gånger texturen
                    color = list(info["tint"]) + [color[3]]
                mat_index[mid] = glb.material(color, diffuse, tex.get(info["nrm"], "normal", None, info.get("tree", False)))
            prims.append({"attributes": attrs, "indices": glb.accessor(idx.astype(np.uint32), "SCALAR", 34963),
                          "material": mat_index[mid]})
            n_tris += len(idx) // 3
        if not prims:
            continue
        world = s["pos"].astype(np.float64) @ m[:3, :3].T + m[:3, 3]
        lo, hi = np.minimum(lo, world.min(axis=0)), np.maximum(hi, world.max(axis=0))
        glb.g["meshes"].append({"name": s["name"], "primitives": prims})
        glb.g["nodes"].append({"name": s["name"], "mesh": len(glb.g["meshes"]) - 1,
                               "matrix": m.T.flatten().tolist()})          # glTF: kolumnvis
        glb.g["scenes"][0]["nodes"].append(len(glb.g["nodes"]) - 1)
    if not glb.g["nodes"]:
        nodes = list(scene.iter("Shape"))
        ids = [int(n.get("shapeId")) for n in nodes if n.get("shapeId")]
        raise ModelError(
            f"inga synliga former: {len(nodes)} former i scenen, "
            f"{sum(n.get('visibility') == 'false' for n in nodes)} dolda, "
            f"{sum(n.get('nonRenderable') == 'true' for n in nodes)} kollisioner eller osynliga, "
            f"{sum(i not in shapes for i in ids)} av {len(ids)} saknas i .i3d.shapes ({len(shapes)} avkodade)")
    glb.write(dst)
    return {"ok": True, "i3d": i3d_ref, "format": version, "former": len(glb.g["nodes"]), "trianglar": n_tris,
            "texturer": len(glb.g["images"]), "saknade_texturer": sorted(tex.missing)[:10],
            "antal_saknade": len(tex.missing), "spelfiler": sorted(tex.game), "varianter": variants,
            "avkodningsfel": decode_errors[:5], "kb": dst.stat().st_size // 1024,
            "bbox": [[round(float(v), 3) for v in lo], [round(float(v), 3) for v in hi]]}


# --- Cache ----------------------------------------------------------------------------------------
_lock = threading.Lock()
_busy = {}                                       # nyckel -> lås, så att samma modell görs om en gång
_failed = {}                                     # nyckel -> (tid, rapport): misslyckanden provas igen efter RETRY s
RETRY = 300
_work = threading.BoundedSemaphore(2)            # högst två konverteringar åt gången (minnet)


def key_of(ref):
    return hashlib.sha1(f"{VERSION}|{ref}".encode()).hexdigest()[:16]


def source_stamp(ref):
    """Moddfilens storlek och ändringstid för en modell ur en modd ('' för spelets filer). Ingår i nyckeln, så
    att en ny version av en modd med samma namn (uppladdad i byggeditorn) ger en ny GLB-fil och inte den gamla."""
    if not ref.startswith("$moddir$"):
        return ""
    mod = ref[len("$moddir$"):].partition("/")[0]
    hit = _stamp_cache.get(mod)                  # (sökväg, dess stat, stämpel): find_mod och en uppackad modd är dyra
    if hit and _sig(hit[0]) == hit[1]:
        return hit[2]
    path = find_mod(mod)
    if path is None:                             # borttagen: aldrig en GLB-fil från en tidigare version
        _stamp_cache.pop(mod, None)
        return "saknas"
    stamp = _stamp_of(path)
    _stamp_cache[mod] = (path, _sig(path), stamp)
    return stamp


def _sig(path):
    """Filens eller mappens storlek, ändringstid och inod: en ny version på samma ställe ger en annan."""
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns, st.st_ino)


def _stamp_of(path):
    try:
        if path.is_dir():                        # uppackad modd: den senast ändrade filen
            st = [q.stat() for q in path.rglob("*") if q.is_file()]
            return f"{len(st)}-{max((x.st_mtime_ns for x in st), default=0)}"
        st = path.stat()
        return f"{st.st_size}-{st.st_mtime_ns}"
    except OSError:
        return ""


def forget_stamps():
    """Glöm moddstämplarna, efter en uppladdning (en fil inne i en uppackad modd ändrar inte mappens stat)."""
    _stamp_cache.clear()


_index_cache = [None, None]                      # (filens storlek och ändringstid, innehållet)
_stamp_cache = {}                                # modd -> (sökväg, stat, stämpel), se source_stamp


def index():
    """build/modeller/index.json. Läses bara om när filen har ändrats (byggeditorn frågar en gång per modell, och
    filen kan vara stor). Returnerar en kopia som anroparen kan ändra i och spara med save_index."""
    path = OUT / "index.json"
    try:
        st = path.stat()
    except OSError:
        return {}
    sig = (str(path), st.st_size, st.st_mtime_ns)
    if _index_cache[0] != sig:
        _index_cache[:] = [sig, json.loads(path.read_text(encoding="utf-8"))]
    return dict(_index_cache[1])


def save_index(idx):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "index.json"
    path.write_text(json.dumps(idx, indent=1, ensure_ascii=False), encoding="utf-8")
    st = path.stat()
    _index_cache[:] = [(str(path), st.st_size, st.st_mtime_ns), dict(idx)]


def ensure(ref, colors=None):
    """GLB-filen för ref (gör om den bara första gången), med egna färger på materialen (farger.py).
    Returnerar rapporten med "fil"."""
    OUT.mkdir(parents=True, exist_ok=True)
    ck = farger.key(colors)
    stamp = source_stamp(ref)
    key = key_of(ref + ("|" + ck if ck else "") + ("|" + stamp if stamp else ""))
    dst = OUT / f"{key}.glb"
    with _lock:
        one = _busy.setdefault(key, threading.Lock())
    with one:
        with _lock:
            idx = index()
            if key in idx and dst.exists() and "bbox" in idx[key]:     # utan bbox: gjord före detaljerna
                return idx[key]
            if key in _failed and time.time() - _failed[key][0] < RETRY:
                gone = _failed[key][1].get("saknad")
                if not (gone and _present(gone)):         # försök igen direkt när den saknade filen har kommit
                    return _failed[key][1]
        return _convert_and_store(ref, key, dst, colors, stamp)


def forget_incomplete():
    """Glöm modellerna som saknade texturer, och misslyckandena, så att de görs om nästa gång de behövs. Efter
    att spelets filer har kommit (speltexturer.py från byggeditorns uppladdning) får de då texturerna, utan att
    hela katalogen görs om som med --katalog --om. Returnerar hur många som glömdes."""
    _stamp_cache.clear()
    with _lock:
        idx = index()
        keep = {k: v for k, v in idx.items() if not v.get("antal_saknade", len(v.get("saknade_texturer") or []))}
        gone = len(idx) - len(keep) + len(_failed)
        _failed.clear()
        if len(keep) != len(idx):
            save_index(keep)
    return gone


def _convert_and_store(ref, key, dst, colors=None, stamp=""):
    try:
        with _work:
            rep = convert(ref, dst, colors)
    except MissingGameFile as e:                 # förs upp i saknas.txt, så att spel_export.ps1 -Server hämtar den
        rep = {"ok": False, "fel": str(e), "saknad": e.ref}
        with _lock:
            need = needed() | {e.ref}
            (OUT / NEED).write_text("".join(f"{n}\n" for n in sorted(need)), encoding="utf-8")
    except ModelError as e:
        rep = {"ok": False, "fel": str(e)}
    except Exception as e:                       # okänt i3d-innehåll: rapportera, krascha inte servern
        rep = {"ok": False, "fel": f"{type(e).__name__}: {e}"}
    rep.update(ref=ref, fil=f"{key}.glb", kalla=stamp)
    with _lock:
        if not rep["ok"]:                        # sparas inte: filerna kan komma senare (spel_export.ps1)
            _failed[key] = (time.time(), rep)
            return rep
        _failed.pop(key, None)
        idx = index()
        for k in [k for k, v in idx.items() if v.get("ref") == ref and v.get("kalla", "") != stamp]:
            (OUT / idx.pop(k)["fil"]).unlink(missing_ok=True)      # en äldre version av modden
        idx[key] = rep
        save_index(idx)
        if rep.get("spelfiler"):
            need = needed() | set(rep["spelfiler"])
            (OUT / NEED).write_text("".join(f"{n}\n" for n in sorted(need)), encoding="utf-8")
    return rep


_materials = {}


def material_list(ref):
    """Modellens material för byggeditorns färgval: [{id, namn, textur, farg}], farg i sRGB (#rrggbb):
    diffuseColor för ett material utan textur, annars texturens medelfärg. Sparas i minnet per modell."""
    mkey = (ref, source_stamp(ref))              # en ny version av modden läses om
    if mkey in _materials:
        return _materials[mkey]
    src = Source(ref)
    i3d_ref = i3d_of(src, ref)
    root = ET.fromstring(src.read(i3d_ref))
    files = {f.get("fileId"): f.get("filename") for f in root.iter("File")}
    out = []
    for m in root.iter("Material"):
        tex = m.find("Texture")
        fn = files.get(tex.get("fileId")) if tex is not None else None
        if fn:
            img = read_texture(src, i3d_ref, fn)
            rgb = farger.mean_color(small(img, size=64)) if img is not None else (180, 180, 180)
        else:
            lin = [float(x) for x in (m.get("diffuseColor") or "0.7 0.7 0.7 1").split()][:3]
            rgb = tuple(farger.linear_to_srgb(v) for v in lin)
        out.append({"id": m.get("materialId"), "namn": m.get("name") or "", "textur": PurePosixPath(fn).stem if fn else None,
                    "farg": farger.hex_of(rgb)})
    area = material_areas(src, i3d_ref, root)
    if area:                                     # störst yta först (fasaden), osynliga material bort
        total = sum(area.values()) or 1.0
        for mat in out:
            mat["andel"] = round(area.get(mat["id"], 0.0) / total, 4)
        out = sorted((mat for mat in out if mat["andel"] > 0), key=lambda mat: -mat["andel"])
    _materials[mkey] = out
    return out


def material_areas(src, i3d_ref, root):
    """{materialId: m² yta} för det som syns av modellen (som convert: LOD 0, inga dolda delar eller
    kollisioner), eller {} om formerna inte går att läsa."""
    shapes_el = root.find("Shapes")
    ext = shapes_el.get("externalShapesFile") if shapes_el is not None else None
    scene = root.find("Scene")
    if not ext or scene is None:
        return {}
    try:
        _v, shapes, _err = decode_shapes(src.read(Source.join(i3d_ref, ext)))
    except (ModelError, OSError, ValueError):
        return {}
    found = visible_shapes(scene)
    if not any(sid in shapes for sid, _, _ in found):
        found = visible_shapes(scene, show_hidden=True)
    out = {}
    for sid, mat_ids, mtx in found:
        s = shapes.get(sid)
        if s is None or not len(s["idx"]):
            continue
        pos = s["pos"].astype(np.float64) @ mtx[:3, :3].T
        for k, (first, count) in enumerate(s["parts"] or [[0, len(s["idx"])]]):
            tri = s["idx"][first:first + count]
            tri = tri[: len(tri) // 3 * 3].reshape(-1, 3)
            if not len(tri):
                continue
            a, b, c = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
            mid = str(mat_ids[k] if k < len(mat_ids) else (mat_ids[-1] if mat_ids else ""))
            out[mid] = out.get(mid, 0.0) + float(np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2)
    return out


def map_game_files(project_dir):
    """Spelets byggnader och maskiner ($data/...) som kartan själv använder: byggnaderna vid
    spannmålsmottagningen (start.json), spelets byggnader i byggnader.json, objekten ur sparfilen
    (placeringar.json), staketen och dekorationerna (ritningar.json) och maskinerna (fordon.xml, fordon_andringar.json). Då hämtar spel_export.ps1 -Server
    deras modeller utan att 3D-vyn först måste ha försökt visa dem."""
    def load(name, empty):
        try:
            v = json.loads((Path(project_dir) / name).read_text(encoding="utf-8"))
            return v if isinstance(v, type(empty)) else empty
        except (OSError, ValueError):
            return empty
    files = [b.get("file") for b in load("start.json", {}).get("mottagning_byggnader") or [] if isinstance(b, dict)]
    files += [b.get("file") for b in load("byggnader.json", []) if isinstance(b, dict) and not b.get("mod")]
    files += [b.get("filename") for b in load("placeringar.json", []) if isinstance(b, dict)]
    files += [m.get("fil") for d in load("ritningar.json", []) if isinstance(d, dict) and d.get("kind") in ("staket", "dekoration")
              for m in (d.get("modell"), d.get("stolpe")) if isinstance(m, dict)]      # staket och dekorationer
    vehicles = [b.get("file") for b in load("fordon_andringar.json", {}).get("nya") or [] if isinstance(b, dict)]
    try:                                         # maskinerna i sparfilen (fordon.read läser samma fil)
        root = ET.parse(Path(project_dir) / "fordon.xml").getroot()
        vehicles += [v.get("filename") for v in root.findall("vehicle")]
    except (OSError, ET.ParseError):
        pass
    norm = lambda fs: {("$" + f) if f.startswith("data/") else f for f in fs if isinstance(f, str)}   # noqa: E731
    refs = norm(files) | norm(vehicles)
    for v in sorted(norm(vehicles)):             # hjulen ligger i spelets delade filer, även för moddarnas maskiner
        refs |= set(vehicle_wheel_files(v))
    return sorted(r for r in refs if r.startswith("$data/"))


DATA_REF = re.compile(r'"(\$data/[^"]+)"|>\s*(\$data/[^<\s]+)\s*<')


def vehicle_wheel_files(ref):
    """Spelets filer som maskinens hjul behöver: hjulfilerna i första <wheelConfiguration> (däcken under
    $data/shared/wheels), och för de hjulfiler som redan finns i data/spel deras egna filer (däckens och
    fälgarnas i3d). Tom lista om maskinens xml inte går att läsa än (den hämtas först, hjulen i nästa omgång)."""
    src = Source(ref)
    try:
        text = src.read(ref).decode("utf-8", "replace")
    except ModelError:
        return []
    start = text.find("<wheelConfiguration")
    block = text[start:text.find("</wheelConfiguration>", start)] if start >= 0 else ""
    wheels = sorted({a or b for a, b in DATA_REF.findall(block)})
    out = set(wheels)
    for w in wheels:
        if not _present(w):
            continue
        try:
            out |= {a or b for a, b in DATA_REF.findall(src.read(w).decode("utf-8", "replace"))}
        except ModelError:
            pass
    return sorted(out)


def _present(n):
    """Finns spelets fil n ($data/...) i data/spel? Spelet har .dds där i3d-filen skriver .png: en räcker."""
    return any((GAME / v[1:]).exists() for v in (n, re.sub(r"\.(png|tga|jpg)$", ".dds", n, flags=re.I)))


def needed(extra=()):
    """Spelets filer som modellerna saknar (build/modeller/saknas.txt) och de av extra (till exempel
    kartans egna byggnader) som inte finns, utan dem som har kommit till data/spel sedan dess."""
    path = OUT / NEED
    lines = path.read_text(encoding="utf-8").split() if path.exists() else []
    return {n for n in [*lines, *extra] if n.startswith("$data") and not _present(n)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", nargs="*", help="modeller att göra om")
    ap.add_argument("--katalog", action="store_true", help="alla byggnader i build/mod_katalog/katalog.json")
    ap.add_argument("--om", action="store_true", help="gör om även de som redan finns")
    ap.add_argument("--trad", action="store_true", help="alla trädstorlekar i data/spel/data/maps/trees (spel_export.ps1)")
    ap.add_argument("--material", action="store_true", help="skriv ut modellernas material (shader, texturer, parametrar)")
    args = ap.parse_args()
    refs = list(args.ref)
    if args.material:
        for r in refs:
            try:
                print(describe_materials(tree_ref(r)))
            except ModelError as e:
                hint = " (ett namn med mellanslag skrivs inom citattecken)" if len(refs) > 1 and not r.startswith("$") else ""
                print(f"FEL  {r}: {e}{hint}")
        return 0
    if args.katalog:
        cat = ROOT / "build" / "mod_katalog" / "katalog.json"
        if not cat.exists():
            sys.exit("Katalogen saknas: kör python scripts/mod_katalog.py data/mods")
        refs += [c["path"] for c in json.loads(cat.read_text(encoding="utf-8"))]
    if args.trad:
        trees = sorted((GAME / "data" / "maps" / "trees").glob("*/*_stage*.i3d"))
        if not trees:
            sys.exit("Inga träd i data/spel/data/maps/trees: kör tools/spel_export.ps1 på Windows-datorn")
        refs += ["$" + p.relative_to(GAME).as_posix() for p in trees]
    if not refs:
        ap.print_help()
        return 1
    if args.om:
        idx = index()
        again = set(refs)
        for k in [k for k, v in idx.items() if v.get("ref") in again]:      # alla färgval och versioner
            idx.pop(k)
        save_index(idx)
    ok = 0
    for r in refs:
        rep = ensure(r)
        ok += bool(rep.get("ok"))
        if rep.get("ok"):
            extra = (f", {rep.get('antal_saknade', len(rep['saknade_texturer']))} texturer saknas" if rep["saknade_texturer"] else "") \
                + (", dolda varianter visas (spelet väljer en)" if rep.get("varianter") else "")
            print(f"OK   {r}: format {rep['format']}, {rep['former']} former, {rep['trianglar']} trianglar, "
                  f"{rep['texturer']} texturer, {rep['kb']} kB{extra}")
            for t in rep["saknade_texturer"][:3]:
                print(f"       saknas: {t}")
        else:
            print(f"FEL  {r}: {rep['fel']}")
    print(f"\n{ok} av {len(refs)} modeller klara i {OUT}")
    need = needed()
    if need:
        (OUT / NEED).write_text("".join(f"{n}\n" for n in sorted(need)), encoding="utf-8")
        print(f"{len(need)} av spelets filer saknas, listan finns i {OUT / NEED}. Hämta dem på Windows-datorn med\n"
              f"  powershell -ExecutionPolicy Bypass -File spel_export.ps1 -Server <serverns namn>:8080")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
