"""Kartans zip-fil och dess moddberoenden, för nedladdning från byggeditorn (byggeditor.py, /api/karta).

build_map.py skriver kartan som build/<namn>/<mod_name>.zip och moddarna som kartan använder som
<dependency> i build/<namn>/<mod_name>/modDesc.xml. Beroendena måste också ligga i spelets mods-mapp; de som
finns i data/mods kan hämtas här. Bara de som står i beroendelistan, så att ingen annan fil kan hämtas.
"""
import re
from datetime import datetime
from pathlib import Path


def mod_name(project):
    """Moddens namn, som build_map.py räknar ut det."""
    return project.config.get("mod_name") or f"FS25_{project.name.capitalize()}"


def dependencies(moddesc):
    """Namnen i <dependency> i modDesc.xml, eller [] om filen saknas."""
    try:
        text = Path(moddesc).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [m.strip() for m in re.findall(r"<dependency>\s*([^<]+?)\s*</dependency>", text)]


def mod_zip(name, mods_dir):
    """Moddens zip-fil i data/mods, även i undermappar och skiftlägesokänsligt som modeller.find_mod, eller None.
    En uppackad modd (mapp) kan inte laddas ner härifrån."""
    mods_dir = Path(mods_dir)
    exact = mods_dir / f"{name}.zip"
    if exact.is_file():
        return exact
    for p in sorted(mods_dir.rglob("*.zip")) if mods_dir.is_dir() else ():
        if p.stem.lower() == name.lower():
            return p
    return None


def info(build_dir, name, mods_dir):
    """Uppgifterna som editorn visar: finns kartan, storlek, när den byggdes och beroendena."""
    z = Path(build_dir) / f"{name}.zip"
    out = {"finns": z.is_file(), "namn": name, "storlek": 0, "tid": None,
           "beroenden": [{"namn": d, "finns": mod_zip(d, mods_dir) is not None}
                         for d in dependencies(Path(build_dir) / name / "modDesc.xml")]}
    if out["finns"]:
        st = z.stat()
        out["storlek"] = st.st_size
        out["tid"] = datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")
    return out


def dependency_zip(build_dir, name, dep, mods_dir):
    """Beroendets zip-fil, bara om dep står i kartans beroendelista, annars None."""
    if dep not in dependencies(Path(build_dir) / name / "modDesc.xml"):
        return None
    return mod_zip(dep, mods_dir)
