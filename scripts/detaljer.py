"""Staket och dekorationer från byggeditorns läge Detaljer: fasta modeller i kartans i3d, som miljöbyggnaderna.

Ritningarna (maps/<namn>/ritningar.json, se drawings.py):

- {"kind": "dekoration", "modell": {...}, "points": [[x, y]], "vridning": grader, "skala": [x, y, z], "lyft": m}:
  en modell på en punkt, till exempel en flaggstång, en bänk eller en brevlåda. Modellens origo står på marken.
- {"kind": "staket", "modell": {...}, "stolpe": {...}, "points": linje, "avstand": m, "luta": bool,
  "strack": bool, "vridning": grader, "skala": [x, y, z], "lyft": m}: modellen (en sektion) upprepas längs
  varje sträcka mellan två punkter, och stolpen står i varje skarv och i ändarna.

"modell" och "stolpe" är {"fil", "nod", "matt", "mitt"} (sparfiler.DetailModel): byggnadens XML eller en i3d-fil
ur katalogen, och valfritt en del av den (en nod i i3d-filens scen, modeller.split_part). Många staket har alla
delar (stolpar, sektioner, grindar) i samma i3d-fil, och då väljs sektionen och stolpen var för sig. Måtten ("matt",
"mitt") läses av byggeditorn ur modellen när den väljs (modeller.convert, "bbox"), så att editorn och bygget lägger
ut modellerna likadant. layout() och layout() i editor/src/lib/detaljer.ts räknar på samma sätt.

Ett staket: sektionens längsta vågräta sida (x eller z i modellen) läggs längs linjen. Varje sträcka delas i så
många sektioner som får plats med avståndet ("avstand", standard sektionens egen längd), och med "strack" (standard)
sträcks eller krymps sektionerna så att de möts precis i skarvarna. Sektionens mitt (bbox) står mitt på sin bit av
linjen. Med "luta" lutar sektionen med marken mellan bitens ändar, annars står den vågrätt på markens höjd i mitten.

Modellerna kopieras in i kartan som miljöbyggnadernas (miljobyggnader.install), så moddarna blir inga beroenden.
En del ur en modell blir en egen kopia av i3d-filen med bara den noden i scenen (install). Spelets modeller
($data/...) används som de är när hela modellen visas. En del ur spelets modell blir en kopia i kartan som pekar
på spelets filer ($data/...), både texturerna och formerna (.i3d.shapes).
"""
import hashlib
import math
import posixpath
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

import miljobyggnader
import modeller

KINDS = ("staket", "dekoration")
SECTION = 2.5                   # m, sektionens längd när modellens mått saknas
MIN_SECTION = 0.2               # m, kortaste sektion och avstånd
MAX_INSTANCES = 20000           # modeller från alla staket och dekorationer tillsammans
KEEP = ("Asset", "Files", "Materials", "Shapes", "Dynamics", "Scene", "UserAttributes")   # i en dels i3d-fil


def model_ref(m):
    """Referensen till modellen eller delen, som i modeller.py: fil, och "#nod" för en del."""
    return m["fil"] + (modeller.PART_SEP + m["nod"] if m.get("nod") else "")


def _size(m):
    """(storlek [x, y, z], mitt [x, y, z]) ur modellens mått, med standardvärden för det som saknas."""
    size = list(m.get("matt") or [SECTION, 1.0, 0.2])
    mid = list(m.get("mitt") or [0.0, 0.0, 0.0])
    return [max(float(v), 0.0) for v in size], [float(v) for v in mid]


def along_z(m):
    """Sektionens längsta vågräta sida är modellens z (annars x)."""
    size, _ = _size(m)
    return size[2] > size[0]


def section_length(m):
    """Sektionens längd längs linjen, m (utan skala)."""
    size, _ = _size(m)
    return max(size[2] if along_z(m) else size[0], MIN_SECTION)


def _num(v, default):
    try:
        return float(v) if v is not None else default
    except (TypeError, ValueError):
        return default


def _instance(ref, x, y, rot, scale, mid=(0.0, 0.0), alfa=0.0, ends=None, lyft=0.0):
    """En modell i kartan. x, y i meter från kartans mitt, rot spelets y-vridning (grader), scale i modellens
    ram, mid (x, z) i modellens ram flyttas till (x, y), alfa vrider modellen före lutningen (en sektion längs z),
    ends: bitens ändar när sektionen lutar med marken."""
    return {"ref": ref, "x": round(x, 3), "y": round(y, 3), "rot": round(rot, 3), "skala": [round(v, 4) for v in scale],
            "mitt": [round(mid[0], 3), round(mid[1], 3)], "alfa": alfa, "ends": ends, "lyft": round(lyft, 3)}


def layout(d):
    """Modellerna för en ritning (staket eller dekoration) som en lista med _instance(), i ritningens koordinater."""
    m = d.get("modell")
    pts = [tuple(map(float, p)) for p in d.get("points") or []]
    if not m or not m.get("fil") or not pts:
        return []
    scale = [_num(v, 1.0) for v in (d.get("skala") or (1, 1, 1))][:3]
    turn, lyft = _num(d.get("vridning"), 0.0), _num(d.get("lyft"), 0.0)
    if d.get("kind") == "dekoration":
        return [_instance(model_ref(m), pts[0][0], pts[0][1], turn, scale, lyft=lyft)]
    if d.get("kind") != "staket" or len(pts) < 2:
        return []
    out, ref = [], model_ref(m)
    _, mid = _size(m)
    z = along_z(m)
    k = 2 if z else 0                                         # skalans index längs linjen
    own = section_length(m)
    gap = max(_num(d.get("avstand"), own * scale[k]), MIN_SECTION)
    stretch = d.get("strack") is not False
    posts = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        length = math.hypot(bx - ax, by - ay)
        if length < 1e-6:
            continue
        ux, uy = (bx - ax) / length, (by - ay) / length
        theta = math.degrees(math.atan2(uy, ux))
        n = max(1, math.floor(length / gap + 0.5))         # som Math.round i byggeditorn
        step = length / n
        sc = list(scale)
        if stretch:
            sc[k] = step / own
        for i in range(n):
            s0, s1 = i * step, (i + 1) * step
            a, b = (ax + ux * s0, ay + uy * s0), (ax + ux * s1, ay + uy * s1)
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            out.append(_instance(ref, cx, cy, theta + turn, sc, (mid[0], mid[2]), 90.0 if z else 0.0,
                                 [[round(v, 3) for v in a], [round(v, 3) for v in b]] if d.get("luta") else None, lyft))
            posts.append((a, theta))
        posts.append(((bx, by), theta))
    p = d.get("stolpe")
    if p and p.get("fil"):
        _, pm = _size(p)
        seen = set()
        for (x, y), theta in posts:
            key = (round(x, 2), round(y, 2))
            if key in seen:
                continue
            seen.add(key)
            out.append(_instance(model_ref(p), x, y, theta + turn, (1.0, 1.0, 1.0), (pm[0], pm[2]), lyft=lyft))
    return out


def instances(drawings):
    """Alla staketens och dekorationernas modeller, högst MAX_INSTANCES."""
    out = []
    for d in drawings:
        if d.get("kind") in KINDS:
            out += layout(d)
    if len(out) > MAX_INSTANCES:
        print(f"  Staket och dekorationer: {len(out)} modeller, bara de första {MAX_INSTANCES} kommer med")
        out = out[:MAX_INSTANCES]
    return out


def items(insts):
    """Modellerna (utan del) som miljobyggnader.install ska lägga in: [{"filename"}]."""
    return [{"filename": f} for f in sorted({modeller.split_part(it["ref"])[0] for it in insts})]


def _node_ids(node):
    return {n.get("nodeId") for n in node.iter() if n.get("nodeId")}


def _trim(root, nod):
    """Bara delen nod kvar i i3d-filens scen (modeller.part_root), och det som hör till den."""
    scene = root.find("Scene")
    if scene is None:
        raise modeller.ModelError("i3d-filen saknar <Scene>")
    part = modeller.part_root(modeller.find_node(scene, nod))
    for k in list(scene):
        scene.remove(k)
    scene.append(part)
    for k in list(root):
        if k.tag not in KEEP:
            root.remove(k)
    ua = root.find("UserAttributes")
    if ua is not None:
        keep = _node_ids(part)
        for a in list(ua):
            if a.get("nodeId") not in keep:
                ua.remove(a)
    return root


def _absolute(root, i3d_ref):
    """Spelets i3d-fil kopierad till kartan: sökvägarna pekar på spelets filer ($data/...)."""
    for f in root.iter("File"):
        fn = (f.get("filename") or "").replace("\\", "/")
        if fn and not fn.startswith("$"):
            f.set("filename", modeller.Source.join(i3d_ref, fn))
    shapes = root.find("Shapes")
    if shapes is not None and shapes.get("externalShapesFile") and not shapes.get("externalShapesFile").startswith("$"):
        shapes.set("externalShapesFile", modeller.Source.join(i3d_ref, shapes.get("externalShapesFile")))


def install(maps_dir, insts, refs):
    """i3d-filerna för delarna. refs: miljobyggnader.install() för modellerna utan del. Returnerar {ref: sökväg i
    kartans i3d} för alla modeller som kom in i kartan, med och utan del. Det som inte gick att lägga in skrivs ut
    och hoppas över."""
    out, failed = {}, set()
    for ref in sorted({it["ref"] for it in insts}):
        base, nod = modeller.split_part(ref)
        full = refs.get(base)                   # item_key för en modell utan färger är filen
        if full is None:
            failed.add(base)
            continue
        if not nod:
            out[ref] = full
            continue
        name = hashlib.sha1(nod.encode()).hexdigest()[:8]
        try:
            if full.startswith("$"):            # spelets modell: en kopia i kartan som pekar på spelets filer
                root = ET.fromstring(modeller.Source(full).read(full))
                _absolute(root, full)
                rel = f"{miljobyggnader.DIR}/spelet/{PurePosixPath(full).stem}_d{name}.i3d"
            else:                               # moddens kopia i kartan: delen bredvid, med samma relativa sökvägar
                root = ET.parse(Path(maps_dir) / full).getroot()
                stem = PurePosixPath(full)
                rel = str(stem.with_name(f"{stem.stem}_d{name}.i3d"))
            _trim(root, nod)
            dest = Path(maps_dir) / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            ET.ElementTree(root).write(dest, encoding="iso-8859-1", xml_declaration=True)
            out[ref] = posixpath.normpath(rel)
        except (modeller.ModelError, ET.ParseError, OSError) as e:
            print(f"  Staket och dekorationer: delen {nod} ur {base} går inte att lägga in ({e}), hoppas över")
    for base in sorted(failed):
        print(f"  Staket och dekorationer: {base} går inte att lägga in i kartan, hoppas över")
    return out


def _pose(it, world, height_at):
    """(spelets x, höjd, z, lutning i grader) för en modell."""
    e, n = world.e0 + it["x"], world.n0 + it["y"]
    gx, gz = world.xz(e, n)
    if it.get("ends"):
        (ax, ay), (bx, by) = it["ends"]
        ha, hb = height_at(world.e0 + ax, world.n0 + ay), height_at(world.e0 + bx, world.n0 + by)
        return gx, (ha + hb) / 2, gz, math.degrees(math.atan2(hb - ha, math.hypot(bx - ax, by - ay) or 1.0))
    return gx, height_at(e, n), gz, 0.0


def add_to_i3d(root, insts, refs, world, height_at, nid, add_file):
    """Modellerna i kartans scen. Vridningen delas på noder med en axel var (y, lutningen kring z, och sektionens
    vridning kring y med skalan), så att ordningen mellan axlarna aldrig spelar roll:
    flytt · vridning(y) · lutning(z) · alfa(y) · skala · (−mitt)."""
    insts = [it for it in insts if it["ref"] in refs and abs(it["x"]) <= world.half and abs(it["y"]) <= world.half]
    if not insts:
        return 0
    group = ET.SubElement(root.find("Scene"), "TransformGroup", {"name": "detaljer", "nodeId": nid()})
    ids = {}
    for it in insts:
        x, h, z, pitch = _pose(it, world, height_at)
        name = PurePosixPath(modeller.split_part(it["ref"])[0]).stem
        node = ET.SubElement(group, "TransformGroup", {"name": name, "translation": f"{x or 0:.3f} {h + it['lyft']:.3f} {z or 0:.3f}",
                                                       "rotation": f"0 {it['rot']:g} 0", "nodeId": nid()})
        if abs(pitch) > 0.01:
            node = ET.SubElement(node, "TransformGroup", {"name": "lutning", "rotation": f"0 0 {pitch:.3f}", "nodeId": nid()})
        sx, sy, sz = it["skala"]
        if it["alfa"] or (sx, sy, sz) != (1, 1, 1):
            node = ET.SubElement(node, "TransformGroup", {"name": "skala", "rotation": f"0 {it['alfa']:g} 0",
                                                          "scale": f"{sx:g} {sy:g} {sz:g}", "nodeId": nid()})
        if it["ref"] not in ids:
            ids[it["ref"]] = add_file(refs[it["ref"]])
        cx, cz = it["mitt"]
        ET.SubElement(node, "ReferenceNode", {"name": name, "translation": f"{-cx or 0:g} 0 {-cz or 0:g}",
                                              "referenceId": ids[it["ref"]], "nodeId": nid()})
    return len(insts)
