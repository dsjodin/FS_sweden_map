# Byggeditorn och skripten i en container: ingen venv, avkodaren för modellfilerna och editorns
# byggsteg följer med. Se docs/installation.md ("Med Docker").
#
#   docker compose up -d                                   # byggeditorn på http://<datorn>:8080
#   docker compose run --rm editor python scripts/build_map.py --map tysslinge
#
# data/, build/ och maps/ monteras från repot (compose.yaml), så kartdata, spelfiler och moddar
# stannar på datorn och kommer aldrig in i avbildningen.

# --- 1. Editorn (Svelte och TypeScript) byggs med Node ---------------------------------------
FROM node:22-bookworm-slim AS editor
WORKDIR /src/editor
COPY editor/package.json editor/package-lock.json editor/.npmrc ./
RUN npm ci --no-audit --no-fund
COPY editor/ ./
RUN npm run build                                    # till /src/tools/editor_dist

# --- 2. Python med skripten ------------------------------------------------------------------
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 && rm -rf /var/lib/apt/lists/*   # för rasterio
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
# Avkodaren för spelets modellformat (GPL-3, ett eget program, se tools/i3d_gpl/README.md), på den
# provade versionen. Den hamnar bara i avbildningen du bygger själv.
ARG I3D_COMMIT=c1526968b64be9a6e7de04f1c16e2d0a12ce9446
RUN python - <<PY
import io, tarfile, urllib.request
url = "https://codeload.github.com/nadine-brinkmann/blender-i3d-importer/tar.gz/$I3D_COMMIT"
with tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(url).read())) as t:
    for m in t.getmembers():
        m.name = "/".join(m.name.split("/")[1:])         # utan arkivets toppmapp
        if m.name and (m.isfile() or m.isdir()):
            t.extract(m, "/opt/blender-i3d-importer")
PY
ENV I3D_IMPORTER=/opt/blender-i3d-importer PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
COPY scripts/ scripts/
COPY tools/ tools/
COPY third_party/ third_party/
COPY --from=editor /src/tools/editor_dist tools/editor_dist
EXPOSE 8080
CMD ["python", "scripts/byggeditor.py", "--map", "tysslinge", "--port", "8080"]
