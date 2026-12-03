"""Fastighetsgränser ur kommunernas webbkartor till data/<namn>/fastigheter.geojson (fastigheter.py).

Lantmäteriets fastighetsindelning kräver ett eget avtal. Flera kommuner visar den i sin webbkarta, och de som
kör MyCarta (Örebro, och kanske grannkommunerna) lämnar ut hela lagret som GeoJSON med beteckningen i TITEL
och typen i BESKRIVNING, samma format som fastigheter.py läser:

  1. Kommunkartans sida och dess skript ger MyCarta-serverns adress och instans (mycartaUrl, instanceId).
  2. GetCapabilities ger lagret med titeln "Fastigheter".
  3. <server><instans>.mcg?request=getfeatures&format=json&crs=EPSG:3006&layers=<lager> ger hela lagret
     (en bbox tas inte emot, så hela kommunen hämtas och klipps här till kartans ruta).

Fastigheterna från flera kommuner läggs ihop, så att en karta över en kommungräns får båda sidor. En
fastighet som finns i två kommuners lager hålls ihop av fastigheter.load (samma beteckning).

Datan kommer från kommunernas kartor och är till för det egna bygget. Beteckningarna hamnar inte i modden,
och filen under data/ checkas inte in.

    python scripts/fetch_fastigheter.py --map lanna                   # alla kända kommunkartor
    python scripts/fetch_fastigheter.py --map lanna --kalla lekeberg
    python scripts/fetch_fastigheter.py --map lanna --kalla https://karta.example.se/ --lager 5000000
"""
import argparse
import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

from shapely.geometry import box, shape

from area import add_map_argument, open_map

KOMMUNKARTOR = {"orebro": ("Örebro", "https://karta.orebro.se/"),
                "lekeberg": ("Lekeberg", "https://karta.lekeberg.se/")}
MARGIN = 300            # m utanför kartrutan, så att fastigheterna i kanten kommer med hela
HEADERS = {"User-Agent": "fs-sweden-map/0.1"}


class SourceError(Exception):
    pass


CA_ISSUERS = bytes.fromhex("06082b06010505073002")      # OID 1.3.6.1.5.5.7.48.2 (AIA, caIssuers)
_contexts = {}                                           # värd -> SSLContext med kompletterad certifikatkedja


def get(url, timeout=120):
    host = urllib.parse.urlsplit(url).hostname
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_contexts.get(host)) as resp:
            return resp.read()
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError) or host in _contexts:
            raise
    try:
        _contexts[host] = complete_chain(host)      # en server som inte skickar sitt mellancertifikat
    except (OSError, ValueError, IndexError) as e:
        raise urllib.error.URLError(f"certifikatet går inte att verifiera, och mellancertifikatet gick inte att "
                                    f"hämta ({e})") from None
    with urllib.request.urlopen(req, timeout=timeout, context=_contexts[host]) as resp:
        return resp.read()


def issuer_url(der):
    """Adressen till utfärdarens certifikat (AIA caIssuers) i ett certifikat i DER, eller None."""
    i = der.find(CA_ISSUERS)
    if i < 0 or der[i + len(CA_ISSUERS)] != 0x86:  # [6] uniformResourceIdentifier
        return None
    n = der[i + len(CA_ISSUERS) + 1]
    start = i + len(CA_ISSUERS) + 2
    if n & 0x80:                                     # längd i flera byte
        k, n = n & 0x7F, int.from_bytes(der[start:start + (n & 0x7F)], "big")
        start += k
    return der[start:start + n].decode("ascii", "replace")


def complete_chain(host, port=443, levels=3):
    """En SSLContext som litar på de vanliga rotcertifikaten och kan bygga kedjan till dem med mellancertifikat
    som hämtas via AIA. Webbläsare gör samma sak när en server bara skickar sitt eget certifikat. Kedjan
    verifieras fortfarande mot rotcertifikaten, så ett falskt certifikat godtas inte."""
    print(f"  {host} skickar inte hela certifikatkedjan, hämtar mellancertifikatet ...", flush=True)
    ctx = ssl.create_default_context()
    der = ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate((host, port), timeout=30))
    for _ in range(levels):
        url = issuer_url(der)
        if not url:
            break
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=60) as resp:
            der = resp.read()
        if der.lstrip().startswith(b"-----BEGIN"):
            der = ssl.PEM_cert_to_DER_cert(der.decode("ascii"))
        ctx.load_verify_locations(cadata=der)
    return ctx


def _text(url):
    try:
        return get(url, 60).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        raise SourceError(f"{url} svarar inte ({getattr(e, 'reason', None) or e}).") from None


def discover(page_url):
    """(mycartaUrl, instanceId) ur kartsidan och skripten den laddar från samma server."""
    page = _text(page_url)
    texts = [page]
    host = urllib.parse.urlsplit(page_url).netloc
    for src in re.findall(r"<script[^>]+src=[\"']([^\"']+)[\"']", page, re.I):
        url = urllib.parse.urljoin(page_url, src)
        if urllib.parse.urlsplit(url).netloc == host:
            try:
                texts.append(_text(url))
            except SourceError:
                pass
    text = "\n".join(texts)
    server = re.search(r"mycartaUrl\s*[=:]\s*[\"']([^\"']+)[\"']", text)
    instance = re.search(r"instanceId\s*[=:]\s*[\"']([^\"']+)[\"']", text)
    if not server or not instance:
        raise SourceError(f"{page_url} ser inte ut att vara en MyCarta-karta (hittar varken mycartaUrl eller "
                          "instanceId i sidan och dess skript). Ange --server och --instans om du vet dem.")
    return urllib.parse.urljoin(page_url, server.group(1)), instance.group(1)


def property_layers(server, instance):
    """Lagren med titeln Fastigheter, ur GetCapabilities: [namn]."""
    xml = _text(f"{server}{instance}.wms?SERVICE=WMS&REQUEST=GetCapabilities")
    return [m.group(1) for m in re.finditer(r"<Layer[^>]*>\s*<Name>([^<]+)</Name>\s*<Title>\s*Fastigheter\s*</Title>",
                                            xml, re.I)]


def features(server, instance, layer):
    url = f"{server}{instance}.mcg?request=getfeatures&format=json&crs=EPSG:3006&layers={urllib.parse.quote(layer)}"
    try:
        data = json.loads(get(url, 600).decode("utf-8"))
    except (urllib.error.URLError, OSError) as e:
        raise SourceError(f"Lagret {layer} gick inte att hämta ({getattr(e, 'reason', None) or e}).") from None
    except ValueError:
        raise SourceError(f"Lagret {layer} gav inget GeoJSON.") from None
    return data.get("features") or []


def fetch_source(page_url, server=None, instance=None, layer=None, log=print):
    """Fastigheterna i en kommuns karta. Utan lager prövas varje lager med titeln Fastigheter, och det första som
    har objekt med TITEL används."""
    if not (server and instance):
        server, instance = discover(page_url)
        log(f"  MyCarta: {server}{instance}")
    names = [layer] if layer else property_layers(server, instance)
    if not names:
        raise SourceError(f"{server}{instance} har inget lager som heter Fastigheter. Ange det med --lager.")
    for name in names:
        feats = features(server, instance, name)
        if any("TITEL" in (f.get("properties") or {}) for f in feats):
            log(f"  Lagret {name}: {len(feats)} objekt")
            return feats
        log(f"  Lagret {name}: {len(feats)} objekt, inga med TITEL")
    raise SourceError("Inget av lagren " + ", ".join(names) + " har fastigheter med TITEL.")


def clip(feats, bbox):
    """Objekten som når in i rutan (min_e, min_n, max_e, max_n) i SWEREF 99 TM."""
    area = box(*bbox)
    out = []
    for f in feats:
        try:
            if f.get("geometry") and shape(f["geometry"]).intersects(area):
                out.append(f)
        except (ValueError, TypeError, AttributeError):        # trasig geometri i kommunens lager
            continue
    return out


def sources(args_kalla):
    """[(namn, sidans adress)] ur --kalla: kända kommuner (KOMMUNKARTOR) eller adresser."""
    out = []
    for k in args_kalla or list(KOMMUNKARTOR):
        if k.lower() in KOMMUNKARTOR:
            out.append(KOMMUNKARTOR[k.lower()])
        elif k.startswith(("http://", "https://")):
            out.append((urllib.parse.urlsplit(k).netloc, k))
        else:
            raise SystemExit(f"Okänd källa {k}. Kända: {', '.join(KOMMUNKARTOR)}, eller en adress (https://...).")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    add_map_argument(ap)
    ap.add_argument("--kalla", nargs="+", help=f"kommunkartor: {', '.join(KOMMUNKARTOR)} eller adresser (standard: alla kända)")
    ap.add_argument("--server", help="MyCarta-serverns adress, om den inte går att läsa ur kartsidan")
    ap.add_argument("--instans", help="MyCarta-instansen, om den inte går att läsa ur kartsidan")
    ap.add_argument("--lager", help="lagrets namn i GetCapabilities, om det inte heter Fastigheter")
    args = ap.parse_args(argv)
    project = open_map(args.map)
    bbox = project.bbox(MARGIN)

    found, failed = [], []
    for name, url in sources(args.kalla):
        print(f"{name} ({url}) ...", flush=True)
        try:
            feats = fetch_source(url, args.server, args.instans, args.lager, log=lambda t: print(t, flush=True))
        except SourceError as e:
            print(f"  {e}", flush=True)
            failed.append(name)
            continue
        inside = clip(feats, bbox)
        print(f"  {len(inside)} inom kartan", flush=True)
        found += inside

    parcels = [f for f in found if (f["properties"].get("BESKRIVNING") or "").startswith("Fastighetsområde")]
    if not parcels:
        where = f" ({', '.join(failed)} svarade inte som väntat)" if failed else ""
        print(f"Hittade inga fastigheter inom kartan{where}. Ingen fil skrevs.")
        return 1
    out = project.root / "data" / project.name / "fastigheter.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"type": "FeatureCollection", "features": found}, ensure_ascii=False), encoding="utf-8")
    titles = {f["properties"].get("TITEL") for f in parcels}
    print(f"Skrev {project.rel(out)}: {len(titles)} fastigheter ({len(found)} ytor)"
          + (f". {', '.join(failed)} saknas." if failed else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
