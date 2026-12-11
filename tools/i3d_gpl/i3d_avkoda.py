#!/usr/bin/env python3
# i3d_avkoda.py: avkodar FS25:s modellfiler (.i3d.shapes) till ett enkelt, öppet format.
#
# Copyright (C) 2026 FS_sweden_map
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU General Public License as published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version. This program is distributed in the hope that it
# will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License (LICENSE in this folder).
#
# Programmet använder avkodaren i blender-i3d-importer (GPL-3, Nadine Brinkmann,
# https://github.com/nadine-brinkmann/blender-i3d-importer), som i sin tur bygger på I3DShapesTool
# (MIT, Daniel Hultgren). Det körs som ett eget program: scripts/modeller.py startar det i en egen
# process och läser bara filen det skriver. Resten av repot använder ingen GPL-kod.
"""Avkoda en .i3d.shapes-fil.

Användning:
    python i3d_avkoda.py IMPORTER_MAPP FIL.i3d.shapes UT.json

IMPORTER_MAPP är en klon av blender-i3d-importer. UT.json får formatversionen och en lista med
former: id, namn, antal hörn, positioner, normaler och UV (float32), index (uint32, 0-baserade)
och delmängder [första index, antal index] per material, alla som base64. Finns de med kommer också
uv-kanal 1–3 ("uv1".."uv3"), hörnfärgen ("farg", rgba) och generic-data ("gen", ett tal per hörn, som
trädens löv har). "tan" säger om formen har tangenter och "fasten" hur många fästen (attachments) den har.
"""
import base64
import importlib.util
import json
import struct
import sys
from pathlib import Path


def load(folder, name):
    """En modul ur avkodarens mapp, utan att köra paketets __init__ (som kräver Blender)."""
    pkg = str(Path(folder) / "blender_i3d_importer")
    if pkg not in sys.path:
        sys.path.insert(0, pkg)         # modulerna importerar varandra (t.ex. _cipher_keys) utan paketnamn
    return importlib.import_module(name)


def b64(fmt, values):
    return base64.b64encode(struct.pack(f"<{len(values)}{fmt}", *values)).decode("ascii")


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    folder, src, dst = sys.argv[1:]
    reader = load(folder, "i3d_shapes_reader")
    models = load(folder, "i3d_shapes_models")
    sf = reader.read_shapes_file(src)
    out = {"version": sf.header.version, "shapes": [], "fel": []}
    for ent in sf.entities:
        if ent.entity_type.name != "SHAPE":          # former; typ 4 och 5 är träd (stam och löv)
            continue
        try:
            s = models.parse_shape_entity(ent, sf.header.version)
        except Exception as e:      # en trasig form ska inte stoppa resten
            out["fel"].append(str(e))
            continue
        if not s.positions or not s.triangles:
            continue
        pos = [c for v in s.positions for c in (v.x, v.y, v.z)]
        item = {"id": s.id, "namn": s.name, "typ": ent.type, "n": len(s.positions), "pos": b64("f", pos),
                "idx": b64("I", [i - 1 for t in s.triangles for i in (t.p1, t.p2, t.p3)]),
                "delar": [[sub.first_index, sub.num_indices] for sub in s.subsets]}
        if s.normals:
            item["nrm"] = b64("f", [c for v in s.normals for c in (v.x, v.y, v.z)])
        if s.uv_sets[0]:
            item["uv"] = b64("f", [c for uv in s.uv_sets[0] for c in (uv.u, uv.v)])
        for k in (1, 2, 3):                          # fler uv-kanaler (trädens vind och grenar)
            if len(s.uv_sets) > k and s.uv_sets[k]:
                item[f"uv{k}"] = b64("f", [c for uv in s.uv_sets[k] for c in (uv.u, uv.v)])
        if s.vertex_colors:
            item["farg"] = b64("f", [c for v in s.vertex_colors for c in (v.x, v.y, v.z, v.w)])
        if s.generic_data:
            item["gen"] = b64("f", s.generic_data)
        item["tan"] = bool(s.tangents)
        item["fasten"] = len(getattr(s, "attachments", None) or [])
        out["shapes"].append(item)
    Path(dst).write_text(json.dumps(out), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
