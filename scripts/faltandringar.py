"""Fältändringar från byggeditorns Fält-läge, som build_map.py gör på fälten före allt annat.

maps/<namn>/faltandringar.json, med x, y i meter från kartans mitt (x österut, y norrut):

    {"groda": [{"punkt": [x, y], "groda": "WHEAT"}],      gröda för fältet som punkten ligger i
     "dela": [[[x, y], [x, y], ...]],                     linjer som delar fälten de korsar
     "sla_ihop": [[[x, y], [x, y], ...]]}                 fälten med punkterna blir ett fält

Fälten pekas ut med punkter inne i dem, som startfälten i start.json, så valen gäller även när
numren ändras mellan byggena. Ordningen är delning, sammanslagning och sist gröda, så att en gröda
kan väljas för en del av ett delat fält.

Grödorna är fs25_objects.EDITOR_FRUITS eller PLOWED (plöjt). Fältets grödkod ersätts med namnet, och
fs25_objects.fruit_of läser båda.
"""
import json

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import fs25_objects as obj

SPLIT_GAP = 1.5          # m på var sida om delningslinjen: en ren på 3 m, som mellan skiften (FIELD_SHRINK)
MERGE_REACH = 2.5        # m: fält närmare varandra än 2 × detta räknas som grannar och kan slås ihop


def load(project, world):
    """Ändringarna med geometrier i SWEREF 99 TM, eller None om filen saknas eller är tom."""
    path = project.dir / "faltandringar.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))

    def pt(p):
        return Point(world.e0 + p[0], world.n0 + p[1])
    edits = {
        "groda": [(pt(g["punkt"]), g["groda"]) for g in data.get("groda", [])
                  if g.get("groda") in obj.EDITOR_FRUITS + (obj.PLOWED,)],
        "dela": [LineString([(world.e0 + x, world.n0 + y) for x, y in line])
                 for line in data.get("dela", []) if len(line) >= 2],
        "sla_ihop": [[pt(p) for p in group] for group in data.get("sla_ihop", []) if len(group) >= 2],
    }
    return edits if any(edits.values()) else None


def _polygons(geom):
    return [geom] if isinstance(geom, Polygon) else [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


def _index_of(fields, point):
    return next((i for i, (geom, _, _) in enumerate(fields) if geom.contains(point)), None)


def split(fields, lines, min_ha):
    """Fälten som korsas av linjerna delas, med en ren längs linjen. Delarna tar fältets plats."""
    if not lines:
        return fields, 0
    gap = unary_union([ln.buffer(SPLIT_GAP, cap_style="flat") for ln in lines])
    out, n = [], 0
    for geom, block, code in fields:
        if not geom.intersects(gap):
            out.append((geom, block, code))
            continue
        parts = [p for p in _polygons(geom.difference(gap)) if p.area / 10_000 >= min_ha]
        parts.sort(key=lambda p: (-p.centroid.y, p.centroid.x))
        out += [(p, block, code) for p in parts]
        n += len(parts) > 1
    return out, n


def merge(fields, groups, cut):
    """Fälten med punkterna i varje grupp blir ett fält, om de ligger intill varandra. Det största fältets
    block och gröda gäller. cut är vägar och vatten, som inte får bli åker."""
    n, warnings = 0, []
    for group in groups:
        idx = sorted({i for i in (_index_of(fields, p) for p in group) if i is not None})
        if len(idx) < 2:
            warnings.append("en sammanslagning pekar på färre än två fält (fälten har ändrats sedan senaste bygget)")
            continue
        geoms = [fields[i][0] for i in idx]
        joined = unary_union([g.buffer(MERGE_REACH, join_style="mitre") for g in geoms]) \
            .buffer(-MERGE_REACH, join_style="mitre")
        joined = unary_union([joined] + geoms)
        if cut is not None and not cut.is_empty:
            joined = joined.difference(cut)
        parts = _polygons(joined)
        if len(parts) != 1:
            warnings.append(f"fälten {', '.join(str(i + 1) for i in idx)} ligger inte intill varandra "
                            "(väg, dike eller annan mark emellan), slås inte ihop")
            continue
        biggest = max(idx, key=lambda i: fields[i][0].area)
        fields[idx[0]] = (parts[0], fields[biggest][1], fields[biggest][2])
        for i in reversed(idx[1:]):
            del fields[i]
        n += 1
    return fields, n, warnings


def set_crops(fields, crops):
    """Grödan för fälten som punkterna ligger i."""
    n = 0
    for point, fruit in crops:
        i = _index_of(fields, point)
        if i is not None:
            geom, block, _ = fields[i]
            fields[i] = (geom, block, fruit)
            n += 1
    return fields, n


def apply(fields, edits, cut, min_ha):
    """Alla ändringar i ordning. Skriver ut vad som gjordes."""
    if not edits:
        return fields
    fields, n_split = split(list(fields), edits["dela"], min_ha)
    fields, n_merged, warnings = merge(fields, edits["sla_ihop"], cut)
    fields, n_crops = set_crops(fields, edits["groda"])
    print(f"  Fältändringar från byggeditorn: {n_split} fält delade, {n_merged} sammanslagningar, "
          f"{n_crops} grödor valda. {len(fields)} fält.")
    for w in warnings:
        print(f"  Varning: {w}")
    return fields
