"""Väglinjer på asfaltvägarna: mittlinje och kantlinjer som tunna vita remsor strax över marken.

Spelets egna kartor har inga separata texturer för vägmarkering att måla terrängen med. Linjerna
sitter i texturerna till vägmesherna (mapEU:s roads_diffuse.dds och sideRoads_diffuse.dds, mapUS:s
mainRoad_diffuse.dds, enligt fillistan från spelets data-mapp). Vi målar vägarna i terrängens
marklager, så linjerna byggs i stället som egna remsor (IndexedTriangleSet) i kartans i3d, på samma
sätt som vattnet (water.add_to_i3d): en remsa LINE_WIDTH bred som följer terrängen LIFT ovanför.

Vilka linjer en väg får (KINDS):
- ritade vägar med "linjer" i ritningar.json: det som valts i byggeditorn (KIND, fylls av
  drawings.apply_land)
- annars förvalet: "mitt och kant" på asfaltvägar som är minst MIN_WIDTH breda, inga på
  smalare vägar och grusvägar

Mittlinjen är streckad (DASH m streck, GAP m mellanrum) och kantlinjerna heldragna, EDGE_IN m innanför
vägkanten. Där linjerna bryts:
- kantlinjen där en annan väg ansluter (dess yta, EDGE_GAP m bredare på var sida)
- mittlinjen bara där en annan väg korsar hela vägen. En väg som slutar vid mittlinjen (T-korsning)
  bryter den inte, så att den större vägen behåller sin linje genom korsningen.
- alla linjer på broarna (broar.footprint): däcket är en egen modell ovanför terrängen
"""
import numpy as np
import shapely
from shapely.ops import substring, unary_union

KINDS = ("inga", "mitt", "kant", "mitt och kant")
MIN_WIDTH = 6.0         # m: asfaltvägar minst så breda får mitt- och kantlinjer som förval
LINE_WIDTH = 0.15       # m linjebredd
EDGE_IN = 0.3           # m från vägkanten in till kantlinjens mitt
DASH, GAP = 3.0, 9.0    # m: mittlinjens streck och mellanrum
STEP = 2.0              # m mellan punkterna längs remsan (höjdkartan har 2 m mellan punkterna)
LIFT = 0.05             # m över terrängen
EDGE_GAP = 1.0          # m utanför en anslutande vägs kant där kantlinjen bryts
END_TRIM = 0.5          # m: en väg som slutar så nära en mittlinje bryter den inte
MIN_PIECE = 0.5         # m: kortare bitar av en linje tas bort
TILE = 250.0            # m: remsorna delas i rutor, en Shape per ruta
CLIP = 350              # m som linjerna syns på
COLOR = "0.85 0.85 0.8 1"
KIND = {}               # vägklass -> linjer, för ritade vägar med "linjer" (drawings.apply_land)


def default_kind(layer, width):
    """Förvalet för en väg med marklagret layer och bredden width (m)."""
    return "mitt och kant" if layer.startswith("asphalt") and width >= MIN_WIDTH else "inga"


def kind_for(cls, layer, width):
    return KIND.get(cls) or default_kind(layer, width)


def _parts(geom):
    return [g for g in shapely.get_parts(geom) if g.geom_type == "LineString" and not g.is_empty] if geom is not None else []


def _dashes(line, dash, gap):
    out, d, n = [], 0.0, line.length
    while d < n:
        seg = substring(line, d, min(d + dash, n))
        if seg.geom_type == "LineString" and seg.length > 0:
            out.append(seg)
        d += dash + gap
    return out


def _trim(line, t):
    return substring(line, t, line.length - t) if line.length > 2 * t + 0.5 else None


def lines(roads, road_style, world, holes=()):
    """Linjernas mittlinjer i SWEREF: [LineString]. roads = [(klass, LineString)], road_style =
    build_map.ROAD_STYLE, holes = ytor utan linjer (broarna)."""
    items = [(cls, ln, road_style[cls][1], kind_for(cls, *road_style[cls])) for cls, ln in roads]
    marked = [i for i, (_, ln, _, kind) in enumerate(items) if kind != "inga" and ln.length > 2]
    if not marked:
        return []
    geoms = [ln for _, ln, _, _ in items]
    tree = shapely.STRtree(geoms)
    edge_cut = [ln.buffer(w / 2 + EDGE_GAP, cap_style="flat") for _, ln, w, _ in items]
    trimmed = [_trim(ln, END_TRIM) for _, ln, _, _ in items]
    mid_cut = [t.buffer(w / 2 + EDGE_GAP / 2, cap_style="flat") if t is not None else None
               for t, (_, _, w, _) in zip(trimmed, items)]
    inside = world.square(1.0)
    if holes:
        inside = inside.difference(unary_union(list(holes)))
    out = []
    for i in marked:
        _, ln, w, kind = items[i]
        near = [int(j) for j in tree.query(ln.buffer(w / 2 + 30)) if j != i]
        pieces = []
        if kind in ("mitt", "mitt och kant"):
            cut = unary_union([mid_cut[j] for j in near if mid_cut[j] is not None])
            for dash in _dashes(ln, DASH, GAP):
                pieces += _parts(dash.difference(cut) if not cut.is_empty else dash)
        off = w / 2 - EDGE_IN
        if kind in ("kant", "mitt och kant") and off > LINE_WIDTH:
            cut = unary_union([edge_cut[j] for j in near])
            for side in (1, -1):
                for edge in _parts(ln.offset_curve(side * off, join_style="round", quad_segs=4)):
                    pieces += _parts(edge.difference(cut) if not cut.is_empty else edge)
        for p in pieces:
            out += [g for g in _parts(p.intersection(inside)) if g.length >= MIN_PIECE]
    return out


def strips(lines_, game, world, sample):
    """Linjerna som remsor: [[(e, n, z), ...]] längs linjens mitt med höjden från game (spelets
    höjdkarta efter planeringen), punkter högst STEP m isär. sample = drawings.sample."""
    out = []
    for ln in lines_:
        c = np.array(shapely.segmentize(ln, STEP).coords)[:, :2]
        z = sample(game, world, c[:, 0], c[:, 1]) + LIFT
        out.append([(float(e), float(n), float(h)) for (e, n), h in zip(c, z)])
    return out


def quads(pts, width=LINE_WIDTH):
    """Remsans hörn och trianglar: pts = [(e, n, z)] längs mitten. Hörnen två och två (vänster, höger)."""
    p = np.array(pts, dtype=float)
    d = np.zeros_like(p[:, :2])
    d[1:-1] = p[2:, :2] - p[:-2, :2]
    d[0], d[-1] = p[1, :2] - p[0, :2], p[-1, :2] - p[-2, :2]
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    nrm = np.stack([-d[:, 1], d[:, 0]], axis=1) * (width / 2)
    verts = []
    for (e, n, z), (ne, nn) in zip(p, nrm):
        verts += [(e + ne, n + nn, z), (e - ne, n - nn, z)]
    tris = []
    for i in range(len(p) - 1):
        a, b, c, d_ = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        tris += [(a, b, c), (b, d_, c)]
    return verts, tris


def for_editor(strips_, world):
    """Remsorna i meter från kartans mitt (x österut, y norrut), till byggeditorns 3D-vy."""
    return [[[round(e - world.e0, 2), round(n - world.n0, 2), round(z, 2)] for e, n, z in s] for s in strips_]


def add_to_i3d(root, strips_, world, nid, flip=False):
    """Remsorna i i3d-filen: ett vitt material utan textur och en Shape per ruta om TILE m, utan
    kollision och skuggor."""
    import xml.etree.ElementTree as ET

    if not strips_:
        return
    mats = root.find("Materials")
    mat_id = str(max(int(m.get("materialId")) for m in mats) + 1)
    ET.SubElement(mats, "Material", {"name": "vaglinjer_mat", "materialId": mat_id, "diffuseColor": COLOR,
                                     "specularColor": "0.3 1 0"})
    shapes = root.find("Shapes")
    if shapes is None:
        shapes = ET.Element("Shapes")
        root.insert(list(root).index(mats) + 1, shapes)
    tiles = {}
    for s in strips_:
        e, n, _ = s[len(s) // 2]
        tiles.setdefault((int((e - world.e0 + world.half) // TILE), int((world.n0 + world.half - n) // TILE)), []).append(s)
    group = ET.SubElement(root.find("Scene"), "TransformGroup", {"name": "vaglinjer", "nodeId": nid()})
    shape_id = len(shapes)
    for (tc, tr), part in sorted(tiles.items()):
        verts, tris = [], []
        for s in part:
            v, t = quads(s)
            tris += [(a + len(verts), b + len(verts), c + len(verts)) for a, b, c in t]
            verts += v
        v = np.array(verts, dtype=float)
        x, y, z = v[:, 0] - world.e0, v[:, 2], world.n0 - v[:, 1]   # spelets x österut, z söderut
        cx, cy, cz = float(x.mean()), float(y.min()), float(z.mean())
        shape_id += 1
        name = f"vaglinjer_{tc}_{tr}"
        its = ET.SubElement(shapes, "IndexedTriangleSet", {"name": name, "shapeId": str(shape_id)})
        vs = ET.SubElement(its, "Vertices", {"count": str(len(v)), "normal": "true"})
        for xi, yi, zi in zip(x, y, z):
            ET.SubElement(vs, "v", {"p": f"{xi - cx:.3f} {yi - cy:.3f} {zi - cz:.3f}", "n": "0 1 0"})
        ts = ET.SubElement(its, "Triangles", {"count": str(len(tris))})
        for a, b, c in tris:
            # Normalen (b - a) × (c - a) ska peka uppåt (+y) i spelets koordinater, som vattnet.
            ny = (z[b] - z[a]) * (x[c] - x[a]) - (x[b] - x[a]) * (z[c] - z[a])
            if (ny < 0) != flip:
                b, c = c, b
            ET.SubElement(ts, "t", {"vi": f"{a} {b} {c}"})
        subs = ET.SubElement(its, "Subsets", {"count": "1"})
        ET.SubElement(subs, "Subset", {"firstVertex": "0", "numVertices": str(len(v)), "firstIndex": "0",
                                       "numIndices": str(3 * len(tris))})
        ET.SubElement(group, "Shape", {"name": name, "shapeId": str(shape_id), "translation": f"{cx:.2f} {cy:.3f} {cz:.2f}",
                                       "nodeId": nid(), "materialIds": mat_id, "castsShadows": "false",
                                       "receiveShadows": "true", "clipDistance": str(CLIP)})
