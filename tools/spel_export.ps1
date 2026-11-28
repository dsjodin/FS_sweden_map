# Exporterar spelets marktexturer till en zip-fil för byggeditorns 3D-vy (speltexturer.py på servern).
#
# Tar bara med färg- och normaltexturerna för marklagren som kartorna använder (gräs, skog, gårdsplan,
# åker, grus, asfalt) och vattnets normaltextur. Filerna stannar på dina egna datorer: de laddas inte
# upp någonstans och kommer inte med i modden.
#
# Kör i PowerShell på Windows-datorn:
#   powershell -ExecutionPolicy Bypass -File spel_export.ps1
#   powershell -ExecutionPolicy Bypass -File spel_export.ps1 -Spel "D:\SteamLibrary\steamapps\common\Farming Simulator 25"
#
# Kopiera sedan zip-filen till servern och packa upp den:
#   scp "$env:USERPROFILE\Downloads\FS25_speltexturer.zip" root@ClaudeVM:~/FS_sweden_map/data/
#   python scripts/speltexturer.py data/FS25_speltexturer.zip
param(
    [string]$Spel = "D:\SteamLibrary\steamapps\common\Farming Simulator 25",
    [string]$Ut = "$env:USERPROFILE\Downloads\FS25_speltexturer.zip"
)
$ErrorActionPreference = "Stop"
$terrang = Join-Path $Spel "data\maps\mapUS\textures\terrain"
if (-not (Test-Path $terrang)) { throw "Hittar inte $terrang. Ange spelets mapp med -Spel." }
$lager = @("grass01", "forestLeaves01", "gravelSmall01", "mudDark01", "gravel01", "asphalt01")
$tmp = Join-Path $env:TEMP "FS25_speltexturer"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$antal = 0
foreach ($l in $lager) {
    foreach ($typ in @("diffuse", "normal")) {
        $f = Get-ChildItem $terrang -File -Filter "$($l)_$typ.*" | Select-Object -First 1
        if ($f) { Copy-Item $f.FullName (Join-Path $tmp $f.Name); $antal++ }
        else { Write-Warning "Saknas: $($l)_$typ" }
    }
}
$vatten = Get-ChildItem (Join-Path $Spel "data\maps\textures\shared") -File -Filter "water_normal.*" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($vatten) { Copy-Item $vatten.FullName (Join-Path $tmp $vatten.Name); $antal++ }
if (Test-Path $Ut) { Remove-Item $Ut -Force }
Compress-Archive -Path (Join-Path $tmp "*") -DestinationPath $Ut
Remove-Item $tmp -Recurse -Force
$mb = [math]::Round((Get-Item $Ut).Length / 1MB, 1)
Write-Host "Skrev $Ut ($antal filer, $mb MB)."
Write-Host "Kopiera den till servern: scp `"$Ut`" root@ClaudeVM:~/FS_sweden_map/data/"
