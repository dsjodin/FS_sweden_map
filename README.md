# FS25 Sverigekartor

Verktyg för att bygga egna kartor till Farming Simulator 25 från verkliga
platser i Sverige. Fokus ligger på svensk landsbygd som är så lik
verkligheten som möjligt.

Datakällorna täcker hela Sverige:

- **Lantmäteriet:** höjdmodell med 1 m upplösning, Marktäcke (skog, vatten,
  bebyggelse, öppen mark), Laserdata Skog (trädkronor), Topografi 10 (vägar,
  vattendrag, byggnader) och ortofoto. Kräver Geotorget-konto.
- **Jordbruksverket:** jordbruksblock och skiften med grödor. De verkliga
  fälten, utan inloggning.
- **OpenStreetMap:** vägar, byggnader, skog, vatten och ortnamn, där Lantmäteriets data saknas.

Varje karta har en egen mapp under `maps/`. Samma skript används för alla
kartor.

## Kartor

| Karta | Område | Storlek | Läge |
|---|---|---|---|
| [tysslinge](maps/tysslinge/) | Tysslinge och Södra Valla, Örebro kommun | 4×4 km | Egen modd med `build_map.py`: terräng, 179 fält, 144 farmlands. Startgård vid Södra Valla. Ska provas i spelet. |

## Så byggs en karta

Allt görs i byggeditorn, en webbsida som körs på servern och öppnas från Windows-datorn
(`http://ClaudeVM:8080`). Startsidan listar kartorna. **Ny karta** söker fram en ort eller tar en punkt i
kartan, och guiden för kartan tar det sedan steg för steg:

1. **Område**: områdesväljaren med OpenStreetMap och statistik per kartstorlek. Flytta rutan, välj storlek
   och tryck **Använd området**.
2. **Data**: Lantmäteriets konto (från serverns `.env`, annars ett formulär), Topografi 10 för länet och
   fastighetsgränserna (valfritt) laddas upp, och ortofotot väljs till eller bort.
3. **Hämta och bygg**: Jordbruksverkets fält, Lantmäteriets höjdmodell, marktäcke och träd, sedan kartan
   och kontrollkartan, med status för varje steg.

Sedan öppnas kartan i editorn. Där sätts byggnader, staket och dekorationer ut och mark, vägar, vatten, träd,
startgård och fält ritas eller ändras. Moddar, spelets filer och sparfiler laddas upp under **Filer**, och kartan laddas ner
därifrån och provas i spelet. Kartväljaren i editorns verktygsfält byter karta. Därmed behövs varken scp
eller ssh i det dagliga arbetet.

```bash
python scripts/byggeditor.py            # eller docker compose up -d, se docs/installation.md
```

Samma steg går att köra från skalet, till exempel på en server utan webbläsare:

```bash
python scripts/new_map.py vreta --title "Vreta kloster" --place "Vreta kloster, Linköping"
python scripts/pipeline.py --map vreta --only osm analys valjare   # maps/vreta/omradesval.html
export LM_USER=ditt-användarnamn
read -rsp "Lösenord: " LM_PASSWORD && echo && export LM_PASSWORD
python scripts/pipeline.py --map vreta --from falt
```

Varje fas, och det som är valfritt (fastighetsgränser, granar, placering i spelets byggläge), beskrivs i
[docs/arbetsgang.md](docs/arbetsgang.md). Byggeditorns lägen och verktyg beskrivs i
[docs/byggeditor.md](docs/byggeditor.md).

## Steg i kedjan

`scripts/pipeline.py` kör stegen i ordning. Med `--only` och `--from` väljer
du vilka steg som körs.

| Steg | Skript | Resultat |
|---|---|---|
| osm | `fetch_osm.py` | `data/<namn>/raw/osm.json` |
| analys | `analyze_area.py` | `maps/<namn>/area_stats.json` och `area_features.geojson` |
| valjare | `build_area_picker.py` | `maps/<namn>/omradesval.html` |
| falt | `fetch_fields.py` | `data/<namn>/raw/jbv_skiften.geojson` och `jbv_block.geojson` |
| osmfil | `make_osm_fields.py` | `build/<namn>/<namn>_faltskiften.osm` (till MapToPlay) |
| hojd | `fetch_heightmap.py` | `data/<namn>/lm/hojd/dtm_area.tif` |
| hojd_total | `fetch_heightmap.py --total` | `data/<namn>/lm/hojd/dtm_total.tif` (till MapToPlay) |
| dem | `make_heightmap.py` | `build/<namn>/data/dem.png` (till GIANTS Editor) |
| marktacke | `fetch_landcover.py --produkt marktacke` | `data/<namn>/lm/vektor/marktacke_<kommun>/` |
| trad | `laser_trees.py` | `data/<namn>/lm/laser/krontak.tif` och `data/<namn>/lm/trad.json` |
| karta | `build_map.py` | `build/<namn>/<mod_name>.zip`, färdig FS25-modd |
| kontroll | `kontrollkarta.py` | `build/<namn>/kontrollkarta/index.html` |
| ortofoto | `fetch_orthophoto.py` (med `--ortofoto`) | `data/<namn>/lm/ortofoto/ortofoto.tif` |

Alla skript tar `--map <namn>`. Finns bara en karta används den
automatiskt. Det går också att sätta miljövariabeln `FS_MAP`.

## Installation

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
```

Eller med Docker, där byggeditorn, skripten och avkodaren för modellfilerna följer med:

```bash
docker compose build
docker compose up -d                                          # byggeditorn på port 8080
docker compose run --rm editor python scripts/build_map.py --map tysslinge
```

[docs/installation.md](docs/installation.md) beskriver båda, och hur arbetet delas mellan servern
(skript, data och byggeditorn) och Windows-datorn (FS25 och exporten av spelets filer).

## Tester och utveckling

```bash
pytest tests/                                      # skripten, bland annat ett helt bygge av en påhittad karta
cd editor && npm install && npm run check && npm test && npm run build   # byggeditorn
```

Samma tester, och ett webbläsartest av byggeditorn, körs i GitHub Actions vid varje push och pull request
(`.github/workflows/test.yml`). Där kontrolleras också att den incheckade sidan i `tools/editor_dist/` är
byggd från den senaste källkoden. Mer om editorns kod, testservern och sparfilernas format finns under
Utveckling i [docs/byggeditor.md](docs/byggeditor.md#utveckling).

Python-paketen är låsta i `requirements.lock`. `requirements.txt` listar dem med lägsta version, och
låsfilen görs om med kommandot som står i den.

## Struktur

```
maps/<namn>/            karta: area.json, områdesväljare och statistik (checkas in) och byggeditorns sparfiler
scripts/                hämtning, bygget, byggeditorns server, gemensamt för alla kartor
editor/                 byggeditorns källkod (Svelte och TypeScript)
tools/                  byggeditorns byggda sida (editor_dist/), områdesväljaren och exportskripten för Windows
tests/                  tester, tests/e2e/ testserver och webbläsartest för byggeditorn
docs/                   arbetsgång, byggeditorn, datakällor, installation, kartformatet, licenser
third_party/            fs25_empty_map, grunden för bygget
data/<namn>/            rådata per karta (checkas inte in)
build/<namn>/           färdiga filer per karta (checkas inte in)
```

## Dokumentation

| Dokument | Innehåll |
|---|---|
| [arbetsgang.md](docs/arbetsgang.md) | Från verklig plats till karta i spelet, fas för fas |
| [byggeditor.md](docs/byggeditor.md) | Byggeditorns lägen, verktyg, sparfiler och utveckling |
| [installation.md](docs/installation.md) | Servern (venv eller Docker) och Windows-datorn |
| [datakallor.md](docs/datakallor.md) | Datakällorna och hur de hämtas |
| [geotorget_ansokningar.md](docs/geotorget_ansokningar.md) | Ansökningar till Lantmäteriets produkter och deras status |
| [fs25_kartformat.md](docs/fs25_kartformat.md) | FS25:s kartformat och hur bygget skriver det |
| [kallor_och_licenser.md](docs/kallor_och_licenser.md) | Källförteckning till modden och villkoren för ortofoto |

## Licenser för data

- OpenStreetMap: © OpenStreetMap-bidragsgivare, ODbL.
- Lantmäteriet: CC BY 4.0. Ortofoto har extra villkor om personuppgifter.
- Jordbruksverket: öppna data.

En färdig källförteckning till modden och villkoren för ortofoto finns i
[docs/kallor_och_licenser.md](docs/kallor_och_licenser.md).
