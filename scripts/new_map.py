#!/usr/bin/env python3
"""Skapar en ny karta: maps/<namn>/area.json.

Ange platsen med ett ortnamn (söks upp i OpenStreetMap) eller med
koordinater. Platser som ska markeras i områdesväljaren anges med --poi.

Exempel:
    python scripts/new_map.py tysslinge --place "Tysslinge, Örebro"
    python scripts/new_map.py vreta --title "Vreta kloster" --center 58.4870,15.5110 --size 4096 \\
        --poi "Vreta klosterkyrka=58.4892,15.5096"

Därefter:
    python scripts/pipeline.py --map <namn>
"""
import argparse
import json
import math
import re
import sys
import unicodedata
import urllib.parse
import urllib.request

from area import MAPS

SIZES = (2048, 4096, 8192, 16384)


# Länen (ISO 3166-2:SE) med länskoden som Lantmäteriets leveranser per län använder (Topografi 10: ln18).
COUNTIES = {"SE-AB": ("01", "Stockholms län"), "SE-C": ("03", "Uppsala län"), "SE-D": ("04", "Södermanlands län"),
            "SE-E": ("05", "Östergötlands län"), "SE-F": ("06", "Jönköpings län"), "SE-G": ("07", "Kronobergs län"),
            "SE-H": ("08", "Kalmar län"), "SE-I": ("09", "Gotlands län"), "SE-K": ("10", "Blekinge län"),
            "SE-M": ("12", "Skåne län"), "SE-N": ("13", "Hallands län"), "SE-O": ("14", "Västra Götalands län"),
            "SE-S": ("17", "Värmlands län"), "SE-T": ("18", "Örebro län"), "SE-U": ("19", "Västmanlands län"),
            "SE-W": ("20", "Dalarnas län"), "SE-X": ("21", "Gävleborgs län"), "SE-Y": ("22", "Västernorrlands län"),
            "SE-Z": ("23", "Jämtlands län"), "SE-AC": ("24", "Västerbottens län"), "SE-BD": ("25", "Norrbottens län")}


def _nominatim(path, params):
    url = f"https://nominatim.openstreetmap.org/{path}?" + urllib.parse.urlencode({**params, "format": "jsonv2"})
    req = urllib.request.Request(url, headers={"User-Agent": "fs-sweden-map/0.1", "Accept-Language": "sv"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def search(query, limit=6):
    """Platser i Sverige som matchar ett ortnamn: [{"namn", "lat", "lon"}]."""
    hits = _nominatim("search", {"q": query, "limit": limit, "countrycodes": "se"})
    return [{"namn": h["display_name"], "lat": round(float(h["lat"]), 5), "lon": round(float(h["lon"]), 5)}
            for h in hits]


def county(lat, lon):
    """Länet för en punkt: (länskod, namn), t.ex. ("18", "Örebro län"), eller (None, None) om det inte går
    att slå upp (inget nät, utanför Sverige)."""
    try:
        hit = _nominatim("reverse", {"lat": lat, "lon": lon, "zoom": 8, "addressdetails": 1})
    except (OSError, ValueError):                # inget nät eller ett svar som inte är JSON
        return None, None
    return COUNTIES.get((hit.get("address") or {}).get("ISO3166-2-lvl4", ""), (None, None))


def geocode(query):
    hits = search(query, limit=1)
    if not hits:
        sys.exit(f"Hittade ingen plats som heter '{query}'. Prova att lägga till kommun, eller ange --center.")
    print(f"Hittade: {hits[0]['namn']}")
    return hits[0]["lat"], hits[0]["lon"]


def parse_latlon(text):
    lat, lon = (float(v) for v in text.split(","))
    if not (55 <= lat <= 69.1 and 10.5 <= lon <= 24.2):
        sys.exit(f"{text} ligger inte i Sverige. Ange som LAT,LON, till exempel 59.27,15.02.")
    return lat, lon


def mod_name(title):
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    words = re.findall(r"[A-Za-z0-9]+", ascii_title)
    return "FS25_" + "".join(w[:1].upper() + w[1:] for w in words)


def osm_bbox(lat, lon, size):
    """Utdraget av OSM till områdesväljaren: rymmer rutan i alla storlekar och lite till."""
    half_m = max(7000, size)
    dlat = half_m / 111_320
    dlon = half_m / (111_320 * math.cos(math.radians(lat)))
    return {"south": round(lat - dlat, 4), "west": round(lon - dlon, 4),
            "north": round(lat + dlat, 4), "east": round(lon + dlon, 4)}


def make_config(name, lat, lon, size=4096, title=None, pois=None, description="", lan=None):
    """area.json för en ny karta (samma för new_map.py och byggeditorns Ny karta)."""
    if not re.fullmatch(r"[a-z0-9_]+", name or ""):
        raise ValueError("Namnet får bara innehålla små bokstäver a–z, siffror och _, till exempel 'vreta_kloster'.")
    if size not in SIZES:
        raise ValueError(f"Storleken ska vara en av {', '.join(map(str, SIZES))} m.")
    if not (55 <= lat <= 69.1 and 10.5 <= lon <= 24.2):
        raise ValueError(f"{lat}, {lon} ligger inte i Sverige.")
    title = title or name.replace("_", " ").title()
    config = {
        "name": name,
        "title": title,
        "mod_name": mod_name(title),
        "description": description,
        "center": {"lat": round(lat, 5), "lon": round(lon, 5)},
        "size_m": size,
        "crs": "EPSG:3006",
        "points_of_interest": pois or {},
        "osm_bbox": osm_bbox(lat, lon, size),
    }
    if lan:
        config["lan"] = lan
    return config


def write_config(config, maps=None, force=False):
    """Skriver maps/<namn>/area.json. FileExistsError om kartan finns och force inte är satt."""
    path = (maps or MAPS) / config["name"] / "area.json"
    if path.exists() and not force:
        raise FileExistsError(f"Kartan '{config['name']}' finns redan.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", help="kortnamn med små bokstäver, siffror och _ (blir mappnamnet)")
    parser.add_argument("--title", help="visningsnamn, till exempel 'Vreta kloster' (standard: namnet)")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--place", help="ortnamn att söka upp, till exempel 'Tysslinge, Örebro'")
    where.add_argument("--center", help="mittpunkt som LAT,LON")
    parser.add_argument("--size", type=int, default=4096, choices=SIZES, help="kartstorlek i meter (standard 4096)")
    parser.add_argument("--poi", action="append", default=[], help="plats att markera, 'Namn=LAT,LON' (flera går bra)")
    parser.add_argument("--description", default="", help="kort beskrivning av området")
    parser.add_argument("--force", action="store_true", help="skriv över en befintlig karta")
    args = parser.parse_args()

    if not re.fullmatch(r"[a-z0-9_]+", args.name):
        sys.exit("Namnet får bara innehålla små bokstäver a–z, siffror och _, till exempel 'vreta_kloster'.")
    if (MAPS / args.name / "area.json").exists() and not args.force:
        sys.exit(f"Kartan '{args.name}' finns redan. Använd --force för att skriva över.")

    lat, lon = geocode(args.place) if args.place else parse_latlon(args.center)
    title = args.title or None
    pois = {}
    for item in args.poi:
        name, _, coords = item.partition("=")
        pois[name.strip()] = dict(zip(("lat", "lon"), parse_latlon(coords)))

    lan, lan_name = county(lat, lon)
    try:
        config = make_config(args.name, lat, lon, args.size, title, pois, args.description, lan)
    except ValueError as e:
        sys.exit(str(e))
    write_config(config, force=args.force)
    if lan:
        print(f"Län: {lan_name} (ln{lan}, för Topografi 10)")
    print(f"Skapade maps/{args.name}/area.json: {config['title']}, {args.size} m, mittpunkt {lat:.5f}, {lon:.5f}")
    print(f"Mod-namn: {config['mod_name']}")
    print(f"Nästa steg: python scripts/pipeline.py --map {args.name}")


if __name__ == "__main__":
    main()
