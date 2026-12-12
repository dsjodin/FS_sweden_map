"""Vatten i FS25-kartan: vattenytor för sjöar och åar och smala vattenremsor i diken och bäckar.

Terrängen har dikena som svackor men inget vatten. Spelets egna kartor har vatten
som egna ytor (Shape) med spelets vattenshader ($data/shaders/oceanShader.xml) och
onCreate = Environment.onCreateWater, avläst från mapEU:s waterplanes.i3d. Vi bygger
ytorna själva som trianglar direkt i i3d-filen (IndexedTriangleSet) och sänker
terrängen under dem, så att vattnet syns:

- vattenytor (Marktäcke/Topografi: sjö, vattendragsyta, anlagt vatten): ytan följer
  strandens höjd, botten sänks LAKE_DEPTH under ytan
- vattendrag som linjer (Topografi 10): en remsa STREAM_WIDTH bred längs linjen med
  höjden från dikets botten (lägsta terräng intill linjen), i en ränna som sänks
  STREAM_DEPTH under vattnet
"""
import numpy as np
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import LineString

STREAM_WIDTH = 2.4       # m, vattenremsans bredd i diken och bäckar
STREAM_DEPTH = 0.7       # m från vattenytan ned till rännans botten
WATER_ABOVE_BOTTOM = 0.3 # m vatten över dikesbottnen
SNAP = 20.0              # m åt sidan där dikets botten söks (Topografi 10:s linjer har 4,5–9,5 m osäkerhet)
EDGE_CLEAR = 0.1         # m som vattnet minst ligger under terrängen strax utanför remsans kanter
CUT_PROFILE = ((0.0, 1.0), (1.5, 1.0), (2.5, 0.45), (3.5, 0.0))   # (m från mitten, andel av STREAM_DEPTH): rännans
                                                                  # tvärsnitt, rakt mellan punkterna
STREAM_STEP = 4.0        # m mellan punkterna längs remsan
LEVEL_SLOPE = 0.08       # lutning på vattnet ned mot en trumma (levels i build_water, _toward_culverts)
ROAD_GAP = 1.5           # m utanför vägkanten där diket går i trumma (inget vatten, ingen ränna)
LAKE_DEPTH = 1.5         # m från vattenytan ned till botten i sjöar och åar
SHORE_SEARCH = 6.0       # m runt en strandpunkt där lägsta terrängen blir vattenytan
BED_SEARCH = 2.0         # m runt en punkt där dikesbotten söks
DECK_EDGE = 0.25         # m utanför vägkanten där ett ritat dike inte sänker marken: en punkt strax utanför kanten bär
                         # vägbanans sista trianglar, och sänks den lutar vägkanten ned i diket
FLIP = False             # vänd trianglarna om vattnet bara syns underifrån
STREAM_PARAMS = {}       # vattendragsklass -> (bredd, djup) för byggeditorns ritade åar och bäckar (drawings.py)
ROAD_DITCH_PARENT = {}   # vattendragsklass -> vägens linje, för diken längs ritade vägar (drawings.road_ditches)
DRY = set()              # vattendragsklasser utan vatten (torra diken, drawings.dry): bara rännan
EXACT = set()            # ritade vattendrag (byggeditorn): bara vägbanan spärras, inte ROAD_GAP utanför den


def _grid(world, n):
    """Transform för spelets höjdkarta (n px, pixelmitt på kartans jämna meter, upp m mellan punkterna)."""
    upp = world.size / (n - 1)
    return from_origin(world.e0 - world.half - upp / 2, world.n0 + world.half + upp / 2, upp, upp), upp


def _sample(arr, world, e, n):
    size = arr.shape[0]
    upp = world.size / (size - 1)
    c = np.clip(np.round((np.asarray(e) - world.e0 + world.half) / upp).astype(int), 0, size - 1)
    r = np.clip(np.round((world.n0 + world.half - np.asarray(n)) / upp).astype(int), 0, size - 1)
    return arr[r, c]


def _lines(geom):
    if geom.geom_type == "LineString":
        return [geom]
    return [g for part in getattr(geom, "geoms", []) for g in _lines(part)]


def _polys(geom):
    if geom.geom_type == "Polygon":
        return [geom]
    return [g for part in getattr(geom, "geoms", []) for g in _polys(part)]


def snap_lines(game, world, waterways):
    """Flytta vattendragslinjerna till dikets botten i höjdmodellen: varje punkt till den
    lägsta terrängen inom SNAP m åt sidan, med utjämnade flyttningar längs linjen."""
    inside = world.square(10)
    offsets = np.arange(-SNAP, SNAP + 0.1, 1.0)
    out = []
    for kind, line in waterways:
        if not line.intersects(inside) or line.length < 2 * STREAM_STEP:
            out.append((kind, line))
            continue
        d = np.linspace(0, line.length, max(int(line.length / STREAM_STEP) + 1, 2))
        pts = np.array([line.interpolate(x).coords[0] for x in d])
        tang = np.gradient(pts, axis=0)
        tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-6)
        nrm = np.column_stack([-tang[:, 1], tang[:, 0]])
        cand = pts[:, None, :] + nrm[:, None, :] * offsets[None, :, None]           # (punkter, förskjutningar, 2)
        h = _sample(game, world, cand[..., 0], cand[..., 1]).astype(float)
        h += np.abs(offsets)[None, :] * 0.02                                        # närmare föredras
        best = offsets[np.argmin(h, axis=1)]
        ok = shapely.contains_xy(inside, pts[:, 0], pts[:, 1])
        best[~ok] = 0.0
        pad = np.pad(best, 2, mode="edge")
        best = np.median(np.lib.stride_tricks.sliding_window_view(pad, 5), axis=1)  # bort med enstaka hopp
        best = np.convolve(np.pad(best, 1, mode="edge"), np.ones(3) / 3, mode="valid")
        out.append((kind, LineString(pts + nrm * best[:, None])))
    return out


class _Zone:
    """En zon av många ytor (parts, till exempel vägarnas buffertar) minus ytorna i minus, plus ytorna i plus.
    Slås aldrig ihop för hela kartan: cut och mask använder bara de delar som når fram (STRtree), och ger samma
    resultat som den sammanslagna zonen."""

    def __init__(self, lines, minus=(), plus=()):
        """lines = [(radie, linje)]: zonen är linjernas buffertar, som görs först när de behövs (det tar tid med
        tusentals vägar och flera zoner)."""
        lines = [(r, ln) for r, ln in lines if not ln.is_empty]
        self.radii, self.lines = [r for r, _ in lines], [ln for _, ln in lines]
        self.reach = max(self.radii, default=0.0)
        self.tree = shapely.STRtree(self.lines) if self.lines else None
        self._parts = {}
        self.minus = [g for g in minus if g is not None and not g.is_empty]
        self.plus = [g for g in plus if g is not None and not g.is_empty]

    def __bool__(self):
        return bool(self.lines or self.plus)

    def _part(self, i):
        if i not in self._parts:
            self._parts[i] = self.lines[i].buffer(self.radii[i])
        return self._parts[i]

    def _query(self, geoms):
        """Linjerna vars buffert kan nå någon av geoms."""
        if self.tree is None or not len(geoms):
            return []
        return np.unique(self.tree.query(geoms, predicate="dwithin", distance=self.reach)[1])

    def near(self, geom):
        """Zonen där den når geom, eller None."""
        idx = self._query([geom])
        zone = shapely.union_all([self._part(i) for i in idx]) if len(idx) else None
        if zone is not None:
            for g in self.minus:
                zone = zone.difference(g)
        plus = [g for g in self.plus if g.intersects(geom)]
        if plus:
            zone = shapely.union_all(([zone] if zone is not None else []) + plus)
        return None if zone is None or zone.is_empty else zone

    def cut(self, geom):
        """geom utan zonen."""
        zone = self.near(geom)
        return geom if zone is None else geom.difference(zone)

    def mask(self, where, shape, transform):
        """Zonen i rutnätet där den når ytorna i where (annars falskt), eller None."""
        idx = self._query(where)
        if not len(idx) and not self.plus:
            return None
        m = rasterize([(self._part(i), 1) for i in idx], out_shape=shape, transform=transform, dtype="uint8") > 0 \
            if len(idx) else np.zeros(shape, bool)
        if self.minus:
            m &= ~(rasterize([(g, 1) for g in self.minus], out_shape=shape, transform=transform, dtype="uint8") > 0)
        if self.plus:
            m |= rasterize([(g, 1) for g in self.plus], out_shape=shape, transform=transform, dtype="uint8") > 0
        return m


def _min_filter(a, r):
    """Lägsta värdet inom r punkter åt varje håll (en ruta på (2r + 1)²), kanterna förlängda: samma som PIL:s
    MinFilter(2r + 1), men delat i rader och kolumner och därför många gånger snabbare. Varje led med fördubbling:
    minimum över 1, 2, 4 … punkter, och sist två överlappande fönster, så att det tar log2(2r + 1) steg i stället
    för 2r + 1 (en höjdkarta med 1 m har fyra gånger så många punkter)."""
    out = np.asarray(a, dtype=np.float32)
    w = 2 * r + 1
    for axis in (0, 1):
        n = out.shape[axis]
        m = np.pad(out, [(r, r) if k == axis else (0, 0) for k in range(2)], mode="edge")
        cut = lambda arr, i, j: arr[i:j] if axis == 0 else arr[:, i:j]      # noqa: E731
        span = 1                                 # m[i] = minimum över span punkter från i
        while 2 * span <= w:
            m = np.minimum(cut(m, 0, m.shape[axis] - span), cut(m, span, m.shape[axis]))
            span *= 2
        out = np.minimum(cut(m, 0, n), cut(m, w - span, w - span + n))
    return out


def road_banks(game, world, transform, water_polys, roads, open_zone=None):
    """Där en väg korsar en vattenyta (höjdmodellen saknar broar) byggs en vägbank i vägens
    höjd strax utanför vattnet, så att vägen går att köra på. Inte där en bro går (open_zone)."""
    for width, line in roads:
        for poly in water_polys:
            if not line.intersects(poly):
                continue
            outside = line.difference(poly.buffer(2)).intersection(poly.buffer(25))
            pts = [q.coords[0] for part in _lines(outside) for q in
                   (part.interpolate(d) for d in np.arange(0, part.length + 0.1, 2.0))]
            if not pts:
                continue
            pts = np.array(pts)
            level = float(np.median(_sample(game, world, pts[:, 0], pts[:, 1])))
            bank = line.buffer(width / 2 + 1.5).intersection(poly.buffer(3))
            if open_zone is not None:
                bank = bank.difference(open_zone)
            if bank.is_empty:
                continue
            m = rasterize([(bank, 1)], out_shape=game.shape, transform=transform, dtype="uint8") > 0
            game[m] = np.maximum(game[m], level)


def _other_roads_zone(line, parent, roads, bridges=(), mouths=(), closed=()):
    """Som road_zone i build_water, men utan vägen som diket går längs (parent): annars tar vägens egen zon,
    som når ROAD_GAP utanför vägkanten, bort hela diket. Andra vägar som når diket ger trumma där de korsar."""
    reach = line.buffer(ROAD_GAP + 20)
    near = [ln.buffer(w / 2 + ROAD_GAP) for w, ln in roads
            if ln is not parent and not ln.equals(parent) and ln.intersects(reach)]
    zone = shapely.union_all(near) if near else None
    if zone is not None and bridges:
        zone = zone.difference(shapely.union_all(list(bridges)))
    if zone is not None and mouths:
        zone = zone.difference(shapely.union_all(list(mouths)))
    if closed:
        zone = shapely.union_all([zone] + list(closed)) if zone is not None else shapely.union_all(list(closed))
    return zone


def build_water(game, world, areas, waterways, roads=(), lake_depths=(), bridges=(), mouths=(), levels=(), closed=()):
    """Sänker terrängen (game, spelets höjder) under vattnet och returnerar vattenytorna som
    [(namn, vertices [(e, n, höjd)], trianglar [(i, j, k)])]. roads = [(bredd, linje)]:
    under vägar blir det varken vatten eller ränna (trummor och broar). lake_depths = [(yta, djup)]
    för byggeditorns ritade sjöar och dammar, andra vattenytor får LAKE_DEPTH. Vattendrag med en
    klass i STREAM_PARAMS får sin egen bredd och sitt eget djup, och en klass i DRY bara rännan. bridges = brornas ytor (broar.footprint):
    där går vattnet och rännan under vägen, och ingen vägbank byggs. mouths = trummornas mynningar
    (broar.mouths): där går diket ända fram till vägkanten, så att röret syns. levels = [((e, n), nivå, m)]
    (broar.culvert_plan): vattnet i diken nära punkten högst i nivån inom m, sedan LEVEL_SLOPE uppåt, så
    att diket sänks mjukt ned till trumman under vägen. closed = trummornas rör (broar.body): där blir det
    varken vatten eller ränna, som under en väg."""
    n = game.shape[0]
    transform, _upp = _grid(world, n)
    px = lambda m: max(1, int(round(m / _upp)))       # meter -> punkter i höjdkartan
    # Vägarnas zoner: road_zone (vägen och ROAD_GAP, trumma under vägen) och deck (bara vägbanan, för ritade diken
    # och vägdiken). Inte en sammanslagen yta för hela kartan (det tar över en halv sekund med tusentals vägar),
    # utan vägarna nära det som klipps (_Zone).
    open_zone = shapely.union_all(list(bridges)) if bridges else None
    road_zone = _Zone([(w / 2 + ROAD_GAP, ln) for w, ln in roads],
                      [open_zone] + ([shapely.union_all(list(mouths))] if mouths else []), closed)
    deck = _Zone([(w / 2, ln) for w, ln in roads], [open_zone], closed)
    deck_edge = _Zone([(w / 2 + DECK_EDGE, ln) for w, ln in roads], [open_zone], closed)   # spärr för rännan
    inner_sq = world.square(4)
    road_banks(game, world, transform,
               [p for c, g in areas if c == "water" for p in _polys(g.intersection(inner_sq)) if p.area > 50],
               [(w, ln) for w, ln in roads if ln.intersects(inner_sq)], open_zone)
    low = _min_filter(game, px(SHORE_SEARCH))
    bed = _min_filter(game, px(BED_SEARCH))      # dikesbotten
    inner = world.square(4)
    meshes, cuts, lakes = [], [], []

    # Sjöar och breda åar
    water_polys = [p for c, g in areas if c == "water" for p in _polys(g.intersection(inner)) if p.area > 50]
    if road_zone:   # vattnet slutar vid vägbanken
        water_polys = [q for p in water_polys for q in _polys(road_zone.cut(p)) if q.area > 50]
    for i, poly in enumerate(water_polys):
        poly = poly.simplify(1.5)
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        tris = [t for t in shapely.get_parts(shapely.constrained_delaunay_triangles(poly)) if t.area > 0.01]
        verts, index, faces = [], {}, []
        for t in tris:
            ids = []
            for x, y in list(t.exterior.coords)[:3]:
                key = (round(x, 2), round(y, 2))
                if key not in index:
                    index[key] = len(verts)
                    verts.append([key[0], key[1], 0.0])
                ids.append(index[key])
            faces.append(tuple(ids))
        if not faces:
            continue
        v = np.array(verts)
        v[:, 2] = _sample(low, world, v[:, 0], v[:, 1])
        meshes.append((f"water{i + 1:03d}", v.tolist(), faces))
        lakes.append(poly.buffer(-1.0))

    # Diken och bäckar, utanför vattenytorna
    surface = shapely.union_all(water_polys).buffer(1.0) if water_polys else None
    for i, (kind, line) in enumerate(waterways):
        geom = line.intersection(inner)
        parent = ROAD_DITCH_PARENT.get(kind)
        if parent is not None:                   # dike längs en väg: bara andra vägar som korsar ger trumma
            zone = _other_roads_zone(line, parent, roads, bridges, mouths, closed)
            if zone is not None:
                geom = geom.difference(zone)
        elif kind in EXACT:
            geom = deck.cut(geom)                # ritat: bara vägbanan och trummans rör
        else:
            geom = road_zone.cut(geom)           # trumma under vägen
        if surface is not None:
            geom = geom.difference(surface)
        width, depth = STREAM_PARAMS.get(kind, (STREAM_WIDTH, STREAM_DEPTH))
        scale = width / STREAM_WIDTH
        for part in _lines(geom):
            if part.length < 2 * STREAM_STEP:
                continue
            d = np.linspace(0, part.length, max(int(part.length / STREAM_STEP) + 1, 2))
            pts = np.array([part.interpolate(x).coords[0] for x in d])
            tang = np.gradient(pts, axis=0)
            tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-6)
            unit = np.column_stack([-tang[:, 1], tang[:, 0]])
            normal = unit * width / 2
            # Vattnet får aldrig ligga över marken strax utanför kanterna (annars svävar det i en slänt).
            reach = unit * (width / 2 + 0.8)
            banks = np.minimum(_sample(game, world, *(pts + reach).T), _sample(game, world, *(pts - reach).T))
            limit = banks.astype(float) - EDGE_CLEAR
            h = _sample(bed, world, pts[:, 0], pts[:, 1]).astype(float) + WATER_ABOVE_BOTTOM
            h = np.convolve(np.pad(np.minimum(h, limit), 2, mode="edge"), np.ones(5) / 5, mode="valid")
            h = np.minimum(h, limit)
            h = _toward_culverts(h, pts, levels)
            left, right = pts + normal, pts - normal
            verts = []
            for k in range(len(pts)):
                verts += [[left[k, 0], left[k, 1], h[k]], [right[k, 0], right[k, 1], h[k]]]
            faces = []
            for k in range(len(pts) - 1):
                a, b, c, e = 2 * k, 2 * k + 1, 2 * k + 2, 2 * k + 3
                faces += [(a, b, c), (b, e, c)]
            if kind not in DRY:                  # ett torrt dike: rännan nedan, men inget vatten
                meshes.append((f"stream{i + 1:03d}_{len(meshes)}", verts, faces))
            cuts.append((pts, h, depth, scale, parent is not None or kind in EXACT))

    lake_mask = rasterize(((g, 1) for g in lakes if not g.is_empty), out_shape=game.shape, transform=transform,
                          dtype="uint8") > 0 if lakes else np.zeros(game.shape, bool)
    depth_map = np.full(game.shape, LAKE_DEPTH, dtype=np.float32)
    if lake_depths:      # ritade sjöar och dammar med eget djup
        depth_map = rasterize(((g, d) for g, d in lake_depths if not g.is_empty), out=depth_map,
                              transform=transform, dtype="float32")
    game[lake_mask] = np.minimum(game[lake_mask], np.maximum(low[lake_mask] - depth_map[lake_mask], 0.5))   # följer fallet
    if cuts:
        near = [LineString(c[0]).buffer(cut_reach(c[3] * STREAM_WIDTH, _upp) + 1) for c in cuts if len(c[0]) >= 2]
        wide = road_zone.mask(near, game.shape, transform) if any(not c[4] for c in cuts) else None
        narrow = deck_edge.mask(near, game.shape, transform) if any(c[4] for c in cuts) else None
        bottom = np.full(game.shape, np.nan, np.float32)
        for pts, h, depth, scale, exact in cuts:
            _carve(bottom, world, pts, h, depth, scale, narrow if exact else wide)
        sel = ~np.isnan(bottom)
        game[sel] = np.minimum(game[sel], np.maximum(bottom[sel], 0.5))
    return meshes


def cut_radii(scale, upp=2.0):
    """CUT_PROFILE:s avstånd från mitten i meter, skalade med scale. Den plana botten är minst 0,75 × upp bred åt
    var sida (höjdkartans avstånd mellan punkterna upp), annars blir ett smalt dike vågigt mellan punkterna;
    slänterna utanför behåller sin bredd."""
    flat = CUT_PROFILE[1][0]
    extra = max(0.0, 0.75 * upp - flat * scale)
    return [r * scale + (extra if r >= flat else 0.0) for r, _s in CUT_PROFILE]


def cut_reach(width, upp=2.0):
    """Rännans radie (m från mitten till där den möter marken) för ett vattendrag med bredden width."""
    return cut_radii(width / STREAM_WIDTH, upp)[-1]


def _toward_culverts(h, pts, levels):
    """Vattnet (h) längs pts sänkt mjukt ned till trummornas nivåer: bara för ett vattendrag som går fram till
    trumman (inom m från punkten), högst i nivån där och sedan LEVEL_SLOPE uppåt. Sänkningen avtar till noll
    där den lutningen når dikets egen nivå i plan mark, så att ett dike som går uppför en brantare slänt
    inte blir allt djupare (en ravin) längre bort från trumman."""
    for (pe, pn), lev, flat in levels:
        d = np.maximum(np.hypot(pts[:, 0] - pe, pts[:, 1] - pn) - flat, 0)
        if d.min() > 0:                          # går inte fram till trumman: orört
            continue
        drop = float(np.max(np.where(d == 0, h, -np.inf))) - lev       # hur mycket som sänks vid trumman
        if drop <= 0:
            continue
        reach = drop / LEVEL_SLOPE
        h = np.minimum(h, np.maximum(lev + d * LEVEL_SLOPE, h - drop * np.clip(1 - d / reach, 0, 1)))
    return h


def _carve(bottom, world, pts, h, depth, scale, blocked=None):
    """Rännan längs punkterna pts med vattenytan h i varje punkt: botten följer h rakt mellan punkterna (inga
    trappsteg i en slänt) och tvärsnittet CUT_PROFILE, skalat med scale. Djupast vinner där rännor möts. Inte i
    blocked (vägar och trummor)."""
    n = bottom.shape[0]
    upp = world.size / (n - 1)
    e0, n0 = world.e0 - world.half, world.n0 + world.half          # pixel (r, c) har mitten i (e0 + c·upp, n0 - r·upp)
    a, b = pts[:-1], pts[1:]
    radii, shares = cut_radii(scale, upp), [s for _r, s in CUT_PROFILE]
    reach = radii[-1]
    span = int(np.ceil((np.hypot(*(b - a).T).max() + 2 * reach) / upp)) + 2
    c0 = np.floor((np.minimum(a[:, 0], b[:, 0]) - reach - e0) / upp).astype(int)
    r0 = np.floor((n0 - np.maximum(a[:, 1], b[:, 1]) - reach) / upp).astype(int)
    step = np.arange(span)
    cc = np.broadcast_to(c0[:, None, None] + step[None, None, :], (len(a), span, span))
    rr = np.broadcast_to(r0[:, None, None] + step[None, :, None], (len(a), span, span))
    x, y = e0 + cc * upp, n0 - rr * upp
    d = (b - a)[:, None, None, :]
    ax, ay = a[:, 0, None, None], a[:, 1, None, None]
    tu = ((x - ax) * d[..., 0] + (y - ay) * d[..., 1]) / np.maximum((d ** 2).sum(-1), 1e-9)
    t = np.clip(tu, 0, 1)
    dist = np.hypot(x - ax - t * d[..., 0], y - ay - t * d[..., 1])
    share = np.interp(dist, radii, shares, right=0.0)
    # Nivån fortsätter med sträckans lutning förbi ändpunkterna: en punkt strax förbi en dikespunkt får annars
    # dikespunktens nivå, som i en slänt är för låg, och botten blir en grop vid varje dikespunkt.
    level = h[:-1, None, None] + np.clip(tu, -1, 2) * (h[1:] - h[:-1])[:, None, None]
    ok = (share > 0) & (cc >= 0) & (rr >= 0) & (cc < n) & (rr < n)
    if blocked is not None:
        ok[ok] = ~blocked[rr[ok], cc[ok]]
    np.fmin.at(bottom, (rr[ok], cc[ok]), (level - depth * share)[ok].astype(np.float32))


def add_to_i3d(root, meshes, world, nid, add_file):
    """Lägg vattenytorna i i3d-filen: material, trianglar och noder med onCreateWater."""
    import xml.etree.ElementTree as ET

    if not meshes:
        return
    shader = add_file("$data/shaders/oceanShader.xml")
    normal = add_file("$data/maps/textures/shared/water_normal.png")
    mats = root.find("Materials")
    mat_id = str(max(int(m.get("materialId")) for m in mats) + 1)
    mat = ET.SubElement(mats, "Material", {"name": "waterSimPonds_mat", "materialId": mat_id,
                                           "diffuseColor": "1 1 1 1", "specularColor": "1 1 1",
                                           "customShaderId": shader})
    ET.SubElement(mat, "Refractionmap", {"type": "planar", "coeff": "1", "bumpScale": "0.01", "withSSRData": "true"})
    ET.SubElement(mat, "CustomParameter", {"name": "depthScale", "value": "0.025"})
    ET.SubElement(mat, "CustomParameter", {"name": "underwaterFogDepth", "value": "1 1 2 1"})
    ET.SubElement(mat, "Normalmap", {"fileId": normal})

    shapes = root.find("Shapes")
    if shapes is None:
        shapes = ET.Element("Shapes")
        root.insert(list(root).index(mats) + 1, shapes)
    scene, uas = root.find("Scene"), root.find("UserAttributes")
    group = ET.SubElement(scene, "TransformGroup", {"name": "waterPlanes", "nodeId": nid()})
    for shape_id, (name, verts, faces) in enumerate(meshes, start=len(shapes) + 1):
        v = np.array(verts, dtype=float)
        x = v[:, 0] - world.e0          # spelets x österut
        z = world.n0 - v[:, 1]          # spelets z söderut
        y = v[:, 2]
        cx, cy, cz = float(x.mean()), float(y.min()), float(z.mean())
        its = ET.SubElement(shapes, "IndexedTriangleSet", {"name": name, "shapeId": str(shape_id)})
        vs = ET.SubElement(its, "Vertices", {"count": str(len(v)), "normal": "true", "uv0": "true"})
        for xi, yi, zi in zip(x, y, z):
            ET.SubElement(vs, "v", {"p": f"{xi - cx:.2f} {yi - cy:.3f} {zi - cz:.2f}", "n": "0 1 0",
                                    "t0": f"{xi / 10:.3f} {zi / 10:.3f}"})
        ts = ET.SubElement(its, "Triangles", {"count": str(len(faces))})
        for a, b, c in faces:
            # Normalen (b - a) × (c - a) ska peka uppåt (+y) i spelets koordinater.
            ny = (z[b] - z[a]) * (x[c] - x[a]) - (x[b] - x[a]) * (z[c] - z[a])
            if (ny < 0) != FLIP:
                b, c = c, b
            ET.SubElement(ts, "t", {"vi": f"{a} {b} {c}"})
        subs = ET.SubElement(its, "Subsets", {"count": "1"})
        ET.SubElement(subs, "Subset", {"firstVertex": "0", "numVertices": str(len(v)),
                                       "firstIndex": "0", "numIndices": str(3 * len(faces))})
        node = nid()
        ET.SubElement(group, "Shape", {
            "name": name, "translation": f"{cx:.2f} {cy:.3f} {cz:.2f}", "shapeId": str(shape_id),
            "static": "true", "collisionFilterGroup": "0x80000000", "collisionFilterMask": "0x1",
            "castsShadows": "false", "receiveShadows": "true", "materialIds": mat_id,
            "clipDistance": "1500", "nodeId": node})
        ua = ET.SubElement(uas, "UserAttribute", {"nodeId": node})
        ET.SubElement(ua, "Attribute", {"name": "onCreate", "type": "scriptCallback",
                                        "value": "Environment.onCreateWater"})
