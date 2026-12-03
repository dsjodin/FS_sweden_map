# Exporterar spelets maskiner till en zip-fil för fordon_katalog.py på servern.
#
# Tar bara med maskinernas XML-filer (namn, märke, kategori, pris, mått) och butiksbilderna
# (store_*.dds), inga modeller eller texturer. Filerna stannar på dina egna datorer.
#
# Kör i PowerShell på Windows-datorn:
#   powershell -ExecutionPolicy Bypass -File fordon_export.ps1
#   powershell -ExecutionPolicy Bypass -File fordon_export.ps1 -Spel "D:\SteamLibrary\steamapps\common\Farming Simulator 25" -UtanBilder
#
# Med -Server laddas zip-filen upp till byggeditorn, som lägger den i data/fordon och gör om maskinkatalogen:
#   powershell -ExecutionPolicy Bypass -File fordon_export.ps1 -Server ClaudeVM:8080
# Utan -Server hamnar den i Hämtade filer, och då släpps den under Filer i byggeditorn.
param(
    [string]$Spel = "D:\SteamLibrary\steamapps\common\Farming Simulator 25",
    [string]$Ut = "$env:USERPROFILE\Downloads\FS25_fordon_data.zip",
    [switch]$UtanBilder,
    [string]$Server = ""
)
$ErrorActionPreference = "Stop"
$fordon = Join-Path $Spel "data\vehicles"
if (-not (Test-Path $fordon)) { throw "Hittar inte $fordon. Ange spelets mapp med -Spel." }

$tmp = Join-Path $env:TEMP "FS25_fordon_data"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
$filter = @("*.xml")
if (-not $UtanBilder) { $filter += "store*.dds" }
$filer = Get-ChildItem $fordon -Recurse -File -Include $filter
foreach ($f in $filer) {
    $rel = $f.FullName.Substring($Spel.Length).TrimStart('\')        # data\vehicles\...
    $mal = Join-Path $tmp $rel
    New-Item -ItemType Directory -Force -Path (Split-Path $mal) | Out-Null
    Copy-Item $f.FullName $mal
}
if (Test-Path $Ut) { Remove-Item $Ut -Force }
Compress-Archive -Path (Join-Path $tmp "data") -DestinationPath $Ut
Remove-Item $tmp -Recurse -Force
$mb = [math]::Round((Get-Item $Ut).Length / 1MB, 1)
Write-Host "Skrev $Ut ($($filer.Count) filer, $mb MB)."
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
