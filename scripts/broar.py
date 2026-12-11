"""Broar där vägar korsar vatten.

Bygget (build_map.py) och byggeditorns förhandsvisning (forhandsvisning.py) hittar varje ställe där
en väg korsar ett vattendrag eller en vattenyta (crossings) och lägger en bro där. Under bron
fortsätter vattnet och rännan (water.build_water får brornas ytor), vägen läggs i brons höjd fram till
bron (ramps), och bron blir en egen modell med kollision i kartan (add_to_i3d), eller en placeable ur
moddkatalogen.

maps/<namn>/broar.json: det du har ändrat i byggeditorn, en lista med objekt. Varje objekt gäller den
korsning som ligger närmast (x, y) (meter från kartans mitt), inom MATCH m, så att inställningarna
följer med även om vägen ritas om lite:
- "typ": "bro" (standard), "trumma" (vattnet i ett rör under vägen) eller "vagbank" (ingen
  öppning: vägen på en bank genom vattnet)
- "variant": "betong" (standard), "tra", "sten" eller "modd" (med "modell": placeable ur katalogen);
  för en trumma "betong" (betongrör) eller "plat" (korrugerad plåt)
- "diameter": trummans rör, m (saknas: efter vattendragets bredd)
- "langd", "bredd": m (saknas: efter vattnets och vägens bredd)
- "hojd": fri höjd över vattnet till däckets undersida, m
- "racken": "stal", "tra", "sten" eller "inga"
- "skift": m längs vägen, "vridning": grader, "lyft": m upp (för en moddbro vars däck ligger högre)
"""
import hashlib
import json
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

import water

MATCH = 12.0             # m: inställningarna i broar.json gäller korsningen närmast, inom så här långt
END = 2.0                # m bro utanför vattnets kant (eller rännans) på var sida
RAMP = 25.0              # m väg från brons ände ned till terrängen
SIDE = 5.0               # m slänt på var sida av vägbanken upp till bron
PLATEAU = 3.0            # m väg i däckets höjd närmast bron (höjdkartan har en punkt var 2:a meter)
UNDER = 1.5              # m in under brons ände där marken lyfts till däckets undersida
DECK = {"betong": 0.5, "tra": 0.35, "sten": 0.6, "modd": 0.0}       # däckets tjocklek, m
DEFAULTS = {"typ": "bro", "variant": "betong", "racken": "stal", "hojd": 0.8, "skift": 0.0, "vridning": 0.0,
            "lyft": 0.0, "langd": None, "bredd": None, "modell": None, "diameter": None}
TYPES = ("bro", "trumma", "vagbank")
VARIANTS = ("betong", "tra", "sten", "modd", "plat")
PIPE_COVER = 0.5         # m jord och väg minst över trummans rör
PIPE_OUT = 0.6           # m som röret sticker ut i diket på var sida
GRID = 2.0               # m mellan höjdkartans punkter (mapcfg.Cfg.UNITS_PER_PIXEL)
MOUTH_CLEAR = 0.5        # m strax innanför mynningen där marken ska ligga under rörets topp
CULVERT_FILL = 10.0      # m längs vägen bortom den plana delen där vägens höjd på var sida söks (svackan fylls)
MOUTH = 0.3              # m utanför vägkanten där diket börjar vid en trumma
PIPE_FILL = 0.35         # andel av trummans höjd som ligger under vattenytan
SEARCH = 15.0            # m ut längs vattnet där dikets (ravinens) botten söks vid en trumma
HUG = 6.0                # m från vägkanten: vattendrag som följer vägen så nära mellan två korsningar blir en trumma
REACH = 12.0             # m som röret högst förlängs genom en vägbank, ut till slänten
CULVERT_RAMP = 15.0      # m väg från trumman ned till terrängen, där vägen höjs över röret
RAILS = ("stal", "tra", "sten", "inga")
# Spelets texturer (finns i spelet, $data) och färgen i byggeditorns 3D-vy.
MATERIALS = {
    "betong": ("$data/maps/mapUS/textures/terrain/concrete01_diffuse.png", (0.62, 0.62, 0.6)),
    "sten": ("$data/maps/mapAS/textures/terrain/rockFloorTiles01_diffuse.png", (0.52, 0.5, 0.46)),
    "mur": ("$data/maps/textures/shared/bricksGeneric_diffuse.dds", (0.55, 0.45, 0.4)),
    "tra": (None, (0.42, 0.3, 0.19)),
    "stal": (None, (0.35, 0.37, 0.4)),
    "plat": (None, (0.56, 0.58, 0.6)),
    "inne": (None, (0.22, 0.22, 0.21)),          # trummans insida
    "morker": (None, (0.02, 0.02, 0.02)),        # längre in i trumman
}
COLLISION = {"static": "true", "collisionFilterGroup": "0x100", "collisionFilterMask": "0xfffff9c3"}   # som terrängen


def _lines(geom):
    return water._lines(geom)


def _dir(line, d):
    """Vägens riktning (enhetsvektor) vid sträckan d längs linjen."""
    a = np.array(line.interpolate(max(d - 1.0, 0)).coords[0])
    b = np.array(line.interpolate(min(d + 1.0, line.length)).coords[0])
    v = b - a
    return v / (np.linalg.norm(v) or 1.0)


JOIN = 2.0               # m: vattendragsdelar vars ändar ligger så nära varandra fogas ihop (joined_waterways)


def joined_waterways(waterways):
    """Vattendragen med delarna fogade där de möts. Kartdatan delar ofta en bäck vid en väg (en linje slutar vid
    vägen och nästa börjar där), och då korsar varje del vägen för sig: två halva trummor. Ändar inom JOIN m
    flyttas först till sin gemensamma mitt, sedan fogas delar av samma klass där exakt två möts
    (drawings.merge_roads). Bara för att hitta korsningarna; vattnet byggs av originalen."""
    import drawings
    ends = []                                     # [(punkt, delens nummer, 0 = början / -1 = slutet)]
    for i, (_k, ln) in enumerate(waterways):
        if ln.geom_type == "LineString" and len(ln.coords) >= 2:
            ends += [(np.array(ln.coords[0][:2]), i, 0), (np.array(ln.coords[-1][:2]), i, -1)]
    moved = {}
    used = [False] * len(ends)
    for a in range(len(ends)):
        if used[a]:
            continue
        group = [b for b in range(a, len(ends)) if not used[b] and np.linalg.norm(ends[b][0] - ends[a][0]) <= JOIN]
        if len(group) < 2:
            continue
        mid = np.mean([ends[b][0] for b in group], axis=0)
        for b in group:
            used[b] = True
            moved[(ends[b][1], ends[b][2])] = (float(mid[0]), float(mid[1]))
    snapped = []
    for i, (k, ln) in enumerate(waterways):
        if (i, 0) in moved or (i, -1) in moved:
            cs = [c[:2] for c in ln.coords]
            cs[0] = moved.get((i, 0), cs[0])
            cs[-1] = moved.get((i, -1), cs[-1])
            ln = LineString(cs)
        snapped.append((k, ln))
    return drawings.merge_roads(snapped)


def _groups(ds, gap, hugs=lambda a, b: False):
    """Lägen längs vattendraget (sorterade) i grupper: grannar som ligger närmare än gap, eller där hugs(a, b)
    säger att vattendraget håller sig intill vägen hela vägen mellan dem. [(första, sista)]."""
    out = []
    for d in ds:
        if out and (d - out[-1][1] < gap or hugs(out[-1][1], d)):
            out[-1][1] = d
        else:
            out.append([d, d])
    return [tuple(g) for g in out]


def _hugs(road, ww, width):
    """hugs för _groups: ligger vattendraget mellan a och b (m längs det) hela tiden inom HUG m från vägkanten?
    Då är det samma korsning, även om vattnet följer vägen en bit innan det går under den."""
    def test(a, b):
        steps = np.arange(a, b, 1.0)
        return bool(len(steps)) and all(road.distance(ww.interpolate(s)) <= width / 2 + HUG for s in steps)
    return test


def _ends(road, ww, d0, d1, edge, limit=40.0):
    """Var vattendraget når vägkanten (edge m från vägens mitt) före korsningen d0 och lämnar den efter d1, längs
    vattendraget, som punkter (np.array). None om det inte går (vattendraget slutar vid vägen, eller följer vägen
    längre än limit m)."""
    def walk(d, step):
        for k in range(1, int(limit / abs(step)) + 1):
            s = d + k * step
            if s < 0 or s > ww.length:
                return None
            q = ww.interpolate(s)
            if road.distance(q) >= edge:
                return np.array([q.x, q.y])
        return None
    a, b = walk(d0, -0.5), walk(d1, 0.5)
    return None if a is None or b is None or np.linalg.norm(b - a) < 0.5 else (a, b)


def _flow_dir(line, d0, d1, reach):
    """Vattnets riktning (enhetsvektor) över sträckan reach m före d0 till reach m efter d1 längs linjen."""
    a = np.array(line.interpolate(max(d0 - reach, 0)).coords[0])
    b = np.array(line.interpolate(min(d1 + reach, line.length)).coords[0])
    v = b - a
    n = np.linalg.norm(v)
    return v / n if n > 1e-6 else _dir(line, d0)


def crossings(roads, waterways, water_polys):
    """Korsningar mellan vägar [(bredd, linje)] och vattendrag [(klass, linje)] eller vattenytor
    [polygon], i SWEREF: [{id, e, n, angle (grader moturs från öster, vägens riktning), span (m vatten
    längs vägen), road (vägens bredd), water (klass)}]."""
    out = []
    waterways = joined_waterways(waterways)
    for width, road in roads:
        if road.length < 2:
            continue
        for kind, ww in waterways:
            if not road.intersects(ww):
                continue
            w = water.STREAM_PARAMS.get(kind, (water.STREAM_WIDTH, water.STREAM_DEPTH))[0]
            ditch = 2 * water.CUT_PROFILE[-1][0] * w / water.STREAM_WIDTH          # rännans hela bredd
            pts = [p for p in shapely.get_parts(road.intersection(ww)) if p.geom_type == "Point"]
            # Ett vattendrag som sicksackar vid vägen korsar den flera gånger på några meter: en korsning, med
            # vattnets riktning ur en längre sträcka (annars pekar den nästan längs vägen och röret blir snett)
            for d0, d1 in _groups(sorted(ww.project(p) for p in pts), max(width + 2 * END, 8.0), _hugs(road, ww, width)):
                # röret från där vattnet når mynningens avstånd från vägen till där det lämnar det (_pipe_axis)
                u0 = _dir(road, road.project(ww.interpolate((d0 + d1) / 2)))
                ends = _ends(road, ww, d0, d1, width / 2 + 2 * _cell(u0) + 0.1 + MOUTH_CLEAR)
                if ends is not None:
                    p_in, p_out = ends
                    at, v = (p_in + p_out) / 2, (p_out - p_in) / np.linalg.norm(p_out - p_in)
                    pipe = float(np.linalg.norm(p_out - p_in)) / 2
                else:
                    mid = ww.interpolate((d0 + d1) / 2)
                    q = road.interpolate(road.project(mid))
                    at, v, pipe = np.array([q.x, q.y]), _flow_dir(ww, d0, d1, width / 2 + SEARCH / 2), None
                u = _dir(road, road.project(Point(*at)))
                sin = abs(u[0] * v[1] - u[1] * v[0])
                c = _crossing(at[0], at[1], u, ditch / max(sin, 0.35), width, kind, v, w)
                if pipe is not None:
                    c["ror"] = pipe
                out.append(c)
        for poly in water_polys:
            if not road.intersects(poly):
                continue
            for seg in _lines(road.intersection(poly)):
                if seg.length < 0.5:
                    continue
                mid = seg.interpolate(0.5, normalized=True)
                u = _dir(road, road.project(mid))
                out.append(_crossing(mid.x, mid.y, u, seg.length, width, "vattenyta", (-u[1], u[0]), seg.length))
    out.sort(key=lambda c: (round(c["n"]), round(c["e"])))
    seen, uniq = set(), []
    for c in out:                                 # samma korsning från två delar av en väg: en gång
        key = (round(c["e"] / 2), round(c["n"] / 2))
        if key not in seen:
            seen.add(key)
            uniq.append(c)
    return uniq


def _crossing(e, n, u, span, width, kind, flow=None, wide=None):
    """flow: vattnets riktning vid korsningen, wide: vattnets bredd (vattenremsan eller ytan), m."""
    cid = "bro:" + hashlib.sha1(f"{round(e)}|{round(n)}".encode()).hexdigest()[:10]
    flow = (-u[1], u[0]) if flow is None else flow
    return {"id": cid, "e": float(e), "n": float(n), "angle": math.degrees(math.atan2(u[1], u[0])),
            "flow": math.degrees(math.atan2(flow[1], flow[0])), "wide": float(wide or water.STREAM_WIDTH),
            "span": float(span), "road": float(width), "water": kind}


def load(project):
    """Inställningarna i maps/<namn>/broar.json (meter från kartans mitt)."""
    path = project.dir / "broar.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def resolve(found, settings, world):
    """Broarna: korsningarna med standardvärdena och det som broar.json säger om den närmaste."""
    out = []
    for c in found:
        best, bd = None, MATCH
        for s in settings:
            dd = math.hypot(world.e0 + float(s.get("x", 0)) - c["e"], world.n0 + float(s.get("y", 0)) - c["n"])
            if dd < bd:
                best, bd = s, dd
        b = {**c, **DEFAULTS, **{k: v for k, v in (best or {}).items() if k in DEFAULTS and v is not None}}
        b["langd"] = float(b["langd"] or c["span"] + 2 * END)
        b["bredd"] = float(b["bredd"] or c["road"] + 1.0)
        a = math.radians(b["angle"])
        b["e"] += math.cos(a) * float(b["skift"])
        b["n"] += math.sin(a) * float(b["skift"])
        b["angle"] += float(b["vridning"])
        b["flow"] = b.get("flow", b["angle"] + 90.0) + float(b["vridning"])
        if b["typ"] == "trumma":
            if b["variant"] not in ("betong", "plat"):
                b["variant"] = "betong"
            b["diameter"] = float(b["diameter"] or min(max(round(0.3 * b.get("wide", water.STREAM_WIDTH), 1), 0.4), 2.0))
        out.append(b)
    return out


def bridges(found, settings, world):
    """Bara de korsningar som blir broar (inte trumma eller vägbank)."""
    return [b for b in resolve(found, settings, world) if b["typ"] == "bro"]


def culverts(found, settings, world):
    """Bara de korsningar som blir trummor."""
    return [b for b in resolve(found, settings, world) if b["typ"] == "trumma"]


def _cell(u):
    """Hur långt tvärs vägen (riktningen u) en punkt på marken vägs ihop med höjdkartans punkter: en ruta,
    GRID rakt i rutnätet och upp till GRID·√2 diagonalt."""
    return GRID * (abs(float(u[0])) + abs(float(u[1])))


def _pipe_axis(b):
    """Trummans mitt, riktning (längs vattnet) och halva längd. Vägbanans höjdkartspunkter når en ruta
    (_cell) utanför vägkanten och ligger kvar i vägens höjd (culvert_road); gropen vid mynningen börjar
    utanför dem. Mynningen ligger ännu en ruta längre ut (plus MOUTH_CLEAR), så att marken strax innanför
    den bara vägs ihop med gropens punkter. Följer vattnet vägen en bit ("ror") går röret minst från där
    vattnet når så långt från vägen till där det lämnar det (crossings)."""
    a, f = math.radians(b["angle"]), math.radians(b["flow"])
    u, w = np.array([math.cos(a), math.sin(a)]), np.array([math.cos(f), math.sin(f)])
    sin = max(abs(u[0] * w[1] - u[1] * w[0]), 0.35)
    clear = (b["road"] / 2 + 2 * _cell(u) + 0.1) / sin + MOUTH_CLEAR
    half = max(clear, (b["road"] / 2 + MOUTH) / sin + PIPE_OUT, float(b.get("ror") or 0))
    return np.array([b["e"], b["n"]]), w, half, sin


def mouths(b):
    """Där diket går fram till vägen vid en trumma (water.build_water: inte i vägens trummzon), på båda
    sidor: från MOUTH m utanför vägkanten och ut, lika brett som rännan."""
    a = math.radians(b["angle"])
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    c = np.array([b["e"], b["n"]])
    _c, w, half, sin = _pipe_axis(b)
    t = max(b["span"] / 2, half * abs(float(u @ w)) + b["span"] * sin / 2) + 1.0     # ut till rörets ändar
    s0, s1 = b["road"] / 2 + MOUTH, max(b["road"] / 2 + water.ROAD_GAP, half * sin) + 1.0    # ut förbi rörets ände
    return [Polygon([c + u * t + v * s * s0, c - u * t + v * s * s0, c - u * t + v * s * s1, c + u * t + v * s * s1])
            for s in (-1, 1)]


def _wall(b):
    return 0.06 if b["variant"] == "plat" else 0.1


def culvert_plan(game, world, items):
    """Trummornas höjd, före vattnet: röret ligger under vägen med PIPE_COVER över sig, och vattnet
    fyller dess nedre del (PIPE_FILL). Ligger vattnet i diket lägre än så sänks röret till vattnet
    (och vägen höjs sedan i culvert_road). Ger nivåerna som water.build_water sänker dikena till:
    [((e, n), vattennivå, m runt punkten där nivån gäller)]."""
    out = []
    for b in items:
        c, w, half, _sin = _pipe_axis(b)
        D = float(b["diameter"])
        road = float(water._sample(game, world, c[0], c[1]))
        natural = []
        for sgn in (-1, 1):                     # dikets botten längs vattnet, också i en ravin under vägbanken
            bed = min(float(water._sample(game, world, *(c + w * sgn * t + q)))
                      for t in np.arange(half, half + SEARCH, 1.0)
                      for q in (np.zeros(2), np.array([-w[1], w[0]]) * 1.5, np.array([w[1], -w[0]]) * 1.5))
            natural.append(bed + water.WATER_ABOVE_BOTTOM)
        z = min(road - PIPE_COVER - _wall(b) - D / 2, min(natural) - PIPE_FILL * D + D / 2)
        b["z"] = z
        b["ends"] = _pipe_ends(b, lambda e, nn: float(water._sample(game, world, e, nn)), z)
        out.append(((float(c[0]), float(c[1])), z - D / 2 + PIPE_FILL * D, half + 2.0))
    return out


def culvert_water(items, water_meshes, game, world):
    """Trummornas höjd efter vattnet (water.build_water): röret läggs i vattnets yta vid mynningarna, så
    att vattnet fyller dess nedre del (PIPE_FILL). Utan vatten där: som vattnet i ett dike (uppskattat ur
    terrängen). Sätter b["z"] (rörets mitt)."""
    pts = np.array([p for _name, verts, _f in water_meshes for p in verts], dtype=float).reshape(-1, 3)
    for b in items:
        c, w, half, _sin = _pipe_axis(b)
        D = float(b["diameter"])
        levels = []
        ends = (b.get("ends") or ((half, half), None))[0]
        for p in (c - w * ends[0], c + w * ends[1]):          # vattnet vid rörets ändar
            near = pts[np.hypot(pts[:, 0] - p[0], pts[:, 1] - p[1]) < max(3.0, D + 1.0)] if len(pts) else pts
            if len(near):
                levels.append(float(near[:, 2].min()))
            else:
                ring = [p + 2.0 * np.array([math.cos(t), math.sin(t)]) for t in np.linspace(0, 2 * math.pi, 9)[:-1]]
                bed = min(float(water._sample(game, world, q[0], q[1])) for q in ring + [p])
                levels.append(min(bed + water.WATER_ABOVE_BOTTOM, float(water._sample(game, world, p[0], p[1])) - water.EDGE_CLEAR))
        z = min(levels) - PIPE_FILL * D + D / 2
        b["z"] = min(z, b["z"]) if "z" in b else z
    return items


def culvert_road(game, world, items):
    """Vägen över trummorna, efter vattnet: höjs där det behövs så att röret täcks (PIPE_COVER) och så att
    vägen inte går ned i en svacka (en ravin som bäcken gått i) utan fylls upp till vägen på den lägre sidan,
    plant över röret och mjukt ned till terrängen längs vägen (CULVERT_RAMP) och åt sidorna (SIDE). Diket
    vid mynningarna höjs inte, och runt rörets ändar grävs marken ned till vattnet, men aldrig i de
    höjdkartspunkter som vägbanan vägs ihop med (en ruta utanför vägkanten, _cell). Sätter b["h"] (vägens
    höjd över röret)."""
    n = game.shape[0]
    upp = world.size / (n - 1)
    for b in items:
        c, w, half, sin = _pipe_axis(b)
        D = float(b["diameter"])
        a = math.radians(b["angle"])
        u = np.array([math.cos(a), math.sin(a)])
        flat = max(D / sin / 2, half * abs(float(u @ w)) + D / 2) + 1.0   # plant över hela röret, längs vägen
        # vägen på var sida bortom den plana delen: en svacka fylls upp till den lägre sidans högsta punkt
        sides = [max(float(water._sample(game, world, *(c + u * sgn * t))) for t in np.arange(flat, flat + CULVERT_FILL + 0.01, 1.0))
                 for sgn in (-1, 1)]
        b["h"] = max(float(water._sample(game, world, c[0], c[1])), b["z"] + D / 2 + _wall(b) + PIPE_COVER, min(sides))
        edge = b["road"] / 2 + _cell(u)                          # vägbanans höjdkartspunkter
        road = edge + 0.01
        ditch = b["span"] * sin / 2                              # rännans halva bredd
        r = math.hypot(flat + CULVERT_RAMP, road + SIDE) + upp
        c0, c1 = max(int((c[0] - r - world.e0 + world.half) / upp), 0), min(int((c[0] + r - world.e0 + world.half) / upp) + 2, n)
        r0, r1 = max(int((world.n0 + world.half - c[1] - r) / upp), 0), min(int((world.n0 + world.half - c[1] + r) / upp) + 2, n)
        if c0 >= c1 or r0 >= r1:
            continue
        ys, xs = np.mgrid[r0:r1, c0:c1]
        dx = world.e0 - world.half + xs * upp - c[0]
        dy = world.n0 + world.half - ys * upp - c[1]
        t = np.abs(dx * u[0] + dy * u[1])                      # längs vägen
        s_ = np.abs(-dx * u[1] + dy * u[0])                    # tvärs vägen
        across = np.abs(-dx * w[1] + dy * w[0])                # från rörets linje
        f = np.clip((t - flat) / CULVERT_RAMP, 0, 1)
        f = f * f * (3 - 2 * f)
        k = np.clip((s_ - road) / SIDE, 0, 1)
        k = k * k * (3 - 2 * k)
        win = game[r0:r1, c0:c1]
        target = b["h"] * (1 - f) + win * f
        lift = np.maximum(target - win, 0) * (1 - k)
        lift[(across < ditch) & (s_ > edge)] = 0                 # diket fram till röret
        win += lift.astype(win.dtype)
        # Runt rörets ändar: marken ned till vattnet, så att slänterna inte skär in i ett stort rör.
        ends, caps = b.get("ends") or _pipe_ends(b, lambda e, nn: float(water._sample(game, world, e, nn)), b["z"])
        level = b["z"] - D / 2 + PIPE_FILL * D
        along = dx * w[0] + dy * w[1]
        # Gropen når en ruta in från mynningen, men inte in bland vägbanans punkter.
        for sgn, cap, end in ((-1, caps[0], ends[0]), (1, caps[1], ends[1])):
            start = min(cap - 0.5, end - upp * math.sqrt(2) - MOUTH_CLEAR)
            pit = ((across < D / 2 + upp) & (along * sgn >= start) & (along * sgn <= end + 2.0) & (s_ > edge))
            win[pit] = np.minimum(win[pit], level + 0.05)

    return items


def _pipe_ends(b, ground, z):
    """Var röret slutar och var mörkret inne i det sitter, på var sida (m från mitten längs röret), ur
    terrängen före dikena: där marken längs röret når ned till rörets mitt, så att röret går igenom en
    vägbank ut till slänten. Når marken inte så långt ned (ett grunt dike, som grävs fram till röret):
    strax utanför vägkanten."""
    c, w, half, sin = _pipe_axis(b)
    R = float(b["diameter"]) / 2
    inner = (b["road"] / 2) / sin
    ends, caps = [], []
    for sgn in (-1, 1):
        t_low = None
        for t in np.arange(inner, half + REACH, 0.25):
            if ground(*(c + w * sgn * t)) < z:         # marken når rörets mitt (ett stort rör ligger djupare än bäcken)
                t_low = float(t)
                break
        if t_low is None:
            caps.append(half - 0.3)
            ends.append(half)
        else:
            caps.append(max(t_low, inner))
            ends.append(max(half, t_low + 0.4))
    return ends, caps


def body(b):
    """Där röret går genom marken (water.build_water: inget vatten och ingen ränna), ut till 0,4 m innanför
    rörets ändar, så att vattnet når in i röret men inte gräver genom vägbanken."""
    c, w, _half, _sin = _pipe_axis(b)
    ends, _caps = b.get("ends") or ((_half, _half), None)
    v = np.array([-w[1], w[0]])
    r = max(float(b["diameter"]) / 2, b["span"] * _sin / 2) + 0.5
    p0, p1 = c - w * (ends[0] - 0.4), c + w * (ends[1] - 0.4)
    return Polygon([p0 + v * r, p1 + v * r, p1 - v * r, p0 - v * r])


def pipe_mesh(b, ground):
    """Trummans rör: [(material, vertices, normaler, uv, trianglar)] som mesh(). Röret ligger längs vattnet,
    i höjden från culvert_water (saknas: i dikets botten, men minst PIPE_COVER under
    vägen). Det sticker ut förbi slänten på var sida, och en mörk skiva inne i röret döljer jorden som
    fyller det i terrängen (höjdkartan kan inte ha hål)."""
    c, w, half, sin = _pipe_axis(b)
    D = float(b["diameter"])
    R = D / 2
    T = _wall(b)
    if "z" in b:
        z = b["z"]
    else:
        z = min(min(ground(*p) for p in (c + w * half, c - w * half)) + R - 0.15 * D, ground(*c) - PIPE_COVER - R)
        b["h"] = float(z)
    ends, caps = b.get("ends") or _pipe_ends(b, ground, z)
    up = np.array([0.0, 0.0, 1.0])
    ax = np.array([w[0], w[1], 0.0])
    side = np.cross(up, ax)
    K = 20
    ang = np.linspace(0, 2 * math.pi, K + 1)
    ring = [side * math.cos(t) + up * math.sin(t) for t in ang]       # enhetsvektorer runt röret
    parts = {}

    def quad(mat, p, nrm, st):
        verts, normals, uvs, tris = parts.setdefault(mat, ([], [], [], []))
        k0 = len(verts)
        for q, (s_, t_) in zip(p, st):
            verts.append([float(x) for x in q])
            normals.append([float(x) for x in nrm])
            uvs.append([s_, t_])
        fwd = np.dot(np.cross(p[1] - p[0], p[2] - p[0]), nrm) >= 0
        if len(p) == 3:                                 # en triangel
            tris.append((k0, k0 + 1, k0 + 2) if fwd else (k0, k0 + 2, k0 + 1))
        elif fwd:
            tris.extend([(k0, k0 + 1, k0 + 2), (k0, k0 + 2, k0 + 3)])
        else:
            tris.extend([(k0, k0 + 2, k0 + 1), (k0, k0 + 3, k0 + 2)])

    o = np.array([c[0], c[1], z])
    a0, a1 = o - ax * ends[0], o + ax * ends[1]
    L = ends[0] + ends[1]
    ri = R - T
    for k in range(K):
        r0, r1 = ring[k], ring[k + 1]
        mid = (r0 + r1) / np.linalg.norm(r0 + r1)
        st = [(k / K * 2, 0), (k / K * 2, L / 2), ((k + 1) / K * 2, L / 2), ((k + 1) / K * 2, 0)]
        quad(b["variant"], [a0 + r0 * R, a1 + r0 * R, a1 + r1 * R, a0 + r1 * R], mid, st)            # utsidan
        quad("inne", [a0 + r0 * ri, a1 + r0 * ri, a1 + r1 * ri, a0 + r1 * ri], -mid, st)              # insidan
        for end, nrm in ((a0, -ax), (a1, ax)):                                                         # kanterna
            quad(b["variant"], [end + r0 * ri, end + r0 * R, end + r1 * R, end + r1 * ri], nrm,
                 [(0, 0), (T, 0), (T, 0.1), (0, 0.1)])
        for sgn, t in ((-1, caps[0]), (1, caps[1])):                                                   # mörkret inne
            m = o + ax * sgn * t
            quad("morker", [m, m + r0 * ri, m + r1 * ri], ax * sgn, [(0, 0), (1, 0), (1, 1)])
    return [(m, *parts[m]) for m in parts]


def footprint(b, extra=0.0):
    """Brons yta i marken (däcket), med extra m runt om."""
    a = math.radians(b["angle"])
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    h, w = b["langd"] / 2 + extra, b["bredd"] / 2 + extra
    c = np.array([b["e"], b["n"]])
    return Polygon([c + u * h + v * w, c - u * h + v * w, c - u * h - v * w, c + u * h - v * w])


def opening(b):
    """Öppningen i vägbanken där vattnet går under bron: bron plus vägens trummzon (water.ROAD_GAP)."""
    return footprint(b, water.ROAD_GAP + 0.5)


def deck_heights(game, world, items):
    """Däckets översida för varje bro: vägens höjd vid brofästena, men minst vattnet plus fri höjd
    och däckets tjocklek. Vattnet räknas från lägsta terrängen under bron (dikesbotten eller strand)."""
    for b in items:
        a = math.radians(b["angle"])
        u = np.array([math.cos(a), math.sin(a)])
        c = np.array([b["e"], b["n"]])
        ends = [c + u * s * (b["langd"] / 2 + 1.0) for s in (-1, 1)]
        h_ends = [float(water._sample(game, world, p[0], p[1])) for p in ends]
        span = [c + u * t for t in np.linspace(-b["langd"] / 2, b["langd"] / 2, 21)]
        low = float(min(water._sample(game, world, p[0], p[1]) for p in span))
        b["h"] = max(max(h_ends), low + water.WATER_ABOVE_BOTTOM + float(b["hojd"]) + DECK.get(b["variant"], 0.5)) + float(b["lyft"])
    return items


def ramps(game, world, items):
    """Vägen upp till brons däck från terrängen: plan i däckets höjd PLATEAU m från bron, sedan mjukt
    ned till terrängen över RAMP m (bara uppåt). Under brons ände lyfts marken till däckets undersida,
    så att höjdkartans punkter (var 2:a meter) inte ger ett hack vid brokanten."""
    n = game.shape[0]
    upp = world.size / (n - 1)
    for b in items:
        a = math.radians(b["angle"])
        u = np.array([math.cos(a), math.sin(a)])
        c = np.array([b["e"], b["n"]])
        reach = b["langd"] / 2 + PLATEAU + RAMP
        half = b["bredd"] / 2 + 1.0
        r = math.hypot(reach, half + SIDE) + upp
        c0, c1 = max(int((c[0] - r - world.e0 + world.half) / upp), 0), min(int((c[0] + r - world.e0 + world.half) / upp) + 2, n)
        r0, r1 = max(int((world.n0 + world.half - c[1] - r) / upp), 0), min(int((world.n0 + world.half - c[1] + r) / upp) + 2, n)
        if c0 >= c1 or r0 >= r1:
            continue
        ys, xs = np.mgrid[r0:r1, c0:c1]
        dx = world.e0 - world.half + xs * upp - c[0]
        dy = world.n0 + world.half - ys * upp - c[1]
        t = np.abs(dx * u[0] + dy * u[1])                      # längs vägen från brons mitt
        s = np.abs(-dx * u[1] + dy * u[0])                     # tvärs vägen
        end = b["langd"] / 2
        on = (s <= half + SIDE) & (t >= end) & (t <= reach)
        win = game[r0:r1, c0:c1]
        if on.any():
            f = np.clip((t - end - PLATEAU) / RAMP, 0, 1)
            f = f * f * (3 - 2 * f)                                    # längs vägen: plan, sedan mjukt ned
            k = np.clip((s - half) / SIDE, 0, 1)
            k = k * k * (3 - 2 * k)                                    # tvärs vägen: slänt ut mot terrängen
            target = b["h"] * (1 - f) + win * f
            lift = np.maximum(target - win, 0) * (1 - k)
            win[on] = win[on] + lift[on]
        under = (s <= half) & (t >= end - UNDER) & (t < end)      # in under brons ände
        if under.any():
            win[under] = np.maximum(win[under], b["h"] - DECK.get(b["variant"], 0.5) - 0.05)


# --- Brons modell ------------------------------------------------------------------------------------
def _box(parts, mat, c, u, v, size, z0):
    """En låda: mitt c (e, n), längd längs u, bredd längs v, höjd uppåt från z0."""
    L, W, H = size
    ex = np.array([u[0], u[1], 0.0]) * L / 2
    ey = np.array([v[0], v[1], 0.0]) * W / 2
    ez = np.array([0.0, 0.0, H])
    o = np.array([c[0], c[1], z0])
    corners = {k: o + sx * ex + sy * ey + sz * ez
               for k, (sx, sy, sz) in enumerate([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0),
                                                 (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)])}
    faces = [((4, 5, 6, 7), (0, 0, 1)), ((3, 2, 1, 0), (0, 0, -1)),
             ((0, 1, 5, 4), (-v[0], -v[1], 0)), ((2, 3, 7, 6), (v[0], v[1], 0)),
             ((1, 2, 6, 5), (u[0], u[1], 0)), ((3, 0, 4, 7), (-u[0], -u[1], 0))]
    verts, normals, uvs, tris = parts.setdefault(mat, ([], [], [], []))
    for quad, nrm in faces:
        k0 = len(verts)
        p = [corners[i] for i in quad]
        e1, e2 = p[1] - p[0], p[3] - p[0]
        l1, l2 = float(np.linalg.norm(e1)), float(np.linalg.norm(e2))
        for q, (s, t) in zip(p, ((0, 0), (l1, 0), (l1, l2), (0, l2))):
            verts.append([float(q[0]), float(q[1]), float(q[2])])
            normals.append([float(x) for x in nrm])
            uvs.append([s / 2, t / 2])                         # 2 m per textur
        # moturs sett utifrån (normalen pekar mot betraktaren)
        if np.dot(np.cross(e1, e2), nrm) >= 0:
            tris += [(k0, k0 + 1, k0 + 2), (k0, k0 + 2, k0 + 3)]
        else:
            tris += [(k0, k0 + 2, k0 + 1), (k0, k0 + 3, k0 + 2)]


def mesh(b, ground=None):
    """Brons modell: [(material, vertices [(e, n, höjd)], normaler, uv, trianglar)]. ground(e, n) ger
    terrängens höjd för landfästena (saknas: 3 m under däcket)."""
    if b["typ"] == "trumma":
        return pipe_mesh(b, ground or (lambda e, n: 0.0))
    if b["variant"] == "modd":
        return []
    a = math.radians(b["angle"])
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    c = np.array([b["e"], b["n"]])
    L, W, top = b["langd"], b["bredd"], b["h"]
    T = DECK.get(b["variant"], 0.5)
    deck_mat = {"betong": "betong", "tra": "tra", "sten": "sten"}.get(b["variant"], "betong")
    parts = {}
    _box(parts, deck_mat, c, u, v, (L, W, T), top - T)                  # däcket
    for s in (-1, 1):                                                   # landfästen ned i marken
        p = c + u * s * (L / 2 - 0.4)
        g = ground(p[0], p[1]) if ground else top - 3
        bottom = min(g, top - T) - 1.0
        _box(parts, "sten" if b["variant"] == "sten" else "betong", p, u, v, (0.8, W + 0.4, top - T - bottom), bottom)
    rail = b["racken"]
    if rail != "inga":
        for s in (-1, 1):
            side = c + v * s * (W / 2 - 0.15)
            if rail == "sten":                                          # låg mur
                _box(parts, "mur", side, u, v, (L, 0.3, 0.7), top)
                continue
            mat = "tra" if rail == "tra" else "stal"
            for z, h in ((0.95, 0.1), (0.5, 0.08)):                     # ledare
                _box(parts, mat, side, u, v, (L, 0.08, h), top + z)
            k = max(2, int(L / 2) + 1)
            for t in np.linspace(-L / 2 + 0.1, L / 2 - 0.1, k):         # stolpar
                _box(parts, mat, side + u * t, u, v, (0.12, 0.12, 1.05), top)
    return [(m, *parts[m]) for m in parts]


# --- Kartan ------------------------------------------------------------------------------------------
def add_to_i3d(root, items, meshes, world, nid, add_file):
    """Brornas modeller i i3d-filen (som vattnet i water.add_to_i3d), med statisk kollision så att
    fordonen kör på däcket. meshes = [mesh(b)] i samma ordning som items."""
    import xml.etree.ElementTree as ET

    if not any(meshes):
        return
    mats = root.find("Materials")
    shapes = root.find("Shapes")
    if shapes is None:
        shapes = ET.Element("Shapes")
        root.insert(list(root).index(mats) + 1, shapes)
    mat_ids = {}

    def material(name):
        if name not in mat_ids:
            tex, col = MATERIALS[name]
            mid = str(max(int(m.get("materialId")) for m in mats) + 1)
            attrs = {"name": f"bro_{name}_mat", "materialId": mid, "diffuseColor": f"{col[0]} {col[1]} {col[2]} 1",
                     "specularColor": "0.2 1 0"}
            el = ET.SubElement(mats, "Material", attrs)
            if tex:
                ET.SubElement(el, "Texture", {"fileId": add_file(tex)})
            mat_ids[name] = mid
        return mat_ids[name]

    scene = root.find("Scene")
    group = ET.SubElement(scene, "TransformGroup", {"name": "broar", "nodeId": nid()})
    shape_id = len(shapes)
    for b, parts in zip(items, meshes):
        for name, verts, normals, uvs, tris in parts:
            shape_id += 1
            v = np.array(verts, dtype=float)
            x, y, z = v[:, 0] - world.e0, v[:, 2], world.n0 - v[:, 1]
            cx, cy, cz = float(x.mean()), float(y.min()), float(z.mean())
            its = ET.SubElement(shapes, "IndexedTriangleSet", {"name": f"{b['id']}_{name}", "shapeId": str(shape_id)})
            vs = ET.SubElement(its, "Vertices", {"count": str(len(v)), "normal": "true", "uv0": "true"})
            for i in range(len(v)):
                ne, nn, nz = normals[i]
                ET.SubElement(vs, "v", {"p": f"{x[i] - cx:.3f} {y[i] - cy:.3f} {z[i] - cz:.3f}",
                                        "n": f"{ne:.3f} {nz:.3f} {-nn:.3f}", "t0": f"{uvs[i][0]:.3f} {uvs[i][1]:.3f}"})
            ts = ET.SubElement(its, "Triangles", {"count": str(len(tris))})
            for a, bb, cc in tris:
                ET.SubElement(ts, "t", {"vi": f"{a} {bb} {cc}"})
            subs = ET.SubElement(its, "Subsets", {"count": "1"})
            ET.SubElement(subs, "Subset", {"firstVertex": "0", "numVertices": str(len(v)), "firstIndex": "0",
                                           "numIndices": str(3 * len(tris))})
            ET.SubElement(group, "Shape", {"name": f"{b['id']}_{name}", "shapeId": str(shape_id),
                                           "translation": f"{cx:.3f} {cy:.3f} {cz:.3f}", "nodeId": nid(),
                                           "materialIds": material(name), "castsShadows": "true",
                                           "receiveShadows": "true", **COLLISION})


def placements(items, world):
    """Moddbroarna som placeables (som byggeditorns byggnader): i vägens riktning och däckets höjd.
    Modellens längd antas ligga längs dess lokala z-axel."""
    out = []
    for b in items:
        if b["variant"] != "modd" or not b.get("modell"):
            continue
        out.append({"filename": b["modell"], "position": [b["e"] - world.e0, b["h"], -(b["n"] - world.n0)],
                    "rotation": [0.0, (b["angle"] + 90.0) % 360 - 180, 0.0], "mod": b.get("mod")})
    return out


def for_editor(items, meshes, world):
    """Broarna till byggeditorn (förhandsvisningen): läge, inställningar och modellen i meter från
    kartans mitt."""
    out = []
    for b, parts in zip(items, meshes):
        out.append({
            "id": b["id"], "x": round(b["e"] - world.e0, 2), "y": round(b["n"] - world.n0, 2), "angle": round(b["angle"], 2),
            "span": round(b["span"], 2), "road": b["road"], "water": b["water"], "h": round(b.get("h", 0.0), 2),
            "flow": round(b.get("flow", b["angle"] + 90), 2), "wide": round(b.get("wide", 0.0), 2),
            "ror": round(float(b.get("ror") or 0), 2),
            **{k: b[k] for k in DEFAULTS},
            "mesh": [[name, [[round(p[0] - world.e0, 3), round(p[1] - world.n0, 3), round(p[2], 3)] for p in verts],
                      [[round(c, 3) for c in nn] for nn in normals], tris] for name, verts, normals, _uv, tris in parts],
        })
    return out
