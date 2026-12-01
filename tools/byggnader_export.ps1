# Exporterar spelets byggnader (placeables) till en zip-fil för mod_katalog.py på servern.
#
# Tar bara med byggnadernas XML-filer (namn, kategori, pris, mått), butiksbilderna (store*.dds, store*.png
# och bilden som byggnadens <image> pekar på) och mapEU:s butikslista (storeItems.xml), inga modeller eller texturer. Då kan spelets
# försäljningsställen, produktioner och silor väljas i byggeditorn. Filerna stannar på dina egna datorer.
#
# Kör i PowerShell på Windows-datorn:
#   powershell -ExecutionPolicy Bypass -File byggnader_export.ps1
#   powershell -ExecutionPolicy Bypass -File byggnader_export.ps1 -Spel "D:\SteamLibrary\steamapps\common\Farming Simulator 25" -UtanBilder
#
# Kopiera sedan zip-filen till servern och bygg om katalogen:
#   scp "$env:USERPROFILE\Downloads\FS25_byggnader_data.zip" root@ClaudeVM:~/FS_sweden_map/data/byggnader/
#   python scripts/mod_katalog.py            (på servern)
param(
    [string]$Spel = "D:\SteamLibrary\steamapps\common\Farming Simulator 25",
    [string]$Ut = "$env:USERPROFILE\Downloads\FS25_byggnader_data.zip",
    [switch]$UtanBilder
)
$ErrorActionPreference = "Stop"
$byggnader = Join-Path $Spel "data\placeables"
if (-not (Test-Path $byggnader)) { throw "Hittar inte $byggnader. Ange spelets mapp med -Spel." }
$butik = Join-Path $Spel "data\maps\mapEU\config\storeItems.xml"

$tmp = Join-Path $env:TEMP "FS25_byggnader_data"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
$filter = @("*.xml")
if (-not $UtanBilder) { $filter += "store*.dds", "store*.png" }
$filer = @(Get-ChildItem $byggnader -Recurse -File -Include $filter)
# Butiksbilden som byggnadens <image> pekar på, även när den inte heter store* eller ligger i en annan mapp.
# Spelet har bilderna som .dds även när XML-filen skriver .png.
if (-not $UtanBilder) {
    $har = @{}
    foreach ($f in $filer) { $har[$f.FullName.ToLower()] = $true }
    foreach ($f in @($filer | Where-Object { $_.Extension -eq ".xml" })) {
        $m = [regex]::Match((Get-Content $f.FullName -Raw), "<image>\s*([^<]+?)\s*</image>")
        if (-not $m.Success) { continue }
        $ref = $m.Groups[1].Value -replace "/", "\"
        if ($ref -like '$data\*') { $bild = Join-Path $Spel ("data\" + $ref.Substring(6)) }
        elseif ($ref -like '$*') { continue }
        else { $bild = Join-Path $f.DirectoryName $ref }
        foreach ($kand in @([IO.Path]::ChangeExtension($bild, ".dds"), $bild)) {
            if ((Test-Path $kand) -and -not $har.ContainsKey($kand.ToLower())) {
                $filer += Get-Item $kand
                $har[$kand.ToLower()] = $true
                break
            }
        }
    }
}
if (Test-Path $butik) { $filer += Get-Item $butik }
else { Write-Warning "Hittar inte $butik. Byggnaderna under placeables\map...\ kommer inte med i katalogen." }
foreach ($f in $filer) {
    $rel = $f.FullName.Substring($Spel.Length).TrimStart('\')        # data\placeables\... och data\maps\...
    $mal = Join-Path $tmp $rel
    New-Item -ItemType Directory -Force -Path (Split-Path $mal) | Out-Null
    Copy-Item $f.FullName $mal
}
if (Test-Path $Ut) { Remove-Item $Ut -Force }
Compress-Archive -Path (Join-Path $tmp "data") -DestinationPath $Ut
Remove-Item $tmp -Recurse -Force
$mb = [math]::Round((Get-Item $Ut).Length / 1MB, 1)
Write-Host "Skrev $Ut ($($filer.Count) filer, $mb MB)."
Write-Host "Kopiera den till servern: scp `"$Ut`" root@ClaudeVM:~/FS_sweden_map/data/byggnader/"
