#!/usr/bin/env python3
"""Kartans klimat: vår egen environment.xml, med värden från SMHI för kartans plats.

Spelet läser kartans väder ur en environment.xml (map.xml pekar på den). Tidigare använde kartan spelets
amerikanska (mapUS). Nu gör bygget en egen, som en kopia av en av spelets kartor (bas: mapEU, mapUS eller
mapAS) med våra värden insatta:

- temperaturer per årstid: variationernas min- och maxtemperatur skalas om till vårt spann, så att
  skillnaden mellan variationerna (soligt varmare än regnigt) finns kvar,
- väder per årstid: vikterna för sol, moln, regn, snö och hagel (andelen dagar), andra vädertyper
  behåller sin andel,
- dimma: 0 tar bort dimman, 1 som baskartan, över 1 mer (vikterna och värdena i dimdelarna skalas),
- latitud: solens höjd och skuggorna.

Värdena kommer från SMHI:s öppna data (dygnets lägsta och högsta temperatur och nederbörd, 1991-2020)
för stationen närmast kartans mitt. Det som ändras i editorns läge Klimat sparas i maps/<namn>/klimat.json,
per årstid, ovanpå SMHI:s värden. En tom fil ger SMHI:s värden.

Spelets egna klimatfiler kommer med tools/spel_export.ps1 till data/spel/data/maps/<karta>/config/.
Finns ingen behåller bygget spelets amerikanska klimat och säger varför.

    python scripts/klimat.py --info            # spelets klimatfiler: årstider, vädertyper, temperaturer, dimma
    python scripts/klimat.py --smhi [--map tysslinge]    # SMHI:s värden och vikterna för kartan
"""
import argparse
import copy
import csv
import io
import json
import math
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = ROOT / "data" / "spel"                    # spel_export.ps1
CACHE = ROOT / "data" / "klimat"                 # SMHI:s filer, hämtade en gång
SMHI = "https://opendata-download-metobs.smhi.se/api/version/1.0"
P_MIN, P_MAX, P_RAIN = 19, 20, 5                 # dygnets lägsta och högsta temperatur, dygnets nederbörd
PERIOD = (1991, 2020)                            # normalperioden
MIN_YEARS = 10                                   # färre år i normalperioden: de senaste 30 åren i stället
WET_MM = 1.0                                     # en dag med nederbörd
SNOW_C = 1.0                                     # dygnets medeltemperatur under: nederbörden räknas som snö
BASES = ("mapEU", "mapUS", "mapAS")
DEFAULT_BASE = "mapEU"
# Årstiderna i spelet och i klimat.json, med månaderna (spelets årstider följer månaderna så här)
SEASONS = {"var": ("spring", (3, 4, 5)), "sommar": ("summer", (6, 7, 8)),
           "host": ("autumn", (9, 10, 11)), "vinter": ("winter", (12, 1, 2))}
SEASON_OF_MONTH = {m: k for k, (_, ms) in SEASONS.items() for m in ms}
# Vädertyperna som editorn styr: namn i klimat.json -> typeName i environment.xml
WEATHER = {"sol": "SUN", "moln": "CLOUDY", "regn": "RAIN", "sno": "SNOW", "hagel": "HAIL"}
FIELDS = ("tmin", "tmax", *WEATHER, "dimma")


# --- SMHI ------------------------------------------------------------------------------------------------------

def _get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "fs-sweden-map-klimat"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _cached(name, url, max_age_days=None):
    """SMHI:s fil i data/klimat, hämtad om den saknas (eller är äldre än max_age_days)."""
    f = CACHE / name
    if f.exists() and (max_age_days is None or time.time() - f.stat().st_mtime < max_age_days * 86400):
        return f.read_bytes()
    body = _get(url)
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_bytes(body)
    tmp.replace(f)
    return body


def distance_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def stations(param, fetch=_cached):
    """SMHI:s aktiva stationer för en parameter: [{id, namn, lat, lon, fran (år)}]."""
    d = json.loads(fetch(f"stationer_{param}.json", f"{SMHI}/parameter/{param}.json", 30))
    return [{"id": int(s["id"]), "namn": s["name"], "lat": s["latitude"], "lon": s["longitude"],
             "fran": time.gmtime(s["from"] / 1000).tm_year}
            for s in d["station"] if s.get("active")]


def nearest_stations(lat, lon, n=5, fetch=_cached):
    """De n närmaste stationerna med både lägsta och högsta temperatur, med avstånd (km)."""
    both = {s["id"] for s in stations(P_MAX, fetch)}
    near = sorted((dict(s, km=round(distance_km(lat, lon, s["lat"], s["lon"]), 1))
                   for s in stations(P_MIN, fetch) if s["id"] in both), key=lambda s: s["km"])
    return near[:n]


def nearest_rain_station(lat, lon, fetch=_cached):
    return min(stations(P_RAIN, fetch), key=lambda s: distance_km(lat, lon, s["lat"], s["lon"]))


def parse_daily(text):
    """SMHI:s CSV för en dygnsparameter: {"ÅÅÅÅ-MM-DD": värde}."""
    rows, data = csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=";"), {}
    started = False
    for r in rows:
        if not started:
            started = len(r) > 3 and r[0].startswith("Från Datum")
            continue
        if len(r) > 3 and re.fullmatch(r"\d{4}-\d\d-\d\d", r[2]) and r[3]:
            data[r[2]] = float(r[3])
    return data


def daily(param, station, fetch=_cached):
    url = f"{SMHI}/parameter/{param}/station/{station}/period/corrected-archive/data.csv"
    return parse_daily(fetch(f"{param}_{station}.csv", url, 120).decode("utf-8"))


def _period(days):
    """Åren som räknas: normalperioden 1991-2020, eller de senaste 30 åren om stationen har för få år där."""
    years = sorted({int(d[:4]) for d in days})
    inside = [y for y in years if PERIOD[0] <= y <= PERIOD[1]]
    if len(inside) >= MIN_YEARS:
        return PERIOD
    return (years[-30] if len(years) >= 30 else years[0], years[-1]) if years else PERIOD


def _pct(values, q):
    v = sorted(values)
    if not v:
        return None
    i = (len(v) - 1) * q
    lo, hi = int(i), min(int(i) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)


def normals(tmin_days, tmax_days, rain_days):
    """Per årstid ur dygnsvärdena: typisk lägsta och högsta temperatur (10 % av dygnens lägsta ligger under
    tmin, 10 % av dygnens högsta över tmax), medel av dygnens lägsta och högsta, och andelen dagar med
    regn, snö (dygnets medeltemperatur under 1 °C) och utan nederbörd (under 1 mm)."""
    years = _period(tmin_days)
    out = {}
    for key in SEASONS:
        def keep(d):
            return SEASON_OF_MONTH[int(d[5:7])] == key and years[0] <= int(d[:4]) <= years[1]
        lows = [v for d, v in tmin_days.items() if keep(d)]
        highs = [v for d, v in tmax_days.items() if keep(d)]
        rain = snow = dry = 0
        for d, mm in rain_days.items():
            if not keep(d):
                continue
            if mm < WET_MM:
                dry += 1
            elif d in tmin_days and d in tmax_days and (tmin_days[d] + tmax_days[d]) / 2 < SNOW_C:
                snow += 1
            else:
                rain += 1
        n = rain + snow + dry
        out[key] = {"tmin": round(_pct(lows, 0.1), 1) if lows else None,
                    "tmax": round(_pct(highs, 0.9), 1) if highs else None,
                    "medel_min": round(sum(lows) / len(lows), 1) if lows else None,
                    "medel_max": round(sum(highs) / len(highs), 1) if highs else None,
                    "regn": round(rain / n, 3) if n else None, "sno": round(snow / n, 3) if n else None,
                    "torrt": round(dry / n, 3) if n else None}
    return {"ar": list(years), "arstider": out}


def smhi_normals(station, rain_station=None, fetch=_cached):
    rs = rain_station or station
    return normals(daily(P_MIN, station, fetch), daily(P_MAX, station, fetch), daily(P_RAIN, rs, fetch))


# --- Spelets klimatfiler ----------------------------------------------------------------------------------------

def game_file(base):
    return GAME / "data" / "maps" / base / "config" / "environment.xml"


def _seasons(root):
    """{nyckel i klimat.json: season-elementet} i environment.xml."""
    by_name = {s.get("name", "").lower(): s for s in root.iter() if s.tag.lower() == "season"}
    return {k: by_name[g] for k, (g, _) in SEASONS.items() if g in by_name}


def _is_fog(el):
    return "fog" in el.tag.lower() or "fog" in (el.get("typeName") or "").lower()


def _latitude(root):
    """Elementet och attributet (None: texten) som har latitud, eller (None, None)."""
    for el in root.iter():
        if el.tag.lower() == "latitude":
            return el, None
        for a in el.attrib:
            if a.lower() == "latitude":
                return el, a
    return None, None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def summary(path):
    """Det editorn visar ur en av spelets klimatfiler: per årstid vädertypernas vikt, temperaturspannet
    över variationerna och antalet dimdelar, och latituden."""
    root = ET.parse(path).getroot()
    el, attr = _latitude(root)
    lat = _num(el.text if attr is None else el.get(attr)) if el is not None else None
    out = {}
    for key, s in _seasons(root).items():
        weights, temps = {}, []
        for o in s.iter():
            t = o.get("typeName")
            if t and o.get("weight") is not None:
                weights[t] = weights.get(t, 0) + (_num(o.get("weight")) or 0)
            for a in ("minTemperature", "maxTemperature"):
                if _num(o.get(a)) is not None:
                    temps.append(_num(o.get(a)))
        out[key] = {"vikter": weights, "tmin": min(temps) if temps else None, "tmax": max(temps) if temps else None,
                    "dimma": sum(1 for o in s.iter() if _is_fog(o))}
    return {"latitud": lat, "arstider": out}


def game_maps():
    """{bas: summary} för spelets klimatfiler som finns i data/spel."""
    return {b: summary(game_file(b)) for b in BASES if game_file(b).exists()}


def info(path):
    """Strukturen i en klimatfil, för att se vilka delar och attribut den har (--info)."""
    root = ET.parse(path).getroot()
    lines = [f"{path.relative_to(GAME) if GAME in path.parents else path}", f"  rot <{root.tag}> {dict(root.attrib)}"]
    el, attr = _latitude(root)
    lines.append(f"  latitud: <{el.tag}> {attr or 'text'} = {el.text if attr is None else el.get(attr)}"
                 if el is not None else "  latitud: hittas inte")
    for child in root:
        if child.tag.lower() != "season" and not any(c.tag.lower() == "season" for c in child.iter()):
            lines.append(f"  <{child.tag}> {dict(child.attrib)} {(child.text or '').strip()[:40]}"
                         f"{' (' + str(len(list(child))) + ' delar)' if len(child) else ''}")
    for key, s in _seasons(root).items():
        lines.append(f"  årstid {s.get('name')} ({key}) {dict(s.attrib)}")
        for o in s:
            lines.append(f"    <{o.tag}> {dict(o.attrib)}")
            for v in o:
                lines.append(f"      <{v.tag}> {dict(v.attrib)}" + "".join(
                    f"\n        <{c.tag}> {dict(c.attrib)}" for c in v))
    rel = sorted({f"{e.tag}@{a}={v}" for e in root.iter() for a, v in e.attrib.items()
                  if "filename" in a.lower() and not v.startswith("$")})
    if rel:
        lines.append("  filer med relativ sökväg (följer inte med i kopian): " + ", ".join(rel))
    return "\n".join(lines)


# --- klimat.json och värdena för bygget -------------------------------------------------------------------------

def load(project):
    f = project.dir / "klimat.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def clean(k):
    """Bara kända fält och årstider, och tal där tal ska vara."""
    out = {}
    if k.get("bas") in BASES:
        out["bas"] = k["bas"]
    if isinstance(k.get("station"), int):
        out["station"] = k["station"]
    if isinstance(k.get("latitud"), (int, float)):
        out["latitud"] = float(k["latitud"])
    seasons = {}
    for key, vals in (k.get("arstider") or {}).items():
        if key in SEASONS and isinstance(vals, dict):
            v = {f: float(vals[f]) for f in FIELDS if isinstance(vals.get(f), (int, float))}
            if v:
                seasons[key] = v
    if seasons:
        out["arstider"] = seasons
    return out


def default_weights(norm, base_summary=None):
    """Vikterna (procent av dagarna) ur SMHI:s andelar: dagar med regn och snö, och de torra dagarna delade
    mellan sol och moln som i baskartan (40 % sol om den saknas). Hagel får baskartans andel."""
    out = {}
    for key, n in norm["arstider"].items():
        bw = (base_summary or {}).get("arstider", {}).get(key, {}).get("vikter", {}) if base_summary else {}
        total = sum(bw.values())
        hail = 100 * bw.get("HAIL", 0) / total if total else 0
        sun, cloud = bw.get("SUN", 0), bw.get("CLOUDY", 0)
        sun_share = sun / (sun + cloud) if sun + cloud else 0.4
        if n["torrt"] is None:
            continue
        rest = 100 - hail
        out[key] = {"sol": round(rest * n["torrt"] * sun_share), "moln": round(rest * n["torrt"] * (1 - sun_share)),
                    "regn": round(rest * n["regn"]), "sno": round(rest * n["sno"]), "hagel": round(hail)}
    return out


def map_latitude(project):
    return float(project.config["center"]["lat"])


def defaults(project, norm, base_summary):
    """Värdena utan ändringar: SMHI:s temperaturer och vikter, dimman som i baskartan."""
    w = default_weights(norm, base_summary)
    return {k: {"tmin": n["tmin"], "tmax": n["tmax"], **w.get(k, {}), "dimma": 1.0}
            for k, n in norm["arstider"].items()}


def smhi_info(project, station=None, base=None, fetch=None):
    """SMHI:s och spelets värden för editorn, utan ändringarna: stationerna nära kartan, vald station (annars
    den närmaste), SMHI:s värden, standardvärdena per årstid för baskartan och spelets kartor.
    Hämtar från SMHI första gången för en station (data/klimat)."""
    fetch = fetch or _cached
    lat, lon = map_latitude(project), float(project.config["center"]["lon"])
    near = nearest_stations(lat, lon, fetch=fetch)
    chosen = next((s for s in near if s["id"] == station), None) or (near[0] if near else None)
    if chosen is None:
        raise RuntimeError("SMHI har ingen station med temperaturer nära kartan")
    rain = nearest_rain_station(chosen["lat"], chosen["lon"], fetch)
    norm = smhi_normals(chosen["id"], rain["id"], fetch)
    games = game_maps()
    base = base if base in BASES else DEFAULT_BASE
    return {"stationer": near, "station": chosen, "nederbord_station": rain, "smhi": norm, "bas": base,
            "standard": defaults(project, norm, games.get(base)), "latitud_karta": round(lat, 2),
            "spelkartor": games, "arstider": {k: g for k, (g, _) in SEASONS.items()}}


def resolve(project, fetch=None):
    """Allt bygget behöver: inställningarna och de värden som gäller (SMHI:s med ändringarna ovanpå)."""
    k = clean(load(project))
    r = smhi_info(project, k.get("station"), k.get("bas"), fetch)
    values = {key: {**r["standard"].get(key, {}), **k.get("arstider", {}).get(key, {})} for key in SEASONS}
    return {**r, "klimat": k, "varden": values, "latitud": k.get("latitud", r["latitud_karta"])}


# --- environment.xml -------------------------------------------------------------------------------------------

def _fmt(x):
    return f"{x:.3f}".rstrip("0").rstrip(".") if abs(x - round(x)) > 1e-9 else str(int(round(x)))


def apply(root, values, latitude, templates=None):
    """Sätter in värdena i environment.xml (ET-roten), på plats. values: {årstid: {tmin, tmax, sol, ...}}.
    templates: andra årstiders vädertyper att kopiera om en årstid saknar en typ som ska få vikt.
    Returnerar en lista med det som inte gick (för utskriften)."""
    notes = []
    seasons = _seasons(root)
    templates = templates or {}
    for key, v in values.items():
        s = seasons.get(key)
        if s is None:
            notes.append(f"årstiden {SEASONS[key][0]} saknas i filen")
            continue
        objs = {o.get("typeName"): o for o in s if o.get("typeName")}
        # vädertyper som ska få vikt men saknas: kopia från en annan årstid i samma fil
        for name, t in WEATHER.items():
            if (v.get(name) or 0) > 0 and t not in objs:
                if t in templates:
                    objs[t] = copy.deepcopy(templates[t])
                    s.append(objs[t])
                else:
                    notes.append(f"{t} finns inte i filen, {SEASONS[key][0]} får ingen")
        # vikterna: våra typer får sin procent, andra typer behåller sin andel
        total = sum(_num(o.get("weight")) or 0 for o in objs.values())
        ours = {t for n, t in WEATHER.items() if v.get(n) is not None}
        other = sum(_num(o.get("weight")) or 0 for t, o in objs.items() if t not in ours)
        keep = 100 * other / total if total else 0
        for t, o in objs.items():
            if t in ours:
                name = next(n for n, tt in WEATHER.items() if tt == t)
                o.set("weight", str(round(max(0.0, v[name]) * (100 - keep) / 100)))
            elif total and (w := _num(o.get("weight")) or 0) > 0:
                o.set("weight", str(max(1, round(w * 100 / total))))   # samma andel, på vår skala
        # temperaturerna: variationernas spann skalas om till [tmin, tmax]
        if v.get("tmin") is not None and v.get("tmax") is not None:
            temps = [(e, a) for e in s.iter() for a in ("minTemperature", "maxTemperature") if _num(e.get(a)) is not None]
            if temps:
                lo, hi = min(_num(e.get(a)) for e, a in temps), max(_num(e.get(a)) for e, a in temps)
                for e, a in temps:
                    x = _num(e.get(a))
                    y = v["tmin"] + (x - lo) * (v["tmax"] - v["tmin"]) / (hi - lo) if hi > lo else (v["tmin"] + v["tmax"]) / 2
                    e.set(a, _fmt(round(y, 1)))
            else:
                notes.append(f"{SEASONS[key][0]} har inga temperaturer i filen")
        # dimman: 0 tar bort, annars skalas vikter och mängder i dimdelarna
        f = v.get("dimma")
        if f is not None and f != 1:
            fogs = [o for o in s.iter() if _is_fog(o)]
            if not fogs and f > 0:
                notes.append(f"{SEASONS[key][0]} har ingen dimma i filen att öka")
            if f <= 0:
                for parent in list(s.iter()):
                    for c in list(parent):
                        if _is_fog(c):
                            parent.remove(c)
            else:
                for o in fogs:
                    for a in list(o.attrib):
                        if re.search(r"weight|density|amount|intensity|chance|probability", a, re.I) \
                                and _num(o.get(a)) is not None:
                            o.set(a, _fmt(round(_num(o.get(a)) * f, 3)))
    if latitude is not None:
        el, attr = _latitude(root)
        if el is None:
            notes.append("filen har ingen latitud: solen går som i baskartan")
        elif attr is None:
            el.text = _fmt(round(latitude, 2))
        else:
            el.set(attr, _fmt(round(latitude, 2)))
    return notes


def build_environment(base_file, values, latitude):
    """Baskartans environment.xml med våra värden, som text, och listan med det som inte gick."""
    tree = ET.parse(base_file)
    root = tree.getroot()
    templates = {}
    for s in _seasons(root).values():
        for o in s:
            if o.get("typeName"):
                templates.setdefault(o.get("typeName"), o)
    templates = {t: copy.deepcopy(o) for t, o in templates.items()}
    notes = apply(root, values, latitude, templates)
    ET.indent(tree, "    ")
    text = '<?xml version="1.0" encoding="utf-8" standalone="no" ?>\n' + ET.tostring(root, encoding="unicode") + "\n"
    return text, notes


MAP_XML_ENV = re.compile(r'(<environment\s+filename=")[^"]*(")')


def write(project, mod_dir, maps_dir, fetch=None):
    """Bygget: maps/config/environment.xml i modden och map.xml pekar på den. Utan spelets klimatfil eller
    SMHI behåller kartan spelets amerikanska klimat. Returnerar sökvägen i modden eller None."""
    k = clean(load(project))
    base = k.get("bas", DEFAULT_BASE)
    base_file = game_file(base)
    if not base_file.exists():
        have = [b for b in BASES if game_file(b).exists()]
        if not have:
            print("Klimat: spelets klimatfiler finns inte i data/spel (kör tools/spel_export.ps1), "
                  "kartan behåller spelets amerikanska klimat.")
            return None
        print(f"Klimat: {base} finns inte i data/spel, använder {have[0]}.")
        base, base_file = have[0], game_file(have[0])
    try:
        r = resolve(project, fetch)
        values, lat = r["varden"], r["latitud"]
        where = f"{r['station']['namn']} {r['smhi']['ar'][0]}-{r['smhi']['ar'][1]}"
    except (OSError, ValueError, RuntimeError, KeyError) as e:
        # utan SMHI: bara det som ändrats i editorn
        values = {key: v for key, v in k.get("arstider", {}).items()}
        lat = k.get("latitud", map_latitude(project))
        where = f"SMHI svarade inte ({e}), bara editorns ändringar"
    text, notes = build_environment(base_file, values, lat)
    out = maps_dir / "config" / "environment.xml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    ref = out.relative_to(mod_dir).as_posix()
    mx = maps_dir / "map.xml"
    xml = mx.read_text(encoding="utf-8")
    xml, n = MAP_XML_ENV.subn(rf"\g<1>{ref}\g<2>", xml, count=1)
    if n:
        mx.write_text(xml, encoding="utf-8")
    temps = ", ".join(f"{SEASONS[s][0]} {_fmt(v['tmin'])}..{_fmt(v['tmax'])} °C" for s, v in values.items()
                      if v.get("tmin") is not None and v.get("tmax") is not None)
    print(f"Klimat: {ref} från {base}, {where}. {temps}. Latitud {_fmt(round(lat, 2))}.")
    for note in notes:
        print(f"  Klimat: {note}")
    return ref


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--info", action="store_true", help="spelets klimatfiler i data/spel")
    ap.add_argument("--smhi", action="store_true", help="SMHI:s värden och vikterna för kartan")
    ap.add_argument("--map", default="tysslinge")
    a = ap.parse_args()
    if a.info:
        files = [game_file(b) for b in BASES if game_file(b).exists()]
        if not files:
            sys.exit("Spelets klimatfiler finns inte i data/spel. Kör tools/spel_export.ps1 (med -Server) först.")
        for f in files:
            print(info(f))
    if a.smhi:
        import kartor
        r = resolve(kartor.project(a.map))
        print(f"Station {r['station']['namn']} ({r['station']['id']}, {r['station']['km']} km), nederbörd "
              f"{r['nederbord_station']['namn']}, år {r['smhi']['ar'][0]}-{r['smhi']['ar'][1]}")
        for key, v in r["varden"].items():
            n = r["smhi"]["arstider"][key]
            print(f"  {SEASONS[key][0]:7} {v['tmin']:6.1f} .. {v['tmax']:5.1f} °C   sol {v.get('sol')} moln {v.get('moln')} "
                  f"regn {v.get('regn')} snö {v.get('sno')} hagel {v.get('hagel')}   (torrt {n['torrt']}, regn {n['regn']}, "
                  f"snö {n['sno']})")
    if not (a.info or a.smhi):
        ap.print_help()


if __name__ == "__main__":
    main()
