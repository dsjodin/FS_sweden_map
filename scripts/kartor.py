"""Kartorna för byggeditorns startsida och guiden för en ny karta (byggeditor.py, /api/kartor och
/k/<namn>/api/forbered).

Startsidan listar kartorna i maps/ med hur långt de har kommit (fas) och vilka källor som finns. Guiden
skapar en ny karta (samma area.json som new_map.py), sparar området från områdesväljaren och kör stegen ur
pipeline.py ett i taget, med Lantmäteriets konto i miljön. Inget här kräver HTTP, så det går att testa.

Faserna:
    ny       area.json finns, men inte OSM-datan och områdesväljaren
    omrade   områdesväljaren finns, datan är inte hämtad
    data     höjdmodellen finns (kartan går att bygga)
    byggd    kartans zip-fil finns

Lantmäteriets konto (LmKonto) tas från LM_USER och LM_PASSWORD i serverns miljö (.env i Docker), annars från
formuläret i guiden. Värdena från formuläret hålls bara i minnet och skrivs aldrig till disk.
"""
import json
import math
import os
import re
import shutil
import sys
import threading
from datetime import datetime

import area
import new_map
import uppladdning
import pipeline

NAME = re.compile(r"^[a-z0-9_]+$")
AREA_STEPS = ["osm", "analys", "valjare"]
# Den grafiska vägen: MapToPlay-stegen (osmfil, hojd_total, dem) körs bara från pipeline.py.
DATA_STEPS = ["falt", "hojd", "marktacke", "trad", "ortofoto", "karta", "kontroll"]
TITLES = {"osm": "OpenStreetMap", "analys": "Statistik per kartstorlek", "valjare": "Områdesväljaren",
          "falt": "Jordbruksverkets fält", "hojd": "Höjdmodellen (Lantmäteriet)",
          "marktacke": "Marktäcke (Lantmäteriet)", "trad": "Träden ur laserdatan (Lantmäteriet)",
          "ortofoto": "Ortofoto (Lantmäteriet)", "karta": "Kartan (build_map.py)", "kontroll": "Kontrollkartan"}
NEEDS_HEIGHT = {"trad", "karta", "kontroll"}     # som i pipeline.py: kräver höjdmodellen


class MapError(Exception):
    """Fel som visas i editorn."""


def root():
    return area.ROOT


def maps_dir():
    return area.MAPS


def project(name):
    """MapProject för en karta, eller MapError om namnet är ogiltigt eller kartan saknas."""
    if not isinstance(name, str) or not NAME.match(name):
        raise MapError(f"Ogiltigt kartnamn: {name!r}")
    path = maps_dir() / name / "area.json"
    if not path.is_file():
        raise MapError(f"Kartan '{name}' finns inte.")
    return area.MapProject(name, json.loads(path.read_text(encoding="utf-8")), root=root())


def _mtime(p):
    try:
        return p.stat().st_mtime
    except OSError:
        return None


def _iso(t):
    return datetime.fromtimestamp(t).isoformat(timespec="seconds") if t else None


def sources(p):
    """Vilka källor som finns för kartan, med tid: {nyckel: iso-tid eller None}."""
    lm, raw = p.lm, p.raw
    files = {"osm": raw / "osm.json", "omradesval": p.dir / "omradesval.html", "falt": raw / "jbv_skiften.geojson",
             "hojd": lm / "hojd" / "dtm_area.tif", "trad": lm / "trad.json", "ortofoto": lm / "ortofoto" / "ortofoto.tif",
             "fastigheter": p.root / "data" / p.name / "fastigheter.geojson"}
    out = {k: _iso(_mtime(f)) for k, f in files.items()}
    marktacke = sorted((lm / "vektor").glob("marktacke_*")) if (lm / "vektor").is_dir() else []
    out["marktacke"] = _iso(max((_mtime(d) or 0 for d in marktacke), default=0) or None)
    return out


def topo_counties(base=None):
    """Länen som Topografi 10 finns för på servern, som länskoder ("18")."""
    d = base or (root() / "data" / "topografi10")
    return sorted({f"{int(m.group(1)):02d}" for f in d.rglob("*_ln*.gpkg")      # var som helst under mappen
                   if (m := re.search(r"_ln(\d+)\.gpkg$", f.name, re.I))}) if d.is_dir() else []


def phase(p, src=None):
    src = src or sources(p)
    if (p.build / f"{_mod(p)}.zip").is_file():
        return "byggd"
    if src["hojd"]:
        return "data"
    if src["omradesval"]:
        return "omrade"
    return "ny"


def _mod(p):
    return p.config.get("mod_name") or f"FS25_{p.name.capitalize()}"


def status(p):
    """Allt om en karta som startsidan och guiden visar."""
    src = sources(p)
    area_time = _mtime(p.dir / "area.json") or 0
    fetched = [k for k in ("falt", "hojd", "marktacke", "trad", "ortofoto") if src[k]]
    # Området ändrat efter att datan hämtades: datan gäller den gamla rutan
    stale = [k for k in fetched if datetime.fromisoformat(src[k]).timestamp() < area_time - 1]
    z = p.build / f"{_mod(p)}.zip"
    c = p.config
    lan = c.get("lan")
    topo = topo_counties(p.root / "data" / "topografi10")
    return {"namn": p.name, "titel": c.get("title", p.name), "storlek": c.get("size_m"), "mitt": c.get("center"),
            "beskrivning": c.get("description", ""), "lan": lan,
            "lan_namn": next((n for k, n in new_map.COUNTIES.values() if k == lan), None),
            "fas": phase(p, src), "kallor": src, "inaktuell": stale, "topografi": topo,
            "topografi_finns": (lan in topo) if lan else bool(topo),
            "topografi_zip": uppladdning.topo_zips(p.root / "data" / "topografi10"),
            "byggd": _iso(_mtime(z)), "kontrollkarta": (p.build / "kontrollkarta" / "index.html").is_file()}


def overview():
    """Alla kartor, senast ändrade först."""
    out = []
    for f in sorted(maps_dir().glob("*/area.json")):
        try:
            out.append(status(project(f.parent.name)))
        except (MapError, ValueError, OSError):
            continue
    return sorted(out, key=lambda s: s["byggd"] or "", reverse=True)


def create(name, lat, lon, size=4096, title=None, description=""):
    """Ny karta: maps/<namn>/area.json som new_map.py skriver den, med länet om det går att slå upp."""
    if not isinstance(name, str) or not NAME.match(name):
        raise MapError("Namnet får bara innehålla små bokstäver a–z, siffror och _, till exempel 'vreta_kloster'.")
    if (maps_dir() / name / "area.json").exists():
        raise MapError(f"Kartan '{name}' finns redan.")
    try:
        lat, lon, size = float(lat), float(lon), int(size)
        lan, _ = new_map.county(lat, lon)
        config = new_map.make_config(name, lat, lon, size, (title or "").strip() or None, None, description, lan)
    except (TypeError, ValueError) as e:
        raise MapError(str(e)) from None
    new_map.write_config(config, maps_dir())
    return project(name)


def suggest_name(title):
    """Kartnamn ur en titel: 'Vreta kloster' -> 'vreta_kloster'."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", plain)).strip("_")[:40]


def set_area(p, lat, lon, size):
    """Spara området från områdesväljaren. Returnerar True om OSM-datan måste hämtas om (den nya rutan, med
    marginalen som bygget behöver, når utanför utdraget). Då blir utdraget lika stort som från new_map.py."""
    lat, lon, size = float(lat), float(lon), int(size)
    if size not in new_map.SIZES:
        raise MapError(f"Storleken ska vara en av {', '.join(map(str, new_map.SIZES))} m.")
    c = dict(p.config)
    c["center"] = {"lat": round(lat, 5), "lon": round(lon, 5)}
    c["size_m"] = size
    e, n = area.to_sweref(lon, lat)
    if "center_sweref99tm" in c:
        c["center_sweref99tm"] = {"n": round(n), "e": round(e)}
    # Bygget läser OSM i dubbla kartans yta (översiktskartan, build_map.World.scaled(2)), plus lite marginal
    half = size + 250
    dlat, dlon = half / 111_320, half / (111_320 * math.cos(math.radians(lat)))
    old = c.get("osm_bbox") or {}
    refetch = not (old and old["south"] <= lat - dlat and old["west"] <= lon - dlon
                   and old["north"] >= lat + dlat and old["east"] >= lon + dlon)
    if refetch:
        c["osm_bbox"] = new_map.osm_bbox(lat, lon, size)
    new_map.write_config(c, maps_dir(), force=True)
    p.config.clear()
    p.config.update(c)
    return refetch


def order(which):
    """Stegens titlar i körordning, till uppladdning.Jobs.add(order=...)."""
    return [TITLES[n] for n in which]


def steps(p, which, lm_ok, orthophoto=False, refetch=False):
    """Stegen att köra, som [(titel, argv)] för uppladdning.Jobs, och de som hoppas över med orsak.
    which: AREA_STEPS eller DATA_STEPS. Samma skript och villkor som pipeline.py."""
    py = [sys.executable, "-u"]
    cmds = {name: cmd for name, cmd, _ in pipeline.STEPS}
    needs_lm = {name: lm for name, _, lm in pipeline.STEPS}
    has_height = (p.lm / "hojd" / "dtm_area.tif").exists() or ("hojd" in which and lm_ok)
    todo, skipped = [], []
    for name in which:
        if name == "ortofoto" and not orthophoto:
            continue
        if needs_lm[name] and not lm_ok:
            skipped.append((TITLES[name], "Lantmäteriets konto saknas"))
            continue
        if name in NEEDS_HEIGHT and not has_height:
            skipped.append((TITLES[name], "höjdmodellen saknas"))
            continue
        cmd = cmds[name]
        extra = ["--hamta-om"] if name == "trad" and refetch else []
        todo.append((TITLES[name], py + [str(pipeline.SCRIPTS / cmd[0]), *cmd[1:], "--map", p.name, *extra]))
    return todo, skipped


def remove(name):
    """Tar bort kartan: maps/<namn>, data/<namn> och build/<namn>. Aldrig de gemensamma mapparna."""
    p = project(name)
    common = {"mods", "byggnader", "fordon", "spel", "topografi10", "verktyg", "uppladdning", "mod_katalog",
              "fordon_katalog", "modeller", "speltexturer"}
    if name in common:
        raise MapError(f"'{name}' är en gemensam mapp och tas inte bort.")
    gone = []
    for base in (p.root / "maps", p.root / "data", p.root / "build"):
        d = (base / name).resolve()
        if d.parent != base.resolve():
            raise MapError(f"Ogiltig sökväg för {name}.")
        if d.exists():
            shutil.rmtree(d)
            gone.append(f"{base.name}/{name}")
    return gone


class LmKonto:
    """Lantmäteriets konto (Geotorget) till stegen som hämtar därifrån. Från serverns miljö om det finns,
    annars från formuläret. Formulärets värden finns bara i minnet."""

    def __init__(self, environ=None):
        self.environ = os.environ if environ is None else environ
        self.lock = threading.Lock()
        self.user = self.password = None

    def _env(self):
        u, pw = self.environ.get("LM_USER"), self.environ.get("LM_PASSWORD")
        return (u, pw) if u and pw else None

    def set(self, user, password):
        with self.lock:
            self.user, self.password = (user or "").strip() or None, password or None

    def credentials(self):
        env = self._env()
        if env:
            return env
        with self.lock:
            return (self.user, self.password) if self.user and self.password else None

    def ok(self):
        return self.credentials() is not None

    def env(self):
        """Miljön till underprocesserna, med kontot om det finns."""
        out = dict(os.environ)
        cred = self.credentials()
        if cred:
            out["LM_USER"], out["LM_PASSWORD"] = cred
        return out

    def status(self):
        env = self._env()
        cred = self.credentials()
        return {"finns": cred is not None, "kalla": "miljo" if env else ("formular" if cred else None),
                "anvandare": cred[0] if cred else None}
