# Installation

Arbetet delas mellan två datorer:

| Dator | Används till |
|---|---|
| **Debian-servern** (utan skrivbord) | Hämta och bearbeta data med skripten i repot. |
| **Windows-datorn** | FS25, GIANTS Editor 10, GIMP och QGIS. Allt som har grafiskt gränssnitt. |

Resultatet från servern (höjdkarta, masker och fält) hämtas över till
Windows med git eller `scp`.

## Debian-servern

### 1. Paket och repo

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git clone https://github.com/dsjodin/FS_sweden_map.git
cd FS_sweden_map
git checkout claude/sweet-darwin-u1j646   # tills arbetet är ihopslaget med main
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
KARTA=tysslinge
UID=1000
GID=1000
ANTHROPIC_API_KEY=
SLUT
```

`UID` och `GID` är din användares (`id -u` och `id -g`), så att filerna som containern skriver
blir dina. Lämna `ANTHROPIC_API_KEY` tom om Claude inte ska användas. Med `BIND=<adress>` lyssnar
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

Skripten körs i samma container. Lantmäteriets inloggning skickas med från skalet:

```bash
docker compose run --rm editor python scripts/build_map.py --map tysslinge
docker compose run --rm -e LM_USER -e LM_PASSWORD editor python scripts/pipeline.py --map tysslinge
```

Efter `git pull` bygger `docker compose build` om avbildningen med de nya skripten och den nya
editorn. `docker compose down` stoppar byggeditorn.

### 3. Hämta data

```bash
source .venv/bin/activate

# Lantmäteriets steg kräver Geotorget-kontot. Läs in lösenordet utan att det
# hamnar i skalhistoriken:
export LM_USER=ditt-användarnamn
read -rsp "Lösenord: " LM_PASSWORD && echo && export LM_PASSWORD

# Hela kedjan för en karta (se README för en ny karta):
python scripts/pipeline.py --map tysslinge
```

### Flytta data från den gamla mappstrukturen

Före stödet för flera kartor låg Tysslinges data direkt i `data/` och
`build/`. Efter `git pull` flyttar du den en gång:

```bash
mkdir -p data/tysslinge build/tysslinge
[ -d data/raw ] && mv data/raw data/tysslinge/
[ -d data/lm ] && mv data/lm data/tysslinge/
[ -f data/tysslinge/lm/hojd/dtm_8km.tif ] && mv data/tysslinge/lm/hojd/dtm_8km.tif data/tysslinge/lm/hojd/dtm_total.tif
for f in data preview heightmap.json; do [ -e build/$f ] && mv build/$f build/tysslinge/; done
```

### 4. Kartgeneratorer

Maps4FS har lagts ner och ersatts av webbtjänsten MapToPlay (maptoplay.com),
som inte behöver installeras. Inget mer behövs på servern för den.

## Windows-datorn

1. **Farming Simulator 25**, för att testa kartan.
2. **GIANTS Editor 10**: logga in på gdn.giants-software.com, gå till
   Downloads och välj GIANTS Editor 10.x för FS25.
3. **GIMP** (gimp.org) för höjdkarta, masker och texturer.
4. **QGIS** (qgis.org, LTR-versionen) för att titta på geodata och jämföra
   med ortofoto.
5. **Git for Windows** (git-scm.com) för att hämta repot.
   Alternativet är att ladda ner zip-filen från GitHub.

Python behövs inte på Windows-datorn, eftersom skripten körs på servern.

### Hämta filer från servern

Har du ändrat eller genererat filer som inte checkas in, hämtar du dem med
`scp` från PowerShell. `scp` ingår i Windows 10 och 11:

```powershell
scp -r användare@server:~/FS_sweden_map/data/tysslinge/lm/hojd .\hojd
```

Har du hellre ett grafiskt program fungerar WinSCP lika bra.
