# Byggeditorn

Byggeditorn är en webbsida som körs på servern och öppnas från Windows-datorn. Där sätter man
moddbyggnader på de verkliga byggnaderna, ritar mark, vägar, vatten och träd, väljer startgård och
spannmålsmottagning, ändrar fält och flyttar maskiner. Allt sparas som JSON-filer i `maps/<namn>/`, och
`build_map.py` lägger det ovanpå kartdatan vid nästa bygge (knappen **Bygg kartan**). Därefter kan
kartan laddas ner och provas i spelet.

## Starta

```bash
python scripts/byggeditor.py                     # öppna http://ClaudeVM:8080 i webbläsaren
python scripts/byggeditor.py --map tysslinge     # samma, men kartan förbereds direkt vid start
```

Moddarna och spelets filer laddas upp i editorn, under **Filer** (se nedan).

Med Docker körs editorn med `docker compose up -d` (se [installation.md](installation.md)). `--host` väljer
nätverkskort, standard är alla, så att Windows-datorn når servern.

Editorn har ingen inloggning. Den stoppar sparningar och andra ändringar som kommer från en annan webbsida
i webbläsaren, men den som själv når porten kan ändra filerna, starta byggen och använda Claude på din
API-nyckel. Släpp därför inte fram porten utanför hemnätet.

## Kartor, Ny karta och guiden

Startsidan (`/`) listar kartorna i `maps/` med storlek, län, hur långt de har kommit (Ny, Område valt,
Data hämtad, Byggd), senaste bygget och vilka källor som saknas. **Öppna** går till editorn för kartan,
`/k/<namn>/`, och **Förbered** till guiden, `/k/<namn>/forbered`. Varje karta har sin adress, så två flikar
kan ha olika kartor öppna. Servern håller högst två kartor förberedda i minnet. En tredje gör att den som
användes längst sedan släpps (inte medan den byggs), och den förbereds igen nästa gång den öppnas.

**Ny karta** söker en ort (Nominatim, via servern) eller tar en punkt där du klickar i kartan. Kartbilden är
OpenStreetMaps och hämtas av webbläsaren. Namnet föreslås ur titeln. Servern skriver `area.json` som
`new_map.py` gör, med länet (`lan`) slaget ur mittpunkten, och hämtar OSM, statistiken och
områdesväljaren (`pipeline.py`-stegen `osm`, `analys` och `valjare`). Sedan öppnas guiden.

Guiden har tre steg (`scripts/kartor.py`):

1. **Område**: områdesväljaren i en ram. **Använd området** och sedan **Spara området** skriver mittpunkten
   och storleken till `area.json` och gör om statistiken och väljaren, och OSM om rutan når utanför utdraget.
2. **Data**: Lantmäteriets konto, Topografi 10 för länet (uppladdad, eller en zip-fil i `data/topografi10/`
   som packas upp med **Packa upp**), fastighetsgränserna (uppladdade, eller hämtade ur kommunernas
   webbkartor med `fetch_fastigheter.py`) och rutan för ortofoto. Kontot
   tas från `LM_USER` och `LM_PASSWORD` i serverns miljö. Finns de inte där skrivs kontot in i guiden, och då
   hålls det bara i serverns minne tills editorn startas om. Det skrivs aldrig till disk, och lösenordet
   skickas aldrig tillbaka till webbläsaren.
3. **Hämta och bygg**: stegen `falt`, `hojd`, `marktacke`, `trad`, `ortofoto` (om rutan är vald), `karta`
   och `kontroll` ur `pipeline.py`, ett i taget, med status och logg. Ett fel stoppar resten, och utan
   Lantmäteriets konto hoppas deras steg över. Ett steg som faller visar orsaken (stegets sista rad i
   loggen). Faller kartan och höjdmodellen finns går den ändå att öppna i editorn, så att till exempel
   startgården kan väljas i Start-läget och kartan byggas med **Bygg kartan** där. Data som hämtades före
   en ändring av området visas som inaktuell och hämtas om. Sedan finns länkar till kontrollkartan och
   till editorn.

En karta kan inte byggas medan guiden hämtar dess data, och tvärtom. MapToPlay-stegen (`osmfil`,
`hojd_total`, `dem`) körs bara från `pipeline.py`.

Kartans titel i verktygsfältet är kartväljaren: de andra kartorna, **Förbered datan igen** (guiden) och
startsidan. En karta tas bort från startsidan med papperskorgen, och namnet måste skrivas in först. Då tas
`maps/<namn>/`, `data/<namn>/` och `build/<namn>/` bort. Det går inte att ångra.

## Översikt

Överst väljer du läge (Byggnader, Mark, Vägar och vatten, Träd, Start, Maskiner, Fält, Detaljer, Klimat, eller
<kbd>1</kbd>–<kbd>9</kbd>) och under det lägets verktyg, med kortkommandon (<kbd>?</kbd> visar alla).
Till vänster tänds och släcks lagren, till höger ändras det du valt. Statusraden visar
koordinaterna, förhandsvisningen och bygget. Ljust och mörkt läge följer datorn eller
väljs med solen/månen.

**Bygg kartan** kör `build_map.py`, och bygget visas i statusraden. När det är klart laddas kartan ner
med knappen bredvid: den visar zip-filen och moddarna kartan beror på, och en PowerShell-rad som hämtar
kartan direkt till spelets mods-mapp.

## Filer

Knappen **Filer** tar filer från Windows-datorn till servern, i stället för scp och ssh. Dra in zip-filerna
var som helst i editorn, eller i panelen, så känner servern igen vad varje fil är, lägger den där skripten
letar och gör om katalogerna (`scripts/uppladdning.py`). När det är klart läser editorn in den nya
katalogen, och nya moddbyggnader och maskiner går att välja direkt. Kartan får dem vid nästa bygge.

| Fil | Känns igen på | Hamnar i | Sedan |
|---|---|---|---|
| Modd | `modDesc.xml` överst, eller prefab-paketet med granar | `data/mods/` | moddkatalogen och maskinkatalogen |
| Spelets byggnader | `byggnader_export.ps1` | `data/byggnader/` | moddkatalogen |
| Spelets maskiner | `fordon_export.ps1` | `data/fordon/` | maskinkatalogen |
| Spelets texturer och modeller | `spel_export.ps1` | `data/spel/`, `build/speltexturer/` | `speltexturer.py` |
| Sparfil | `placeables.xml` och `vehicles.xml` | `data/<namn>/savegame_uppladdad/` | `import_savegame.py` |
| Topografi 10 | `<tema>_ln<NN>.gpkg`, ensam, i en zip-fil eller i en zip per tema och län i en zip-fil | `data/topografi10/ln<NN>/` | inget, läses vid nästa bygge |
| Fastighetsgränser | GeoJSON med polygoner | `data/<namn>/fastigheter.geojson` | inget, läses vid nästa bygge |

En modd med samma namn som en som redan finns ersätter den, så en ny version laddas upp på samma sätt.
Webbläsarens tillägg för dubbletter, som i `FS25_Lada (1).zip`, tas bort, eftersom spelet bara läser moddar
vars namn har bokstäver, siffror och understreck. En zip-fil där `modDesc.xml` ligger i en mapp vägras med
en förklaring, eftersom spelet inte heller läser den. Panelen listar moddarna på servern, vilka av dem kartan
använder och vilka kartan använder men som saknas på servern. En modd tas bort med papperskorgen.

**Sparfilen** väljs som mapp (`Dokument\My Games\FarmingSimulator2025\savegameN`). Bara `placeables.xml`
och `vehicles.xml` skickas. Byggnaderna och objekten läggs till i `placeringar.json`, och med rutan
**Maskiner** ersätter gårdens maskiner startgårdens (se [arbetsgang.md](arbetsgang.md), fas 6).

**Spelets filer** exporteras på Windows-datorn. Panelen visar en PowerShell-rad per exportskript som hämtar
skriptet från editorn (`/verktyg/<skript>.ps1`) och kör det med `-Server`, så att zip-filen laddas upp
direkt. Repot behöver därmed inte finnas på Windows-datorn. Utan `-Server` hamnar zip-filen i Hämtade filer,
och då dras den in i editorn.

Moddarna och spelets filer är gemensamma för alla kartor. Sparfiler och fastighetsgränser hör till en karta
och tas bara emot från kartans editor eller guide (exportskripten laddar upp utan karta). Uppladdningen och
katalogerna väntar på ett pågående bygge, och tvärtom. Skydden är desamma som för
sparningarna: en uppladdning från en annan webbsida stoppas, men den som når porten kan ladda upp filer.

## Byggnader

Klicka på en verklig byggnad (Topografi 10), välj en moddbyggnad, dra och vrid
den. Placeringarna sparas i `maps/<namn>/byggnader.json` och blir byggnader i
kartan när `build_map.py` körs. Moddarna blir beroenden.

**Lasso** fyller ett helt område: varje kontur utan byggnad inne i slingan får den moddbyggnad som passar
bäst i storlek, bland dem som filtret visar. **Placera fritt** sätter ut moddbyggnader var som helst, till
exempel på gårdsplanen.

Spelets egna byggnader (försäljningsställen, produktioner, silor med mera) kommer med i katalogen om du kör
`tools/byggnader_export.ps1` på Windows-datorn (raden finns under **Filer**). Exporten tar bara
med XML-filer, butiksbilder och mapEU:s butikslista. I editorn ligger de under **Spelet** i moddlistan, med
kategorierna `sellingPoints` och `productionPoints`, och blir inga beroenden. Byggnader som hör till spelets andra
kartor (mapUS med flera) tas bara med om de står i mapEU:s butik, eftersom kartan bara laddar den.

En **miljöbyggnad** blir en fast modell i kartan, utan funktion i spelet. Den kan skalas, och dess material
kan få egna färger. Färgvalet visar hur stor del av huset varje material täcker. Modellen kopieras in i kartans
zip-fil, så modden blir inget beroende och behövs inte hos den som spelar. Tas krysset bort blir byggnaden en
vanlig byggnad igen, och modden ett beroende. Går en miljöbyggnad ur en modd inte att lägga in (modden saknas i
`data/mods`, eller modellen pekar inte ut någon i3d-fil) stoppas bygget med orsaken för varje byggnad, i stället
för att modden blir ett beroende. Byggets logg listar också varje modd som kartan kräver och vad som kräver den.

Objekten från sparfilen (`placeringar.json`, se [arbetsgang.md](arbetsgang.md)) syns som grå rutor. De kan inte
flyttas i editorn, men tas bort vid nästa bygge om du väljer dem och trycker **Ta bort vid nästa bygge** (eller
<kbd>Delete</kbd>). Valen sparas i `maps/<namn>/placeringar_bort.json`.

Editorn **varnar** för byggnader som står på vägar, vid diken, i vatten, utanför kartan eller ovanpå varandra, och
för maskiner i vatten eller utanför kartan: röda streckade ringar i kartan och en lista under Byggnader och
Maskiner. Vägarna och vattnet kommer från senaste bygget med dina ritade vägar och vatten, och före första bygget
från kartdatan. Byggnader på en gårdsväg eller infart kan vara rätt, eftersom de vägarna ofta går fram till husen.

## Mark

Läget **Mark** ritar ytor (gräs, åker, gårdsplan, asfaltyta, skog, tomt, sudda
vägar, inga träd), punkt för punkt eller med **penseln**: måla med musen och vald
radie, så slås draget ihop med ytor av samma typ. Med <kbd>Shift</kbd> suddar penseln.
En vald yta flyttas hel när du drar i den (eller med piltangenterna).

Fälten från senaste bygget (orange) och tomterna och gårdsplanerna från datan
(streckade) går att **ta över**: klicka på dem, så blir de ritade ytor med hörn som går
att dra. Ett övertaget fält behåller sin gröda och sitt block, och bygget använder din
kontur i stället för skiftets. En tomt kan byta typ, till exempel till gräs. Tar du bort
den ritade ytan kommer originalet tillbaka. Tomterna blir gräsmatta med grus närmast
husen. En **åkerholme** ritad i en åker stansar ett hål i fältet, även i ett övertaget fält.

Under **Kanter** ställs gräskanten runt åkrarna, gräset mellan väg och åker och
vägrenens bredd för hela kartan (`maps/<namn>/kanter.json`). Under **Gräset** väljs gräsets
höjd i spelet: klippt (bara marken), kort, mellan, högt eller högt med hundkex, vallmo och tistel.
Standard är kort gräs på öppen mark och klippta tomter. Närmast vägen är gräset slaget, längre ut
mot åkern högt med örter, och längs åkerkanterna likaså. Bredderna ställs in för hela kartan, och
yttypen **gräshöjd** ändrar bara gräset på en plats (till exempel högt längs ett dike). 3D-vyn
visar samma höjder.

Under **Höjdkartan** väljs avståndet mellan höjdkartans punkter för hela kartan, 2 m (som spelets
egna kartor) eller 1 m (`hojd_m_per_punkt` i `kanter.json`). Med 1 m följer markens form diken och
vägkanter med hälften så stora trianglar. Höjdkartan blir då 4097 × 4097 punkter för en 4 km-karta,
lika många som en 8 km-karta med 2 m, och bygget och förhandsvisningen tar längre tid. Inställningen
gäller först när kartan byggts om: tidsknappen i statusraden visar höjdkartans avstånd i underlaget
och "bygg om" så länge det skiljer sig från inställningen. Prova 1 m med en ny sparfil, och välj 2 m
igen om kartan inte fungerar i spelet.

### Höjder

Varje yta kan få en egen **höjd** i terrängen: en **kulle** som är högst mitt i ytan
(till exempel en åkerholme), **höj eller sänk** hela ytan, eller **plana** den till medelhöjden.
Ändringen tonas in innanför ytans kant, så att marken runt omkring ligger kvar. Yttypen **höjd**
ändrar bara terrängen, inte marken eller fälten.

Med **höjdpenseln** (<kbd>H</kbd>) höjer du marken längs ett drag med musen, och med <kbd>Shift</kbd> sänker du den.
Bredd (2–100 m) och höjd per drag (0,25–5 m) ställs in till höger. Marken ändras mest mitt på draget och mjukt ut
mot kanterna, flera drag på samma ställe läggs på varandra, och ett klick utan att dra gör en rund kulle eller grop.
Varje drag sparas i `ritningar.json` och går att välja, flytta, ändra (bredd och höjd, upp till ±30 m) och ta bort.

Med **klonpenseln** (<kbd>K</kbd>) kopierar du markhöjd från ett ställe till ett annat: <kbd>Alt</kbd>+klicka där
höjden ska tas ifrån, och dra sedan där den ska hamna. Källan följer draget på samma avstånd (en streckad ring visar
var), och avståndet gäller också nästa drag tills du väljer en ny källa. Målet får källans höjd i meter, fullt mitt
på draget och mjukt ut mot kanterna, och med lägre styrka blandas källan med marken som finns. Klonerna sparas som
höjddragen och går att välja, flytta (källan följer med), ändra och ta bort.

Förhandsvisningen och 3D-vyn visar den nya höjden en stund efter ändringen.

## Vägar och vatten

Läget **Vägar & vatten** ritar vägar efter profil (riksväg, småväg, grusväg,
brukningsväg, gårdsväg, skogsbilväg) och vatten (å, bäck, dike som linjer, sjö och damm som
ytor). Allt går att ändra i efterhand: dra styrpunkterna, lägg till punkter med de
små mittpunkterna, ta bort med högerklick, dela en väg vid en punkt. Per väg väljs
ytskikt, bredd, kurvor (raka till mjuka), vägren (grus eller gräs), diken (bredd och
djup) och vägbank, där bygget jämnar ut terrängen längs vägen med en slänt ut mot
den verkliga terrängen. Ytskiktet är ett av spelets marklager: asfaltväg, sprucken asfalt, dammig asfalt, mörk
asfalt (med löv och kvistar), grusväg, fint grus, jordgrus, grus med gräs eller grus med mossa. Sorterna utöver
asfaltväg och grusväg visas med spelets texturer i 3D-vyn först när `spel_export.ps1` har körts igen, innan dess
med en egen färg. Vägarnas ändar fäster mot andra vägar inom 3 m. Åar och
bäckar får egen bredd och eget djup, sjöar och dammar eget djup. Ritningarna sparas i
`maps/<namn>/ritningar.json` (se `scripts/drawings.py`).

Ett dike kan vara **utan vatten** (rutan Utan vatten, under Nytt vatten när typen är dike, på det valda diket
och under Diken för en väg). Ett torrt dike grävs som ett vattendike, med samma bredd och djup, men får ingen
vattenremsa och ingen kaveldun, så att det blir gräs i botten. Där en väg korsar ligger trumman kvar, utan vatten
i röret. Ett dike från Topografi 10 görs torrt genom att du tar över det och kryssar i rutan. I kartan visas torra
diken streckade i gräsbrunt i stället för blått.

Vägarna och vattnet från datan visas efter första bygget (`build/<namn>/vagar.json` och `vatten.json`).
Klicka på en väg eller ett vatten för att **ta över** den som en ritad kopia att ändra, eller ta bort den
helt. Tar du bort kopian kommer originalet tillbaka. En ritad väg ersätter också datans vägar som ligger på
samma ställe.

Vägarna är hela mellan korsningarna: Topografi 10 och OSM delar en väg i många bitar, också där vägens
uppgifter ändras, och bygget slår ihop bitar av samma klass där bara två bitar möts (`drawings.merge_roads`).
Bitar du redan har tagit över eller tagit bort ligger kvar som de var. Därmed tar en övertagen väg hela
sträckan mellan två korsningar, och den kan delas vid en punkt.

Verktyget **Slå ihop** (<kbd>J</kbd>) slår ihop två vägar eller två vattendrag, ritade eller från datan:
klicka på den första och sedan på den andra. De ändar som ligger närmast varandra fogas ihop, och ett glapp (högst
200 m) blir en rak bit. Resultatet blir en ritad väg eller ett ritat vattendrag med den förstas inställningar, som
ersätter alla original ("ersatter" och "ersatter_fler" i `ritningar.json`). Tar du bort det kommer originalen tillbaka.

### Broar och trummor

Där en väg korsar ett vattendrag eller en vattenyta lägger bygget en bro: vattnet och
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

## Träd

Läget **Träd** sätter ut träd av vald art och storlek, och enskilda träd går att vrida. Där ritas också
**trädrader** (en sida eller allé på båda sidor) och **planteringar** som fyller en yta, med avstånd,
oregelbundenhet och blandad ålder. Samma inställningar ger samma träd i editorn och i bygget. Granarna
finns om prefab-paketet ligger i `data/mods` (se [arbetsgang.md](arbetsgang.md)).

### Fri höjd under kronan

Spelets stora lövträd har grenverket nära marken, så i en allé fastnar maskinerna i grenarna. **Fri höjd under
kronan** (i panelen, för valt träd, vald trädrad eller plantering, och som förval för nya) lyfter kronan till
2–8 m, i steg om 0,5 m. Knappen **4,5 m (allé)** ger det vanliga måttet för allé- och gårdsträd. Panelen visar
var grenverket börjar för vald art och storlek, och listan under varnar för trädrader och träd vars krona når in
över en väg med lägre fri höjd än 4,5 m.

Bygget gör då en egen kopia av trädet i `maps/trees/kronlyft/<storlek>_f<höjd i dm>.i3d`
(`scripts/tradkrona.py`): stammen förlängs, kronan flyttas upp och behåller sin form, och kollisionen är bara en
cylinder runt stammen. Trädet blir ett **prydnadsträd** som inte går att fälla. 3D-vyn visar samma modell.
Granarna ur prefab-paketet lyfts inte.

I spelets lövträd sitter kollisionen på stammens nät (formtyp 4), som också har de grova grenarna. Det är där
maskinerna fastnar. Kvistar och löv (`LOD0Attachments`, formtyp 5) har ingen kollision, men de har generic-data
per hörn (lövets gren, troligen för vinden), och den följer med i kopian. Formerna har också tangenter för
barkens och lövens normalkartor. Kopian skriver dem som GIANTS exportör gör: flaggan `tangent="true"`, och spelet
räknar fram dem. Stammens radie mäts på stammens nät mellan 0,5 och 1,5 m, så att löv och skott nära marken inte
gör kollisionscylindern bredare än stammen. Lägsta gren i
storlek 4: ek 2,6 m, lind 1,4 m, asp 2,4 m och alm 5,3 m. Almen behöver alltså inget lyft, och bygget behåller
då spelets träd.

- `python scripts/tradkrona.py --info oak_stage04` skriver ut trädets noder, LOD-nivåer, kollision, formerna med
  typ, hörndata (tangenter, generic-data, fästen) och uppmätta mått (stamradie, lägsta gren). `--mat` mäter alla
  svenska träd i förväg, så att editorn visar måtten direkt. Saknas en arts filer, hämtar
  `tools/spel_export.ps1` dem (alla svenska arter utom granarna ur prefab-paketet). Kör `--info` om ett lyft träd ser fel ut i spelet.
- Om trädets shader inte klarar det omskrivna nätet (fel färg eller vind i kronan), bygg med
  `KRONLYFT_LAGE=strack`. Då behålls spelets egna former, trädet sträcks i höjdled (högst 1,5 gånger) och
  kollisionen är fortfarande bara stammen. Det räcker inte hela vägen: linden får då 2,0 m fri höjd och eken 3,9 m.

## Start

Läget **Start** väljer var startgården står (en gul gårdsplan som går att dra, med valfri
bredd, längd och vridning, med eller utan spelets gårdshus, maskinhall och silo) och vilka
fält du äger från start (klicka på fälten från senaste bygget).

Utan val här letar bygget själv: en gårdsplan nära startpunkten, annars en ledig ruta på 100 × 100 m inom
800 m från den, helst utanför skogen. Finns ingen sådan ruta får gården stå i skog (träden runt den tas
bort), och i sista hand på närmaste lediga plats på kartan. Bygget skriver då ut var den hamnade. Fält,
vägar och vatten är alltid spärrade.

Här väljer du också var spannmålsmottagningen står: bygget väljer en plats intill en länsväg (streckad lila ruta),
du placerar den själv (verktyget **Spannmålsmottagning**, <kbd>M</kbd>, eller dra den streckade rutan) och vrider den
med <kbd>Q</kbd>/<kbd>E</kbd>, eller så blir det ingen, till exempel om du sätter ut egna försäljningsställen. Spelets
mottagning (`grainMill.xml`) är bara säljfunktionen: en osynlig lossningsyta, en markör och en väg för hjälparna,
ingen byggnad. Under **Byggnader vid mottagningen** lägger du därför till silor eller andra byggnader ur katalogen.
De står på den planade ytan, följer med när mottagningen flyttas eller vrids, och kan dras och vridas för sig
(`start.json` `mottagning_byggnader`). Finns spelets `grainMill.i3d` i `data/spel` visar en orange ring var man
lossar. Ytan runt mottagningen, som planas och blir grus, är 110 × 110 m om du inte väljer annan bredd och längd.
Editorn varnar om en byggnad vid mottagningen sticker ut ur ytan.

Valen sparas i `maps/<namn>/start.json`. Utan val väljer bygget själv.

## Fält

Läget **Fält** visar fälten från senaste bygget, färgade efter gröda, med markområdets storlek och pris. Klicka på
ett fält och välj gröda (vete, korn, havre, raps, gräs eller plöjt). **Dela fält** (<kbd>D</kbd>) ritar en linje tvärs
över fältet: det blir en ren på 3 m och varje del ett eget fält och markområde. **Slå ihop** (<kbd>H</kbd>) slår ihop
det valda fältet med grannfältet du klickar på. Ligger en väg eller ett dike emellan skriver bygget en varning och
låter dem vara. Ändringarna sparas i `maps/<namn>/faltandringar.json` och görs av bygget (se
`scripts/faltandringar.py`), så de syns i förhandsvisningen och 3D-vyn först efter nästa bygge. Bakgrunden
**Markområden** visar markområdena från senaste bygget.

## Maskiner

Läget **Maskiner** visar startgårdens maskiner (från `import_savegame.py --fordon`, se
[arbetsgang.md](arbetsgang.md)). Dra en maskin för att flytta den, med påkopplade redskap, och vrid med
<kbd>Q</kbd>/<kbd>E</kbd>. Bygget sätter den på marken där den hamnar. Nya maskiner väljs ur en katalog: kör
`tools/fordon_export.ps1` på Windows-datorn (spelets maskinfiler och butiksbilder i en zip, raden finns under
**Filer**). Moddarnas maskiner i `data/mods` kommer också med. Ändringarna sparas i `maps/<namn>/fordon_andringar.json`.

## Detaljer

Läget **Detaljer** sätter ut staket och dekorationer: flaggstänger, bänkar, brevlådor, skyltar, vedtravar och annat
som ger liv åt gården. Modellerna väljs i samma katalog som byggnaderna, alltså moddarnas byggnader och spelets
egna om `byggnader_export.ps1` har körts. Sök till exempel på *fence*, *gate*, *flag*, *bench* eller *decoration*.

**Staket** (<kbd>S</kbd>) öppnar katalogen för sektionen. Klicka sedan punkt för punkt längs staketet, och
dubbelklicka eller tryck <kbd>Enter</kbd> för att avsluta. Varje rak bit mellan två punkter delas i så många
sektioner som får plats, och sektionerna sträcks eller krymps lite så att de möts i skarvarna. Sektionens längsta
vågräta sida läggs längs linjen. Till höger väljs:

- **Del**: många staketmoddar har stolpar, sektioner och grindar i samma modellfil. Listan visar modellens delar
  (noderna i i3d-filen), och den valda delen läggs ut ensam. Siffran efter namnet är antalet former i delen.
- **Stolpe**: en modell (eller en del av samma modell, **Ur samma**) som står i varje skarv och i ändarna.
- **Sektion var**: avståndet mellan skarvarna, som standard sektionens egen längd. Utan krysset för att sträcka
  står sektionerna i sin egen längd, med glapp eller överlapp.
- **Luta med marken**: sektionen följer marken mellan sina ändar, annars står den vågrätt.
- **Höjd**, **Lyft** och **Vänd** (ett halvt varv, om framsidan ska åt andra hållet).

**Dekoration** (<kbd>D</kbd>) öppnar katalogen och sätter sedan ut modellen där du klickar, en gång för varje
klick tills du trycker <kbd>Esc</kbd>. En dekoration dras för att flyttas, vrids med <kbd>Q</kbd>/<kbd>E</kbd> och
kan skalas, göras högre och lyftas. Även en dekoration kan vara en del ur en modell.

Staket och dekorationer blir fasta modeller i kartans i3d, som miljöbyggnaderna (`scripts/detaljer.py`): modden
kopieras in i kartan och blir inget beroende, och modellen har ingen funktion i spelet. En grind går alltså inte att
öppna, och en lykta tänds inte på kvällen. Behövs funktionen sätts föremålet ut med **Placera fritt** under
Byggnader i stället. En vald del blir en egen kopia av modellfilen med bara den delen. Är delen ur spelets egen
modell pekar kopian på spelets texturer och former (`$data/...`). Måtten läses ur modellen när den väljs och sparas
i ritningen (`maps/<namn>/ritningar.json`), så att 2D-kartan, 3D-vyn och bygget lägger ut den likadant.

## Klimat

Läget **Klimat** (<kbd>9</kbd>) bestämmer kartans väder: temperaturer, väder och dimma per årstid, och solens
latitud. I mitten finns en tabell med en kolumn per årstid och en rad per inställning: du skriver värdet direkt i
rutan. Ändrade rutor markeras, ↺ i rutan tar tillbaka standardvärdet och **hela årstiden** under årstidens namn tar
bort alla ändringar för den. Under varje ruta står spelets värde i grått. Panelen till höger har station, grund och
latitud. Bygget gör en egen `environment.xml` till kartan (`scripts/klimat.py`) och `map.xml` pekar på den. Utan den
använder kartan spelets amerikanska klimat (Riverbend Springs).

- **SMHI:** värdena börjar som SMHI:s för stationen närmast kartans mitt, normalperioden 1991–2020 (eller de senaste
  30 åren om stationen är yngre). Lägst och högst är spannet som 9 av 10 dygn håller sig inom. Andelen dagar med
  regn och snö kommer från dygnets nederbörd (minst 1 mm, snö när dygnets medeltemperatur är under 1 °C). Stationen
  går att byta i panelen. SMHI:s filer hämtas en gång och sparas i `data/klimat/`.
- **Grund:** en av spelets kartor (Europa, USA eller Asien). Filen kopieras och får våra värden, och resten (vind,
  moln, regnets och snöns utseende, hur länge vädret håller i sig) är som i spelets. Spelets tre kartor har samma
  väder (vikter, temperaturer, dimma och latitud 40,6°), de skiljer sig i ljus och himmel.
- **Temperatur:** årstidens variationer i grunden (soligt, mulet, regn) skalas om till ditt spann, så att skillnaden
  mellan dem finns kvar.
- **Väder:** procent av dagarna för sol, moln, regn, snö, hagel och tromb. Torra dagar delas mellan sol och moln som
  i grunden. Hagel och tromber har ingen SMHI-statistik: som standard 1 % hagel på våren och sommaren och inga tromber
  (vikt 0, de kommer aldrig). Behövs en vädertyp som grunden inte har den årstiden, till exempel regn på vintern
  eller snö på våren, kopieras den från en annan årstid och får egna temperaturer: snö högst 2 °C, regn lägst 1 °C.
- **Dimma:** markdimmans och höjddimmans täthet (`groundLevelDensity` min och max i `fog/groundFog` och
  `fog/heightFog`), 0 ingen dimma och 1 mycket tät. Raden **Tätast** visar markdimmans högsta täthet per årstid
  (i spelets kartor 0,25 på våren och hösten och 0,05 på sommaren och vintern). Ändras den skalas markdimman och
  höjddimman med samma faktor, som sparas i `klimat.json` (`dimma`). 0 ger ingen dimma. Dimdelarna finns alltid kvar. Spelet har ingen egen sannolikhet för dimma, men väljer tätheten varje dag mellan ett lägsta och ett
  högsta värde. **Hur ofta** sätter markdimmans lägsta täthet som andel av den högsta: nära 0 ger många dagar nästan
  utan dimma, 100 % ger lika tät dimma varje dag. I spelets kartor är det 20 %. Hur spelet väljer mellan dem är inte
  dokumenterat, så det behöver provas i spelet.
- **Latitud:** solens höjd och skuggornas längd. Den ändrar inte temperaturerna.

Det du ändrar sparas per årstid i `maps/<namn>/klimat.json`, ovanpå SMHI:s värden. Årstidernas månader går inte att ändra (våren är mars–maj och så vidare).

Spelets klimatfiler kommer med `tools/spel_export.ps1`. Finns de inte behåller bygget det amerikanska klimatet och
säger det i loggen. `python scripts/klimat.py --info` visar vad spelets filer innehåller per årstid, och
`python scripts/klimat.py --smhi` visar SMHI:s värden för kartan. Formatet för environment.xml är inte dokumenterat
av GIANTS. Dimman och latituden letas upp efter namn i filen, och bygget skriver i loggen om något inte hittades.

## Förhandsvisning och 3D

Bakgrunden **Förhandsvisning** räknar servern om marklagren, fälten, vägbankarna och vattnet med dina
ritningar en halv sekund efter varje ändring, med samma kod som bygget (`scripts/forhandsvisning.py`,
ungefär 0,3 s för en 1 km-karta och 1 s för 4 km). Det kräver ett bygge med den här versionen av
`build_map.py` (underlaget sparas i `build/<namn>/forhandsvisning/`).

**3D** (eller <kbd>Tab</kbd>) visar samma sak i 3D på samma plats, och där går det också att
redigera: alla verktyg fungerar som i kartan, och man klickar och drar direkt på byggnader, träd,
maskiner och punkter (<kbd>Q</kbd>/<kbd>E</kbd> vrider, <kbd>Ctrl</kbd>+<kbd>Z</kbd> ångrar). Styrningen är som i Fusion 360:
vänster musknapp vrider runt punkten mitt i vyn, nedtryckt scrollhjul ändrar höjden (dra uppåt för
högre), höger musknapp flyttar längs marken och hjulet zoomar mot muspekaren. Vykuben uppe till
höger visar riktningen: klicka på en sida (OVAN, N, S, Ö, V), en kant eller ett hörn för den vyn,
dra i den för att vrida, och huset går tillbaka till startvyn. <kbd>Tab</kbd> går tillbaka till kartan.

Spannmålsmottagningen och spelets gårdshus, maskinhall och silo syns i 3D-vyn där bygget sätter dem, som spelets
egna modeller när spelets filer är exporterade och annars som lådor. Fältändringarna, objekten från sparfilen och
varningarna syns bara i 2D-kartan.

### Spelets modeller och texturer i 3D

Byggnaderna i 3D är moddarnas egna modeller och träden närmast kameran spelets egna, med
spelets marktexturer, skuggor och gräs. Modellerna görs om till GLB av `scripts/modeller.py`
första gången de behövs (`build/modeller/`). Det kräver avkodaren för spelets modellformat, ett
eget program under GPL-3 i `tools/i3d_gpl/` som hämtas en gång (se `tools/i3d_gpl/README.md`, i Docker
följer den med):

```bash
git clone https://github.com/nadine-brinkmann/blender-i3d-importer data/verktyg/blender-i3d-importer
git -C data/verktyg/blender-i3d-importer checkout c1526968b64be9a6e7de04f1c16e2d0a12ce9446
python scripts/modeller.py --katalog             # prova alla byggnader i moddkatalogen
```

Spelets marktexturer och trädmodeller hämtas från Windows-datorn med `tools/spel_export.ps1` (raden finns under
**Filer**), som laddar upp zip-filen till editorn. Servern packar upp den med `speltexturer.py`.
Spelets egna byggnader som kartan använder (spannmålsmottagningen, gårdshuset, maskinhallen och silon) och
byggnader ur spelet i katalogen visas som spelets modeller när deras filer finns i `data/spel`. Med byggeditorn igång
hämtar `spel_export.ps1 -Server ClaudeVM:8080` dem, hela byggnadens mapp, och då görs modellerna om direkt.

Moddarnas modeller lånar ofta texturer ur spelet. `modeller.py` listar dem som saknas
(`build/modeller/saknas.txt`), och med byggeditorn igång hämtar exportskriptet listan själv:
`spel_export.ps1 -Server ClaudeVM:8080`. När zip-filen är uppladdad görs modellerna som saknade texturer om
nästa gång de visas. Från kommandoraden gör `python scripts/modeller.py --katalog --om` om alla på en gång. Delar vars textur saknas visas i materialets egen färg, och
modeller där alla delar är dolda (spelet tänder en variant) visas med alla varianter. Byggnadernas
färg kommer ur materialens parametrar (`colorScale`, `colorMat0`) och spelets materialmallar.
`python scripts/modeller.py --material '<modell>'` visar varje materials shader, texturer och
parametrar, om en byggnad ändå får fel färg.

Filerna hamnar i `build/speltexturer/` och `data/spel/` och stannar på dina egna datorer. Utan dem
visas marken i enkla färger och träden som enkla former. Ljuset och gräset är three.js egna, inte
spelets, och grödor visas inte, så helt likt spelet blir det inte.

## Claude

Överst i panelen finns en kommandorad där du skriver på svenska vad som ska göras,
till exempel "allé av ek från vägen till gården", "granskog på 2 ha norr om fält 14" eller "sätt
lador på ekonomibyggnaderna i byn". Claude (via Anthropics API) svarar med
förslag som ritas lila och streckade i kartan, och inget ändras förrän du godkänner dem. Ett
godkännande är ett steg att ångra. **Föreslå byggnader** låter Claude välja moddbyggnad till varje
kontur utan byggnad utifrån ändamål och storlek, med en uppskattad kostnad innan det körs. Trädrader och
planteringar som Claude föreslår kan få fri höjd under kronan, till exempel 4,5 m i en allé längs en väg.

Det kräver paketet `anthropic` i projektets venv (det ingår i `requirements.lock`) och en API-nyckel i
`ANTHROPIC_API_KEY`. Starta `byggeditor.py` i samma venv, annars döljs funktionen. Claude får fälten,
Topografi 10:s byggnader, vägarna och vattnet, moddkatalogen och dina ritningar, men aldrig ortofotot eller
fastighetsbeteckningar (se `scripts/claude_editor.py` och `tests/test_claude_editor.py`).
Varje fråga kostar några cent till någon krona, och kostnaden visas i panelen.

## Ångra, ta bort och sparande

<kbd>Ctrl</kbd>+<kbd>Z</kbd> ångrar och <kbd>Ctrl</kbd>+<kbd>Y</kbd> gör om, i alla lägen (pilarna överst, med vad som
ångras när man håller musen över). Historiken finns bara så länge sidan är öppen. Under en pågående
ritning tar <kbd>Ctrl</kbd>+<kbd>Z</kbd> bort senaste punkten. <kbd>Delete</kbd> tar bort det valda, men inte
<kbd>Backspace</kbd>, som är för lätt att trycka på av misstag.

Allt sparas direkt. Har en fil ändrats i en annan flik eller på en annan dator sedan sidan laddades, sparas inget
mer härifrån och editorn ber dig ladda om, så att ingenting skrivs över. En sparning som inte stämmer med filens
format vägras också, och editorn visar vad som var fel.

| Fil i `maps/<namn>/` | Läge |
|---|---|
| `byggnader.json` | Byggnader |
| `placeringar_bort.json` | Byggnader (objekt från sparfilen som tas bort) |
| `ritningar.json` | Mark, Vägar och vatten, Träd |
| `kanter.json` | Mark (kanter och gräs för hela kartan) |
| `broar.json` | Vägar och vatten (broar och trummor) |
| `start.json` | Start |
| `faltandringar.json` | Fält |
| `fordon_andringar.json` | Maskiner |
| `klimat.json` | Klimat |
| `maps/modellriktning.json` | Byggnader (dörrens sida per modell, gemensam för kartorna) |

Filerna checkas inte in i git. Formatet för varje fil står i `scripts/sparfiler.py`, och
`python scripts/sparfiler.py --kontrollera` kontrollerar filerna som finns.

## Utveckling

Editorn är skriven i Svelte och TypeScript (`editor/`), och den byggda sidan ligger i
`tools/editor_dist/`, så servern behöver inte Node. Ändrar du i `editor/`:

```bash
cd editor && npm install && npm run check && npm test && npm run build
python tests/e2e/mockserver.py 8790 &              # testserver med påhittad data
node tests/e2e/editor_e2e.js http://127.0.0.1:8790 # webbläsartest (Playwright)
```

`npm test` jämför editorns geometri med Python-koden och behöver därför projektets venv aktiv. Under
utveckling skickar `npm run dev` frågorna vidare till en byggeditor som körs (`BYGGEDITOR`, standard
`http://127.0.0.1:8080`). Checka in `tools/editor_dist/` efter `npm run build`: CI kontrollerar att den är
byggd från den senaste källkoden.

Sparfilernas format står på ett ställe, i `scripts/sparfiler.py`. Servern vägrar en sparning som inte stämmer
med det, och editorns typer (`editor/src/lib/sparfiler.ts`) skrivs därifrån. Ändras ett format: ändra modellen i
`sparfiler.py`, kör `python scripts/sparfiler.py --ts` och sedan `npm run check`, som visar var editorn behöver
ändras.
