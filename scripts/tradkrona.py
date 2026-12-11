"""Fri höjd under trädkronan: prydnadsträd med lyft krona, för alléer och gårdsträd.

Spelets stora lövträd har grenverket nära marken, och kollisionen sitter på stammens nät (formtyp 4) med de grova
grenarna, så att maskinerna fastnar i en allé. Ett träd, en trädrad eller en plantering i byggeditorn (ritningar.json) med "fri_hojd" (meter) får i
stället en egen kopia av spelets träd i kartan, maps/trees/kronlyft/<storlek>_f<decimeter>.i3d
(fs25_objects.tree_file):

- Nätet: allt ovanför lägsta grenen flyttas upp, och stammen under den sträcks i höjdled (lift_y), så att kronan
  behåller sin form och bara stammen blir längre. Barkens uv följer med, så att barken inte sträcks. Formerna
  skrivs direkt i filen (IndexedTriangleSet), med trädets material, som pekar på spelets texturer och shader
  ($data/...). Alla LOD-nivåer lyfts på samma sätt. Lövens generic-data följer med (g), och tangenterna räknar
  spelet fram (tangent="true"), som GIANTS exportör gör.
- Kollisionen: bara en cylinder runt stammen, upp en bit in i kronan. Grenarna har ingen kollision, och ingen form
  har splitType, så trädet går inte att fälla. Det är ett prydnadsträd.

Reservläget "strack" (miljövariabeln KRONLYFT_LAGE=strack) behåller spelets egna former och sträcker hela trädet i
höjdled, högst STRACK_MAX gånger, med samma stamkollision. Det används om spelets trädshader inte klarar de omskrivna
formerna. Kronan når då inte lika högt, men maskinerna fastnar inte i grenarna.

Måtten (stammens radie och höjden till lägsta gren) mäts i trädets första LOD-nivå (measure) och sparas i
build/modeller/tradkrona.json. Byggeditorn visar dem och varnar för trädrader med låg krona över en väg. 3D-vyn
visar samma träd som bygget (modeller.convert med "|kronlyft=" i referensen, som anropar apply här).

    python scripts/tradkrona.py --info oak_stage04          # trädets noder, kollision, hörnattribut och mått
    python scripts/tradkrona.py --mat                       # mät alla svenska träd i spelet
"""
import argparse
import copy
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

import numpy as np

import fs25_objects as obj
import modeller

TYP_STAM, TYP_LOV = 4, 5        # formtyperna för stammen och löven i spelets .shapes-filer
VERSION = 3                     # ändras när mätningen eller lyftet räknas annorlunda (cachen görs om)
STEG = 0.5                      # m, den fria höjden avrundas hit, så att det blir få trädfiler
MIN_FRI, MAX_FRI = 2.0, 8.0     # m
ALLE = 4.5                      # m, vanlig fri höjd i en allé (och gränsen för byggeditorns varning)
ROT = 0.5                       # m, rotbenen: hörn under den här höjden räknas inte som grenar
MARGINAL = 0.35                 # m utanför stammen innan ett hörn räknas som gren
SKIVA = 0.25                    # m, höjden på skivorna som stammens radie mäts i
BROST = 1.5                     # m, stammens radie mäts mellan ROT och den här höjden (ungefär brösthöjd)
SKARV = 0.1                     # m under lägsta gren där stammen slutar sträckas
STRACK_MAX = 1.5                # reservläget sträcker trädet högst så här mycket
LAGE = os.environ.get("KRONLYFT_LAGE", "nat")      # "nat" (formerna skrivs om) eller "strack" (reservläget)
SEGMENT = 12                    # stamkollisionens cylinder
# Som broarna (broar.COLLISION): fast föremål som fordonen kör emot.
COLLISION = {"static": "true", "collisionFilterGroup": "0x100", "collisionFilterMask": "0xfffff9c3"}
# Fysiken på spelets former som tas bort: kollision, fällning (split) och massa.
PHYSICS = {"static", "dynamic", "kinematic", "compound", "compoundChild", "collision", "collisionMask",
           "collisionFilterGroup", "collisionFilterMask", "trigger", "density", "solverIterationCount", "ccd",
           "restitution", "staticFriction", "dynamicFriction", "linearDamping", "angularDamping", "mass",
           "splitType", "splitMinU", "splitMinV", "splitMaxU", "splitMaxV", "splitUvWorldScale"}
CACHE = modeller.OUT / "tradkrona.json"
FILE = re.compile(r"^(?P<stage>[A-Za-z]+_[A-Za-z0-9_]+?)_f(?P<dm>\d{2,3})\.i3d$")


def round_free(v):
    """Den fria höjden avrundad till STEG och inom MIN_FRI..MAX_FRI, eller None (spelets eget träd)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return min(max(round(v / STEG) * STEG, MIN_FRI), MAX_FRI)


def parse_file(filename):
    """(storlek, fri höjd) ur en kronlyft-fils sökväg (fs25_objects.tree_file), annars None."""
    if not filename.startswith(obj.KRONLYFT_DIR + "/"):
        return None
    m = FILE.match(PurePosixPath(filename).name)
    return (m.group("stage"), int(m.group("dm")) / 10) if m else None


# --- Mätning ------------------------------------------------------------------------------------------
def measure_points(pts, trunk=None):
    """Måtten för ett träd ur dess hörn i trädets ram (y uppåt, marken vid y = 0): stammens mitt och radie, höjden
    till lägsta gren, höjden och kronans radie. trunk: stammens egna hörn (formtyp 4), som stammens mitt och radie
    mäts på, så att löv och kvistar nära marken inte gör stammen bredare; annars alla hörn.

    Stammen mäts på stammens eget nät som medianen av skivorna (SKIVA m höga) mellan rotbenen och BROST, eftersom
    nätet smalnar av uppåt. Utan stammens nät är stammen den smalaste skivan mellan rotbenen och halva höjden: där
    når nästan inga hörn längre ut än barken. Lägsta gren är det lägsta hörnet ovanför rotbenen som ligger mer än
    MARGINAL m utanför stammen."""
    p = np.asarray(pts, dtype=float).reshape(-1, 3)
    p = p[np.isfinite(p).all(axis=1)]
    if len(p) < 8:
        raise modeller.ModelError("trädet har för få hörn att mäta")
    y = p[:, 1]
    top = float(y.max())
    t = p
    if trunk is not None:
        t = np.asarray(trunk, dtype=float).reshape(-1, 3)
        t = t[np.isfinite(t).all(axis=1)]
        if len(t) < 8:
            t = p
    ty = t[:, 1]
    base = t[(ty >= 0) & (ty < max(ROT, top * 0.05))]
    if len(base) < 3:
        base = t[ty <= np.quantile(ty, 0.05)]
    cx, cz = float(np.median(base[:, 0])), float(np.median(base[:, 2]))
    r = np.hypot(p[:, 0] - cx, p[:, 2] - cz)
    tr = np.hypot(t[:, 0] - cx, t[:, 2] - cz)
    def slice_radii(lo_y, hi_y):
        out = []
        for lo in np.arange(lo_y, hi_y, SKIVA):
            sel = (ty >= lo) & (ty < lo + SKIVA)
            if sel.sum() >= 4:
                out.append(float(np.quantile(tr[sel], 0.9)))
        return out
    low = slice_radii(ROT, BROST) if t is not p and top > BROST * 2 else []
    if low:                                      # stammens eget nät: radien vid marken (ungefär brösthöjd)
        stam = float(np.median(low))
    else:                                        # alla hörn: den smalaste skivan, där inga grenar når ut
        radii = slice_radii(min(ROT, top / 4), max(top / 2, ROT + SKIVA))
        stam = min(radii) if radii else float(np.quantile(tr, 0.1))
    stam = min(max(stam, 0.05), 2.0)
    branch = (r > stam * 1.5 + MARGINAL) & (y > ROT)
    gren = float(y[branch].min()) if branch.any() else top
    return {"mitt": [round(cx, 3), round(cz, 3)], "stam": round(stam, 3), "gren": round(gren, 2),
            "hojd": round(top, 2), "krona": round(float(r.max()), 2)}


def _source(stage):
    """(Source, i3d-referensen, i3d-roten) för spelets träd."""
    art = stage.split("_")[0]
    if art in obj.PREFAB_TREES:
        raise modeller.ModelError(f"{stage} är ett prefab-träd (gran), bara spelets egna träd kan få lyft krona")
    ref = obj.tree_file(art, stage)
    src = modeller.Source(ref)
    return src, ref, ET.fromstring(src.read(ref))


def _decode(src, ref, root):
    shapes_el = root.find("Shapes")
    ext = shapes_el.get("externalShapesFile") if shapes_el is not None else None
    if not ext:
        raise modeller.ModelError("trädets i3d-fil har inga externa former (.i3d.shapes)")
    _version, shapes, _errors = modeller.decode_shapes(src.read(modeller.Source.join(ref, ext)))
    return shapes


def measure_scene(scene, shapes):
    """measure_points för de synliga formerna i första LOD-nivån (modeller.visible_shapes). Stammen mäts på
    stammens form (typ 4 i spelets .shapes-fil) om den finns."""
    pts, trunk = [], []
    for sid, _mats, m in modeller.visible_shapes(scene):
        s = shapes.get(sid)
        if s is not None:
            pts.append(s["pos"].astype(float) @ m[:3, :3].T + m[:3, 3])
            if s.get("typ") == TYP_STAM:
                trunk.append(pts[-1])
    if not pts:
        raise modeller.ModelError("trädet har inga synliga former")
    return measure_points(np.vstack(pts), np.vstack(trunk) if trunk else None)


def _cache():
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def cached():
    """{storlek: mått} som redan är mätta (för byggeditorns trädlista)."""
    return {k: v for k, v in _cache().items() if v.get("v") == VERSION and "gren" in v}


def measure(stage):
    """Måtten för en trädstorlek (measure_points), mätta en gång och sparade i CACHE."""
    hit = cached().get(stage)
    if hit:
        return hit
    src, ref, root = _source(stage)
    info = {**measure_scene(root.find("Scene"), _decode(src, ref, root)), "v": VERSION}
    data = _cache()
    data[stage] = info
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return info


# --- Lyftet --------------------------------------------------------------------------------------------
def lift_y(y, gren, fri):
    """Höjderna efter lyftet: ovanför lägsta gren (minus SKARV) flyttas allt upp med fri - gren, och stammen under
    sträcks så att den möter kronan. Under marken ändras inget."""
    y = np.asarray(y, dtype=float)
    d = fri - gren
    if d <= 0:
        return y.copy()
    cut = max(gren - SKARV, 0.3)
    k = (cut + d) / cut
    return np.where(y < 0, y, np.where(y < cut, y * k, y + d))


def stretch(info, fri):
    """Reservlägets sträckning i höjdled (högst STRACK_MAX)."""
    return min(max(fri / max(info["gren"], 0.3), 1.0), STRACK_MAX)


def _all_shapes(scene):
    """[(nod, världsmatris)] för varje form i scenen, alla LOD-nivåer och dolda delar, i trädets ram."""
    out = []

    def walk(node, parent):
        m = parent @ modeller._matrix(node)
        if node.tag == "Shape" and node.get("shapeId"):
            out.append((node, m))
        for k in node:
            if k.tag in ("TransformGroup", "Shape", "Light", "Camera"):
                walk(k, m)
    for top in scene:
        walk(top, np.eye(4))
    return out


def _trunk_uv(pos_t, new_y, uv, info, cut):
    """Barkens uv efter sträckningen: följer barkens v höjden (i hörnen nära stammen under kronan) flyttas v lika
    mycket som hörnet flyttades, så att barken får samma täthet som förut. Annars som den var."""
    if uv is None:
        return None
    cx, cz = info["mitt"]
    r = np.hypot(pos_t[:, 0] - cx, pos_t[:, 2] - cz)
    sel = (r <= info["stam"] * 1.5 + MARGINAL) & (pos_t[:, 1] >= 0) & (pos_t[:, 1] < cut)
    if sel.sum() < 6:
        return uv
    y0, v0 = pos_t[sel, 1], uv[sel, 1].astype(float)
    if np.ptp(y0) < 0.2 or np.ptp(v0) < 1e-6:
        return uv
    corr = np.corrcoef(y0, v0)[0, 1]
    if not np.isfinite(corr) or abs(corr) < 0.9:
        return uv
    slope = np.polyfit(y0, v0, 1)[0]
    out = uv.astype(np.float32).copy()
    out[sel, 1] = v0 + slope * (new_y[sel] - y0)
    return out


def apply(scene, shapes, info, fri, lage=None):
    """Lyfter trädet i scenen till fri höjd. Returnerar (scen, former) för modeller.convert och bygget: i läget "nat"
    nya former (samma id, hörnen flyttade), i läget "strack" en kopia av scenen sträckt i höjdled."""
    lage = lage or LAGE
    if lage == "strack":
        s = stretch(info, fri)
        out = ET.Element("Scene")
        group = ET.SubElement(out, "TransformGroup", {"name": "kronlyft", "scale": f"1 {s:.4f} 1"})
        for top in scene:
            group.append(copy.deepcopy(top))
        return out, shapes
    cut = max(info["gren"] - SKARV, 0.3)
    new = dict(shapes)
    done = set()
    for node, m in _all_shapes(scene):
        sid = int(node.get("shapeId"))
        s = shapes.get(sid)
        if s is None or sid in done:
            continue
        done.add(sid)
        m3, t = m[:3, :3], m[:3, 3]
        pos_t = s["pos"].astype(float) @ m3.T + t
        new_y = lift_y(pos_t[:, 1], info["gren"], fri)
        moved = pos_t.copy()
        moved[:, 1] = new_y
        local = (moved - t) @ np.linalg.inv(m3).T
        new[sid] = {**s, "pos": local.astype(np.float32), "uv": _trunk_uv(pos_t, new_y, s.get("uv"), info, cut)}
    return scene, new


# --- Trädfilen i kartan ---------------------------------------------------------------------------------
def _absolute(root, ref):
    """Spelets i3d-fil kopierad till kartan: filerna pekar på spelets ($data/...)."""
    for f in root.iter("File"):
        fn = (f.get("filename") or "").replace("\\", "/")
        if fn and not fn.startswith("$"):
            f.set("filename", modeller.Source.join(ref, fn))
    shapes_el = root.find("Shapes")
    ext = shapes_el.get("externalShapesFile") if shapes_el is not None else None
    if ext and not ext.startswith("$"):
        shapes_el.set("externalShapesFile", modeller.Source.join(ref, ext))


def _strip(node):
    """Ingen fysik på spelets former: ingen kollision och ingen fällning."""
    for a in list(node.attrib):
        if a in PHYSICS or a.startswith("split") or a.startswith("collision"):
            del node.attrib[a]


def _f(v):
    return f"{float(v):.6g}"                    # som GIANTS exportör: millimeter även i toppen av ett 25 m träd


def write_its(shapes_el, shape_id, name, s):
    """En form direkt i i3d-filen (IndexedTriangleSet), med normaler, uv-kanalerna, hörnfärgen och generic-data
    som finns."""
    pos, n = s["pos"], len(s["pos"])
    has = {k: s.get(k) is not None and len(s[k]) == n for k in ("nrm", "uv", "uv1", "uv2", "uv3", "farg", "gen")}
    its = ET.SubElement(shapes_el, "IndexedTriangleSet", {"name": name, "shapeId": str(shape_id)})
    attrs = {"count": str(n)}
    if has["nrm"]:
        attrs["normal"] = "true"
    for k, a in (("uv", "uv0"), ("uv1", "uv1"), ("uv2", "uv2"), ("uv3", "uv3")):
        if has[k]:
            attrs[a] = "true"
    if has["farg"]:
        attrs["color"] = "true"
    if has["gen"]:                               # lövens referens till sin gren (vinden), som GIANTS exportör skriver den
        attrs["generic"] = "true"
    if s.get("tan"):                             # spelet räknar fram tangenterna själv (exportören skriver inga värden)
        attrs["tangent"] = "true"
    vs = ET.SubElement(its, "Vertices", attrs)
    for i in range(n):
        v = {"p": " ".join(_f(c) for c in pos[i])}
        if has["nrm"]:
            v["n"] = " ".join(_f(c) for c in s["nrm"][i])
        for k, a in (("uv", "t0"), ("uv1", "t1"), ("uv2", "t2"), ("uv3", "t3")):
            if has[k]:
                v[a] = " ".join(_f(c) for c in s[k][i])
        if has["farg"]:
            v["c"] = " ".join(_f(c) for c in s["farg"][i])
        if has["gen"]:
            v["g"] = _f(s["gen"][i])
        ET.SubElement(vs, "v", v)
    idx = np.asarray(s["idx"]).reshape(-1, 3)
    ts = ET.SubElement(its, "Triangles", {"count": str(len(idx))})
    for a, b, c in idx:
        ET.SubElement(ts, "t", {"vi": f"{a} {b} {c}"})
    parts = s.get("parts") or [[0, len(s["idx"])]]
    subs = ET.SubElement(its, "Subsets", {"count": str(len(parts))})
    flat = np.asarray(s["idx"])
    for first, count in parts:
        sel = flat[first:first + count]
        lo, hi = (int(sel.min()), int(sel.max())) if len(sel) else (0, -1)
        ET.SubElement(subs, "Subset", {"firstVertex": str(lo), "numVertices": str(hi - lo + 1),
                                       "firstIndex": str(first), "numIndices": str(count)})
    return its


def cylinder(cx, cz, radius, height, segments=SEGMENT):
    """Stamkollisionens cylinder (med lock) som form: {"pos", "nrm", "idx", "parts"}."""
    pos, nrm = [], []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        x, z = math.cos(a), math.sin(a)
        for yy in (0.0, height):
            pos.append([cx + radius * x, yy, cz + radius * z])
            nrm.append([x, 0.0, z])
    bottom, top = len(pos), len(pos) + 1
    pos += [[cx, 0.0, cz], [cx, height, cz]]
    nrm += [[0, -1, 0], [0, 1, 0]]
    idx = []
    for i in range(segments):
        a0, a1, b0, b1 = 2 * i, 2 * i + 1, 2 * ((i + 1) % segments), 2 * ((i + 1) % segments) + 1
        idx += [a0, b0, a1, a1, b0, b1, bottom, b0, a0, top, a1, b1]
    idx = np.array(idx, dtype=np.uint32)
    return {"pos": np.array(pos, dtype=np.float32), "nrm": np.array(nrm, dtype=np.float32), "idx": idx,
            "parts": [[0, len(idx)]]}


def _collision(scene, shapes_el, shape_id, info, fri, mat_id, nid):
    top = min(info["hojd"], fri + 1.5)
    s = cylinder(info["mitt"][0], info["mitt"][1], max(info["stam"], 0.12), max(top, 1.0))
    write_its(shapes_el, shape_id, "stamkollision", s)
    ET.SubElement(scene, "Shape", {"name": "stamkollision", "shapeId": str(shape_id), "nodeId": str(nid),
                                   "materialIds": str(mat_id), "nonRenderable": "true", "castsShadows": "false",
                                   "receiveShadows": "false", **COLLISION})


def _max_node(root):
    ids = [int(n.get("nodeId")) for n in root.iter() if (n.get("nodeId") or "").isdigit()]
    return max(ids, default=0)


def _first_material(root):
    m = root.find("Materials/Material")
    return int(m.get("materialId")) if m is not None else 1


def build_files(stage, fri, root, shapes, info, ref, lage=None):
    """{filnamn: i3d-roten} för trädet med lyft krona (filnamnen relativt KRONLYFT_DIR). root: spelets i3d-fil."""
    lage = lage or LAGE
    name = PurePosixPath(obj.tree_file(stage.split("_")[0], stage, fri)).name
    root = copy.deepcopy(root)
    _absolute(root, ref)
    scene = root.find("Scene")
    for node in scene.iter("Shape"):
        _strip(node)
    if lage == "strack":                         # spelets former, sträckta; kollisionen i en egen fil runt den
        bild_name = name.replace(".i3d", "_bild.i3d")
        new_scene, _ = apply(scene, shapes, info, fri, "strack")
        new_scene[0].set("nodeId", str(_max_node(root) + 1))
        at = list(root).index(scene)
        root.remove(scene)
        root.insert(at, new_scene)
        top = ET.Element("i3D", {"name": stage + "_kronlyft", "version": root.get("version", "1.6")})
        ET.SubElement(ET.SubElement(top, "Files"), "File", {"fileId": "1", "filename": bild_name})
        mats = ET.SubElement(top, "Materials")
        ET.SubElement(mats, "Material", {"name": "stamkollision", "materialId": "1", "diffuseColor": "0.4 0.3 0.2 1"})
        shapes_el = ET.SubElement(top, "Shapes")
        sc = ET.SubElement(top, "Scene")
        ET.SubElement(sc, "ReferenceNode", {"name": stage, "referenceId": "1", "nodeId": "1"})
        _collision(sc, shapes_el, 1, info, info["gren"] * stretch(info, fri), 1, 2)
        return {name: top, bild_name: root}
    new_scene, new_shapes = apply(scene, shapes, info, fri, "nat")
    shapes_el = root.find("Shapes")
    for k in list(shapes_el.attrib):
        del shapes_el.attrib[k]
    for k in list(shapes_el):
        shapes_el.remove(k)
    ids = {}
    for node, _m in _all_shapes(new_scene):
        sid = int(node.get("shapeId"))
        if node.get("nonRenderable") == "true" or sid not in new_shapes:     # kollisionsformer: bara noden blir kvar
            node.tag = "TransformGroup"
            for a in ("shapeId", "materialIds", "nonRenderable", "castsShadows", "receiveShadows"):
                node.attrib.pop(a, None)
            continue
        if sid not in ids:
            ids[sid] = len(ids) + 1
            write_its(shapes_el, ids[sid], new_shapes[sid]["name"] or f"form{sid}", new_shapes[sid])
        node.set("shapeId", str(ids[sid]))
    _collision(new_scene, shapes_el, len(ids) + 1, info, fri, _first_material(root), _max_node(root) + 1)
    return {name: root}


def build(stage, fri, maps_dir, lage=None):
    """Skriver trädet med lyft krona till kartan. Returnerar (sökvägen i kartan, måtten) eller (None, måtten) när
    trädets grenar redan sitter högre än fri."""
    fri = round_free(fri)
    info = measure(stage)
    if fri is None or info["gren"] >= fri:
        return None, info
    src, ref, root = _source(stage)
    shapes = _decode(src, ref, root)
    files = build_files(stage, fri, root, shapes, info, ref, lage)
    folder = Path(maps_dir) / obj.KRONLYFT_DIR
    folder.mkdir(parents=True, exist_ok=True)
    for fn, r in files.items():
        ET.indent(r, space=" ")
        ET.ElementTree(r).write(folder / fn, encoding="iso-8859-1", xml_declaration=True)
    return obj.tree_file(stage.split("_")[0], stage, fri), info


def install(maps_dir, trees):
    """Träden [(e, n, storlek, fil[, vridning])] med kronlyft-filer (fs25_objects.tree_file med fri höjd): filerna
    skrivs till kartan. Ett träd vars fil inte går att göra, eller vars grenar redan sitter högre, får spelets
    eget träd. Returnerar träden och {storlek: antal träd med lyft krona}."""
    wanted = sorted({t[3] for t in trees if parse_file(t[3])})
    if not wanted:
        return trees, {}
    done = {}
    for fn in wanted:
        stage, fri = parse_file(fn)
        try:
            path, info = build(stage, fri, maps_dir)
            done[fn] = path
            if path is None:
                print(f"  Kronlyft: {stage} har redan grenarna på {info['gren']:.1f} m, spelets träd används")
        except (modeller.ModelError, ET.ParseError, OSError) as e:
            done[fn] = None
            print(f"  Kronlyft: {stage} går inte att lyfta ({e}), spelets träd används")
    out, counts = [], {}
    for t in trees:
        hit = parse_file(t[3])
        if not hit:
            out.append(t)
            continue
        stage = hit[0]
        path = done.get(t[3])
        if path:
            counts[stage] = counts.get(stage, 0) + 1
            out.append((*t[:3], path, *t[4:]))
        else:
            out.append((*t[:3], obj.tree_file(stage.split("_")[0], stage), *t[4:]))
    return out, counts


# --- Kommandoraden --------------------------------------------------------------------------------------
def info_text(stage):
    """Trädets noder, fysik, hörnattribut och mått, för att se var kollisionen sitter."""
    src, ref, root = _source(stage)
    lines = [f"{ref}"]
    mats = {m.get("materialId"): m for m in root.iter("Material")}
    files = {f.get("fileId"): f.get("filename") for f in root.iter("File")}

    def walk(node, depth):
        if node.tag not in ("TransformGroup", "Shape", "ReferenceNode"):
            return
        keys = ("shapeId", "lodDistance", "nonRenderable", "visibility", "materialIds", "clipDistance")
        a = " ".join(f"{k}={node.get(k)}" for k in keys if node.get(k))
        phys = " ".join(f"{k}={v}" for k, v in node.attrib.items() if k in PHYSICS or k.startswith(("split", "collision")))
        lines.append("  " * depth + f"{node.tag} '{node.get('name')}' {a}" + (f"  FYSIK: {phys}" if phys else ""))
        for k in node:
            walk(k, depth + 1)
    for top in root.find("Scene"):
        walk(top, 1)
    for mid, m in mats.items():
        shader = files.get(m.get("customShaderId") or "", "")
        lines.append(f"  material {mid} '{m.get('name')}' shader={shader} variation={m.get('customShaderVariation')}")
    shapes = _decode(src, ref, root)
    for sid, s in sorted(shapes.items()):
        extra = [k for k in ("nrm", "uv", "uv1", "uv2", "uv3", "farg") if s.get(k) is not None]
        extra += ["tangenter"] * bool(s.get("tan")) + ["generic"] * (s.get("gen") is not None)
        if s.get("fasten"):
            extra.append(f"{s['fasten']} fästen")
        typ = {TYP_STAM: " (stam)", TYP_LOV: " (löv)"}.get(s.get("typ"), "")
        lines.append(f"  form {sid} '{s['name']}' typ {s.get('typ', '?')}{typ}: {len(s['pos'])} hörn, "
                     f"{len(s['idx']) // 3} trianglar, {', '.join(extra)}")
    info = measure_scene(root.find("Scene"), shapes)
    lines.append(f"  mått: stam {info['stam']} m, lägsta gren {info['gren']} m, höjd {info['hojd']} m, "
                 f"krona {info['krona']} m, mitt {info['mitt']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--info", nargs="+", metavar="STORLEK", help="trädets noder och mått, t.ex. oak_stage04")
    ap.add_argument("--mat", action="store_true", help="mät alla svenska träd i spelet")
    args = ap.parse_args()
    if args.info:
        for stage in args.info:
            try:
                print(info_text(stage))
            except modeller.ModelError as e:
                print(f"{stage}: {e}")
        return 0
    if args.mat:
        for art, (name, stages, swedish) in obj.TREE_SPECIES.items():
            if not swedish or art in obj.PREFAB_TREES:
                continue
            for st in stages:
                try:
                    i = measure(f"{art}_{st}")
                    print(f"{name:20} {st:16} grenar från {i['gren']:5.1f} m, höjd {i['hojd']:5.1f} m, stam {i['stam']:.2f} m")
                except modeller.ModelError as e:
                    print(f"{name:20} {st:16} {e}")
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
