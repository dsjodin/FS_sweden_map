"""Miljöbyggnader: hus som bara ska synas i landskapet, utan funktion i spelet.

En vanlig byggnad blir en placeable (placeables.xml) och kan inte skalas. En miljöbyggnad (byggeditorns
"Miljöbyggnad", "miljo": true i byggnader.json) läggs i stället som en ReferenceNode i kartans i3d, som träden
(fs25_objects.add_trees), och får då en egen skala på bredd, höjd och längd ("skala": [x, y, z]). Den kan inte
köpas, säljas eller användas i spelet.

ReferenceNoden pekar på byggnadens i3d-fil:
- spelets byggnader ($data/...): direkt på spelets fil, som träden;
- moddarnas: i3d-filen och filerna den pekar på (former, texturer, shaders) kopieras in i kartan under
  maps/miljo/<modd>/, med samma sökvägar som i modden, så att i3d-filens relativa sökvägar fortsätter att gälla.
  Modden blir då inget beroende för kartan.

Egna moddar (panelen Filer, data/mods/egna_modeller.json): modeller som man gör själv för att fylla
landskapet. Allt som kartan placerar ur en sådan modd (byggeditorns byggnader, sparfilens objekt, byggnaderna
vid spannmålsmottagningen och broarna) blir miljöbyggnader, även utan kryss i byggeditorn. En egen modd blir
aldrig ett beroende: går den inte att lägga in i kartan tas objektet bort, med en varning i byggets logg, så
att kartan ändå startar hos den som inte har modden.

Egna färger ("farger": {materialId: "#rrggbb"}, farger.py) ger en egen kopia av i3d-filen per färgval,
<namn>_f<nyckel>.i3d i samma mapp, med de omfärgade texturerna bredvid originalen. Spelets byggnader kan inte
färgas än (de kopieras inte in).
"""
import json
import posixpath
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

import farger
import modeller
from area import ROOT

DIR = "miljo"                                   # i kartans maps-mapp, bredvid kartans i3d-fil
GAME_EXPORT = ROOT / "data" / "byggnader"       # byggnader_export.ps1: spelets placeable-XML:er
OWN_FILE = "egna_modeller.json"                 # i data/mods: {"moddar": ["FS25_MinLada", ...]}


def own_mods(folder=None):
    """Namnen på de egna moddarna (gemener), ur egna_modeller.json i folder (standard data/mods)."""
    try:
        data = json.loads((Path(folder or modeller.MODS) / OWN_FILE).read_text(encoding="utf-8"))
        return {str(m).lower() for m in data.get("moddar", [])}
    except (OSError, ValueError, AttributeError):
        return set()


def set_own(mod, own, folder=None):
    """Markerar modden som egen (own True) eller inte. Returnerar de egna moddarnas namn (gemener)."""
    path = Path(folder or modeller.MODS) / OWN_FILE
    try:
        names = [str(m) for m in json.loads(path.read_text(encoding="utf-8")).get("moddar", [])]
    except (OSError, ValueError, AttributeError):
        names = []
    names = [m for m in names if m.lower() != mod.lower()] + ([mod] if own else [])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"moddar": sorted(names, key=str.lower)}, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
    return {m.lower() for m in names}


def mod_of(item):
    """Modden som en placering kommer från: "mod", annars ur sökvägen ($moddir$Modd/...). None för spelets."""
    if item.get("mod"):
        return str(item["mod"])
    m = re.match(r"\$moddir\$([^/\\]+)[/\\]", item.get("filename") or "")
    return m.group(1) if m else None


def is_own(item, own):
    """Kommer placeringen från en egen modd (own: own_mods())?"""
    mod = mod_of(item)
    return bool(mod) and mod.lower() in own


def _game_xml(ref):
    """Spelets placeable-XML ($data/...) ur data/spel, annars ur exporten i data/byggnader."""
    try:
        return modeller.Source(ref).read(ref)
    except modeller.ModelError:
        pass
    name = ref[1:].lower()
    for z in sorted(GAME_EXPORT.glob("*.zip")):
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                if n.replace("\\", "/").lower() == name:
                    return zf.read(n)
    raise modeller.MissingGameFile(ref)


def i3d_ref(file):
    """i3d-filen för en byggnad (placeable-XML eller i3d), som modeller.i3d_of."""
    if file.lower().endswith(".i3d"):
        return file
    data = _game_xml(file) if file.startswith("$data") else modeller.Source(file).read(file)

    class One:                                  # i3d_of läser XML:en via src.read
        def read(self, _ref):
            return data
    return modeller.i3d_of(One(), file)


def _localize(root, ref):
    """Gör i3d-filens sökvägar till modden själv ($moddir$Modd/...) relativa till i3d-filen (ref), eftersom
    filerna kopieras in i kartan och modden inte finns där. Returnerar True om något ändrades."""
    mod, _, rel = ref[len("$moddir$"):].partition("/")
    prefix, changed = f"$moddir${mod}/".lower(), False
    for f in root.iter("File"):
        fn = (f.get("filename") or "").replace("\\", "/")
        if fn.lower().startswith(prefix):
            f.set("filename", posixpath.relpath(fn[len(prefix):], posixpath.dirname(rel) or "."))
            changed = True
    return changed


def _copy_mod_model(src, ref, maps_dir):
    """Kopierar moddens i3d (ref, $moddir$Modd/...) och filerna den pekar på till maps/miljo/<Modd>/.
    Returnerar sökvägen till i3d-filen relativt kartans maps-mapp och antalet saknade filer."""
    mod, _, rel = ref[len("$moddir$"):].partition("/")
    target = Path(maps_dir) / DIR / mod

    def put(rel_path, data):
        p = PurePosixPath(rel_path)
        if ".." in p.parts or p.is_absolute():
            return False
        dest = target / p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return True
    text = src.read(ref)
    root = ET.fromstring(text)
    if _localize(root, ref):
        text = ET.tostring(root, encoding="iso-8859-1", xml_declaration=True)
    put(rel, text)
    wanted = [f.get("filename") for f in root.iter("File") if f.get("filename")]
    shapes = root.find("Shapes")
    if shapes is not None and shapes.get("externalShapesFile"):
        wanted.append(shapes.get("externalShapesFile"))
    missing = 0
    for fn in wanted:
        if fn.startswith("$"):                  # spelets filer ($data/...) laddar spelet själv
            if fn.lower().startswith("$moddir$"):
                print(f"  Miljöbyggnad {ref}: {fn} ligger i en annan modd och kommer inte med i kartan")
                missing += 1
            continue
        joined = modeller.Source.join(ref, fn)
        rel_fn = joined[len("$moddir$") + len(mod) + 1:]
        for cand in (joined, re.sub(r"\.(png|tga|jpg)$", ".dds", joined, flags=re.I)):
            try:
                data = src.read(cand)
            except modeller.ModelError:
                continue
            put(cand[len("$moddir$") + len(mod) + 1:] if cand != joined else rel_fn, data)
            break
        else:
            missing += 1
    return f"{DIR}/{mod}/{rel}", missing


def item_key(it):
    """Nyckeln för en miljöbyggnad i install(): filen, och färgvalet om det finns."""
    ck = farger.key(it.get("farger"))
    return it["filename"] + ("|" + ck if ck else "")


def _colored_variant(src, ref, rel_i3d, colors, maps_dir):
    """En kopia av moddens i3d (redan inkopierad som rel_i3d under maps/) med färgerna, och de omfärgade
    texturerna bredvid originalen. Returnerar den nya i3d-filens sökväg relativt maps/."""
    root = ET.fromstring(src.read(ref))
    _localize(root, ref)
    folder = Path(maps_dir) / PurePosixPath(rel_i3d).parent
    for name, img in farger.apply(root, colors, lambda fn: modeller.read_texture(src, ref, fn), farger.copy_name):
        dest = folder / name
        if ".." in PurePosixPath(name).parts:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(farger.dds(img))
    stem = PurePosixPath(rel_i3d)
    out = str(stem.with_name(f"{stem.stem}_f{farger.key(colors)}.i3d"))
    ET.ElementTree(root).write(Path(maps_dir) / out, encoding="iso-8859-1", xml_declaration=True)
    return out


def install(maps_dir, items):
    """Gör i3d-filerna klara för miljöbyggnaderna [{"filename", "farger"?, ...}]. Returnerar {item_key: sökväg i
    kartans i3d} för de som gick; de andra skrivs ut och blir vanliga byggnader (anroparen)."""
    shutil.rmtree(Path(maps_dir) / DIR, ignore_errors=True)
    out, copied = {}, {}
    for it in sorted(items, key=item_key):
        k, file = item_key(it), it["filename"]
        if k in out:
            continue
        try:
            ref = i3d_ref(file)
            if ref.startswith("$data"):
                if farger.key(it.get("farger")):
                    print(f"  Miljöbyggnad {file}: spelets byggnader kan inte färgas än, får sina vanliga färger")
                out[k] = ref
            elif ref.startswith("$moddir$"):
                src = modeller.Source(ref)
                if file not in copied:
                    copied[file], missing = _copy_mod_model(src, ref, maps_dir)
                    if missing:
                        print(f"  Miljöbyggnad {file}: {missing} filer som modellen pekar på saknas i modden")
                ck = farger.key(it.get("farger"))
                out[k] = _colored_variant(src, ref, copied[file], it["farger"], maps_dir) if ck else copied[file]
            else:
                raise modeller.ModelError(f"okänd sökväg {ref}")
        except (modeller.ModelError, ET.ParseError, OSError) as e:
            print(f"  Miljöbyggnad {file} går inte att lägga in i kartan ({e}): blir en vanlig byggnad utan skala")
    return out


def add_to_i3d(root, items, refs, world, nid, add_file):
    """ReferenceNodes för miljöbyggnaderna. items: [{"filename", "position" [x, y, z] i spelets koordinater,
    "rotation" [rx, ry, rz], "skala" [x, y, z]}], refs: install()."""
    if not items:
        return
    group = ET.SubElement(root.find("Scene"), "TransformGroup", {"name": "miljobyggnader", "nodeId": nid()})
    for it in items:
        if item_key(it) not in refs:
            continue
        x, y, z = it["position"]
        sx, sy, sz = it.get("skala") or (1, 1, 1)
        ET.SubElement(group, "ReferenceNode", {
            "name": PurePosixPath(it["filename"]).stem, "translation": f"{x:.2f} {y:.3f} {z:.2f}",
            "rotation": " ".join(f"{v:g}" for v in it["rotation"]), "scale": f"{sx:g} {sy:g} {sz:g}",
            "referenceId": add_file(refs[item_key(it)]), "nodeId": nid()})
