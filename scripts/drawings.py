"""Ritningar från byggeditorn (lägena "Måla mark", "Vägar & vatten" och "Träd") som build_map.py
lägger ovanpå datan.

maps/<namn>/ritningar.json: en lista med objekt, x, y i meter från kartans mitt (x österut, y norrut):

Ytor ({"kind": "yta", "type": ..., "points": [[x, y], ...]}) tar över det som fanns där innan, i den
ordning de ritades:
- gräs, gårdsplan, asfaltyta: marktextur, inga fält, ingen skog och inga träd
- tomt: gräsmatta med grus närmast byggnaderna (TOMT_GRUS), inga fält och ingen skog
- åker: ett nytt fält (eget markområde), fält och skog som fanns där tas bort
- skog: skogsmark och träd
- sudda vägar: vägar inom ytan tas bort (marken under blir gräs)
- inga träd: de automatiska träden inom ytan tas bort, marken ändras inte
- gräshöjd: bara gräsets höjd i spelet ("grashojd"), marken och fälten ändras inte
- höjd: bara terrängens höjd ("terrang", se nedan), marken och fälten ändras inte

Alla ytor kan också ha "terrang": {"form": "lyft" | "kulle" | "plan", "meter": m, "kant": m} som
ändrar höjden inom ytan (terrain): lyft höjer eller sänker hela ytan, kulle gör en rundad kulle som
är högst mitt i ytan (åkerholmar), plan planar ytan till medelhöjden plus meter. Ändringen tonas in
över kant meter innanför ytans gräns, så att marken utanför ligger kvar.

Höjddrag från höjdpenseln ({"kind": "höjddrag", "points": [[x, y], ...], "bredd": m, "meter": m}) höjer
(meter > 0) eller sänker (meter < 0) marken längs dragets väg: mest mitt på draget och mjukt ut till halva
bredden. Dragen läggs på varandra i ritordning, efter höjdytorna (terrain).

Kloner från klonpenseln ({"kind": "höjdklon", "points": [[x, y], ...], "bredd": m, "kalla": [dx, dy],
"styrka": 0–1}) kopierar höjden från punkten (dx, dy) meter bort till varje punkt längs draget, med samma
mjuka kant som höjddragen: ny = gammal × (1 − w × styrka) + källans höjd × w × styrka. De läggs på i
ritordning tillsammans med höjddragen.

Gräs- och tomtytor kan också ha "grashojd": klippt, kort, mellan, högt eller örter (högt gräs med
hundkex, vallmo och tistel), se build_map.GRASS_KINDS.

Vägar ({"kind": "väg", "type": ytskikt, "width": m, "points": styrpunkter}), där ytskiktet är ett av
ROAD_LAYER: asfaltväg, sprucken asfalt, dammig asfalt, mörk asfalt, grusväg, fint grus, jordgrus, grus med gräs
eller grus med mossa. Valfria fält:
- "profil": förvalet vägen ritades med (ROAD_PROFILES), bara som etikett
- "kurva": 0 = raka linjer mellan styrpunkterna, upp till 1 = mjuka kurvor (spline() nedan,
  samma formel som i byggeditorn)
- "vagren": {"bredd": m, "typ": "grus" | "gräs"} en remsa på var sida om vägbanan
- "dike": {"bredd": m, "djup": m, "torrt": bool} diken på båda sidor, utanför vägrenen (torrt: utan vatten,
  bara rännan med gräs i botten)
- "vagbank": {"utjamning": m, "slant": m} terrängen jämnas ut längs vägen (höjden i mitten
  utjämnad över "utjamning" meter) och möter den verkliga terrängen "slant" meter ut
- "ersatter": id för en väg från datan (build/<namn>/vagar.json) som ritningen tar över

Vatten ({"kind": "vatten", "type": ..., "points": [...]}):
- linjer "å", "bäck", "dike" med "bredd" och "djup" (m) och "kurva" som vägarna. Ett dike med "torrt": true
  får inget vatten, bara rännan med gräs i botten
- ytor "sjö", "damm" med "djup" (m från vattenytan till botten)
- "ersatter": id för ett vattendrag eller en vattenyta från datan (build/<namn>/vatten.json)

En väg eller ett vattendrag som slagits ihop av flera i byggeditorn ersätter dem alla: "ersatter" är det första
id:t och "ersatter_fler" en lista med resten (replaced_ids nedan). Tas den bort kommer alla originalen tillbaka.

Ytor kan ha hål: "halen": [[[x, y], ...], ...] (en tomt eller gårdsplan som tagits över med hål i).

Fält och markytor från datan som tagits över ("ersatter"):
- en åker med "ersatter": "skifte:<id>" ersätter alla delar av skiftet (build/<namn>/falt_bas.json) och
  behåller "grodkod" och "block"
- en tomt eller gårdsplan med "ersatter" ersätter ytan med samma id i build/<namn>/markytor.json

Borttaget ({"kind": "bort", "ersatter": id}): en väg, ett vatten, ett fält eller en markyta från datan
som inte ska vara med.

Kanterna (maps/<namn>/kanter.json, se build_map.apply_edges) gäller hela kartan.

Träd ({"kind": "träd", "type": "oak_stage04", "art": "oak", "points": [[x, y]]}): ett träd av vald
art och storlek på platsen, oavsett vad som finns där. Trädrader och planteringar: se planted(). Med
"fri_hojd" (meter) blir träden prydnadsträd med lyft krona och bara stammen som kollision (tradkrona.py).

Staket ({"kind": "staket", "modell": {...}, "points": linje, ...}) och dekorationer ({"kind": "dekoration",
"modell": {...}, "points": [[x, y]], ...}): fasta modeller i kartan, se detaljer.py.
"""
import hashlib
import json
import re

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

import water
from analyze_area import Land

AREA_LAYER = {"gräs": "grass01", "åker": "mudDark01", "gårdsplan": "gravelSmall01",
              "asfaltyta": "asphalt01", "skog": "forestLeaves01", "sudda vägar": "grass01", "tomt": "grass01",
              "åkerholme": "grass01"}         # åkerholme: gräs med kulle (terrang), skärs ur fälten, träden står kvar
TOMT_GRUS = 3.0                                              # m grus runt byggnaderna på en tomt
LAND_CLASSES = {"residential": "tomt", "farmyard": "gårdsplan"}   # markytor från datan som kan tas över
ROAD_LAYER = {"asfaltväg": "asphalt01", "sprucken asfalt": "asphaltCracks01", "dammig asfalt": "asphaltDusty01",
              "mörk asfalt": "asphaltTwigs01", "grusväg": "gravel01", "fint grus": "gravelSmall02",
              "jordgrus": "mudGravel01", "grus med gräs": "gravelPebblesMossPatchy01",
              "grus med mossa": "gravelDirtMoss01"}   # ytskikt -> marklager (build_map.ROAD_LAYERS)
CLEARS_ROADS = {"gräs", "åker", "skog", "sudda vägar"}     # ytor som tar bort vägar under sig
NO_TREES = "inga träd"
GRASS_ONLY = "gräshöjd"
HEIGHT_ONLY = "höjd"
HOLME = "åkerholme"
COINCIDE = 1.5                  # m utanför en ritad vägs kant där en väg från datan räknas som samma väg
COINCIDE_SHARE = 0.9            # andel av datavägen som ska ligga där för att den ska tas bort
HEIGHT_STROKE = "höjddrag"      # höjdpenseln: ett drag som höjer eller sänker marken längs vägen
HEIGHT_CLONE = "höjdklon"       # klonpenseln: ett drag som kopierar höjden från en punkt bredvid
STROKE_WIDTH = (2.0, 400.0)     # m, dragets bredd
STROKE_METER = 30.0             # m, mest ett drag får höja eller sänka
TERRAIN_FORMS = ("lyft", "kulle", "plan")
GROUND_TYPES = set(AREA_LAYER)                               # ytor som ändrar marken
MIN_FIELD_HA = 0.1
ROAD_PROFILES = {"riksväg": ("asfaltväg", 7.0), "småväg": ("asfaltväg", 5.0), "grusväg": ("grusväg", 3.5),
                 "brukningsväg": ("grusväg", 3.0), "gårdsväg": ("grusväg", 3.0), "skogsbilväg": ("grus med gräs", 3.5)}
VERGE_LAYER = {"grus": "gravel01", "gräs": "grass01"}
WATER_LINES = {"å": (6.0, 1.2), "bäck": (2.4, 0.7), "dike": (1.5, 0.5)}    # standardbredd och -djup, m
WATER_AREAS = {"sjö": 2.0, "damm": 1.5}                                    # standarddjup, m
SPLINE_STEP = 2.0                                                          # m mellan punkterna längs en kurva


def spline(points, kurva=0.0, step=SPLINE_STEP):
    """Kurva genom styrpunkterna (kardinal-spline, Catmull-Rom vid kurva = 1). kurva = 0 ger
    styrpunkterna som de är. Samma formel som curve() i editor/src/lib/geo.ts."""
    pts = [tuple(map(float, p)) for p in points]
    k = max(0.0, min(1.0, float(kurva or 0)))
    if k == 0 or len(pts) < 3:
        return pts
    P = np.array(pts)
    m = np.zeros_like(P)
    m[1:-1] = k * (P[2:] - P[:-2]) / 2
    m[0], m[-1] = k * (P[1] - P[0]), k * (P[-1] - P[-2])
    out = [pts[0]]
    for i in range(len(P) - 1):
        n = max(2, int(np.ceil(np.hypot(*(P[i + 1] - P[i])) / step)))
        t = np.arange(1, n + 1) / n
        h00, h10, h01, h11 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t, -2 * t**3 + 3 * t**2, t**3 - t**2
        seg = h00[:, None] * P[i] + h10[:, None] * m[i] + h01[:, None] * P[i + 1] + h11[:, None] * m[i + 1]
        out += [tuple(q) for q in seg]
    return out


def write_atomic(path, data):
    """Skriv filen i ett steg (först en tillfällig fil, sedan byte), så att byggeditorns förhandsvisning
    aldrig läser en halvskriven fil medan bygget pågår. data: text eller bytes."""
    import os
    tmp = path.with_name(path.name + ".tmp")
    if isinstance(data, str):
        tmp.write_text(data, encoding="utf-8")
    else:
        tmp.write_bytes(data)
    os.replace(tmp, path)


def feature_id(kind, geom):
    """Stabilt id för en väg, ett vattendrag eller en vattenyta från datan: samma data ger samma id
    vid varje bygge, så att byggeditorn kan ta över just det objektet ("ersatter")."""
    key = "%s|%.0f|%.0f|%.0f|%.0f|%.0f" % (kind, *geom.bounds, geom.length)
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def replaced_ids(drawings):
    """Id:n för allt från datan som ritningarna tar över eller tar bort ("ersatter" och "ersatter_fler")."""
    out = set()
    for d in drawings:
        if d.get("ersatter"):
            out.add(d["ersatter"])
        out.update(x for x in d.get("ersatter_fler") or [] if x)
    return out


def merge_roads(roads, keep=()):
    """Vägarna från datan som hela vägar: bitar av samma klass slås ihop där exakt två bitar möts, så att en väg
    bara delas i korsningar (tre eller fler bitar, oavsett klass), där klassen byts och i datans kanter.
    Topografi 10 och OSM delar annars vägarna också där vägens uppgifter ändras. Bitar vars feature_id finns i
    keep (övertagna eller borttagna i byggeditorn, "ersatter") lämnas som de är, så att deras id inte ändras.
    roads: [(klass, LineString)]. Ändpunkterna jämförs avrundade till 0,1 m."""
    from shapely.ops import linemerge
    keep = set(keep)
    key = lambda c: (round(c[0], 1), round(c[1], 1))   # noqa: E731
    ok = [ln.geom_type == "LineString" and not ln.is_empty and len(ln.coords) >= 2 for _c, ln in roads]
    fixed = {i for i, (c, ln) in enumerate(roads) if ok[i] and feature_id(c, ln) in keep}
    ends = {}                                     # avrundad ändpunkt -> bitarna som slutar där
    for i, (_c, ln) in enumerate(roads):
        if ok[i]:
            for c in (ln.coords[0], ln.coords[-1]):
                ends.setdefault(key(c), []).append(i)
    parent = list(range(len(roads)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for idx in ends.values():
        if len(idx) == 2 and idx[0] != idx[1]:
            a, b = idx
            if roads[a][0] == roads[b][0] and a not in fixed and b not in fixed:
                parent[find(a)] = find(b)
    groups = {}
    for i in range(len(roads)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for g in sorted(groups.values(), key=min):    # i ursprunglig ordning
        if len(g) == 1:
            out.append(roads[g[0]])
            continue
        cls = roads[g[0]][0]
        lines = []
        for i in g:                               # ändpunkterna exakt lika, annars slår linemerge inte ihop dem
            cs = list(roads[i][1].coords)
            cs[0], cs[-1] = key(cs[0]), key(cs[-1])
            lines.append(LineString(cs))
        merged = linemerge(lines)
        out += [(cls, ln) for ln in _parts(merged, "LineString")]
    return out


def _parts(geom, kind):
    if geom.geom_type == kind:
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if g.geom_type == kind]


def water_parts(areas, classes=("water",)):
    """Vattenytorna (eller ytorna av klasserna classes) som enkla polygoner: en multipolygon blir flera,
    så att de kan tas över en och en."""
    out = []
    for cls, g in areas:
        out += [(cls, p) for p in _parts(g, "Polygon")] if cls in classes else [(cls, g)]
    return out


def skifte_id(geom):
    """Stabilt id för ett skifte (Jordbruksverkets polygon före kapning): alla fält som blir av skiftet
    har samma id, så att ett övertaget fält ersätter hela skiftet."""
    return "skifte:" + feature_id("skifte", geom)


def save_for_editor(build_dir, osm, world):
    """Vägarna, vattnet, tomterna och gårdsplanerna ur datan (före ritningarna) som byggeditorn kan ta
    över: build/<namn>/vagar.json, vatten.json och markytor.json, med id, klass och koordinater i meter
    från mitten."""
    import json as _json
    sq = world.square(-50)

    def rel(coords):
        return [[round(x - world.e0, 1), round(y - world.n0, 1)] for x, y in coords]
    areas, roads, waterways = osm.areas, osm.roads, osm.waterways
    vagar = [{"id": feature_id(c, ln), "klass": c, "points": rel(ln.simplify(0.5).coords)}
             for c, ln in roads if ln.intersects(sq)]
    vatten = [{"id": feature_id(k, ln), "klass": k, "linje": True, "points": rel(ln.simplify(0.5).coords)}
              for k, ln in waterways if ln.intersects(sq)]
    vatten += [{"id": feature_id("water", p), "klass": "vattenyta", "linje": False,
                "points": rel(p.simplify(1.0).exterior.coords)[:-1]}
               for c, p in water_parts(areas) if c == "water" and p.intersects(sq)]
    vagar = [f for f in vagar if len(f["points"]) >= 2]           # förenklingen kan krympa små objekt till inget
    vatten = [f for f in vatten if len(f["points"]) >= (2 if f["linje"] else 3)]
    mark = []                                                     # tomter och gårdsplaner, med hål
    for c, p in water_parts(areas, tuple(LAND_CLASSES)):
        if c in LAND_CLASSES and p.intersects(sq):
            q = p.simplify(1.0)
            if q.geom_type == "Polygon" and not q.is_empty and len(q.exterior.coords) >= 4:
                mark.append({"id": feature_id(c, p), "klass": LAND_CLASSES[c], "points": rel(q.exterior.coords)[:-1],
                             "halen": [rel(r.coords)[:-1] for r in q.interiors if len(r.coords) >= 4]})
    write_atomic(build_dir / "vagar.json", _json.dumps(vagar, ensure_ascii=False))
    write_atomic(build_dir / "vatten.json", _json.dumps(vatten, ensure_ascii=False))
    write_atomic(build_dir / "markytor.json", _json.dumps(mark, ensure_ascii=False))


def load(project, world):
    """Ritningarna med geometrier i SWEREF 99 TM."""
    path = project.dir / "ritningar.json"
    if not path.exists():
        return []
    return parse(json.loads(path.read_text(encoding="utf-8")), world)


def parse(items, world):
    """Ritningar (som i ritningar.json) med geometrier i SWEREF 99 TM. Ofullständiga hoppas över."""
    out = []
    for d in items:
        if d.get("kind") == "bort" and d.get("ersatter"):   # en väg eller ett vatten från datan, borttaget
            out.append({**d, "geom": None})
            continue
        pts = [(world.e0 + x, world.n0 + y) for x, y in d.get("points", [])]
        if d.get("kind") == "yta" and len(pts) >= 3 and (d.get("type") in AREA_LAYER or d.get("type") in (NO_TREES, GRASS_ONLY, HEIGHT_ONLY)):
            holes = [[(world.e0 + x, world.n0 + y) for x, y in h] for h in d.get("halen") or [] if len(h) >= 3]
            geom = Polygon(pts, holes).buffer(0)
        elif d.get("kind") == "väg" and len(pts) >= 2 and d.get("type") in ROAD_LAYER:
            geom = LineString(spline(pts, d.get("kurva")))
        elif d.get("kind") == "vatten" and d.get("type") in WATER_LINES and len(pts) >= 2:
            geom = LineString(spline(pts, d.get("kurva")))
        elif d.get("kind") == "vatten" and d.get("type") in WATER_AREAS and len(pts) >= 3:
            geom = Polygon(pts).buffer(0)
        elif d.get("kind") == "trädrad" and len(pts) >= 2 and d.get("type"):
            geom = LineString(pts)
        elif d.get("kind") == "plantering" and len(pts) >= 3 and d.get("type"):
            geom = Polygon(pts).buffer(0)
        elif d.get("kind") == "träd" and pts and d.get("type") and d.get("art"):
            geom = Point(pts[0])
        elif d.get("kind") == "staket" and len(pts) >= 2 and (d.get("modell") or {}).get("fil"):
            geom = LineString(pts)
        elif d.get("kind") == "dekoration" and pts and (d.get("modell") or {}).get("fil"):
            geom = Point(pts[0])
        elif d.get("kind") == HEIGHT_STROKE and pts and float(d.get("meter") or 0) and float(d.get("bredd") or 0) > 0:
            geom = LineString(pts) if len(pts) >= 2 else Point(pts[0])   # ett klick utan dragning blir en rund kulle
        elif (d.get("kind") == HEIGHT_CLONE and pts and float(d.get("bredd") or 0) > 0
              and len(d.get("kalla") or []) == 2 and float(d.get("styrka", 1) or 0) > 0):
            geom = LineString(pts) if len(pts) >= 2 else Point(pts[0])   # ett klick utan dragning klonar en rund fläck
        else:
            continue
        if not geom.is_empty:
            out.append({**d, "geom": geom})
    return out


def areas_of(drawings, types=GROUND_TYPES):
    return [d["geom"] for d in drawings if d["kind"] == "yta" and d["type"] in types]


def road_width(d):
    return float(d.get("width") or 4)


def side_bands(d):
    """(vägren, diken) som ytor för en ritad väg, eller tomma ytor."""
    line, half = d["geom"], road_width(d) / 2
    verge = float((d.get("vagren") or {}).get("bredd") or 0)
    ditch = float((d.get("dike") or {}).get("bredd") or 0) if d.get("dike") else 0.0
    empty = Polygon()
    band_v = line.buffer(half + verge, cap_style="flat").difference(line.buffer(half, cap_style="flat")) \
        if verge > 0 else empty
    band_d = line.buffer(half + verge + ditch, cap_style="flat").difference(
        line.buffer(half + verge, cap_style="flat")) if ditch > 0 else empty
    return band_v, band_d


def road_ditches(d):
    """Dikena längs en ritad väg med "dike": vägens linje förskjuten till dikets mitt (utanför vägrenen) på var
    sida. De blir vattendiken i water.build_water, som de ritade dikena: en vattenremsa med dikets bredd och en
    mjuk ränna under. Bara i terrängen (höjdkartan har 1 eller 2 m mellan punkterna) blir ett dike på 1–1,5 m
    antingen gropar eller flera meter brett."""
    if d.get("kind") != "väg" or not d.get("dike"):
        return []
    line = d["geom"]
    off = road_width(d) / 2 + float((d.get("vagren") or {}).get("bredd") or 0) \
        + float(d["dike"].get("bredd") or 1.5) / 2
    out = []
    for side in (1, -1):
        g = line.offset_curve(side * off, join_style="round")
        out += [p for p in shapely.get_parts(g) if p.geom_type == "LineString" and p.length > 4]
    return out


def dry(d):
    """Ett torrt dike: ett ritat dike med "torrt", eller en väg vars diken har "torrt"."""
    if d.get("kind") == "väg":
        return bool((d.get("dike") or {}).get("torrt"))
    return d.get("kind") == "vatten" and d.get("type") == "dike" and bool(d.get("torrt"))


def water_kind(d):
    what = "torrt dike" if dry(d) else d["type"]
    return f"ritad {what} {float(d.get('bredd') or WATER_LINES[d['type']][0]):g} m"


def apply_land(osm, drawings, road_style, water_cut=None, replace=True):
    """OSM-tupeln med ritningarna: vägar och vatten tas bort och läggs till, skog och gårdsplaner ändras.
    road_style och water_cut (build_map.ROAD_STYLE, WATER_CUT) får de ritade klasserna. replace=False:
    originalen som ritningarna ersätter är redan borttagna (byggeditorns förhandsvisning)."""
    if not drawings:
        return osm
    areas, roads, waterways, rail, buildings, places = osm
    replaced = replaced_ids(drawings) if replace else set()
    if replaced:   # vägar och vatten från datan som byggeditorn har tagit över
        n0 = len(roads) + len(waterways)
        roads = [(c, ln) for c, ln in roads if feature_id(c, ln) not in replaced]
        waterways = [(k, ln) for k, ln in waterways if feature_id(k, ln) not in replaced]
        parts = water_parts(areas, ("water",) + tuple(LAND_CLASSES))
        areas = [(c, g) for c, g in parts if not (c in ("water",) + tuple(LAND_CLASSES) and feature_id(c, g) in replaced)]
        gone = n0 + len(parts) - len(roads) - len(waterways) - len(areas)
        if gone < len(replaced):
            print(f"  Varning: {len(replaced) - gone} vägar eller vatten som byggeditorn tog över finns inte "
                  f"längre i datan (ny data?). De ritade kopiorna används ändå.")
    clear = unary_union(areas_of(drawings, CLEARS_ROADS))
    if not clear.is_empty:
        new_roads = []
        for cls, line in roads:
            rest = line.difference(clear) if line.intersects(clear) else line
            parts = [rest] if rest.geom_type == "LineString" else [g for g in getattr(rest, "geoms", [])
                                                                    if g.geom_type == "LineString"]
            new_roads += [(cls, p) for p in parts if p.length > 1]
        roads = new_roads
    # En ritad väg ersätter datans vägar som ligger på samma ställe, även när "ersatter" inte träffar (datan har
    # delats annorlunda sedan vägen togs över, eller har samma väg två gånger med olika klass). Annars ligger
    # två vägar på varandra: dubbla trummor där en bäck korsar, och ett vägdike som korsar den andra vägen.
    corridors = [d["geom"].buffer(road_width(d) / 2 + COINCIDE) for d in drawings if d["kind"] == "väg"]
    if corridors:
        tree = shapely.STRtree(corridors)
        kept = []
        for cls, line in roads:
            near = tree.query(line)
            if any(line.intersection(corridors[i]).length >= COINCIDE_SHARE * line.length for i in near):
                continue
            kept.append((cls, line))
        roads = kept
    n_ditch = 0
    for d in drawings:
        if d["kind"] == "väg":
            width = road_width(d)
            cls = f"ritad {d['type']} {width:g} m"
            road_style[cls] = (ROAD_LAYER[d["type"]], width)
            roads.append((cls, d["geom"]))
            for line in road_ditches(d):         # dikena som vattendiken, som de ritade (water.build_water)
                n_ditch += 1
                dw, dd = float(d["dike"].get("bredd") or 1.5), float(d["dike"].get("djup") or 0.5)
                kind = f"{'torrt ' if dry(d) else ''}vägdike {dw:g} m #{n_ditch}"
                water.STREAM_PARAMS[kind] = (dw, dd)
                if dry(d):
                    water.DRY.add(kind)
                water.ROAD_DITCH_PARENT[kind] = d["geom"]
                if water_cut is not None:
                    water_cut[kind] = dw / 2 + 1.0
                waterways.append((kind, line))
        elif d["kind"] == "vatten" and d["type"] in WATER_LINES:
            width, depth = WATER_LINES[d["type"]]
            width, depth = float(d.get("bredd") or width), float(d.get("djup") or depth)
            kind = water_kind(d)
            water.STREAM_PARAMS[kind] = (width, depth)
            water.EXACT.add(kind)
            if dry(d):
                water.DRY.add(kind)
            if water_cut is not None:
                water_cut[kind] = width / 2 + 1.0
            waterways.append((kind, d["geom"]))
        elif d["kind"] == "vatten":
            areas.append(("water", d["geom"]))
    covered = unary_union(areas_of(drawings))
    if not covered.is_empty:   # ritade ytor tar över skog och gårdsplaner under sig
        kept = []
        for cls, g in areas:
            if cls in ("forest", "barrskog", "farmyard", "residential") and g.intersects(covered):
                g = g.difference(covered)
                if g.is_empty:
                    continue
            kept.append((cls, g))
        areas = kept
    areas = areas + [("forest", g) for g in areas_of(drawings, {"skog"})] \
                  + [("farmyard", g) for g in areas_of(drawings, {"gårdsplan", "asfaltyta"})] \
                  + [("residential", g) for g in areas_of(drawings, {"tomt"})]
    return Land(areas, roads, waterways, rail, buildings, places)


def apply_fields(fields, drawings, cut, inner, shrink):
    """Fälten utan ritade ytor (och utan ritade vägars vägrenar och diken), plus ritade åkrar som nya
    fält (eget block, okänd gröda)."""
    covered = unary_union(areas_of(drawings) + [b for d in drawings if d["kind"] == "väg" for b in side_bands(d)])
    if covered.is_empty:
        return list(fields)
    out = []
    for geom, block, code in fields:
        if geom.intersects(covered):
            geom = geom.difference(covered.buffer(shrink))
            parts = [geom] if geom.geom_type == "Polygon" else [g for g in getattr(geom, "geoms", [])
                                                                 if g.geom_type == "Polygon"]
            out += [(p, block, code) for p in parts if p.area / 10_000 >= MIN_FIELD_HA]
        else:
            out.append((geom, block, code))
    ytor = [d for d in drawings if d["kind"] == "yta"]
    holmar = unary_union([d["geom"] for d in ytor if d["type"] == HOLME])
    for i, d in enumerate(d for d in ytor if d["type"] == "åker"):
        # Skärs av åkerholmar var de än ligger i ritordningen, och av andra marktyper som ritats efter åkern
        later = [e["geom"] for e in ytor[ytor.index(d) + 1:] if e["type"] in GROUND_TYPES - {"åker"}]
        hole = unary_union([holmar, *later])
        geom = d["geom"].intersection(inner).difference(cut)
        if not hole.is_empty:
            geom = geom.difference(hole.buffer(shrink))
        geom = geom.buffer(-shrink, join_style="mitre")
        parts = [geom] if geom.geom_type == "Polygon" else [g for g in getattr(geom, "geoms", [])
                                                             if g.geom_type == "Polygon"]
        block = d.get("block") or f"ritat-{i + 1}"                  # ett övertaget fält behåller sitt block
        out += [(p, block, d.get("grodkod")) for p in parts if p.area / 10_000 >= MIN_FIELD_HA]
    return out


def tomt_gravel(geom, buildings):
    """Gruset på en tomt: TOMT_GRUS runt byggnaderna, inom tomten."""
    near = [b for b in buildings if b.intersects(geom)]
    return unary_union([b.buffer(TOMT_GRUS, join_style="mitre") for b in near]).intersection(geom) if near else Polygon()


def overrides(drawings, buildings=()):
    """[(marklager, yta)] att måla över fält och skog, i ritordning. Ritade vägars vägrenar kommer med
    (vägbanan målas ovanpå av build_map.ground_labels), diken blir gräs. En tomt blir gräs med grus runt
    byggnaderna (buildings)."""
    out = []
    # Åkerholmarna sist, så att en åker som ritats eller tagits över efter holmen inte målar över den
    drawings = [d for d in drawings if d.get("type") != HOLME] + [d for d in drawings if d.get("type") == HOLME]
    for d in drawings:
        if d["kind"] == "yta" and d["type"] in AREA_LAYER:
            out.append((AREA_LAYER[d["type"]], d["geom"]))
            if d["type"] == "tomt":
                gravel = tomt_gravel(d["geom"], buildings)
                if not gravel.is_empty:
                    out.append(("gravelSmall01", gravel))
        elif d["kind"] == "väg":
            verge, ditch = side_bands(d)
            if not verge.is_empty:
                out.append((VERGE_LAYER.get((d.get("vagren") or {}).get("typ"), "gravel01"), verge))
            if not ditch.is_empty:
                out.append(("grass01", ditch))
    return out


def lake_depths(drawings):
    """[(yta, djup)] för ritade sjöar och dammar (water.build_water)."""
    return [(d["geom"], float(d.get("djup") or WATER_AREAS[d["type"]]))
            for d in drawings if d["kind"] == "vatten" and d["type"] in WATER_AREAS]


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def terrain(game, world, drawings):
    """Höjden på ritade ytor med "terrang" (se överst): höjdkartan (spelets höjder, 1 eller 2 m per pixel)
    ändras inom varje yta, i ritordning. Körs efter att gårdsplanerna har planats och före vägbankarna,
    så att en ritad väg över ytan får sin bank som vanligt."""
    n = game.shape[0]
    upp = world.size / (n - 1)
    for d in drawings:
        t = d.get("terrang") or {}
        if d["kind"] != "yta" or t.get("form") not in TERRAIN_FORMS or d["geom"].is_empty:
            continue
        meter, kant = float(t.get("meter") or 0), max(float(t.get("kant") or 0), 0.0)
        if t["form"] != "plan" and meter == 0:
            continue
        minx, miny, maxx, maxy = d["geom"].bounds
        c0 = max(int((minx - world.e0 + world.half) / upp), 0)
        c1 = min(int((maxx - world.e0 + world.half) / upp) + 2, n)
        r0 = max(int((world.n0 + world.half - maxy) / upp), 0)
        r1 = min(int((world.n0 + world.half - miny) / upp) + 2, n)
        if c0 >= c1 or r0 >= r1:
            continue
        ys, xs = np.mgrid[r0:r1, c0:c1]
        ex = world.e0 - world.half + xs * upp
        ny = world.n0 + world.half - ys * upp
        inside = shapely.contains_xy(d["geom"], ex, ny)
        if not inside.any():
            continue
        depth = np.zeros(ex.shape)                # avståndet in till ytans gräns (och hålen)
        depth[inside] = shapely.distance(d["geom"].boundary, shapely.points(ex[inside], ny[inside]))
        win = game[r0:r1, c0:c1]
        if t["form"] == "kulle":                  # högst där ytan är som bredast, rundad mot kanterna
            w = _smooth(depth / max(depth.max(), upp))
            win[inside] += (meter * w)[inside]
            continue
        w = _smooth(depth / kant) if kant > 0 else np.ones(ex.shape)
        if t["form"] == "lyft":
            win[inside] += (meter * w)[inside]
        else:                                     # plan: medelhöjden inom ytan, plus meter
            level = float(win[inside].mean()) + meter
            win[inside] = (win * (1 - w) + level * w)[inside]
    for d in drawings:                            # höjdpenselns drag och klonpenselns kloner, efter ytorna
        if d["kind"] == HEIGHT_STROKE:
            stroke(game, world, d["geom"], float(d.get("bredd") or 0), float(d.get("meter") or 0))
        elif d["kind"] == HEIGHT_CLONE:
            dx, dy = (float(v) for v in d["kalla"])
            clone(game, world, d["geom"], float(d.get("bredd") or 0), dx, dy, float(d.get("styrka", 1) or 0),
                  bool(d.get("forma")))


def _brush(game, world, geom, bredd):
    """Penselns fönster i höjdkartan: (rader, kolumner, x, y, vikt), där vikten går som cosinus från 1 mitt på
    geom (linje eller punkt) till 0 vid halva bredden. None om draget ligger utanför kartan."""
    n = game.shape[0]
    upp = world.size / (n - 1)
    r = max(min(max(bredd, STROKE_WIDTH[0]), STROKE_WIDTH[1]) / 2, upp)
    if geom.is_empty:
        return None
    minx, miny, maxx, maxy = geom.buffer(r).bounds
    c0 = max(int((minx - world.e0 + world.half) / upp), 0)
    c1 = min(int((maxx - world.e0 + world.half) / upp) + 2, n)
    r0 = max(int((world.n0 + world.half - maxy) / upp), 0)
    r1 = min(int((world.n0 + world.half - miny) / upp) + 2, n)
    if c0 >= c1 or r0 >= r1:
        return None
    ys, xs = np.mgrid[r0:r1, c0:c1]
    ex = world.e0 - world.half + xs * upp
    ny = world.n0 + world.half - ys * upp
    dist = shapely.distance(geom, shapely.points(ex, ny))
    return slice(r0, r1), slice(c0, c1), ex, ny, 0.5 * (1 + np.cos(np.pi * np.clip(dist / r, 0, 1)))


def stroke(game, world, geom, bredd, meter):
    """Ett höjddrag: höjdkartan (spelets höjder, 1 eller 2 m per pixel) höjs med meter (sänks om negativ) längs
    geom (linje eller punkt), fullt mitt på draget och ned till noll vid halva bredden (cosinus)."""
    meter = max(-STROKE_METER, min(STROKE_METER, meter))
    b = _brush(game, world, geom, bredd) if meter else None
    if b is None:
        return
    rows, cols, _ex, _ny, w = b
    game[rows, cols] += meter * w


def sample(game, world, e, n_):
    """Höjden i punkterna (e, n_) (SWEREF), bilinjärt mellan höjdkartans punkter, kläms inom kartan."""
    n = game.shape[0]
    upp = world.size / (n - 1)
    col = np.clip((e - world.e0 + world.half) / upp, 0, n - 1)
    row = np.clip((world.n0 + world.half - n_) / upp, 0, n - 1)
    c0, r0 = np.minimum(col.astype(int), n - 2), np.minimum(row.astype(int), n - 2)
    fc, fr = col - c0, row - r0
    return ((game[r0, c0] * (1 - fc) + game[r0, c0 + 1] * fc) * (1 - fr)
            + (game[r0 + 1, c0] * (1 - fc) + game[r0 + 1, c0 + 1] * fc) * fr)


def _blur(a, k):
    """Medelvärde i en k × k-ruta (k udda), kanterna utsträckta."""
    p = k // 2
    out = np.pad(np.asarray(a, float), p, mode="edge")
    for axis in (0, 1):
        c = np.cumsum(np.insert(out, 0, 0, axis=axis), axis=axis)
        out = (np.take(c, range(k, c.shape[axis]), axis=axis) - np.take(c, range(0, c.shape[axis] - k), axis=axis)) / k
    return out


def clone(game, world, geom, bredd, dx, dy, styrka=1.0, forma=False):
    """En klon: höjden från (dx, dy) meter bort kopieras till geom (linje eller punkt), fullt mitt på draget och
    mjukt ut mot halva bredden, med styrka 0–1. Källans höjder läses innan något skrivs, så att en klon som
    överlappar sin egen källa inte kopierar sig själv. forma: bara formen kopieras, källans detaljer (höjden minus
    dess utjämnade nivå över penselns bredd) läggs på målets utjämnade nivå; annars blir draget en ränna där
    källan ligger lägre än målet."""
    styrka = max(0.0, min(1.0, styrka))
    b = _brush(game, world, geom, bredd) if styrka else None
    if b is None:
        return
    rows, cols, ex, ny, w = b
    src = sample(game, world, ex + dx, ny + dy)
    if forma:                                    # källans detaljer på målets lokala nivå (utjämnad över penseln)
        upp = world.size / (game.shape[0] - 1)
        k = max(3, 2 * int(round(max(bredd, STROKE_WIDTH[0]) / 2 / upp)) + 1)
        src = src - _blur(src, k) + _blur(game[rows, cols].astype(float), k)
    a = w * styrka
    game[rows, cols] = game[rows, cols] * (1 - a) + src * a


def roadbed(game, world, drawings):
    """Vägbank för ritade vägar: höjdkartan (spelets höjder, 1 eller 2 m per pixel) jämnas ut längs vägar med
    "vagbank", vägrenen och dikena inräknade. Dikena grävs sedan i water.build_water (road_ditches).
    Körs efter att gårdsplanerna har planats."""
    n = game.shape[0]
    upp = world.size / (n - 1)
    for d in drawings:
        if d["kind"] != "väg" or not d.get("vagbank"):        # dikena grävs i water.build_water (road_ditches)
            continue
        line, half = d["geom"], road_width(d) / 2
        verge = float((d.get("vagren") or {}).get("bredd") or 0)
        bank, dike = d.get("vagbank") or {}, d.get("dike") or {}
        slope = float(bank.get("slant") or 6) if bank else 0.0
        dw = float(dike.get("bredd") or 1.5) if dike else 0.0
        reach = half + verge + max(slope, dw) + upp
        minx, miny, maxx, maxy = line.buffer(reach).bounds
        c0 = max(int((minx - world.e0 + world.half) / upp), 0)
        c1 = min(int((maxx - world.e0 + world.half) / upp) + 2, n)
        r0 = max(int((world.n0 + world.half - maxy) / upp), 0)
        r1 = min(int((world.n0 + world.half - miny) / upp) + 2, n)
        if c0 >= c1 or r0 >= r1:
            continue
        ys, xs = np.mgrid[r0:r1, c0:c1]
        ex = world.e0 - world.half + xs * upp
        ny = world.n0 + world.half - ys * upp
        pts = shapely.points(ex.ravel(), ny.ravel())
        dist = shapely.distance(line, pts).reshape(ex.shape)
        near = dist <= reach
        if not near.any():
            continue
        win = game[r0:r1, c0:c1]
        along = shapely.line_locate_point(line, pts).reshape(ex.shape)
        if bank:   # vägens höjdprofil: terrängen längs mittlinjen, utjämnad
            step = upp
            s = np.arange(0, line.length + step, step)
            cps = np.array([line.interpolate(x).coords[0] for x in s])
            cc = np.clip(((cps[:, 0] - world.e0 + world.half) / upp).round().astype(int), 0, n - 1)
            rr = np.clip(((world.n0 + world.half - cps[:, 1]) / upp).round().astype(int), 0, n - 1)
            prof = game[rr, cc].astype(float)
            k = max(1, int(float(bank.get("utjamning") or 30) / step))
            if k > 1:
                pad = np.pad(prof, k // 2, mode="edge")
                prof = np.convolve(pad, np.ones(k) / k, mode="valid")[:len(s)]
            target = np.interp(along, s, prof)
            flat = half + verge + dw                         # vägbana, vägren och diken på samma nivå
            w = np.clip(1 - (dist - flat) / max(slope, 0.1), 0, 1)
            w = w * w * (3 - 2 * w)
            win[near] = (win * (1 - w) + target * w)[near]


def grass_areas(drawings):
    """[(yta, gräshöjd)] i ritordning: ytorna "gräshöjd" och gräs- och tomtytor med "grashojd"."""
    return [(d["geom"], d["grashojd"]) for d in drawings
            if d["kind"] == "yta" and d.get("grashojd") and (d["type"] in ("gräs", "tomt", "åkerholme", GRASS_ONLY))]


def no_tree_zone(drawings):
    """Där de automatiska träden inte ska stå. Tomter och åkerholmar behåller sina träd."""
    return unary_union(areas_of(drawings, (GROUND_TYPES - {"skog", "tomt", "åkerholme"}) | {NO_TREES}))


def trees(drawings, tree_file, world=None):
    """Utsatta träd, trädrader och planteringar som (e, n, steg, fil) i samma form som
    fs25_objects.tree_points. Ett utsatt träd med "vridning" (grader, spelets y-vridning) får den som femte värde.
    En ritning med "fri_hojd" (m under kronan) får kronlyft-filen (fs25_objects.tree_file, tradkrona.install)."""
    def file(art, stage, d):                  # med fri höjd under kronan: ett träd med lyft krona (tradkrona.py)
        return tree_file(art, stage, d["fri_hojd"]) if d.get("fri_hojd") else tree_file(art, stage)
    out = [(d["geom"].x, d["geom"].y, d["type"], file(d["art"], d["type"], d))
           + ((float(d["vridning"]),) if d.get("vridning") is not None else ())
           for d in drawings if d["kind"] == "träd"]
    rows = [d for d in drawings if d["kind"] in ("trädrad", "plantering")]
    if rows and world is not None:
        types = tree_types()
        for d in rows:
            out += [(world.e0 + x, world.n0 + y, st, file(st.split("_")[0], st, d)) for x, y, st in planted(d, types)]
    return out


def tree_types():
    """Alla trädarter och storlekar i spelet, svenska arter först."""
    import fs25_objects as obj
    out = []
    for art, (name, stages, swedish) in obj.TREE_SPECIES.items():
        for stage in stages:
            num = re.search(r"stage(\d+)", stage)
            var = re.search(r"(?i)var_?(\d+)", stage)
            label = f"{name}, storlek {int(num.group(1))}" + (f" (variant {int(var.group(1))})" if var else "")
            out.append({"art": art, "stage": f"{art}_{stage}", "label": label if swedish else label + " – utländsk",
                        "swedish": swedish})
    return sorted(out, key=lambda t: (not t["swedish"], t["label"]))

# --- Trädrader och planteringar ----------------------------------------------------------------
# {"kind": "trädrad", "type": stage, "art": art, "points": linje, "avstand": m, "sidor": 1 | 2,
#  "forskjutning": m, "jitter": 0..1, "blandad": bool, "seed": heltal}: träd längs linjen, på en sida
#  eller båda, forskjutning meter från linjen. {"kind": "plantering", ..., "points": yta, "kant": m}:
#  träd i ett skakat rutnät inne i ytan, minst kant meter från kanten. Samma seed ger samma träd, och
#  byggeditorn räknar ut träden på samma sätt (treesOf() i editor/src/lib/geo.ts).
MAX_PLANTED = 5000


def mulberry32(seed):
    """Liten slumpgenerator som ger samma tal som mulberry32() i byggeditorn."""
    a = int(seed) & 0xFFFFFFFF

    def rnd():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return rnd


def _stages(art, stage, mixed, types):
    if not mixed:
        return [stage]
    same = [t["stage"] for t in types if t["art"] == art]
    return same or [stage]


def planted(d, types):
    """[(x, y, stage)] i ritningens koordinater (meter från mitten) för en trädrad eller plantering."""
    rnd = mulberry32(d.get("seed") or 1)
    gap = max(2.0, float(d.get("avstand") or 8))
    jit = max(0.0, min(1.0, float(d.get("jitter") or 0))) * gap * 0.4
    stages = _stages(d.get("art"), d.get("type"), d.get("blandad"), types)
    pick = (lambda: stages[min(int(rnd() * len(stages)), len(stages) - 1)]) if len(stages) > 1 else (lambda: stages[0])
    out = []
    pts = [tuple(map(float, p)) for p in d.get("points", [])]
    if d["kind"] == "trädrad" and len(pts) >= 2:
        line = LineString(pts)
        off = float(d.get("forskjutning") or 0)
        sides = [off, -off] if int(d.get("sidor") or 1) == 2 else [off]
        s = gap / 2
        while s <= line.length:
            p, q = line.interpolate(max(s - 0.5, 0)), line.interpolate(min(s + 0.5, line.length))
            tx, ty = q.x - p.x, q.y - p.y
            ln = (tx * tx + ty * ty) ** 0.5 or 1.0
            c = line.interpolate(s)
            for o in sides:
                jx, jy = (rnd() * 2 - 1) * jit, (rnd() * 2 - 1) * jit
                out.append((c.x - ty / ln * o + jx, c.y + tx / ln * o + jy, pick()))
            s += gap
    elif d["kind"] == "plantering" and len(pts) >= 3:
        poly = Polygon(pts).buffer(0)
        core = poly.buffer(-float(d.get("kant") or 0)) if float(d.get("kant") or 0) > 0 else poly
        if core.is_empty:
            return []
        minx, miny, maxx, maxy = poly.bounds
        y = miny + gap / 2
        while y < maxy and len(out) < MAX_PLANTED:
            x = minx + gap / 2
            while x < maxx and len(out) < MAX_PLANTED:
                jx, jy = (rnd() * 2 - 1) * jit, (rnd() * 2 - 1) * jit
                stage = pick()
                if core.contains(Point(x + jx, y + jy)):
                    out.append((x + jx, y + jy, stage))
                x += gap
            y += gap
    return [(round(x, 2), round(y, 2), st) for x, y, st in out]
