#!/usr/bin/env python3
"""Hämtar Lantmäteriets Marktäcke och Byggnad (Nedladdning, vektor, CC BY 4.0)
för kartans område via Lantmäteriets STAC-tjänst.

Datan levereras som en zip-fil per kommun. Skriptet laddar ner de kommuner som
området berör, packar upp dem och skriver en sammanfattning av vilka lager,
fält och klasser som finns. Sammanfattningen behövs för att koppla
Lantmäteriets klasser (skog, åker, sankmark med flera) till FS25:s marklager.

Kräver behörighet till Marktäcke Nedladdning, vektor och Byggnad Nedladdning,
vektor på Geotorget. Kontot anges i LM_USER och LM_PASSWORD.

Resultat:
    data/<namn>/lm/vektor/<produkt>_<kommun>/   uppackade filer
    data/<namn>/lm/vektor/sammanfattning.txt    lager, fält och klasser

Användning:
    python scripts/fetch_landcover.py [--map tysslinge] [--list] [--produkt marktacke]
    python scripts/fetch_landcover.py --summarize MAPP_ELLER_FIL [--out sammanfattning.txt]

Med --summarize sammanfattas valfria vektorfiler, till exempel en leverans av
Topografi 10 Nedladdning, vektor (GeoPackage).
"""
import argparse
import base64
import json
import os
import sys
import urllib.parse
import urllib.request
import zipfile
from collections import Counter

from pyproj import Transformer

from area import add_map_argument, open_map

STAC_SEARCH = "https://api.lantmateriet.se/stac-vektor/v1/search"
COLLECTIONS = ("marktacke", "byggnader")
to_wgs = Transformer.from_crs("EPSG:3006", "EPSG:4326", always_xy=True).transform


def search(bbox, collections=COLLECTIONS):
    min_e, min_n, max_e, max_n = bbox
    lon0, lat0 = to_wgs(min_e, min_n)
    lon1, lat1 = to_wgs(max_e, max_n)
    url = STAC_SEARCH + "?" + urllib.parse.urlencode({
        "collections": ",".join(collections), "bbox": f"{lon0},{lat0},{lon1},{lat1}", "limit": 50})
    with urllib.request.urlopen(url, timeout=60) as resp:
        return [(f["collection"], f["id"], f["assets"]["data"]["href"]) for f in json.load(resp)["features"]]


def download(href, path, user, password):
    req = urllib.request.Request(href)
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    req.add_header("Authorization", f"Basic {token}")
    with urllib.request.urlopen(req, timeout=600) as resp, open(path, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)


def summarize(folder):
    """Lager, fält och vanligaste värden i alla vektorfiler i en mapp (eller en enskild fil)."""
    import pyogrio  # pip install pyogrio

    exts = (".gpkg", ".shp", ".geojson", ".gml")
    paths = [folder] if folder.is_file() else sorted(p for p in folder.rglob("*") if p.suffix.lower() in exts)
    lines = []
    for path in paths:
        for layer, geomtype in pyogrio.list_layers(path):
            info = pyogrio.read_info(path, layer=layer)
            lines.append(f"\n## {path.name} / {layer} ({geomtype}, {info['features']} objekt)")
            lines.append("Fält: " + ", ".join(info["fields"]))
            meta, _fids, _geom, data = pyogrio.raw.read(path, layer=layer, read_geometry=False,
                                                         max_features=200_000)
            for col, values in zip(meta["fields"], data):
                counts = Counter(str(v) for v in values if v is not None)
                if 0 < len(counts) <= 60:
                    lines.append(f"  {col}: " + "; ".join(f"{v} ({n})" for v, n in counts.most_common(40)))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    add_map_argument(parser)
    parser.add_argument("--list", action="store_true", help="visa vilka filer som skulle hämtas och avsluta")
    parser.add_argument("--produkt", nargs="+", choices=COLLECTIONS, default=list(COLLECTIONS),
                        help="hämta bara dessa produkter (standard: alla)")
    parser.add_argument("--summarize", help="sammanfatta vektorfiler i en mapp eller fil och avsluta")
    parser.add_argument("--out", help="skriv sammanfattningen till fil")
    args = parser.parse_args()
    if args.summarize:
        from pathlib import Path
        text = summarize(Path(args.summarize).expanduser())
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"Skrev {args.out}")
        else:
            print(text)
        return 0
    project = open_map(args.map)

    items = search(project.bbox(project.size / 2), args.produkt)
    print(f"{len(items)} filer: " + ", ".join(f"{c} kommun {i}" for c, i, _ in items))
    if args.list:
        return 0
    user, password = os.environ.get("LM_USER"), os.environ.get("LM_PASSWORD")
    if not user or not password:
        print("Ange Geotorget-kontot i LM_USER och LM_PASSWORD.", file=sys.stderr)
        return 1

    out_dir = project.lm / "vektor"
    out_dir.mkdir(parents=True, exist_ok=True)
    denied = set()
    for coll, item_id, href in items:
        target = out_dir / f"{coll}_{item_id}"
        zpath = out_dir / f"{coll}_{item_id}.zip"
        if coll in denied:
            continue
        if not target.exists():
            print(f"Hämtar {coll} för kommun {item_id} ...")
            try:
                download(href, zpath, user, password)
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    print(f"  {exc}. Kontot har inte behörighet till {coll} än, hoppar över.", file=sys.stderr)
                    denied.add(coll)
                    zpath.unlink(missing_ok=True)
                    continue
                print(f"  {exc}", file=sys.stderr)
                return 1
            with zipfile.ZipFile(zpath) as z:
                z.extractall(target)
            zpath.unlink()
        print(f"  {project.rel(target)}")

    try:
        text = summarize(out_dir)
    except ImportError:
        print("Installera pyogrio för sammanfattningen: pip install -r requirements.lock", file=sys.stderr)
        return 1
    (out_dir / "sammanfattning.txt").write_text(text, encoding="utf-8")
    print(f"\nSkrev {project.rel(out_dir / 'sammanfattning.txt')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
