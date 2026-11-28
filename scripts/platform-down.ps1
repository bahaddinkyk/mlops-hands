# Yerel platformu kapatir ve RAM/disk'i geri verir.
#   .\scripts\platform-down.ps1           kind kumesini + compose yiginini durdurur
#   .\scripts\platform-down.ps1 -Prune    ayrica kullanilmayan Docker imajlarini siler (disk acar)
param([switch]$Prune)
$Root = Split-Path $PSScriptRoot -Parent
$env:Path = "$(Join-Path $Root 'tools\bin');$env:Path"
Set-Location $Root

if ((kind get clusters 2>$null) -contains "mlops") { kind delete cluster --name mlops }
docker compose -f platform\docker-compose.platform.yml down 2>$null
if ($Prune) { docker image prune -a -f }
Write-Host "Kapatildi." -ForegroundColor Green
