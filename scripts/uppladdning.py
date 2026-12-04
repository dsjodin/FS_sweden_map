"""Filer från Windows-datorn till servern genom byggeditorn, i stället för med scp och ssh.

Byggeditorns panel Filer, och exportskripten i tools/ med -Server, skickar filerna till byggeditor.py
(/api/filer/ladda_upp). Servern känner igen vad en fil är (sorten), lägger den där skripten letar och
kör sedan skripten som gör katalogerna, ett i taget, med loggen i editorn. Därefter läser editorn om
datan, så att nya moddbyggnader och maskiner syns direkt.

| Sort         | Känns igen på                                  | Hamnar i                       | Sedan                                  |
|--------------|------------------------------------------------|--------------------------------|----------------------------------------|
| modd         | modDesc.xml överst, eller ett prefab-paket     | data/mods/<namn>.zip           | mod_katalog.py och fordon_katalog.py   |
| byggnader    | data/placeables/ (byggnader_export.ps1)        | data/byggnader/<namn>.zip      | mod_katalog.py                         |
| fordon       | bara data/vehicles/ (fordon_export.ps1)        | data/fordon/<namn>.zip         | fordon_katalog.py                      |
| speltexturer | marklagrens texturer överst (spel_export.ps1)  | data/FS25_speltexturer.zip     | speltexturer.py                        |
| sparfil      | placeables.xml eller vehicles.xml              | data/<karta>/savegame_uppladdad/ | import_savegame.py (byggnader, maskiner) |
| topografi10  | <tema>_ln<NN>.gpkg (Topografi 10 per län)       | data/topografi10/ln<NN>/       | inget (bygget läser dem)               |
| fastigheter  | .geojson med polygoner                          | data/<karta>/fastigheter.geojson | inget (bygget läser den)             |

En modd med samma namn som en som redan finns ersätter den (en ny version). Webbläsarens tillägg för
dubbletter ("FS25_Lada (1).zip") tas bort, eftersom spelet bara läser moddar vars namn har bokstäver,
siffror och understreck.
"""
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from area import ROOT

DATA = ROOT / "data"
MODS = DATA / "mods"
GAME_BUILDINGS = DATA / "byggnader"                 # byggnader_export.ps1 (mod_katalog.GAME_DIR)
GAME_VEHICLES = DATA / "fordon"                     # fordon_export.ps1 (fordon_katalog.GAME_DIR)
TEXTURES_ZIP = DATA / "FS25_speltexturer.zip"
STAGING = DATA / "uppladdning"                       # pågående uppladdningar, flyttas när de är klara
TOPO = DATA / "topografi10"                          # landcover.TOPO_DIR, gemensam för kartorna
TOPO_FILE = re.compile(r"(^|/)([a-z0-9_]+_ln(\d+)\.gpkg)$", re.I)
TOPO_ZIP = re.compile(r"(^|/)[a-z0-9_]+_ln\d+\.zip$", re.I)   # Geotorgets uttag: en zip per tema och län
# Temana som bygget läser (landcover.topo_files). Ur en zip-fil packas bara de upp: ett uttag för flera län har
# också text, naturvård, militärområden m.m., som tar plats utan att användas.
TOPO_THEMES = ("byggnadsverk", "hydro", "kommunikation", "ledningar", "mark")
SAVEGAME_DIR = "savegame_uppladdad"                  # i data/<karta>/, utanför git (.gitignore: data/*/savegame*/)
SAVEGAME_FILES = ("placeables.xml", "vehicles.xml")
MOD_NAME = re.compile(r"^[A-Za-z0-9_]+$")
SORTS = ("modd", "byggnader", "fordon", "speltexturer", "sparfil", "topografi10", "fastigheter")
LABELS = {"modd": "modd", "byggnader": "spelets byggnader", "fordon": "spelets maskiner",
          "speltexturer": "spelets texturer och modeller", "sparfil": "sparfil", "topografi10": "Topografi 10",
          "fastigheter": "fastighetsgränser"}
SCRIPTS = ROOT / "scripts"
EXPORT_SCRIPTS = ("byggnader_export.ps1", "fordon_export.ps1", "spel_export.ps1")   # i tools/, hämtas från byggeditorn


class UploadError(Exception):
    """Filen kan inte tas emot. Texten visas i editorn."""


def clean_name(name):
    """Filnamnet utan sökväg och utan webbläsarens tillägg för dubbletter: 'FS25_Lada (1).zip' -> 'FS25_Lada.zip'."""
    base = PurePosixPath(str(name).replace("\\", "/")).name.strip()
    stem, dot, ext = base.rpartition(".")
    if not dot:
        stem, ext = base, ""
    stem = re.sub(r"\s*\(\d+\)$", "", stem).strip()
    if not stem or stem.startswith("."):
        raise UploadError(f"Ogiltigt filnamn: {name!r}")
    return f"{stem}.{ext}" if ext else stem


def _prefab_names():
    import fs25_objects as obj
    return {p["zip"].lower() for p in obj.PREFAB_TREES.values()}


def classify(path, name):
    """Sorten för en uppladdad fil (se tabellen överst), eller UploadError med vad som är fel."""
    low = name.lower()
    if low in SAVEGAME_FILES:
        return "sparfil"
    if low.endswith((".geojson", ".json")):
        return _check_parcels(path, name)
    if TOPO_FILE.search(low):
        return "topografi10"
    if not low.endswith(".zip"):
        raise UploadError(f"{name}: bara zip-filer, Topografi 10 (gpkg), fastighetsgränser (GeoJSON), eller "
                          "placeables.xml och vehicles.xml ur en sparfil tas emot.")
    try:
        with zipfile.ZipFile(path) as z:
            names = [n.replace("\\", "/") for n in z.namelist()]   # Compress-Archive i PowerShell 5 skriver bakåtstreck
    except zipfile.BadZipFile:
        raise UploadError(f"{name} är ingen hel zip-fil. Laddades den ner helt?") from None
    files = [n for n in names if not n.endswith("/")]
    top = {n.lower() for n in files if "/" not in n}
    if "moddesc.xml" in top:
        return "modd"
    if any(TOPO_FILE.search(n) or TOPO_ZIP.search(n) for n in files):
        return "topografi10"
    if low in _prefab_names():
        return "modd"                                # prefab-paket utan modDesc.xml (prefab_trees.py)
    if {f.rsplit("/", 1)[-1].lower() for f in files} & set(SAVEGAME_FILES) and "careersavegame.xml" in \
            {f.rsplit("/", 1)[-1].lower() for f in files}:
        return "sparfil"
    if any(re.search(r"_(diffuse|normal)\.(dds|png)$", n) for n in top):
        return "speltexturer"
    if files and all(n.startswith("data/vehicles/") for n in files):
        return "fordon"
    if any(n.startswith("data/placeables/") for n in files):
        return "byggnader"
    if any(n.lower().endswith("/moddesc.xml") for n in files):
        raise UploadError(f"{name}: modDesc.xml ligger i en mapp i zip-filen. Spelet läser bara moddar där den "
                          "ligger överst. Packa upp den och gör en ny zip-fil av innehållet i mappen.")
    raise UploadError(f"{name}: känner inte igen innehållet. Det är varken en modd (modDesc.xml överst) eller en "
                      "export från byggnader_export.ps1, fordon_export.ps1 eller spel_export.ps1.")


def destination(sort, name, project):
    """Var filen ska ligga, och kontroll av moddens namn."""
    if sort == "modd":
        stem = name[:-4]
        if not MOD_NAME.match(stem):
            raise UploadError(f"{name}: spelet läser bara moddar vars namn har bokstäver, siffror och understreck. "
                              "Byt namn på filen, till exempel till " + re.sub(r"[^A-Za-z0-9_]", "_", stem) + ".zip.")
        return MODS / name
    if sort == "byggnader":
        return GAME_BUILDINGS / name
    if sort == "fordon":
        return GAME_VEHICLES / name
    if sort == "speltexturer":
        return TEXTURES_ZIP
    if sort == "topografi10":
        return TOPO
    if project is None:                              # uppladdat utan karta (startsidan, -Server i exportskripten)
        what = "Fastighetsgränser" if sort == "fastigheter" else "Sparfiler"
        raise UploadError(f"{name}: {what} hör till en karta. Ladda upp filen från kartans editor eller guide.")
    if sort == "fastigheter":
        return project.root / "data" / project.name / "fastigheter.geojson"
    return savegame_dir(project) / name.lower()


def savegame_dir(project):
    return project.root / "data" / project.name / SAVEGAME_DIR


def receive(stream, length, name, project, chunk=1 << 20):
    """Tar emot en fil från webbläsaren eller PowerShell (length byte ur stream), känner igen den och lägger den
    på sin plats. Returnerar {"sort", "fil", "ersatte"}. Filen skrivs först till data/uppladdning/, så att en
    avbruten uppladdning aldrig ersätter en hel fil."""
    name = clean_name(name)
    STAGING.mkdir(parents=True, exist_ok=True)
    tmp = STAGING / f".{threading.get_ident()}-{name}.part"
    try:
        left = length
        with tmp.open("wb") as fh:
            while left > 0:
                data = stream.read(min(chunk, left))
                if not data:
                    raise UploadError(f"{name}: uppladdningen avbröts efter {length - left} av {length} byte.")
                fh.write(data)
                left -= len(data)
        sort = classify(tmp, name)
        dst = destination(sort, name, project)
        replaced = dst.exists()
        dst.parent.mkdir(parents=True, exist_ok=True)
        if sort == "sparfil" and name.lower().endswith(".zip"):
            replaced = _unpack_savegame(tmp, dst.parent)
            dst = dst.parent
        elif sort == "topografi10":
            replaced = _unpack_topo(tmp, name, dst)
        else:
            if sort == "modd":
                _drop_other_case(dst)
            shutil.move(str(tmp), str(dst))
        return {"sort": sort, "fil": rel(dst), "ersatte": replaced}
    except OSError as e:
        raise UploadError(f"{name}: kunde inte spara filen ({e.strerror or e}). Är disken full?") from None
    finally:
        tmp.unlink(missing_ok=True)


def _check_parcels(path, name):
    """Fastighetsgränser: en FeatureCollection med polygoner (fastigheter.py)."""
    import json
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise UploadError(f"{name} är ingen läsbar GeoJSON-fil.") from None
    feats = data.get("features") if isinstance(data, dict) else None
    if not feats or not any((f.get("geometry") or {}).get("type") in ("Polygon", "MultiPolygon") for f in feats):
        raise UploadError(f"{name}: fastighetsgränserna ska vara en GeoJSON FeatureCollection med polygoner.")
    return "fastigheter"


def _unpack_topo(path, name, base):
    """Topografi 10: varje <tema>_ln<NN>.gpkg till data/topografi10/ln<NN>/, där landcover.py letar. En zip-fil
    från Geotorget packas upp, även när den har en zip per tema och län (mark_ln18.zip, ...) i sig. En enskild
    gpkg-fil flyttas. Returnerar om något ersattes."""
    replaced = False

    def used(fname):
        return re.sub(r"_ln\d+\.(gpkg|zip)$", "", fname.rsplit("/", 1)[-1].lower()) in TOPO_THEMES

    def put(fname, write):
        nonlocal replaced
        m = TOPO_FILE.search(fname)
        out = base / f"ln{int(m.group(3)):02d}" / m.group(2).lower()
        out.parent.mkdir(parents=True, exist_ok=True)
        replaced |= out.exists()
        write(out)
    if name.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                n = info.filename.replace("\\", "/")
                if not used(n):
                    continue
                if TOPO_FILE.search(n):
                    put(n, lambda out, info=info: _extract(z, info, out))
                elif TOPO_ZIP.search(n):
                    inner = path.parent / f"{path.name}.inre"      # packas ut först: en zip i en zip går inte att söka i
                    try:
                        _extract(z, info, inner)
                        replaced |= _unpack_topo(inner, n, base)
                    except zipfile.BadZipFile:
                        raise UploadError(f"{n} i {name} är ingen hel zip-fil.") from None
                    finally:
                        inner.unlink(missing_ok=True)
    else:
        put(name, lambda out: shutil.copyfile(path, out))
    return replaced


def topo_zips(base=None):
    """Zip-filerna med Topografi 10 som ligger direkt i data/topografi10/ (deras fasta plats på servern, dit en
    stor fil kan kopieras utan webbläsaren): [{"fil", "storlek", "uppackad"}]. uppackad är falsk tills
    unpack_topo_folder har packat upp den, och igen om filen byts ut eller TOPO_THEMES ändras."""
    base = base or TOPO
    out = []
    for z in sorted(base.glob("*.zip")) if base.is_dir() else []:
        mark = base / f".{z.name}.uppackad"
        done = mark.is_file() and mark.stat().st_mtime >= z.stat().st_mtime and \
            mark.read_text(encoding="utf-8").split() == list(TOPO_THEMES)
        out.append({"fil": z.name, "storlek": z.stat().st_size, "uppackad": done})
    return out


def unpack_topo_folder(base=None, write=print):
    """Packar upp zip-filerna i data/topografi10/ som inte är uppackade (topo_zips). Zip-filerna ligger kvar.
    Returnerar antalet zip-filer som inte gick att packa upp."""
    base = base or TOPO
    failed = 0
    todo = [z for z in topo_zips(base) if not z["uppackad"]]
    if not todo:
        write("Alla zip-filer i data/topografi10/ är redan uppackade.\n" if topo_zips(base) else
              "Det finns ingen zip-fil i data/topografi10/. Lägg Topografi 10-filen där och försök igen.\n")
        return 0 if topo_zips(base) else 1
    for z in todo:
        path = base / z["fil"]
        write(f"Packar upp {z['fil']} ({z['storlek'] / 1e9:.1f} GB), temana {', '.join(TOPO_THEMES)} ...\n")
        try:
            with zipfile.ZipFile(path) as zf:
                names = [n.replace("\\", "/") for n in zf.namelist()]
            if not any(TOPO_FILE.search(n) or TOPO_ZIP.search(n) for n in names):
                raise UploadError(f"{z['fil']} har ingen <tema>_ln<NN>.gpkg eller <tema>_ln<NN>.zip i sig. Är det "
                                  "Topografi 10 Nedladdning, vektor (GeoPackage)?")
            _unpack_topo(path, z["fil"], base)
        except zipfile.BadZipFile:
            write(f"{z['fil']} är ingen hel zip-fil. Kopierades den klart?\n")
            failed += 1
            continue
        except UploadError as e:
            write(f"{e}\n")
            failed += 1
            continue
        (base / f".{z['fil']}.uppackad").write_text(" ".join(TOPO_THEMES), encoding="utf-8")
        lan = sorted({d.name[2:] for d in base.glob("ln*") if d.is_dir()})
        write(f"Klar. Topografi 10 finns nu för län {', '.join(lan)}.\n")
    return failed


def _extract(z, info, out):
    """En fil ur zip-filen i bitar (gpkg-filerna för ett län kan vara flera GB)."""
    with z.open(info) as src, out.open("wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)


def _drop_other_case(dst):
    """En äldre version av samma modd med annat skiftläge i namnet (FS25_lada.zip mot FS25_Lada.zip) tas bort,
    så att samma modd inte ligger två gånger i katalogen."""
    for p in dst.parent.glob("*.zip"):
        if p.name != dst.name and p.name.lower() == dst.name.lower():
            p.unlink()


def _unpack_savegame(zip_path, folder):
    """placeables.xml och vehicles.xml ur en zip-fil med sparfilens mapp."""
    replaced = False
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            base = info.filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
            if base in SAVEGAME_FILES:
                out = folder / base
                replaced |= out.exists()
                out.write_bytes(z.read(info))
    return replaced


def rel(path):
    try:
        return Path(path).relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


# --- Efterarbetet: skripten som gör katalogerna ----------------------------------------------

def steps(sorts, project, savegame=None):
    """Skripten som ska köras efter uppladdningen, i ordning och utan dubbletter: [(rubrik, argv)].
    savegame: {"byggnader": bool, "fordon": bool, "ersatt": bool} för sparfilen."""
    py = [sys.executable, "-u"]
    sorts = set(sorts)
    out = []
    if sorts & {"modd", "byggnader"}:
        out.append(("Moddkatalogen (byggnader)", py + [str(SCRIPTS / "mod_katalog.py")]))
    if sorts & {"modd", "fordon"}:
        out.append(("Maskinkatalogen", py + [str(SCRIPTS / "fordon_katalog.py")]))
    if "speltexturer" in sorts:
        out.append(("Spelets texturer och modeller", py + [str(SCRIPTS / "speltexturer.py"), str(TEXTURES_ZIP)]))
    if "sparfil" in sorts and project is not None:
        sg = savegame or {"byggnader": True}
        folder = str(savegame_dir(project))
        base = py + [str(SCRIPTS / "import_savegame.py"), "--map", project.name, folder]
        if sg.get("byggnader"):
            out.append(("Byggnader ur sparfilen", base + (["--ersatt"] if sg.get("ersatt") else [])))
        if sg.get("fordon"):
            out.append(("Maskiner ur sparfilen", base + ["--fordon"]))
    return out


class Jobs:
    """Kör skript i en egen tråd, ett i taget. Det som läggs till medan något körs väntar i kön, och samma
    skript ligger aldrig två gånger i kön. after(sorter) körs när kön är tom, med sorterna som laddades upp
    (byggeditor.py läser då om katalogerna).

    Samma kö kör guidens steg för en ny karta (kartor.py): då stoppar ett fel resten (stop_on_error), env()
    ger miljön med Lantmäteriets konto, och status() har varje stegs läge."""

    def __init__(self, after=lambda sorts: None, runner=None, stop_on_error=False, env=None):
        self.after = after
        self.runner = runner or self._run
        self.stop_on_error = stop_on_error
        self.env = env
        self.lock = threading.Lock()
        self.queue = []
        self.running = False
        self.log = ""
        self.round = 0              # ökas när kön har körts klart: editorn läser då om datan
        self.failed = False
        self.sorts = set()
        self.steps = []             # [{"titel", "status": väntar|kör|klar|fel|hoppad|avbruten, "orsak"?}]
        self.last = ""              # stegets senaste icke-tomma utskriftsrad: orsaken om steget faller

    def add(self, todo, sorts=(), skipped=(), order=()):
        """todo: [(titel, argv)]. skipped: [(titel, orsak)] som visas som hoppade. order: titlarna i den ordning
        stegen ska visas (pipeline-ordningen), annars de hoppade först."""
        with self.lock:
            if not self.running:
                self.log, self.failed, self.sorts, self.steps = "", False, set(), []
            self.sorts |= set(sorts)
            new = [{"titel": title, "status": "hoppad", "orsak": why} for title, why in skipped]
            for step in todo:
                if step not in self.queue:
                    self.queue.append(step)
                    new.append({"titel": step[0], "status": "väntar"})
            if order:
                new.sort(key=lambda st: order.index(st["titel"]) if st["titel"] in order else len(order))
            self.steps += new
            if self.running or not self.queue:
                return
            self.running = True
        threading.Thread(target=self._work, daemon=True).start()

    def _mark(self, title, state, why=None):
        for st in self.steps:
            if st["titel"] == title and st["status"] in ("väntar", "kör"):
                st["status"] = state
                if why:
                    st["orsak"] = why
                return

    def _work(self):
        while True:
            with self.lock:
                if not self.queue:
                    sorts, self.sorts = self.sorts, set()
                    step = None
                else:
                    step = self.queue.pop(0)
                    self.log += f"\n== {step[0]} ==\n"
                    self.last = ""
                    self._mark(step[0], "kör")
            if step is None:
                try:
                    self.after(sorts)
                except Exception as e:
                    self._write(f"Kunde inte läsa om datan: {e}\n")
                with self.lock:
                    if self.queue:                       # något kom till medan datan lästes om
                        continue
                    self.log += "\nFel, se ovan.\n" if self.failed else "\nKlart.\n"
                    self.round += 1
                    self.running = False
                return
            try:
                code = self.runner(step[1], self._write)
            except Exception as e:                       # skriptet gick inte att starta
                self._write(f"{type(e).__name__}: {e}\n")
                code = -1
            with self.lock:
                self._mark(step[0], "fel" if code else "klar", self.last if code else None)
                if code:
                    self.failed = True
                    self.log += f"Avslutades med fel (kod {code}).\n"
                    if self.stop_on_error and self.queue:
                        for rest in self.queue:
                            self._mark(rest[0], "avbruten")
                        self.log += "Resten av stegen körs inte. Rätta felet och starta igen.\n"
                        self.queue = []

    def _write(self, text):
        with self.lock:
            self.log += text
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if lines:
                self.last = lines[-1]

    def _run(self, argv, write):
        proc = subprocess.Popen(argv, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", env=self.env() if self.env else None)
        for line in proc.stdout:
            write(line)
        return proc.wait()

    def status(self):
        with self.lock:
            return {"arbetar": self.running, "logg": self.log.lstrip("\n"), "omgang": self.round, "fel": self.failed,
                    "steg": [dict(x) for x in self.steps]}


# --- Vad som finns på servern -----------------------------------------------------------------

def _stamp(p):
    st = p.stat()
    return {"storlek": st.st_size, "tid": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")}


def used_mods(project, dependencies=()):
    """Moddarna som kartan använder: beroendena i senaste bygget och moddarna i byggeditorns sparfiler
    (byggnader, sparfilens objekt, maskiner). Med gemener, för jämförelsen med filnamnen."""
    import json
    used = {d.lower() for d in dependencies}
    if project is None:
        return used
    for fname in ("byggnader.json", "placeringar.json"):
        p = project.dir / fname
        try:
            used |= {str(x["mod"]).lower() for x in json.loads(p.read_text(encoding="utf-8")) if x.get("mod")}
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    fordon = project.dir / "fordon.xml"
    if fordon.exists():
        used |= {m.lower() for m in re.findall(r"\$moddir\$([^/\\\"]+)", fordon.read_text(encoding="utf-8", errors="replace"))}
    return used


def inventory(project, dependencies=()):
    """Det som editorns panel Filer visar: moddarna i data/mods och exporterna av spelets filer."""
    import miljobyggnader
    used = used_mods(project, dependencies)
    own = miljobyggnader.own_mods(MODS)
    mods = []
    for p in sorted(MODS.rglob("*.zip"), key=lambda p: p.name.lower()) if MODS.is_dir() else []:
        if STAGING in p.parents:
            continue
        mods.append({"namn": p.stem, "fil": p.relative_to(MODS).as_posix(), **_stamp(p),
                     "anvands": p.stem.lower() in used, "prefab": p.name.lower() in _prefab_names(),
                     "egen": p.stem.lower() in own})
    folders = sorted({q.parent for q in MODS.rglob("modDesc.xml")}) if MODS.is_dir() else []
    for d in folders:
        mods.append({"namn": d.name, "fil": d.relative_to(MODS).as_posix() + "/", "storlek": None, "tid": None,
                     "anvands": d.name.lower() in used, "prefab": False, "mapp": True, "egen": d.name.lower() in own})
    game = {}
    for sort, d in (("byggnader", GAME_BUILDINGS), ("fordon", GAME_VEHICLES)):
        game[sort] = [{"fil": rel(p), **_stamp(p)} for p in sorted(d.glob("*.zip"))] if d.is_dir() else []
    game["speltexturer"] = [{"fil": rel(TEXTURES_ZIP), **_stamp(TEXTURES_ZIP)}] if TEXTURES_ZIP.exists() else []
    sg = savegame_dir(project) if project else None
    savegame = [{"fil": rel(sg / f), **_stamp(sg / f)} for f in SAVEGAME_FILES if sg and (sg / f).exists()]
    return {"moddar": mods, "spel": game, "sparfil": savegame}


def set_own(name, own):
    """Markerar en modd i data/mods som egen modell (miljobyggnader.py): den läggs in i kartan och blir aldrig
    ett beroende. Bara moddar som finns i data/mods."""
    import miljobyggnader
    names = {p.stem for p in MODS.rglob("*.zip") if STAGING not in p.parents} if MODS.is_dir() else set()
    names |= {q.parent.name for q in MODS.rglob("modDesc.xml")} if MODS.is_dir() else set()
    match = [n for n in names if n.lower() == str(name).lower()]
    if not match:
        raise UploadError(f"{name} finns inte i data/mods")
    miljobyggnader.set_own(match[0], bool(own), MODS)
    return match[0]


def remove_mod(fil):
    """Tar bort en moddfil (zip) i data/mods. fil är sökvägen inom data/mods, som inventory skriver den."""
    p = (MODS / fil).resolve()
    if MODS.resolve() not in p.parents or p.suffix.lower() != ".zip" or not p.is_file():
        raise UploadError(f"Ingen moddfil {fil} i data/mods.")
    p.unlink()
    return p.stem


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Packar upp Topografi 10 som ligger som zip-fil i data/topografi10/.")
    ap.add_argument("--packa-upp-topografi", action="store_true", required=True)
    ap.parse_args()
    sys.exit(1 if unpack_topo_folder(write=lambda t: print(t, end="", flush=True)) else 0)
