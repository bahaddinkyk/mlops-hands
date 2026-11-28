param([ValidateSet("durum","test","egit","metrik")][string]$Gorev = "test")
$ErrorActionPreference = "Continue"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$py = Join-Path $Root ".venv\Scripts\python.exe"
$rapor = "C:\AjanSirketi\paylasim\RAPOR\MLOPS-SON.md"
$out = @("# MLOps durum - $(Get-Date -Format 'yyyy-MM-dd HH:mm')", "Gorev: $Gorev")
function Calistir($ad, $komut) {
  $o = & cmd /c "$komut 2>&1"
  $script:out += "`n## $ad (kod $LASTEXITCODE)`n" + (($o | Select-Object -Last 15) -join "`n")
}
if ($Gorev -ne "durum") { Calistir "ruff" "`"$py`" -m ruff check ." }
if ($Gorev -eq "egit") { Calistir "dvc repro" "`"$py`" -m dvc repro" }
if ($Gorev -ne "durum") { Calistir "pytest" "`"$py`" -m pytest -q" }
if ($Gorev -eq "metrik" -or $Gorev -eq "test") { Calistir "sirket metrikleri (MLflow)" "`"$py`" src\sirket_metrikleri.py" }
Calistir "dvc status" "`"$py`" -m dvc status"
if (Test-Path "metrics.json") { $out += "`n## metrics.json`n" + (Get-Content metrics.json -Raw) }
$out += "`n## git`n" + ((git status --short 2>&1 | Select-Object -First 15) -join "`n")
$out -join "`n" | Set-Content $rapor -Encoding UTF8
Write-Host ($out -join "`n")
