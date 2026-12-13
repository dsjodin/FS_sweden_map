# Exporterar spelets marktexturer till en zip-fil för byggeditorns 3D-vy (speltexturer.py på servern).
#
# Tar med färg- och normaltexturerna för marklagren som kartorna använder (gräs, skog, gårdsplan,
# åker, grus och asfalt i flera sorter), vattnets normaltextur och trädmodellerna för arterna i
# kartorna (i3d, shapes och texturer under data\maps\trees). Filerna stannar på dina egna datorer: de laddas inte upp
# någonstans och kommer inte med i modden. Med -UtanTrad hoppas träden över.
#
# Moddarnas modeller lånar ofta texturer ur spelet. scripts/modeller.py listar dem som saknas, och
# med -Server hämtar skriptet listan direkt från byggeditorn (som måste vara igång), eller med
# -Lista från en kopierad fil (build/modeller/saknas.txt). Filerna tas med under samma sökvägar.
# Med -Server laddas zip-filen dessutom upp till byggeditorn, som packar upp den (speltexturer.py).
# Spelets byggnader som kartan använder (spannmålsmottagningen, gårdshuset, maskinhallen, silon) och
# byggnader ur spelet i katalogen kommer med hela sina mappar, så att 3D-vyn kan visa dem.
# Spelets klimatfiler (environment.xml för mapEU, mapUS och mapAS) kommer också med: bygget gör kartans
# eget klimat av en av dem (scripts/klimat.py, läget Klimat i byggeditorn).
#   powershell -ExecutionPolicy Bypass -File spel_export.ps1 -Server ClaudeVM:8080
#
# Kör i PowerShell på Windows-datorn:
#   powershell -ExecutionPolicy Bypass -File spel_export.ps1
#   powershell -ExecutionPolicy Bypass -File spel_export.ps1 -Spel "D:\SteamLibrary\steamapps\common\Farming Simulator 25"
#
# Utan -Server hamnar zip-filen i Hämtade filer, och då släpps den under Filer i byggeditorn.
param(
    [string]$Spel = "D:\SteamLibrary\steamapps\common\Farming Simulator 25",
    [string]$Ut = "$env:USERPROFILE\Downloads\FS25_speltexturer.zip",
    [switch]$UtanTrad,
    [string]$Server = "",
    [string]$Lista = ""
)
$ErrorActionPreference = "Stop"
$terrang = Join-Path $Spel "data\maps\mapUS\textures\terrain"
if (-not (Test-Path $terrang)) { throw "Hittar inte $terrang. Ange spelets mapp med -Spel." }
# Samma lager som build_map.GROUND, med vägarnas olika sorters asfalt och grus
$lager = @("grass01", "forestLeaves01", "gravelSmall01", "mudDark01", "gravel01", "asphalt01",
    "asphaltCracks01", "asphaltDusty01", "asphaltTwigs01", "gravelSmall02", "mudGravel01",
    "gravelPebblesMossPatchy01", "gravelDirtMoss01")
$tmp = Join-Path $env:TEMP "FS25_speltexturer"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
# Texturfilerna heter som marklagret, utom gravel01 som använder asphaltGravel01 (base_terrain_layers.json).
$filnamn = @{ "gravel01" = "asphaltGravel01" }
$antal = 0
foreach ($l in $lager) {
    $stam = if ($filnamn.ContainsKey($l)) { $filnamn[$l] } else { $l }
    foreach ($typ in @("diffuse", "normal")) {
        $f = Get-ChildItem $terrang -File -Filter "$($stam)_$typ.*" | Select-Object -First 1
        # sparas under lagrets namn, som byggeditorns 3D-vy letar efter
        if ($f) { Copy-Item $f.FullName (Join-Path $tmp "$($l)_$typ$($f.Extension)"); $antal++ }
        else { Write-Warning "Saknas: $($stam)_$typ" }
    }
}
# Trädmodellerna, med samma sökvägar som i spelet (data\maps\trees\<art>\...), för byggeditorns 3D-vy
if (-not $UtanTrad) {
    # samma arter som fs25_objects.TREE_SPECIES (svenska, utom granarna ur prefab-paketet), tests/test_tradkrona.py
    $arter = @("pinusSylvestris", "lodgepolePine", "betulaErmanii", "aspen", "oak", "tiliaAmurensis", "americanElm",
               "boxelder", "beech", "cherry", "apple", "downyServiceBerry")
    $trad = Join-Path $Spel "data\maps\trees"
    $mappar = @($arter | ForEach-Object { Join-Path $trad $_ }) + @(Get-ChildItem $trad -Directory |
        Where-Object { $_.Name -match '^(shared|textures)$' } | ForEach-Object { $_.FullName })
    foreach ($m in $mappar) {
        if (-not (Test-Path $m)) { Write-Warning "Saknas: $m"; continue }
        foreach ($f in Get-ChildItem $m -Recurse -File -Include *.i3d, *.shapes, *.dds, *.png) {
            $rel = $f.FullName.Substring($Spel.Length).TrimStart('\')
            $mal = Join-Path $tmp $rel
            New-Item -ItemType Directory -Force -Path (Split-Path $mal) | Out-Null
            Copy-Item $f.FullName $mal
            $antal++
        }
    }
}
# Spelets filer som moddarnas modeller behöver (scripts/modeller.py, build/modeller/saknas.txt)
$behov = @()
if ($Server) {
    $url = "http://$Server/api/saknas"
    try { $behov = (Invoke-WebRequest -UseBasicParsing $url).Content -split "`n" }
    catch { throw "Kunde inte hämta $url. Är byggeditorn igång? ($($_.Exception.Message))" }
} elseif ($Lista) {
    $behov = Get-Content $Lista
}
# Materialmallarna (byggnadernas färger, scripts/modeller.py) tas alltid med
$behov = @($behov) + @('$data/shared/detailLibrary/materialTemplates.xml', '$data/shared/brandMaterialTemplates.xml')
$hittade = 0
$saknas = 0
foreach ($rad in $behov) {
    $rad = $rad.Trim()
    if (-not $rad.StartsWith('$data')) { continue }
    $rel = $rad.Substring(1) -replace '/', '\'                     # $data/maps/... -> data\maps\...
    if ($rel -match '\.\.') { continue }
    $kandidater = @($rel, ($rel -replace '\.(png|tga|jpg)$', '.dds'))
    $fil = $kandidater | ForEach-Object { Join-Path $Spel $_ } | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $fil) { $saknas++; continue }
    # En byggnad eller maskin (XML eller i3d under data\placeables eller data\vehicles): hela dess mapp, med
    # modell, former och texturer
    $filer = @($fil)
    # Ett däck (XML under data\shared\wheels\tires): hela däckets mapp, med däckets modell och texturer
    if ($rel -match '^data\\(placeables|vehicles)\\.+\.(xml|i3d)$' -or $rel -match '^data\\shared\\wheels\\tires\\.+\.xml$') {
        $filer = @(Get-ChildItem (Split-Path $fil) -Recurse -File -Include *.xml, *.i3d, *.shapes, *.dds, *.png | ForEach-Object { $_.FullName })
    } elseif ($fil -match '\.i3d$' -and (Test-Path "$fil.shapes")) {
        $filer += "$fil.shapes"                                     # en enskild modell, till exempel en fälg: med sina former
    }
    foreach ($f in $filer) {
        $mal = Join-Path $tmp $f.Substring($Spel.Length).TrimStart('\')
        New-Item -ItemType Directory -Force -Path (Split-Path $mal) | Out-Null
        Copy-Item $f $mal -Force
        $antal++
    }
    $hittade++
}
if ($behov.Count) { Write-Host "Spelets filer för modellerna: $hittade kopierade, $saknas finns inte i spelet." }
# Spelets klimatfiler, grunden för kartans environment.xml (scripts/klimat.py)
foreach ($karta in @("mapEU", "mapUS", "mapAS")) {
    $rel = "data\maps\$karta\config\environment.xml"
    $fil = Join-Path $Spel $rel
    if (-not (Test-Path $fil)) { Write-Warning "Saknas: $rel"; continue }
    $mal = Join-Path $tmp $rel
    New-Item -ItemType Directory -Force -Path (Split-Path $mal) | Out-Null
    Copy-Item $fil $mal
    $antal++
}
$vatten = Get-ChildItem (Join-Path $Spel "data\maps\textures\shared") -File -Filter "water_normal.*" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($vatten) { Copy-Item $vatten.FullName (Join-Path $tmp $vatten.Name); $antal++ }
if (Test-Path $Ut) { Remove-Item $Ut -Force }
Compress-Archive -Path (Join-Path $tmp "*") -DestinationPath $Ut
Remove-Item $tmp -Recurse -Force
$mb = [math]::Round((Get-Item $Ut).Length / 1MB, 1)
Write-Host "Skrev $Ut ($antal filer, $mb MB)."
if ($Server) {
    # Direkt till byggeditorn (Filer), som lägger filen rätt och gör om katalogen (scripts/uppladdning.py)
    $url = "http://$Server/api/filer/ladda_upp?namn=$([uri]::EscapeDataString((Split-Path $Ut -Leaf)))&klart=1"
    Write-Host "Laddar upp till byggeditorn på $Server ..."
    try { $svar = Invoke-RestMethod -Method Post -Uri $url -InFile $Ut -ContentType "application/zip" }
    catch {
        $fel = $_.Exception.Message
        try { $fel = ($_.ErrorDetails.Message | ConvertFrom-Json).error } catch { }
        throw "Kunde inte ladda upp till $url. Är byggeditorn igång? ($fel)"
    }
    Write-Host "Uppladdad till $($svar.fil). Servern gör om katalogen, och byggeditorn läser in den när den är klar."
} else {
    Write-Host "Ladda upp den under Filer i byggeditorn, eller kör skriptet med -Server ClaudeVM:8080 så laddas den upp direkt."
}
