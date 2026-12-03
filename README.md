# FS25 Sverigekartor

Verktyg för att bygga egna kartor till Farming Simulator 25 från verkliga
platser i Sverige. Fokus ligger på svensk landsbygd som är så lik
verkligheten som möjligt.

Datakällorna täcker hela Sverige:

- **Lantmäteriet:** höjdmodell med 1 m upplösning, Marktäcke (skog, vatten,
  bebyggelse, öppen mark), ortofoto (kräver Geotorget-konto).
- **Jordbruksverket:** jordbruksblock och skiften med grödor. De verkliga
  fälten, utan inloggning.
- **OpenStreetMap:** vägar, byggnader, skog, vatten och ortnamn.

Varje karta har en egen mapp under `maps/`. Samma skript används för alla
kartor.

## Kartor

| Karta | Område | Storlek | Läge |
|---|---|---|---|
| [tysslinge](maps/tysslinge/) | Tysslinge och Södra Valla, Örebro kommun | 4×4 km | Egen modd med `build_map.py`: terräng, 179 fält, 144 farmlands. Startgård vid Södra Valla. Ska provas i spelet. |

## Ny karta, steg för steg

```bash
# 1. Skapa kartan från ett ortnamn (eller --center LAT,LON)
python scripts/new_map.py vreta --title "Vreta kloster" --place "Vreta kloster, Linköping"

# 2. Hämta OSM och bygg områdesväljaren
python scripts/pipeline.py --map vreta --only osm analys valjare

# 3. Öppna maps/vreta/omradesval.html, flytta rutan och välj storlek.
#    För in mittpunkt och storlek i maps/vreta/area.json och bygg om väljaren
#    om du ändrade något.

# 4. Kör resten av kedjan (Lantmäteriets steg kräver LM_USER och LM_PASSWORD)
export LM_USER=ditt-användarnamn
read -rsp "Lösenord: " LM_PASSWORD && echo && export LM_PASSWORD
python scripts/pipeline.py --map vreta --from falt
```

Efteråt finns detta till MapToPlay:

- `data/<namn>/lm/hojd/dtm_total.tif`: höjdmodell för hela området
  (dubbla kartstorleken), att ladda upp som DTM.
- `build/<namn>/<namn>_faltskiften.osm`: OSM-data där åkrarna är utbytta
  mot Jordbruksverkets skiften, att ladda upp som vektordata.

Med `scripts/build_map.py` (steget `karta`) byggs en färdig modd utan
MapToPlay: `build/<namn>/<mod_name>.zip`. Den bygger på
`third_party/fs25_empty_map` och innehåller terräng, fält, farmlands,
marktexturer och översiktskarta. Se [docs/fs25_kartformat.md](docs/fs25_kartformat.md).

### Träd ur laserdata och kontrollkarta

```bash
python scripts/laser_trees.py --map tysslinge    # krontak och träd utanför skogen ur Laserdata Skog
python scripts/build_map.py --map tysslinge
python scripts/kontrollkarta.py --map tysslinge  # build/tysslinge/kontrollkarta/index.html
```

Kontrollkartan visar ortofotot, laserns trädkronor, de utplacerade träden och
Marktäckes skogar. Den innehåller ortofoto och ska bara visas på egna datorer.

FS25 saknar gran. Lägg prefab-paketet `FS25_sprucepack_prefab.zip` i `data/mods`,
så kopierar `build_map.py` in granarna i kartan (`scripts/prefab_trees.py`). De blir
huvudträdet i barr- och blandskogen och kan väljas i byggeditorns Träd-läge. Spelaren
behöver ingen extra modd. Utan paketet blir det tall i stället. Granarna kan fällas och
säljs som gran. Se `python scripts/i3d_info.py <zip>` för hur ett paket är uppbyggt.

### Fastighetsgränser som markområden

Lägg fastighetsområdena som GeoJSON i `data/<namn>/fastigheter.geojson` (polygoner med
beteckningen i `TITEL` och typen i `BESKRIVNING`). FS25 tillåter bara ett fält per
markområde, så varje fält blir ett köpbart markområde, och resten av fastigheten (skog,
gårdsplan) går till dess närmaste fält. Fastigheter utan fält blir egna markområden, fält
som ligger på två fastigheter delas längs gränsen, och fälten på fastigheten närmast
startpunkten ägs från start. Samfälligheter, vägar och
tomter under 0,5 ha går till grannarna. Beteckningarna kommer inte med i modden
(se `scripts/fastigheter.py`). Utan filen används Jordbruksverkets block.

### Byggeditor: moddbyggnader på de verkliga byggnaderna

```bash
python scripts/mod_katalog.py                    # katalog över byggnaderna i data/mods och i spelet
python scripts/byggeditor.py --map tysslinge     # öppna http://ClaudeVM:8080 i webbläsaren
```

Spelets egna byggnader (försäljningsställen, produktioner, silor med mera) kommer med i katalogen om du kör
`tools/byggnader_export.ps1` på Windows-datorn och kopierar zip-filen till `data/byggnader/`. Exporten tar bara
med XML-filer, butiksbilder och mapEU:s butikslista. I editorn ligger de under **Spelet** i moddlistan, med
kategorierna `sellingPoints` och `productionPoints`, och blir inga beroenden. Byggnader som hör till spelets andra
kartor (mapUS med flera) tas bara med om de står i mapEU:s butik, eftersom kartan bara laddar den.

Överst väljer du läge (Byggnader, Mark, Vägar och vatten, Träd, Start, Maskiner, Fält, eller
<kbd>1</kbd>–<kbd>7</kbd>) och under det lägets verktyg, med kortkommandon (<kbd>?</kbd> visar alla).
Till vänster tänds och släcks lagren, till höger ändras det du valt. Statusraden visar
koordinaterna, förhandsvisningen och bygget. Ljust och mörkt läge följer datorn eller
väljs med solen/månen.

Klicka på en verklig byggnad (Topografi 10), välj en moddbyggnad, dra och vrid
den. Placeringarna sparas i `maps/<namn>/byggnader.json` och blir byggnader i
kartan när `build_map.py` körs (knappen "Bygg kartan"). Moddarna blir beroenden.

Läget **Mark** ritar ytor (gräs, åker, gårdsplan, asfaltyta, skog, tomt, sudda
vägar, inga träd), punkt för punkt eller med **penseln**: måla med musen och vald
radie, så slås draget ihop med ytor av samma typ. Med <kbd>Shift</kbd> suddar penseln.
En vald yta flyttas hel när du drar i den (eller med piltangenterna).
Fälten från senaste bygget (orange) och tomterna och gårdsplanerna från datan
(streckade) går att **ta över**: klicka på dem, så blir de ritade ytor med hörn som går
att dra. Ett övertaget fält behåller sin gröda och sitt block, och bygget använder din
kontur i stället för skiftets. En tomt kan byta typ, till exempel till gräs. Tar du bort
den ritade ytan kommer originalet tillbaka. Tomterna blir gräsmatta med grus närmast
husen. Under **Kanter** ställs gräskanten runt åkrarna, gräset mellan väg och åker och
vägrenens bredd för hela kartan (`maps/<namn>/kanter.json`). Under **Gräset** väljs gräsets
höjd i spelet: klippt (bara marken), kort, mellan, högt eller högt med hundkex, vallmo och tistel.
Standard är kort gräs på öppen mark och klippta tomter. Närmast vägen är gräset slaget, längre ut
mot åkern högt med örter, och längs åkerkanterna likaså. Bredderna ställs in för hela kartan, och
yttypen **gräshöjd** ändrar bara gräset på en plats (till exempel högt längs ett dike). 3D-vyn
visar samma höjder.
Med **höjdpenseln** (<kbd>H</kbd>) höjer du marken längs ett drag med musen, och med <kbd>Shift</kbd> sänker du den.
Bredd (2–100 m) och höjd per drag (0,25–5 m) ställs in till höger. Marken ändras mest mitt på draget och mjukt ut
mot kanterna, flera drag på samma ställe läggs på varandra, och ett klick utan att dra gör en rund kulle eller grop.
Varje drag sparas i `ritningar.json` och går att välja, flytta, ändra (bredd och höjd, upp till ±30 m) och ta bort.
Förhandsvisningen och 3D-vyn visar den nya höjden en stund efter draget.
Med **klonpenseln** (<kbd>K</kbd>) kopierar du markhöjd från ett ställe till ett annat: <kbd>Alt</kbd>+klicka där
höjden ska tas ifrån, och dra sedan där den ska hamna. Källan följer draget på samma avstånd (en streckad ring visar
var), och avståndet gäller också nästa drag tills du väljer en ny källa. Målet får källans höjd i meter, fullt mitt
på draget och mjukt ut mot kanterna, och med lägre styrka blandas källan med marken som finns. Klonerna sparas som
höjddragen och går att välja, flytta (källan följer med), ändra och ta bort.
Varje yta kan också få en egen **höjd** i terrängen: en **kulle** som är högst mitt i ytan
(till exempel en åkerholme), **höj eller sänk** hela ytan, eller **plana** den till medelhöjden.
Ändringen tonas in innanför ytans kant, så att marken runt omkring ligger kvar. Yttypen **höjd**
ändrar bara terrängen, inte marken eller fälten. Förhandsvisningen i 3D visar den nya höjden.
Under **Byggnader** fyller **lasso** ett helt område: varje kontur utan byggnad inne
i slingan får den moddbyggnad som passar bäst i storlek, bland dem som filtret visar.
I läget **Träd** ritas också **trädrader** (en sida eller allé på båda sidor) och
**planteringar** som fyller en yta, med avstånd, oregelbundenhet och blandad ålder.
Samma inställningar ger samma träd i editorn och i bygget.

Läget **Vägar & vatten** ritar vägar efter profil (riksväg, småväg, grusväg,
brukningsväg, gårdsväg) och vatten (å, bäck, dike som linjer, sjö och damm som
ytor). Allt går att ändra i efterhand: dra styrpunkterna, lägg till punkter med de
små mittpunkterna, ta bort med högerklick, dela en väg vid en punkt. Per väg väljs
ytskikt, bredd, kurvor (raka till mjuka), vägren (grus eller gräs), diken (bredd och
djup) och vägbank, där bygget jämnar ut terrängen längs vägen med en slänt ut mot
den verkliga terrängen. Vägarnas ändar fäster mot andra vägar inom 3 m. Åar och
bäckar får egen bredd och eget djup, sjöar och dammar eget djup. Vägarna och vattnet
från datan visas efter första bygget (`build/<namn>/vagar.json` och `vatten.json`). Vägarna är hela mellan
korsningarna: Topografi 10 och OSM delar en väg i många bitar, också där vägens uppgifter ändras, och bygget slår
ihop bitar av samma klass där bara två bitar möts (`drawings.merge_roads`). Bitar du redan har tagit över eller tagit
bort ligger kvar som de var. Därmed tar en övertagen väg hela sträckan mellan två korsningar, och den kan delas vid
en punkt. Verktyget **Slå ihop** (<kbd>J</kbd>) slår ihop två vägar eller två vattendrag, ritade eller från datan:
klicka på den första och sedan på den andra. De ändar som ligger närmast varandra fogas ihop, och ett glapp (högst
200 m) blir en rak bit. Resultatet blir en ritad väg eller ett ritat vattendrag med den förstas inställningar, som
ersätter alla original ("ersatter" och "ersatter_fler" i `ritningar.json`). Tar du bort det kommer originalen tillbaka. Klicka på en väg eller ett vatten för att **ta över** den som en ritad kopia att ändra, eller ta bort den
helt. Tar du bort kopian kommer originalet tillbaka. Läget **Träd**
sätter ut träd av vald art och storlek. Ritningarna sparas i
`maps/<namn>/ritningar.json` och läggs ovanpå datan av `build_map.py`
(se `scripts/drawings.py`).

**Broar.** Där en väg korsar ett vattendrag eller en vattenyta lägger bygget en bro: vattnet och
rännan fortsätter under den, vägen går upp till däcket från terrängen, och bron blir en modell med
kollision i kartan (betong som standard). I läget Vägar & vatten syns broarna som bruna rutor. Klicka
på en för att byta till trumma (vattnet i rör under vägen) eller vägbank, välja variant (betong, trä,
sten eller en bro ur moddkatalogen), ändra längd, bredd, fri höjd över vattnet och räcken, och vrida
den. Dra den för att flytta den längs vägen. Ändringarna sparas i `maps/<namn>/broar.json` och gäller
korsningen närmast, även om vägen ritas om lite (se `scripts/broar.py`).
En **trumma** blir ett rör (betong eller korrugerad plåt) längs vattnet under vägen, med minst
0,5 m täckning. Röret läggs i vattnet så att vattnet fyller dess nedre tredjedel: i en ravin går det
genom hela vägbanken ut till slänten, och i ett grunt dike sänks diket mjukt ned till röret (8 %
lutning). Vägen höjs bara om röret inte får plats under den. Insidan är mörk, eftersom terrängen inte
kan ha hål. Diametern går att ändra (standard efter vattendragets bredd).

Läget **Start** väljer var startgården står (en gul gårdsplan som går att dra, med valfri
bredd, längd och vridning, med eller utan spelets gårdshus, maskinhall och silo) och vilka
fält du äger från start (klicka på fälten från senaste bygget). Här väljer du också var
spannmålsmottagningen står: bygget väljer en plats intill en länsväg (streckad lila ruta), du placerar den själv
(verktyget **Spannmålsmottagning**, <kbd>M</kbd>, eller dra den streckade rutan) och vrider den med <kbd>Q</kbd>/<kbd>E</kbd>,
eller så blir det ingen, till exempel om du sätter ut egna försäljningsställen. Spelets mottagning
(`grainMill.xml`) är bara säljfunktionen: en osynlig lossningsyta, en markör och en väg för hjälparna, ingen byggnad.
Under **Byggnader vid mottagningen** lägger du därför till silor eller andra byggnader ur katalogen. De står på den
planade ytan, följer med när mottagningen flyttas eller vrids, och kan dras och vridas för sig (`start.json`
`mottagning_byggnader`). Finns spelets `grainMill.i3d` i `data/spel` visar en orange ring var man lossar. Ytan runt mottagningen, som planas
och blir grus, är 110 × 110 m om du inte väljer annan bredd och längd. Editorn varnar om en byggnad vid mottagningen sticker ut ur ytan. Valen sparas i
`maps/<namn>/start.json`. Utan val väljer bygget själv.

Läget **Fält** visar fälten från senaste bygget, färgade efter gröda, med markområdets storlek och pris. Klicka på
ett fält och välj gröda (vete, korn, havre, raps, gräs eller plöjt). **Dela fält** (<kbd>D</kbd>) ritar en linje tvärs
över fältet: det blir en ren på 3 m och varje del ett eget fält och markområde. **Slå ihop** (<kbd>H</kbd>) slår ihop
det valda fältet med grannfältet du klickar på. Ligger en väg eller ett dike emellan skriver bygget en varning och
låter dem vara. Ändringarna sparas i `maps/<namn>/faltandringar.json` och görs av bygget (se
`scripts/faltandringar.py`), så de syns i förhandsvisningen och 3D-vyn först efter nästa bygge. Bakgrunden
**Markområden** visar markområdena från senaste bygget. Under **Byggnader → Placera fritt**
sätter du ut moddbyggnader var som helst, till exempel på gårdsplanen.

Läget **Maskiner** visar startgårdens maskiner (från `import_savegame.py --fordon`). Dra en
maskin för att flytta den, med påkopplade redskap, och vrid med <kbd>Q</kbd>/<kbd>E</kbd>. Bygget sätter
den på marken där den hamnar. Nya maskiner väljs ur en katalog: kör `tools/fordon_export.ps1`
på Windows-datorn (spelets maskinfiler och butiksbilder i en zip), kopiera zip-filen till
`data/fordon/` och kör `python scripts/fordon_katalog.py`. Moddarnas maskiner i `data/mods`
kommer också med. Ändringarna sparas i `maps/<namn>/fordon_andringar.json`.

Objekten från sparfilen (`placeringar.json`, se nedan) syns som grå rutor under **Byggnader**. De kan inte
flyttas i editorn, men tas bort vid nästa bygge om du väljer dem och trycker **Ta bort vid nästa bygge** (eller
<kbd>Delete</kbd>). Valen sparas i `maps/<namn>/placeringar_bort.json`.

Editorn **varnar** för byggnader som står på vägar, vid diken, i vatten, utanför kartan eller ovanpå varandra, och
för maskiner i vatten eller utanför kartan: röda streckade ringar i kartan och en lista under Byggnader och
Maskiner. Vägarna och vattnet kommer från senaste bygget med dina ritade vägar och vatten, och före första bygget
från kartdatan. Byggnader på en gårdsväg eller infart kan vara rätt, eftersom de vägarna ofta går fram till husen.

<kbd>Delete</kbd> tar bort det valda, men inte <kbd>Backspace</kbd>, som är för lätt att trycka på av misstag. Har en
fil ändrats i en annan flik eller på en annan dator sedan sidan laddades, sparas inget mer härifrån och editorn
ber dig ladda om, så att ingenting skrivs över. Spannmålsmottagningen och spelets gårdshus, maskinhall och silo
syns i 3D-vyn där bygget sätter dem, som spelets egna modeller när spelets filer är exporterade
(`spel_export.ps1`) och annars som lådor. Fältändringarna, objekten från sparfilen och varningarna syns bara i
2D-kartan.

**Förhandsvisning och 3D.** Bakgrunden "Förhandsvisning" räknar servern
om marklagren, fälten, vägbankarna och vattnet med dina ritningar en halv sekund efter varje ändring,
med samma kod som bygget (`scripts/forhandsvisning.py`, ungefär 0,3 s för en 1 km-karta och
1 s för 4 km). **3D** (eller <kbd>Tab</kbd>) visar samma sak i 3D på samma plats, och där går det också att
redigera: alla verktyg fungerar som i kartan, och man klickar och drar direkt på byggnader, träd,
maskiner och punkter (<kbd>Q</kbd>/<kbd>E</kbd> vrider, <kbd>Ctrl</kbd>+<kbd>Z</kbd> ångrar). Styrningen är som i Fusion 360:
vänster musknapp vrider runt punkten mitt i vyn, nedtryckt scrollhjul ändrar höjden (dra uppåt för
högre), höger musknapp flyttar längs marken och hjulet zoomar mot muspekaren. Vykuben uppe till
höger visar riktningen: klicka på en sida (OVAN, N, S, Ö, V), en kant eller ett hörn för den vyn,
dra i den för att vrida, och huset går tillbaka till startvyn. <kbd>Tab</kbd> går tillbaka till kartan.
Det kräver ett bygge med den här versionen av `build_map.py`
(underlaget sparas i `build/<namn>/forhandsvisning/`).

Byggnaderna i 3D är moddarnas egna modeller och träden närmast kameran spelets egna, med
spelets marktexturer, skuggor och gräs. Modellerna görs om till GLB av `scripts/modeller.py`
första gången de behövs (`build/modeller/`). Det kräver avkodaren för spelets modellformat, ett
eget program under GPL-3 i `tools/i3d_gpl/` som hämtas en gång (se `tools/i3d_gpl/README.md`):

```bash
git clone https://github.com/nadine-brinkmann/blender-i3d-importer data/verktyg/blender-i3d-importer
git -C data/verktyg/blender-i3d-importer checkout c1526968b64be9a6e7de04f1c16e2d0a12ce9446
python scripts/modeller.py --katalog             # prova alla byggnader i moddkatalogen
```

Spelets marktexturer och trädmodeller hämtas från Windows-datorn: kör `tools/spel_export.ps1`,
kopiera zip-filen till servern och kör `python scripts/speltexturer.py data/FS25_speltexturer.zip`.
Spelets egna byggnader som kartan använder (spannmålsmottagningen, gårdshuset, maskinhallen och silon) och
byggnader ur spelet i katalogen visas som spelets modeller när deras filer finns i `data/spel`. Med byggeditorn igång
hämtar `spel_export.ps1 -Server ClaudeVM:8080` dem, hela byggnadens mapp, och då görs modellerna om direkt.
Moddarnas modeller lånar ofta texturer ur spelet. `modeller.py` listar dem som saknas
(`build/modeller/saknas.txt`), och med byggeditorn igång hämtar exportskriptet listan själv:
`spel_export.ps1 -Server ClaudeVM:8080`. Kör sedan `python scripts/modeller.py --katalog --om` så att
modellerna görs om med texturerna. Delar vars textur saknas visas i materialets egen färg, och
modeller där alla delar är dolda (spelet tänder en variant) visas med alla varianter. Byggnadernas
färg kommer ur materialens parametrar (`colorScale`, `colorMat0`) och spelets materialmallar.
`python scripts/modeller.py --material '<modell>'` visar varje materials shader, texturer och
parametrar, om en byggnad ändå får fel färg.
Filerna hamnar i `build/speltexturer/` och `data/spel/` och stannar på dina egna datorer. Utan dem
visas marken i enkla färger och träden som enkla former. Ljuset och gräset är three.js egna, inte
spelets, och maskiner och grödor visas inte, så helt likt spelet blir det inte.

**Claude.** Överst i panelen finns en kommandorad där du skriver på svenska vad som ska göras,
till exempel "allé av ek från vägen till gården", "granskog på 2 ha norr om fält 14" eller "sätt
lador på ekonomibyggnaderna i byn". Claude (Claude Opus 5.5 via Anthropics API) svarar med
förslag som ritas lila och streckade i kartan, och inget ändras förrän du godkänner dem. Ett
godkännande är ett steg att ångra. **Föreslå byggnader** låter Claude välja moddbyggnad till varje
kontur utan byggnad utifrån ändamål och storlek, med en uppskattad kostnad innan det körs. Det
kräver paketet `anthropic` i projektets venv (`source .venv/bin/activate` och sedan
`pip install -r requirements.lock`, se `docs/installation.md`) och en API-nyckel i
`ANTHROPIC_API_KEY`. Starta `byggeditor.py` i samma venv, annars döljs funktionen. Claude får fälten, Topografi 10:s byggnader,
vägarna och vattnet, moddkatalogen och dina ritningar, men aldrig ortofotot eller
fastighetsbeteckningar (se `scripts/claude_editor.py` och `tests/test_claude_editor.py`).
Varje fråga kostar några cent till någon krona, och kostnaden visas i panelen.

<kbd>Ctrl</kbd>+<kbd>Z</kbd> ångrar och <kbd>Ctrl</kbd>+<kbd>Y</kbd> gör om, i alla lägen (pilarna överst, med vad som
ångras när man håller musen över). Historiken finns bara så länge sidan är öppen. Under en pågående
ritning tar <kbd>Ctrl</kbd>+<kbd>Z</kbd> bort senaste punkten.

Editorn är skriven i Svelte och TypeScript (`editor/`) och den byggda sidan ligger i
`tools/editor_dist/`, så servern behöver inte Node. Ändrar du i `editor/`:

```bash
cd editor && npm install && npm run check && npm test && npm run build
python tests/e2e/mockserver.py 8790 &              # testserver med påhittad data
node tests/e2e/editor_e2e.js http://127.0.0.1:8790 # webbläsartest (Playwright)
```

`npm test` jämför editorns geometri med Python-koden och behöver därför projektets venv aktiv. Samma kommandon,
och Python-testerna (`pytest tests/`), körs i GitHub Actions vid varje push (`.github/workflows/test.yml`). Där
kontrolleras också att den incheckade sidan i `tools/editor_dist/` är byggd från den senaste källkoden.

Sparfilernas format (`ritningar.json`, `start.json`, `broar.json` med flera) står på ett ställe, i
`scripts/sparfiler.py`. Servern vägrar en sparning som inte stämmer med det, och editorns typer
(`editor/src/lib/sparfiler.ts`) skrivs därifrån. Ändras ett format: ändra modellen i `sparfiler.py`, kör
`python scripts/sparfiler.py --ts` och sedan `npm run check`, som visar var editorn behöver ändras.
`python scripts/sparfiler.py --kontrollera` kontrollerar filerna som redan finns för kartorna.

### Bygga i spelet i stället för i GIANTS Editor

Placera byggnader och objekt i spelets byggläge, kopiera sparfilen till
servern och för in dem i kartan:

```bash
scp -r "$env:USERPROFILE\Documents\My Games\FarmingSimulator2025\savegame1" root@ClaudeVM:~/FS_sweden_map/data/tysslinge/   # från Windows
python scripts/import_savegame.py --map tysslinge data/tysslinge/savegame1
python scripts/build_map.py --map tysslinge
```

Placeringarna sparas i `maps/<namn>/placeringar.json` och följer med i varje
ombyggnad. Objekt från andra moddar blir beroenden i kartans `modDesc.xml`.

Startgårdens maskiner väljs på samma sätt: köp dem i ett testspel, ställ dem på gården,
spara och kör `import_savegame.py --fordon` med samma sparfil. Gårdens ägda maskiner
(inte leasade) sparas i `maps/<namn>/fordon.xml`, ersätter den förra listan och blir
kartans `vehicles.xml`, som spelet läser vid nytt spel som Ny lantbrukare.

Det här finns till GIANTS Editor:

- `build/<namn>/data/dem.png`: höjdkarta i FS25-format, med värdena i
  `build/<namn>/heightmap.json`.

Exempel på inställningar i MapToPlay: spelbar yta = kartstorleken, total
yta = dubbla kartstorleken, rotation 0, output size = kartstorleken.

## Steg i kedjan

`scripts/pipeline.py` kör stegen i ordning. Med `--only` och `--from` väljer
du vilka steg som körs.

| Steg | Skript | Resultat |
|---|---|---|
| osm | `fetch_osm.py` | `data/<namn>/raw/osm.json` |
| analys | `analyze_area.py` | `maps/<namn>/area_stats.json` och `area_features.geojson` |
| valjare | `build_area_picker.py` | `maps/<namn>/omradesval.html` |
| falt | `fetch_fields.py` | `data/<namn>/raw/jbv_skiften.geojson` och `jbv_block.geojson` |
| osmfil | `make_osm_fields.py` | `build/<namn>/<namn>_faltskiften.osm` |
| hojd | `fetch_heightmap.py` | `data/<namn>/lm/hojd/dtm_area.tif` |
| hojd_total | `fetch_heightmap.py --total` | `data/<namn>/lm/hojd/dtm_total.tif` |
| dem | `make_heightmap.py` | `build/<namn>/data/dem.png` |
| marktacke | `fetch_landcover.py --produkt marktacke` | `data/<namn>/lm/vektor/marktacke_<kommun>/` |
| trad | `laser_trees.py` | `data/<namn>/lm/laser/krontak.tif` och `data/<namn>/lm/trad.json` |
| karta | `build_map.py` | `build/<namn>/<mod_name>.zip`, färdig FS25-modd |
| kontroll | `kontrollkarta.py` | `build/<namn>/kontrollkarta/index.html` |
| ortofoto | `fetch_orthophoto.py` (med `--ortofoto`) | `data/<namn>/lm/ortofoto/ortofoto.tif` |

Alla skript tar `--map <namn>`. Finns bara en karta används den
automatiskt. Det går också att sätta miljövariabeln `FS_MAP`.

## Arbetsgång för en karta

| Fas | Vad | Var det görs |
|---|---|---|
| 1 | Välj område och storlek | `maps/<namn>/omradesval.html`, `maps/<namn>/area.json` |
| 2 | Hämta data | `scripts/pipeline.py` |
| 3 | Gör om datan till FS25-format | `scripts/pipeline.py` |
| 4 | Generera grundkarta och öppna den i GIANTS Editor 10 | MapToPlay och GIANTS Editor på Windows |
| 5 | Bygg ut: terrängtexturer, fält, vägar, gårdar, skog, vatten, svenska detaljer | GIANTS Editor |
| 6 | Gör kartan spelbar: gårdar, spannmålsmottagning, försäljningsställen, PDA-karta | GIANTS Editor och XML |
| 7 | Testa i spelet, paketera som mod | FS25 |

Mer om varje fas finns i [docs/arbetsgang.md](docs/arbetsgang.md).
Datakällorna beskrivs i [docs/datakallor.md](docs/datakallor.md), och
[docs/installation.md](docs/installation.md) beskriver hur arbetet delas
mellan Debian-servern (skript och data) och Windows-datorn (FS25 och
GIANTS Editor).

## Struktur

```
maps/<namn>/            karta: area.json, områdesväljare, statistik (checkas in)
scripts/                hämtning och bearbetning, gemensamt för alla kartor
tools/                  områdesväljaren, byggeditorns byggda sida (editor_dist/) och exportskripten
editor/                 byggeditorns källkod (Svelte och TypeScript)
tests/                  tester, tests/e2e/ testserver och webbläsartest för byggeditorn
docs/                   arbetsgång, datakällor, installation, licenser
data/<namn>/            rådata per karta (checkas inte in)
build/<namn>/           färdiga filer per karta (checkas inte in)
```

## Installation

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
```

Eller med Docker, där byggeditorn, skripten och avkodaren för modellfilerna följer med
(se `docs/installation.md`):

```bash
docker compose build
docker compose up -d                                          # byggeditorn på port 8080
docker compose run --rm editor python scripts/build_map.py --map tysslinge
```

## Licenser för data

- OpenStreetMap: © OpenStreetMap-bidragsgivare, ODbL.
- Lantmäteriet: CC BY 4.0. Ortofoto har extra villkor om personuppgifter.
- Jordbruksverket: öppna data.

En färdig källförteckning till modden och villkoren för ortofoto finns i
[docs/kallor_och_licenser.md](docs/kallor_och_licenser.md).
Färdiga texter för ansökningar på Geotorget, och status för varje produkt,
finns i [docs/geotorget_ansokningar.md](docs/geotorget_ansokningar.md).
