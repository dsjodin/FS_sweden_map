# Arbetsgång från verklig plats till FS25-karta

Den här guiden går igenom hur en karta byggs från början, för den som aldrig byggt en FS25-karta.
Skripten körs på servern (ClaudeVM), byggeditorn öppnas i webbläsaren på Windows-datorn, och kartan
provas i spelet. Varje fas avslutas med något som går att titta på innan nästa fas börjar.

Från början var planen att generera en grundkarta med MapToPlay och bygga ut den i GIANTS Editor. I dag
gör `build_map.py` hela modden och byggeditorn det mesta av utbyggnaden. GIANTS Editor behövs bara för
sådant som byggeditorn inte klarar (se sist).

## Program som behövs

| Program | Till vad | Var |
|---|---|---|
| Python 3.11 eller senare, eller Docker | Skripten och byggeditorn | Servern |
| Farming Simulator 25 | Prova kartan, och exportera spelets filer till byggeditorn | Windows |
| En webbläsare | Byggeditorn | Windows |
| QGIS (valfritt) | Titta på geodata och jämföra med ortofoto | Windows |
| GIANTS Editor 10 (valfritt) | Det som byggeditorn inte gör | Windows |

Installationen beskrivs i [installation.md](installation.md).

Faserna 1–3 görs i byggeditorn, på startsidan och i kartans guide. Under varje fas står också hur samma
sak görs från skalet.

## Fas 1: Välj område och storlek

Öppna byggeditorn (`http://ClaudeVM:8080`) och tryck **Ny karta**. Sök fram en ort eller klicka i kartan
där mitten ska vara, välj storlek och namn, och tryck **Skapa och hämta OpenStreetMap**. Servern skriver
`maps/<namn>/area.json`, slår upp länet och hämtar OSM. Sedan öppnas guiden för kartan.

I guidens första steg, **Område**, visas områdesväljaren. Flytta rutan och jämför storlekarna: FS25 stöder
2048, 4096, 8192 och 16384 m, och en meter i verkligheten blir en meter i spelet. **Använd området** och
**Spara området** skriver mittpunkt och storlek till `area.json` och gör om väljaren. Når den nya rutan
utanför OSM-utdraget hämtas OSM igen.

Från skalet:

```bash
python scripts/new_map.py vreta --title "Vreta kloster" --place "Vreta kloster, Linköping"   # eller --center LAT,LON
python scripts/pipeline.py --map vreta --only osm analys valjare
```

Öppna då `maps/vreta/omradesval.html`, för in mittpunkt och storlek i `maps/vreta/area.json`, och bygg om
väljaren om du ändrade något.

**Klart när:** `maps/<namn>/area.json` har rätt mittpunkt och storlek.

## Fas 2: Hämta data

I guidens andra steg, **Data**, läggs det in som hämtningen behöver:

- **Lantmäteriets konto.** Höjdmodellen, Marktäcke och trädkronorna ur Laserdata Skog kräver ett
  Geotorget-konto med behörighet till produkterna, se [datakallor.md](datakallor.md) och
  [geotorget_ansokningar.md](geotorget_ansokningar.md). Står `LM_USER` och `LM_PASSWORD` i serverns miljö
  (`.env` med Docker) används de. Annars skrivs kontot in i guiden, och hålls då bara i serverns minne tills
  byggeditorn startas om. Det skrivs aldrig till disk.
- **Topografi 10** för länet (valfritt men rekommenderat). Ladda ner *Topografi 10 Nedladdning, vektor*
  (GeoPackage) för länet från Geotorget och ladda upp zip-filen. Ett uttag för flera län, med en zip per
  tema och län (`mark_ln18.zip`, `hydro_ln18.zip`, ...), går att ladda upp som det är. Filerna packas upp i
  `data/topografi10/ln<NN>/` och är gemensamma för kartorna i länet. Bara temana som bygget läser packas upp
  (`byggnadsverk`, `hydro`, `kommunikation`, `ledningar`, `mark`). En stor fil kan i stället kopieras till
  `data/topografi10/` på servern, där den får ligga kvar. Guiden visar den då med knappen **Packa upp**, och
  samma sak gör `python scripts/uppladdning.py --packa-upp-topografi`. Bygget hittar gpkg-filerna var de än
  ligger under `data/topografi10/`. Den ger vägar, vattendrag och byggnader från Lantmäteriet i stället
  för OSM, och byggeditorns konturer att sätta byggnader på kommer därifrån.
- **Fastighetsgränser** (valfritt) som GeoJSON, sparas som `data/<namn>/fastigheter.geojson` (polygoner med
  beteckningen i `TITEL` och typen i `BESKRIVNING`). FS25 tillåter bara ett fält per markområde, så varje
  fält blir ett köpbart markområde, och resten av fastigheten (skog, gårdsplan) går till dess närmaste fält.
  Fastigheter utan fält blir egna markområden, fält som ligger på två fastigheter delas längs gränsen, och
  fälten på fastigheten närmast startpunkten ägs från start. Samfälligheter, vägar och tomter under 0,5 ha
  går till grannarna. Beteckningarna kommer inte med i modden (se `scripts/fastigheter.py`). Utan filen
  används Jordbruksverkets block.

  Lantmäteriets fastighetsindelning kräver ett eget avtal. **Hämta från kommunernas kartor** i guiden (eller
  `python scripts/fetch_fastigheter.py --map <namn>`) hämtar i stället fastigheterna ur kommunernas
  webbkartor: Örebros MyCarta-karta (hela kommunens lager, 26 MB, som klipps till kartan) och Lekebergs
  karta, som visar Sydnärkes GeoServer (WFS, bara kartans ruta). Kommunkartorna står i `KOMMUNKARTOR` i
  skriptet. En annan MyCarta-karta prövas med `--kalla https://karta.<kommun>.se/`, en annan WFS med
  `--wfs <adress> --lager <typnamn>`. Datan är till för det egna bygget.
- **Ortofoto** (ruta). Det används som bakgrund i byggeditorn och i kontrollkartan, aldrig i modden.

I tredje steget, **Hämta och bygg**, körs Jordbruksverkets skiften, Lantmäteriets höjdmodell, Marktäcke
och träd, ortofotot om det valts, och sist kartan och kontrollkartan (fas 3). Stegen körs ett i taget med
status och logg, och ett fel stoppar resten. Utan Lantmäteriets konto hoppas deras steg över. Har området
ändrats sedan datan hämtades markeras den som inaktuell, och hämtas då om.

Från skalet:

```bash
export LM_USER=ditt-användarnamn
read -rsp "Lösenord: " LM_PASSWORD && echo && export LM_PASSWORD
python scripts/pipeline.py --map vreta --from falt      # --ortofoto för ortofotot
```

Topografi 10 läggs då uppackad i `data/topografi10/` och fastighetsgränserna i `data/<namn>/fastigheter.geojson`.

**Klart när:** rådatan ligger i `data/<namn>/raw/` och `data/<namn>/lm/`.

## Fas 3: Bygg kartan

Guidens sista steg gör det här, och sedan finns länkar till kontrollkartan och till editorn. Efter en
ändring byggs kartan om med **Bygg kartan** i editorn, eller från skalet:

```bash
python scripts/build_map.py --map vreta
python scripts/kontrollkarta.py --map vreta     # build/vreta/kontrollkarta/index.html
```

`build_map.py` bygger en färdig modd, `build/<namn>/<mod_name>.zip`, ovanpå
`third_party/fs25_empty_map`: terräng, marktexturer, fält och farmlands med grödor, vägar, vatten med
broar och trummor, träd, startgård, spannmålsmottagning och översiktskarta (PDA). Formatet beskrivs i
[fs25_kartformat.md](fs25_kartformat.md).

Träden står där laserdatan visar kronor, så kalhyggen blir kala och åkerholmar, trädrader och gårdsträd
utanför skogen kommer med. FS25 saknar gran. Ladda upp prefab-paketet `FS25_sprucepack_prefab.zip` under **Filer** i byggeditorn (det
hamnar i `data/mods`), så kopierar bygget in granarna i kartan (`scripts/prefab_trees.py`). De blir huvudträdet i barr-
och blandskogen och kan väljas i byggeditorns Träd-läge. Spelaren behöver ingen extra modd, och granarna kan
fällas och säljs som gran. Utan paketet blir det tall i stället. `python scripts/i3d_info.py <zip>` visar hur
ett paket är uppbyggt.

Kontrollkartan visar ortofotot, laserns trädkronor, de utplacerade träden och Marktäckes skogar. Den
innehåller ortofoto och ska bara visas på egna datorer.

**Klart när:** zip-filen finns och kontrollkartan ser rimlig ut mot ortofotot.

## Fas 4: Prova kartan i spelet tidigt

Starta byggeditorn (se [byggeditor.md](byggeditor.md)) och ladda ner kartan med knappen bredvid
**Bygg kartan**. Den visar en PowerShell-rad som hämtar zip-filen direkt till spelets mods-mapp, och vilka
moddar kartan beror på. Starta ett nytt spel som Ny lantbrukare och kör en traktor på kartan.

Prova tidigt, redan innan kartan är snygg. Då märks fel i grundinställningarna innan mycket arbete lagts
på dem. Kontrollera spelets logg (`log.txt` i `Documents\My Games\FarmingSimulator2025`) efter fel och
varningar.

**Klart när:** kartan laddar utan fel, och det går att köra på den.

## Fas 5: Bygg ut i byggeditorn

Det mesta av utbyggnaden görs i [byggeditorn](byggeditor.md): moddbyggnader på de verkliga byggnaderna,
mark, vägar och vatten, träd, startgård, spannmålsmottagning, fält och startgårdens maskiner. Varje ändring
syns direkt i förhandsvisningen och 3D-vyn, och **Bygg kartan** gör en ny modd att prova.

Arbetet går i varv: rita i editorn, bygg, prova i spelet, rätta.

## Fas 6 (valfritt): Placera i spelets byggläge

Byggnader och objekt kan också placeras i spelets byggläge och föras in i kartan. Spara spelet, öppna
**Filer** i byggeditorn och välj sparfilens mapp (`Dokument\My Games\FarmingSimulator2025\savegameN`).
Servern kör `import_savegame.py` med den, och sedan byggs kartan om med **Bygg kartan**. Från kommandoraden
blir det:

```bash
scp -r "$env:USERPROFILE\Documents\My Games\FarmingSimulator2025\savegame1" root@ClaudeVM:~/FS_sweden_map/data/tysslinge/   # från Windows
python scripts/import_savegame.py --map tysslinge data/tysslinge/savegame1
python scripts/build_map.py --map tysslinge
```

Placeringarna sparas i `maps/<namn>/placeringar.json` och följer med i varje ombyggnad. Objekt från andra
moddar blir beroenden i kartans `modDesc.xml`, utom de som är markerade som egna modeller under **Filer**: de
läggs in i kartan. I byggeditorn syns de som grå rutor och kan tas bort vid
nästa bygge.

Startgårdens maskiner väljs på samma sätt: köp dem i ett testspel, ställ dem på gården, spara och ladda upp
sparfilen med rutan **Maskiner** ikryssad (eller kör `import_savegame.py --fordon` med samma sparfil). Gårdens ägda maskiner (inte leasade) sparas i
`maps/<namn>/fordon.xml`, ersätter den förra listan och blir kartans `vehicles.xml`, som spelet läser vid
nytt spel som Ny lantbrukare. Därefter kan de flyttas och kompletteras i byggeditorns Maskiner-läge.

## Det som fortfarande kräver GIANTS Editor

Bygget och byggeditorn täcker inte allt. Det här görs i dag inte av repots verktyg:

- AI-trafik och fotgängare längs vägarna (splines).
- Egna 3D-modeller, till exempel en röd ladugård med vita knutar eller Tysslinge kyrka. De görs i Blender
  med GIANTS I3D-exportern och används sedan som moddbyggnader.

Ändringar gjorda direkt i GIANTS Editor skrivs över vid nästa `build_map.py`, eftersom bygget gör hela
modden från början. Det som ska ligga kvar behöver därför göras som en egen modd eller föras in i bygget.

## Alternativet MapToPlay

Kedjan kan fortfarande ta fram underlag till MapToPlay (maptoplay.com), om man vill generera en grundkarta
där i stället:

- `data/<namn>/lm/hojd/dtm_total.tif`: höjdmodell för hela området (dubbla kartstorleken), att ladda upp som DTM.
- `build/<namn>/<namn>_faltskiften.osm`: OSM-data där åkrarna är utbytta mot Jordbruksverkets skiften, att
  ladda upp som vektordata.
- `build/<namn>/data/dem.png`: höjdkarta i FS25-format för GIANTS Editor, med värdena i
  `build/<namn>/heightmap.json`.

Exempel på inställningar i MapToPlay: spelbar yta = kartstorleken, total yta = dubbla kartstorleken,
rotation 0, output size = kartstorleken.
