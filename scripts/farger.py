"""Egna färger på miljöbyggnadernas material (byggeditorns "Färger", "farger" i byggnader.json).

Moddhusen färgas på två sätt (avläst ur bland annat FS25_RodVilla189, FS25_GultMansardhus och
FS25_ScanianFarmhousePack, som inte har några färgparametrar i shadern):
- ett material utan textur har sin färg i diffuseColor (linjär RGB): den skrivs om;
- ett material med textur har färgen i texturen: en omfärgad kopia görs, där varje pixel får den valda färgen
  gånger sin ljushet relativt texturens medelljushet. Mönstret (brädor, puts, fogar) blir kvar, och texturens
  medelfärg blir den valda. Kopian skrivs som okomprimerad DDS med mipmaps, som spelet läser.

Samma kod används av 3D-vyn (modeller.convert, med farger) och bygget (miljobyggnader.install), så att huset
ser likadant ut i båda.
"""
import hashlib
import io
import re
import struct

import numpy as np
from PIL import Image

TEX_LIMIT = 2048            # px: större texturer skalas ned i den omfärgade kopian


def parse(colors):
    """{materialId: (r, g, b)} i sRGB 0–255 ur {materialId: "#rrggbb"}; felaktiga värden hoppas över."""
    out = {}
    for k, v in (colors or {}).items():
        if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            out[str(k)] = tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
    return out


def key(colors):
    """Kort nyckel för en uppsättning färger ('' utan färger), samma för samma val."""
    c = parse(colors)
    if not c:
        return ""
    text = ";".join(f"{k}=#{r:02x}{g:02x}{b:02x}" for k, (r, g, b) in sorted(c.items()))
    return hashlib.sha1(text.encode()).hexdigest()[:8]


def srgb_to_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(c):
    c = max(0.0, min(1.0, float(c)))
    return round(255 * (c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))


def hex_of(rgb):
    return "#" + "".join(f"{int(v):02x}" for v in rgb)


def mean_color(img):
    """Texturens medelfärg (sRGB 0–255) över de pixlar som syns."""
    a = np.asarray(img.convert("RGBA"), dtype=np.float32)
    seen = a[..., 3] > 127
    px = a[..., :3][seen] if seen.any() else a[..., :3].reshape(-1, 3)
    return tuple(int(round(v)) for v in px.mean(axis=0))


def recolor(img, rgb):
    """Texturen med färgen rgb (sRGB 0–255): pixelns ljushet relativt medelljusheten gånger färgen."""
    img = img.convert("RGBA")
    if max(img.size) > TEX_LIMIT:
        img.thumbnail((TEX_LIMIT, TEX_LIMIT), Image.LANCZOS)
    a = np.asarray(img, dtype=np.float32)
    lum = a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722
    seen = a[..., 3] > 127
    m = float(lum[seen].mean()) if seen.any() else float(lum.mean())
    rel = lum / max(m, 1.0)
    out = np.empty_like(a)
    for i, c in enumerate(rgb):
        out[..., i] = np.clip(rel * c, 0, 255)
    out[..., 3] = a[..., 3]
    return Image.fromarray(out.round().astype(np.uint8), "RGBA")


def dds(img):
    """Okomprimerad DDS (B8G8R8A8) med alla mipmap-nivåer."""
    img = img.convert("RGBA")
    w, h = img.size
    levels, data = [], []
    while True:
        levels.append(img)
        if w == 1 and h == 1:
            break
        w, h = max(1, w // 2), max(1, h // 2)
        img = img.resize((w, h), Image.BOX)
    for im in levels:
        a = np.asarray(im)
        data.append(a[..., [2, 1, 0, 3]].tobytes())              # RGBA -> BGRA
    W, H = levels[0].size
    flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x8             # CAPS, HEIGHT, WIDTH, PIXELFORMAT, MIPMAPCOUNT, PITCH
    pf = struct.pack("<II4sIIIII", 32, 0x41, b"\0\0\0\0", 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    caps = 0x1000 | 0x8 | 0x400000                               # TEXTURE, COMPLEX, MIPMAP
    header = struct.pack("<7I", 124, flags, H, W, W * 4, 0, len(levels)) + b"\0" * 44 + pf \
        + struct.pack("<5I", caps, 0, 0, 0, 0)
    return b"DDS " + header + b"".join(data)


def png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", compress_level=1)
    return buf.getvalue()


def apply(root, colors, read_image, new_name):
    """Färgerna i i3d-trädet root (ElementTree, ändras på plats). read_image(filnamn) ger texturen som PIL-bild
    eller None, new_name(filnamn) namnet på den omfärgade kopian (samma mapp, så att sökvägen fungerar).
    Returnerar [(nytt filnamn, PIL-bild)] för texturerna som ska skrivas bredvid i3d-filen."""
    c = parse(colors)
    if not c:
        return []
    files_el = root.find("Files")
    files = {f.get("fileId"): f.get("filename") for f in root.iter("File")}
    next_id = max([int(i) for i in files if i and i.isdigit()] or [0]) + 1
    out = []
    for m in root.iter("Material"):
        rgb = c.get(m.get("materialId"))
        if rgb is None:
            continue
        tex = m.find("Texture")
        if tex is None or tex.get("fileId") not in files:
            alpha = (m.get("diffuseColor") or "1 1 1 1").split()[3:4] or ["1"]
            m.set("diffuseColor", " ".join(f"{srgb_to_linear(v):.4f}" for v in rgb) + f" {alpha[0]}")
            continue
        img = read_image(files[tex.get("fileId")])
        if img is None:
            continue
        name = new_name(files[tex.get("fileId")], rgb)
        out.append((name, recolor(img, rgb)))
        if files_el is None:
            files_el = root.makeelement("Files", {})
            root.insert(0, files_el)
        el = files_el.makeelement("File", {"fileId": str(next_id), "filename": name})
        files_el.append(el)
        tex.set("fileId", str(next_id))
        files[str(next_id)] = name
        next_id += 1
    return out


def copy_name(filename, rgb):
    """Den omfärgade texturens namn: samma mapp, färgen i namnet."""
    stem = re.sub(r"\.[^./]+$", "", filename)
    return f"{stem}_{hex_of(rgb)[1:]}.dds"
