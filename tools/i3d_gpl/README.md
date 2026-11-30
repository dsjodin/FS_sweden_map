# i3d_gpl: avkodare för FS25:s modellfiler (GPL-3)

Den här mappen är ett eget program under **GNU General Public License version 3** (se `LICENSE`).
Resten av repot omfattas inte av GPL: `scripts/modeller.py` startar `i3d_avkoda.py` i en egen
process och läser bara JSON-filen det skriver.

`i3d_avkoda.py` använder avkodaren i [blender-i3d-importer](https://github.com/nadine-brinkmann/blender-i3d-importer)
(GPL-3, Nadine Brinkmann), som bygger på [I3DShapesTool](https://github.com/Donkie/I3DShapesTool)
(MIT, Daniel Hultgren). Den koden finns inte i repot. Hämta den en gång:

```bash
git clone https://github.com/nadine-brinkmann/blender-i3d-importer data/verktyg/blender-i3d-importer
git -C data/verktyg/blender-i3d-importer checkout c1526968b64be9a6e7de04f1c16e2d0a12ce9446
```

Versionen ovan är den som är provad. Avkodaren behöver inte Blender, bara Python.
