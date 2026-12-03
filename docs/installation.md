# Installation

Arbetet delas mellan två datorer:

| Dator | Används till |
|---|---|
| **Debian-servern** (utan skrivbord) | Skripten, datan, bygget och byggeditorn. |
| **Windows-datorn** | FS25, webbläsaren med byggeditorn, och exporten av spelets filer till byggeditorn. |

Kartan laddas ner från byggeditorn, som visar en PowerShell-rad som hämtar den direkt till spelets
mods-mapp. Åt andra hållet laddas moddar, spelets filer och sparfiler upp under **Filer** i byggeditorn (se
[byggeditor.md](byggeditor.md#filer)), så scp och ssh behövs bara för att installera och starta servern.

## Debian-servern

### 1. Paket och repo

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git clone https://github.com/dsjodin/FS_sweden_map.git
cd FS_sweden_map
```

### 2. Python-miljö

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
```

`rasterio` levereras med GDAL inbyggt, så inga GDAL-paket från apt behövs.
Python 3.11 (Debian 12) och senare fungerar.

### 2b. Med Docker i stället (valfritt)

Containern har Python med paketen, avkodaren för spelets modellfiler och den byggda
editorn. Ingen venv behövs, och samma miljö kör både byggeditorn och skripten. Kartdata,
spelfiler och moddar ligger kvar i `data/`, `build/` och `maps/` på servern: de monteras
in i containern och hamnar aldrig i avbildningen.

Installera Docker Engine med Compose (version 2.24 eller senare) enligt
[docs.docker.com/engine/install/debian](https://docs.docker.com/engine/install/debian/), och
lägg till din användare i gruppen `docker` (logga ut och in efteråt):

```bash
sudo usermod -aG docker $USER
```

Skapa en `.env` i repot (checkas inte in) med det som ska gälla:

```bash
cat > .env <<'SLUT'
UID=1000
GID=1000
ANTHROPIC_API_KEY=
LM_USER=
LM_PASSWORD=
SLUT
chmod 600 .env
```

`UID` och `GID` är din användares (`id -u` och `id -g`), så att filerna som containern skriver
blir dina. Lämna `ANTHROPIC_API_KEY` tom om Claude inte ska användas. `LM_USER` och `LM_PASSWORD` är
Geotorget-kontot som guiden för en ny karta hämtar Lantmäteriets data med. Lämnas de tomma skrivs kontot in
i guiden i stället, och hålls då bara i minnet tills byggeditorn startas om. Med `KARTA=<namn>` förbereds
den kartan direkt när byggeditorn startar, så att den öppnas snabbare. Med `BIND=<adress>` lyssnar
byggeditorn bara på det nätverkskortet (till exempel serverns adress på hemnätet, eller `127.0.0.1` för
bara servern själv). Utan den lyssnar den på alla.

Byggeditorn har ingen inloggning. Den stoppar sparningar och andra ändringar som kommer från en annan
webbsida i webbläsaren, men den som själv når porten kan ändra filerna, starta byggen och använda
Claude på din API-nyckel. Släpp därför inte fram porten utanför hemnätet. Bygg och starta:

```bash
docker compose build
docker compose up -d                  # byggeditorn på http://ClaudeVM:8080
docker compose logs -f                # vad servern skriver, Ctrl+C slutar titta
```

Kartorna skapas och datan hämtas i byggeditorn (se [arbetsgang.md](arbetsgang.md)). Skripten kan också
köras i samma container. Lantmäteriets inloggning skickas då med från skalet:

```bash
docker compose run --rm editor python scripts/build_map.py --map tysslinge
docker compose run --rm -e LM_USER -e LM_PASSWORD editor python scripts/pipeline.py --map tysslinge
```

Efter `git pull` bygger `docker compose build` om avbildningen med de nya skripten och den nya
editorn. `docker compose down` stoppar byggeditorn.

### 3. Hämta data

Datan hämtas i byggeditorns guide för kartan (steg 4 nedan, och [arbetsgang.md](arbetsgang.md)). Från skalet:

```bash
source .venv/bin/activate

# Lantmäteriets steg kräver Geotorget-kontot. Läs in lösenordet utan att det
# hamnar i skalhistoriken:
export LM_USER=ditt-användarnamn
read -rsp "Lösenord: " LM_PASSWORD && echo && export LM_PASSWORD

# Hela kedjan för en karta (se README för en ny karta):
python scripts/pipeline.py --map tysslinge
```

### 4. Byggeditorn

```bash
python scripts/byggeditor.py     # öppna http://ClaudeVM:8080 från Windows-datorn
```

Startsidan listar kartorna och har **Ny karta**. Lantmäteriets konto tas från `LM_USER` och `LM_PASSWORD` i
miljön när byggeditorn startas, annars skrivs det in i guiden. Moddarna laddas upp i byggeditorn under **Filer**, som också gör katalogen. Ligger moddarna redan i
`data/mods` görs katalogen med `python scripts/mod_katalog.py`.

Se [byggeditor.md](byggeditor.md) för spelets filer i 3D-vyn och Claude i editorn.

## Windows-datorn

1. **Farming Simulator 25**, för att prova kartan.
2. **En webbläsare** för byggeditorn.
3. **Exportskripten** i `tools/` (`spel_export.ps1`, `byggnader_export.ps1`, `fordon_export.ps1`) körs i
   PowerShell och tar med spelets texturer, modeller, byggnader och maskiner till byggeditorn. Under
   **Filer** i byggeditorn finns en rad per skript som hämtar det från servern och kör det med `-Server`, så
   att zip-filen laddas upp direkt. Repot behöver därför inte finnas på Windows-datorn.
4. **QGIS** (qgis.org, LTR-versionen), valfritt, för att titta på geodata och jämföra med ortofoto.
5. **GIANTS Editor 10**, valfritt, för det som byggeditorn inte gör (se [arbetsgang.md](arbetsgang.md)):
   logga in på gdn.giants-software.com, gå till Downloads och välj GIANTS Editor 10.x för FS25.

Python behövs inte på Windows-datorn, eftersom skripten körs på servern.

### Hämta filer från servern

Kartan och dess moddar laddas ner i byggeditorn. Andra filer som inte checkas in hämtar du med
`scp` från PowerShell. `scp` ingår i Windows 10 och 11:

```powershell
scp -r användare@server:~/FS_sweden_map/data/tysslinge/lm/hojd .\hojd
```

Har du hellre ett grafiskt program fungerar WinSCP lika bra.
