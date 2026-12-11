"""Claude i byggeditorn: kommandorad på svenska och automatiska byggnadsförslag.

Claude får en sammanfattning av kartan och svarar med *förslag* (ritningar, byggnader, startgård)
som byggeditorn visar och användaren godkänner. Inget sparas här.

Dataskydd: kontexten byggs bara av det som står i vitlistan i context_for() nedan, alltså
Topografi 10:s byggnadskonturer (typ, ändamål, mått, läge), fälten från senaste bygget (nummer,
gröda, hektar, läge), vägarna och vattnet från datan, byggeditorns egna ritningar, startgården,
moddkatalogen och trädarterna. Ortofotot (Lantmäteriets villkor LM2025/009269: bara på egna
datorer) och fastighetsbeteckningar skickas aldrig. Modulen läser inga filer själv: byggeditor.py
lämnar över datan. tests/test_claude_editor.py kontrollerar det.

Nyckeln läses av Anthropic-SDK:n från ANTHROPIC_API_KEY (eller en profil från `ant auth login`).
"""
import json
import math
import threading
import time

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points

import tradkrona

MODEL = "claude-opus-5-5"
BETAS = ["server-side-fallback-2026-07-01"]
PRICE = {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0}   # USD per miljon token
MAX_TURNS = 25
CANDIDATES = 8          # katalogbyggnader per kontur i de automatiska förslagen
BATCH = 50              # konturer per anrop
DIRECTIONS = {"N": (0, 1), "NO": (1, 1), "O": (1, 0), "SO": (1, -1), "S": (0, -1), "SV": (-1, -1), "V": (-1, 0),
              "NV": (-1, 1)}

SYSTEM = """Du hjälper till att bygga en karta till Farming Simulator 25 från en verklig plats i Sverige, i \
en webbaserad byggeditor. Användaren skriver på svenska vad som ska göras, och du gör det genom att lägga \
FÖRSLAG med verktygen. Förslagen visas i editorn och användaren godkänner dem innan något sparas.

Koordinater: meter från kartans mitt, x österut och y norrut. Kartan går från -{half} till {half} i båda \
led. Räkna inte ut koordinater i huvudet när ett verktyg kan göra det: använd punkt_vid, narmaste_vag, \
rektangel, objekt_i och area för läge, avstånd och storlek. Kontrollera storlekar (till exempel hektar) \
med area innan du föreslår en yta.

Typiskt svenskt landskap: alléer leder till gårdar, åkerholmar har ek och björk, barrskog är mest gran och \
tall, diken går längs vägar och åkerkanter. Brukningsvägar är grus, 3–3,5 m. Gör det användaren ber om, \
inte mer, och fråga hellre än gissa om något är oklart. Svara kort på svenska när du är klar: vad du \
föreslog och varför. Skriv inte ut koordinatlistor i svaret.

Kartan:
{context}"""


# --- Kontext (vitlista) ------------------------------------------------------------------------
def context_for(data):
    """Kartans sammanfattning för systemprompten. data: dict från byggeditor.py med nycklarna
    half, buildings, fields, roads, waters, catalog, treeTypes, profiles, waterLines, waterAreas.
    Bara fälten nedan används."""
    lines = [f"Halva sidan: {data['half']} m."]
    lines.append("\nFält (nr, gröda, hektar, mitt x,y):")
    for f in data["fields"]:
        c = Polygon(f["poly"]).representative_point()
        lines.append(f"fält {f['nr']}: {f['fruit']}, {f['ha']} ha, {c.x:.0f},{c.y:.0f}")
    lines.append("\nVerkliga byggnader från Topografi 10 (id, typ, ändamål, mått, mitt x,y, långsidans vinkel):")
    for b in data["buildings"]:
        purpose = (b.get("purpose") or "").replace(b.get("type", "") + ";", "")
        lines.append(f"byggnad {b['id']}: {b['type']}{', ' + purpose if purpose and purpose != b['type'] else ''}"
                     f"{', huvudbyggnad' if b.get('main') else ''}, {b['length']}x{b['width']} m, "
                     f"{b['cx']:.0f},{b['cy']:.0f}, {b['angle']:.0f}°")
    lines.append("\nVägar från datan (id, klass, längd):")
    for r in data["roads"]:
        lines.append(f"väg {r['id']}: {r['klass']}, {LineString(r['points']).length:.0f} m")
    lines.append("\nVatten från datan (id, klass):")
    for w in data["waters"]:
        lines.append(f"vatten {w['id']}: {w['klass']}")
    lines.append("\nModdbyggnader i katalogen (nr, namn, kategori, modd, bredd x längd):")
    for i, c in enumerate(data["catalog"]):
        size = "mått okända" if c.get("guess") else f"{c['width']}x{c['length']} m"
        lines.append(f"katalog {i}: {c['name']}, {c.get('category') or '-'}, {c['mod']}, {size}")
    lines.append("\nTrädarter (art: storlekar):")
    arts = {}
    for t in data["treeTypes"]:
        arts.setdefault(t["art"], []).append(t["stage"])
    for art, stages in arts.items():
        lines.append(f"{art}: {', '.join(stages)}")
    lines.append("\nVägprofiler: " + ", ".join(f"{k} ({t}, {w} m)" for k, (t, w) in data["profiles"].items()))
    lines.append("Vatten som linje: " + ", ".join(data["waterLines"]) + ". Vatten som yta: " + ", ".join(data["waterAreas"]))
    return "\n".join(lines)


def state_text(state):
    """Läget nu (byggeditorns ritningar, byggnader och startgård), skickas med varje fråga."""
    lines = ["Läget i editorn nu:"]
    for i, d in enumerate(state.get("drawings", [])):
        pts = d.get("points") or []
        where = f"{Polygon(pts).area / 10_000:.2f} ha" if len(pts) >= 3 and d["kind"] in ("yta", "plantering") or \
            (d["kind"] == "vatten" and d.get("type") in ("sjö", "damm") and len(pts) >= 3) else \
            f"{LineString(pts).length:.0f} m" if len(pts) >= 2 else ""
        c = (Polygon(pts).representative_point() if len(pts) >= 3 else LineString(pts).interpolate(0.5, True)
             if len(pts) >= 2 else Point(pts[0])) if pts else None
        lines.append(f"ritning {i}: {d['kind']} {d.get('type', '')} {where}"
                     + (f" vid {c.x:.0f},{c.y:.0f}" if c is not None else ""))
    for p in state.get("placed", []):
        lines.append(f"placerad byggnad: {p['name']} på {'byggnad ' + str(p['ref']) if isinstance(p['ref'], int) else 'fri plats'}"
                     f" vid {p['x']:.0f},{p['y']:.0f}")
    s = state.get("start") or {}
    if s.get("gard"):
        lines.append(f"startgård: {s['gard'][0]:.0f},{s['gard'][1]:.0f}, {s.get('bredd')}x{s.get('langd')} m, "
                     f"vridning {s.get('vridning', 0):.0f}°")
    v = state.get("view")
    if v:
        lines.append(f"Användaren tittar på rutan x {v[0]:.0f}..{v[2]:.0f}, y {v[1]:.0f}..{v[3]:.0f}.")
    if state.get("selection"):
        lines.append(f"Markerat i editorn: {state['selection']}")
    return "\n".join(lines)


# --- Verktyg -------------------------------------------------------------------------------------
def _schema(props, required=None):
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


PTS = {"type": "array", "items": {"type": "array", "items": {"type": "number"}},
       "description": "Punkter [[x, y], ...] i meter från kartans mitt."}
FRI = {"type": "number", "description": "Fri höjd under kronan i meter (0 = spelets eget träd). 4,5 i alléer och längs "
       "vägar och gårdsplaner, så att maskinerna går fria. Trädet blir ett prydnadsträd som inte går att fälla."}
OBJ = {"type": "string", "description": "'fält 12', 'byggnad 345', 'gård', 'väg <id>', 'ritning 3' eller en punkt 'x,y'."}

TOOLS = [
    {"name": "punkt_vid", "description": "En punkt vid ett objekt: i riktningen (N, NO, O, SO, S, SV, V, NV eller "
     "mitt) från objektet, avstand meter utanför dess kant (mitt: objektets mitt).",
     "input_schema": _schema({"objekt": OBJ, "riktning": {"type": "string", "enum": list(DIRECTIONS) + ["mitt"]},
                              "avstand": {"type": "number"}})},
    {"name": "narmaste_vag", "description": "Närmaste punkt på en väg (från datan eller ritad) från en punkt eller ett objekt.",
     "input_schema": _schema({"objekt": OBJ})},
    {"name": "rektangel", "description": "Hörnen för en rektangel med mitt, bredd (öst-väst före vridning), höjd "
     "(nord-syd) och vridning i grader moturs. Svarar också med arean i hektar.",
     "input_schema": _schema({"x": {"type": "number"}, "y": {"type": "number"}, "bredd": {"type": "number"},
                              "hojd": {"type": "number"}, "vridning": {"type": "number"}})},
    {"name": "area", "description": "Area (hektar) och omkrets för en yta, eller längd för en linje.",
     "input_schema": _schema({"punkter": PTS})},
    {"name": "objekt_i", "description": "Fält, byggnader, vägar och ritningar inom en ruta.",
     "input_schema": _schema({"x0": {"type": "number"}, "y0": {"type": "number"}, "x1": {"type": "number"},
                              "y1": {"type": "number"}})},
    {"name": "foresla_yta", "description": "Föreslå en målad yta: gräs, åker, gårdsplan, asfaltyta, skog, sudda vägar "
     "eller inga träd.", "input_schema": _schema({"typ": {"type": "string", "enum": ["gräs", "åker", "gårdsplan",
     "asfaltyta", "skog", "sudda vägar", "inga träd"]}, "punkter": PTS, "beskrivning": {"type": "string"}})},
    {"name": "foresla_vag", "description": "Föreslå en väg. kurva 0 = raka linjer, 1 = mjuka kurvor. vagbank jämnar ut "
     "terrängen längs vägen. Ändarna fästs mot andra vägar inom 3 m.",
     "input_schema": _schema({"profil": {"type": "string"}, "punkter": PTS, "kurva": {"type": "number"},
                              "vagren": {"type": "number"}, "diken": {"type": "boolean"},
                              "torra_diken": {"type": "boolean", "description": "Dikena utan vatten (gräsdiken)."},
                              "vagbank": {"type": "boolean"}, "beskrivning": {"type": "string"}})},
    {"name": "foresla_vatten", "description": "Föreslå vatten: å, bäck eller dike som linje (med bredd och djup), "
     "sjö eller damm som yta (bredd ignoreras).",
     "input_schema": _schema({"typ": {"type": "string"}, "punkter": PTS, "bredd": {"type": "number"},
                              "djup": {"type": "number"},
                              "torrt": {"type": "boolean", "description": "Bara för dike: utan vatten, ett gräsdike."},
                              "beskrivning": {"type": "string"}})},
    {"name": "foresla_tradrad", "description": "Föreslå en trädrad längs en linje (sidor 2 = allé på båda sidor, "
     "forskjutning meter från linjen).",
     "input_schema": _schema({"stage": {"type": "string", "description": "Trädart och storlek, t.ex. 'oak_stage04'."},
                              "punkter": PTS, "avstand": {"type": "number"}, "sidor": {"type": "integer"},
                              "forskjutning": {"type": "number"}, "fri_hojd": FRI, "beskrivning": {"type": "string"}})},
    {"name": "foresla_plantering", "description": "Föreslå en plantering som fyller en yta med träd (blandad = alla "
     "storlekar av arten).", "input_schema": _schema({"stage": {"type": "string"}, "punkter": PTS,
     "avstand": {"type": "number"}, "blandad": {"type": "boolean"}, "fri_hojd": FRI, "beskrivning": {"type": "string"}})},
    {"name": "foresla_byggnad", "description": "Föreslå en moddbyggnad (katalognummer) på en verklig byggnad "
     "(byggnad_id) eller fritt på en punkt (byggnad_id -1, x, y, vridning i grader).",
     "input_schema": _schema({"katalog": {"type": "integer"}, "byggnad_id": {"type": "integer"},
                              "x": {"type": "number"}, "y": {"type": "number"}, "vridning": {"type": "number"},
                              "beskrivning": {"type": "string"}})},
    {"name": "foresla_borttagning", "description": "Föreslå att en befintlig ritning tas bort (ritningens nummer).",
     "input_schema": _schema({"ritning": {"type": "integer"}, "beskrivning": {"type": "string"}})},
    {"name": "foresla_startgard", "description": "Föreslå var startgårdens gårdsplan ska ligga, hur stor och hur vriden.",
     "input_schema": _schema({"x": {"type": "number"}, "y": {"type": "number"}, "bredd": {"type": "number"},
                              "langd": {"type": "number"}, "vridning": {"type": "number"}, "beskrivning": {"type": "string"}})},
    {"name": "foresla_startfalt", "description": "Föreslå vilka fält (nummer) som ägs från start.",
     "input_schema": _schema({"falt": {"type": "array", "items": {"type": "integer"}}, "beskrivning": {"type": "string"}})},
]
for _t in TOOLS:
    _t["strict"] = True


def start_rot(b, c):
    """Samma som startRot() i byggeditorn: modellens längsta sida längs konturens långsida."""
    return ((b["angle"] + 90 if c["length"] >= c["width"] else b["angle"]) + 540) % 360 - 180


def fit(b, c):
    """Samma som fit() i byggeditorn: avvikelse i meter mellan konturen och modellen."""
    return abs(max(c["width"], c["length"]) - b["length"]) + abs(min(c["width"], c["length"]) - b["width"])


class Session:
    """En konversation med Claude om kartan. Förslagen samlas i self.proposals."""

    def __init__(self, data, client=None):
        self.data, self.client = data, client
        self.messages, self.proposals, self.log = [], [], []
        self.next_id = 1        # förslagens nummer, löpande även när listan rensas
        self.usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
        self.running, self.error, self.answer = False, None, ""
        self.lock = threading.Lock()
        self.system = SYSTEM.format(half=data["half"], context=context_for(data))
        self.state = {}

    # --- geometri ------------------------------------------------------------------------------
    def _geom(self, ref):
        """Ett objekt som shapely-geometri ur en referens som 'fält 12' eller '120,-40'."""
        ref = str(ref).strip().lower()
        if "," in ref and ref.replace(",", "").replace(".", "").replace("-", "").replace(" ", "").isdigit():
            x, y = (float(v) for v in ref.split(",")[:2])
            return Point(x, y)
        kind, _, key = ref.partition(" ")
        if kind == "fält":
            f = next((f for f in self.data["fields"] if str(f["nr"]) == key), None)
            if f:
                return Polygon(f["poly"])
        if kind == "byggnad":
            b = next((b for b in self.data["buildings"] if str(b["id"]) == key), None)
            if b:
                return Polygon(b["poly"])
        if kind == "gård":
            s = self.state.get("start") or {}
            if s.get("gard"):
                return Point(*s["gard"]).buffer(max(s.get("bredd", 100), s.get("langd", 100)) / 2, cap_style=3)
        if kind == "väg":
            r = next((r for r in self.data["roads"] if r["id"] == key), None)
            if r:
                return LineString(r["points"])
        if kind == "ritning":
            ds = self.state.get("drawings", [])
            if key.isdigit() and int(key) < len(ds):
                pts = ds[int(key)].get("points") or []
                return Polygon(pts) if len(pts) >= 3 and ds[int(key)]["kind"] in ("yta", "plantering") else \
                    LineString(pts) if len(pts) >= 2 else Point(pts[0])
        raise ValueError(f"okänt objekt: {ref}")

    def _roads(self):
        out = [LineString(r["points"]) for r in self.data["roads"] if len(r["points"]) >= 2]
        out += [LineString(d["points"]) for d in self.state.get("drawings", [])
                if d["kind"] == "väg" and len(d.get("points") or []) >= 2]
        return out

    # --- verktygen -----------------------------------------------------------------------------
    def run_tool(self, name, a):
        r2 = lambda v: round(float(v), 1)   # noqa: E731
        if name == "punkt_vid":
            g = self._geom(a["objekt"])
            if a["riktning"] == "mitt":
                p = g.representative_point() if g.geom_type == "Polygon" else g.centroid
                return {"punkt": [r2(p.x), r2(p.y)]}
            dx, dy = DIRECTIONS[a["riktning"]]
            n = math.hypot(dx, dy)
            dx, dy = dx / n, dy / n
            # objektets kant längst ut i riktningen, sett från dess mitt
            coords = list(g.exterior.coords) if g.geom_type == "Polygon" else list(g.coords)
            c = g.centroid
            reach = max((x - c.x) * dx + (y - c.y) * dy for x, y in coords)
            d = reach + float(a["avstand"])
            return {"punkt": [r2(c.x + dx * d), r2(c.y + dy * d)]}
        if name == "narmaste_vag":
            g = self._geom(a["objekt"])
            roads = self._roads()
            if not roads:
                return {"fel": "inga vägar"}
            best = min(roads, key=lambda ln: ln.distance(g))
            p = nearest_points(best, g)[0]
            return {"punkt": [r2(p.x), r2(p.y)], "avstand_m": r2(best.distance(g))}
        if name == "rektangel":
            r = math.radians(a["vridning"])
            w, h = a["bredd"] / 2, a["hojd"] / 2
            pts = [[r2(a["x"] + u * math.cos(r) - v * math.sin(r)), r2(a["y"] + u * math.sin(r) + v * math.cos(r))]
                   for u, v in ((-w, -h), (w, -h), (w, h), (-w, h))]
            return {"punkter": pts, "hektar": round(a["bredd"] * a["hojd"] / 10_000, 2)}
        if name == "area":
            pts = a["punkter"]
            if len(pts) >= 3:
                p = Polygon(pts)
                return {"hektar": round(p.area / 10_000, 2), "omkrets_m": r2(p.length), "giltig": p.is_valid}
            return {"langd_m": r2(LineString(pts).length) if len(pts) >= 2 else 0}
        if name == "objekt_i":
            q = box(min(a["x0"], a["x1"]), min(a["y0"], a["y1"]), max(a["x0"], a["x1"]), max(a["y0"], a["y1"]))
            return {"falt": [f["nr"] for f in self.data["fields"] if Polygon(f["poly"]).intersects(q)][:60],
                    "byggnader": [f"{b['id']} {b['type']}" for b in self.data["buildings"]
                                  if q.contains(Point(b["cx"], b["cy"]))][:80],
                    "vagar": [f"{r['id']} {r['klass']}" for r in self.data["roads"] if LineString(r["points"]).intersects(q)][:40],
                    "ritningar": [i for i, d in enumerate(self.state.get("drawings", []))
                                  if (d.get("points") and (LineString(d["points"]) if len(d["points"]) >= 2
                                                           else Point(d["points"][0])).intersects(q))][:40]}
        if name.startswith("foresla_"):
            return self.propose(name, a)
        raise ValueError(f"okänt verktyg {name}")

    def propose(self, name, a):
        """Gör om ett förslagsverktyg till en ändring i byggeditorns format."""
        d = self.data
        text = a.get("beskrivning") or name
        if name == "foresla_yta":
            p = {"typ": "ritning", "data": {"kind": "yta", "type": a["typ"], "points": a["punkter"]}}
        elif name == "foresla_vag":
            if a["profil"] not in d["profiles"]:
                raise ValueError(f"okänd profil, välj bland {', '.join(d['profiles'])}")
            t, w = d["profiles"][a["profil"]]
            road = {"kind": "väg", "profil": a["profil"], "type": t, "width": w, "kurva": max(0, min(1, a["kurva"])),
                    "vagren": {"bredd": max(0, a["vagren"]), "typ": "gräs"}, "points": a["punkter"]}
            if a["diken"]:
                road["dike"] = {"bredd": 1.5, "djup": 0.5, **({"torrt": True} if a.get("torra_diken") else {})}
            if a["vagbank"]:
                road["vagbank"] = {"utjamning": 30, "slant": 6}
            p = {"typ": "ritning", "data": road}
        elif name == "foresla_vatten":
            if a["typ"] in d["waterLines"]:
                p = {"typ": "ritning", "data": {"kind": "vatten", "type": a["typ"], "bredd": a["bredd"], "djup": a["djup"],
                                                "kurva": 0.5, "points": a["punkter"],
                                                **({"torrt": True} if a["typ"] == "dike" and a.get("torrt") else {})}}
            elif a["typ"] in d["waterAreas"]:
                p = {"typ": "ritning", "data": {"kind": "vatten", "type": a["typ"], "djup": a["djup"], "points": a["punkter"]}}
            else:
                raise ValueError("typ ska vara " + ", ".join(list(d["waterLines"]) + list(d["waterAreas"])))
        elif name in ("foresla_tradrad", "foresla_plantering"):
            t = next((t for t in d["treeTypes"] if t["stage"] == a["stage"]), None)
            if not t:
                raise ValueError("okänd trädstorlek, se listan Trädarter")
            base = {"type": t["stage"], "art": t["art"], "avstand": max(2, a["avstand"]), "jitter": 0.2,
                    "seed": int(time.time() * 1000) % 1_000_000_007, "points": a["punkter"]}
            if name == "foresla_tradrad":
                base.update(kind="trädrad", sidor=2 if a["sidor"] == 2 else 1, forskjutning=max(0, a["forskjutning"]),
                            blandad=False)
            else:
                base.update(kind="plantering", kant=1, blandad=bool(a["blandad"]), jitter=0.5)
            fri = tradkrona.round_free(a.get("fri_hojd"))
            if fri:
                base["fri_hojd"] = fri
            p = {"typ": "ritning", "data": base}
        elif name == "foresla_byggnad":
            if not 0 <= a["katalog"] < len(d["catalog"]):
                raise ValueError("okänt katalognummer")
            c = d["catalog"][a["katalog"]]
            b = next((b for b in d["buildings"] if b["id"] == a["byggnad_id"]), None) if a["byggnad_id"] >= 0 else None
            if a["byggnad_id"] >= 0 and not b:
                raise ValueError("okänd byggnad")
            place = {"ref": b["id"] if b else f"fri-{int(time.time() * 1000)}", "file": c["path"], "mod": c["mod"],
                     "name": c["name"], "thumb": c.get("thumb"), "w": c["width"], "l": c["length"],
                     "x": b["cx"] if b else a["x"], "y": b["cy"] if b else a["y"],
                     "rot": start_rot(b, c) if b else a["vridning"]}
            p = {"typ": "byggnad", "data": place}
            text = f"{c['name']} på {'byggnad ' + str(b['id']) if b else 'fri plats'}: " + text
        elif name == "foresla_borttagning":
            if not 0 <= a["ritning"] < len(self.state.get("drawings", [])):
                raise ValueError("okänt ritningsnummer")
            p = {"typ": "bort", "data": {"index": a["ritning"], "was": self.state["drawings"][a["ritning"]]}}
        elif name == "foresla_startgard":
            p = {"typ": "start", "data": {"gard": [a["x"], a["y"]], "bredd": a["bredd"], "langd": a["langd"],
                                          "vridning": a["vridning"]}}
        elif name == "foresla_startfalt":
            pts = []
            for nr in a["falt"]:
                f = next((f for f in d["fields"] if f["nr"] == nr), None)
                if not f:
                    raise ValueError(f"okänt fält {nr}")
                q = Polygon(f["poly"]).representative_point()
                pts.append([round(q.x, 1), round(q.y, 1)])
            p = {"typ": "startfalt", "data": {"falt": pts}}
        else:
            raise ValueError(name)
        with self.lock:
            p.update(id=self._id(), text=text)
            self.proposals.append(p)
        return {"forslag": p["id"], "ok": True}

    # --- anropen -------------------------------------------------------------------------------
    def _client(self):
        if self.client is None:
            import anthropic
            self.client = anthropic.Anthropic()
        return self.client

    def _count(self, usage):
        self.usage["input"] += usage.input_tokens or 0
        self.usage["output"] += usage.output_tokens or 0
        self.usage["cache_read"] += getattr(usage, "cache_read_input_tokens", 0) or 0
        self.usage["cache_write"] += getattr(usage, "cache_creation_input_tokens", 0) or 0

    def _id(self):
        self.next_id += 1
        return self.next_id - 1

    def cost(self):
        return round(sum(self.usage[k] * PRICE[k] for k in PRICE) / 1e6, 4)

    def ask(self, text, state):
        """Kör en fråga till slut (anropas i en egen tråd av byggeditor.py)."""
        self.state, self.running, self.error, self.answer = state, True, None, ""
        self.log.append(f"Du: {text}")
        self.messages.append({"role": "user", "content": state_text(state) + "\n\n" + text})
        try:
            for _ in range(MAX_TURNS):
                resp = self._client().beta.messages.create(
                    model=MODEL, max_tokens=16000, betas=BETAS, fallbacks="default",
                    thinking={"type": "adaptive"}, output_config={"effort": "medium"},
                    system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
                    cache_control={"type": "ephemeral"}, tools=TOOLS, messages=self.messages)
                self._count(resp.usage)
                self.messages.append({"role": "assistant", "content": resp.content})   # oförändrat, med tankeblocken
                if resp.stop_reason == "refusal":
                    self.error = "Claude avböjde frågan."
                    break
                calls = [b for b in resp.content if b.type == "tool_use"]
                said = "".join(b.text for b in resp.content if b.type == "text").strip()
                if said:
                    self.answer = said
                if resp.stop_reason == "max_tokens":
                    self.error = "Svaret blev för långt och avbröts."
                    break
                if not calls:
                    break
                results = []
                for c in calls:
                    try:
                        out, err = self.run_tool(c.name, c.input), False
                        if c.name.startswith("foresla_"):
                            self.log.append(f"Förslag: {c.input.get('beskrivning') or c.name}")
                    except (ValueError, KeyError, TypeError, IndexError) as e:
                        out, err = {"fel": str(e)}, True
                    results.append({"type": "tool_result", "tool_use_id": c.id, "content": json.dumps(out, ensure_ascii=False),
                                    **({"is_error": True} if err else {})})
                self.messages.append({"role": "user", "content": results})
            else:
                self.error = f"Avbröt efter {MAX_TURNS} varv."
            if self.answer:
                self.log.append("Claude: " + self.answer)
        except Exception as e:      # nätverk, nyckel, API-fel: visas i editorn
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.running = False

    # --- automatiska byggnadsförslag -------------------------------------------------------------
    def candidates(self, only_open=True, mod=None):
        """Konturerna utan byggnad och de bäst passande katalogbyggnaderna för var och en."""
        placed = {p["ref"] for p in self.state.get("placed", [])}
        cat = [(i, c) for i, c in enumerate(self.data["catalog"]) if not c.get("guess") and (not mod or c["mod"] == mod)]
        out = []
        for b in self.data["buildings"]:
            if (only_open and b["id"] in placed) or b["area"] < 30:
                continue
            best = sorted(cat, key=lambda ic: fit(b, ic[1]))[:CANDIDATES]
            if best:
                out.append((b, best))
        return out

    def _batch_prompt(self, batch):
        lines = ["Välj den moddbyggnad som passar bäst på varje verklig byggnad. Väg in ändamålet (bostad, ladugård, "
                 "lada, maskinhall, garage), om det är huvudbyggnaden på gården och storleken. Välj kandidat -1 om "
                 "ingen passar (t.ex. ett bostadshus när bara lador finns). Svara för varje byggnad i listan."]
        for b, cands in batch:
            purpose = (b.get("purpose") or "").replace(b["type"] + ";", "")
            lines.append(f"\nbyggnad {b['id']}: {b['type']}{', ' + purpose if purpose and purpose != b['type'] else ''}"
                         f"{', huvudbyggnad' if b.get('main') else ''}, {b['length']}x{b['width']} m")
            for i, c in cands:
                lines.append(f"  kandidat {i}: {c['name']} ({c.get('category') or '-'}, {c['width']}x{c['length']} m, "
                             f"avvikelse {fit(b, c):.1f} m)")
        return "\n".join(lines)

    SCHEMA = {"type": "json_schema", "schema": _schema({"val": {"type": "array", "items": _schema({
        "byggnad": {"type": "integer"}, "kandidat": {"type": "integer"}, "vand": {"type": "boolean"},
        "motivering": {"type": "string"}})}})}

    def _batch_request(self, batch):
        return dict(model=MODEL, max_tokens=16000, betas=BETAS, fallbacks="default", thinking={"type": "adaptive"},
                    output_config={"effort": "low", "format": self.SCHEMA},
                    messages=[{"role": "user", "content": self._batch_prompt(batch)}])

    def estimate(self, state, only_open=True, mod=None):
        """Uppskattad kostnad för de automatiska förslagen: räknade token för första omgången gånger antalet."""
        self.state = state
        cands = self.candidates(only_open, mod)
        if not cands:
            return {"konturer": 0, "omgangar": 0, "usd": 0}
        batches = [cands[i:i + BATCH] for i in range(0, len(cands), BATCH)]
        req = self._batch_request(batches[0])
        req.pop("max_tokens")
        req.pop("fallbacks")
        req["betas"] = []
        n = self._client().beta.messages.count_tokens(**req).input_tokens
        out_guess = 60 * len(batches[0]) + 1500          # svar och tänkande, grovt
        usd = len(batches) * (n * PRICE["input"] + out_guess * PRICE["output"]) / 1e6
        return {"konturer": len(cands), "omgangar": len(batches), "usd": round(usd, 3)}

    def auto_buildings(self, state, only_open=True, mod=None):
        """Förslag på moddbyggnader för alla konturer (anropas i en egen tråd)."""
        self.state, self.running, self.error = state, True, None
        cat = self.data["catalog"]
        try:
            cands = self.candidates(only_open, mod)
            by_id = {b["id"]: (b, {i for i, _ in cs}) for b, cs in cands}
            for k in range(0, len(cands), BATCH):
                batch = cands[k:k + BATCH]
                self.log.append(f"Byggnader {k + 1}–{k + len(batch)} av {len(cands)} …")
                resp = self._client().beta.messages.create(**self._batch_request(batch))
                self._count(resp.usage)
                if resp.stop_reason in ("refusal", "max_tokens"):
                    self.log.append(f"  omgången avbröts ({resp.stop_reason})")
                    continue
                text = next((b.text for b in resp.content if b.type == "text"), "{}")
                for v in json.loads(text).get("val", []):
                    b, allowed = by_id.get(v["byggnad"], (None, set()))
                    if not b or v["kandidat"] not in allowed:
                        continue
                    c = cat[v["kandidat"]]
                    rot = start_rot(b, c) + (180 if v["vand"] else 0)
                    place = {"ref": b["id"], "file": c["path"], "mod": c["mod"], "name": c["name"], "thumb": c.get("thumb"),
                             "w": c["width"], "l": c["length"], "x": b["cx"], "y": b["cy"], "rot": (rot + 540) % 360 - 180}
                    with self.lock:
                        self.proposals.append({"id": self._id(), "typ": "byggnad", "data": place,
                                               "text": f"{c['name']} på byggnad {b['id']} ({b['type']}): {v['motivering']}"})
            self.log.append(f"Klart: {sum(p['typ'] == 'byggnad' for p in self.proposals)} byggnadsförslag.")
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.running = False

    def status(self):
        with self.lock:
            return {"running": self.running, "error": self.error, "log": self.log[-40:], "answer": self.answer,
                    "proposals": list(self.proposals), "usage": dict(self.usage), "usd": self.cost()}
