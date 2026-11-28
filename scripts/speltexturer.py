#!/usr/bin/env python3
"""Spelets marktexturer för byggeditorns 3D-vy.

Packar upp zip-filen från tools/spel_export.ps1 (spelets DDS-texturer för marklagren) och sparar
dem som PNG i build/speltexturer/, högst 1024 × 1024 pixlar. Texturerna stannar på servern och
visas bara i byggeditorn på dina egna datorer.

Användning:
    python scripts/speltexturer.py data/FS25_speltexturer.zip
"""
import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

from area import ROOT

OUT = ROOT / "build" / "speltexturer"
LAYERS = ROOT / "third_party" / "fs25_empty_map" / "tools" / "base_terrain_layers.json"
MAX_SIZE = 1024


def unit_sizes():
    """Meter per texturupprepning (unitSize) per marklager, ur spelets lagerdefinitioner."""
    layers = json.loads(LAYERS.read_text(encoding="utf-8"))["Layer"]
    return {lay["name"]: float(lay.get("unitSize") or 2) for lay in layers}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    done, failed = [], []
    with zipfile.ZipFile(sys.argv[1]) as z:
        for info in z.infolist():
            name = Path(info.filename).name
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
    print(f"{len(done)} texturer i {OUT}")
    for f in failed:
        print("  Kunde inte läsa", f, file=sys.stderr)
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
