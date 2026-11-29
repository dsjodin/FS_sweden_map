#!/usr/bin/env python3
"""Spelets marktexturer och trädmodeller för byggeditorns 3D-vy.

Packar upp zip-filen från tools/spel_export.ps1: marklagrens DDS-texturer sparas som PNG i
build/speltexturer/ (högst 1024 × 1024 pixlar), och spelets trädmodeller (data/maps/trees/...)
hamnar i data/spel/ med spelets sökvägar, där modeller.py hittar dem. Filerna stannar på servern
och visas bara i byggeditorn på dina egna datorer.

Användning:
    python scripts/speltexturer.py data/FS25_speltexturer.zip
"""
import io
import json
import sys
import zipfile
from pathlib import PurePosixPath

from PIL import Image

from area import ROOT

OUT = ROOT / "build" / "speltexturer"
GAME = ROOT / "data" / "spel"                   # spelets filer med spelets sökvägar (modeller.py)
LAYERS = ROOT / "third_party" / "fs25_empty_map" / "tools" / "base_terrain_layers.json"
MAX_SIZE = 1024


def unit_sizes():
    """Meter per texturupprepning (unitSize) per marklager, ur spelets lagerdefinitioner."""
    layers = json.loads(LAYERS.read_text(encoding="utf-8"))["Layer"]
    return {lay["name"]: float(lay.get("unitSize") or 2) for lay in layers}


def clear_files(folder):
    """Tar bort filer som står där kataloger ska vara (en äldre version packade upp katalogposter
    med bakåtstreck som tomma filer, t.ex. data/spel/data/maps)."""
    for parent in reversed([folder, *folder.parents]):
        if parent.is_file() and GAME in parent.parents:
            parent.unlink()


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    done, failed, game_files = [], [], 0
    with zipfile.ZipFile(sys.argv[1]) as z:
        for info in z.infolist():
            # Compress-Archive i Windows PowerShell skriver bakåtstreck, även i katalogposter ("data\\maps\\")
            norm = info.filename.replace("\\", "/")
            if norm.endswith("/"):
                continue
            rel = PurePosixPath(norm)
            if rel.parts and rel.parts[0] in ("data", "dataS") and ".." not in rel.parts:
                dst = GAME.joinpath(*rel.parts)          # spelets filer (träd och texturer) med spelets sökvägar
                clear_files(dst.parent)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(z.read(info))
                game_files += 1
                continue
            name = rel.name
            stem, ext = name.rsplit(".", 1) if "." in name else (name, "")
            if ext.lower() not in ("dds", "png"):
                continue
            try:
                img = Image.open(io.BytesIO(z.read(info)))
                img.load()
            except Exception as e:          # okänt DDS-format (Pillow saknar avkodare)
                failed.append(f"{name}: {e}")
                continue
            img = img.convert("RGB")
            if max(img.size) > MAX_SIZE:
                img = img.resize((MAX_SIZE, MAX_SIZE), Image.LANCZOS)
            img.save(OUT / f"{stem}.png")
            done.append(stem)
    (OUT / "texturer.json").write_text(json.dumps({"files": sorted(done), "unitSize": unit_sizes()}, indent=1),
                                       encoding="utf-8")
    print(f"{len(done)} texturer i {OUT}, {game_files} av spelets filer (träd och modellernas texturer) i {GAME}")
    for f in failed:
        print("  Kunde inte läsa", f, file=sys.stderr)
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
