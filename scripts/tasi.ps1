# =====================================================================
#  MLOps ortamini arizali E: diskinden saglam bir diske tasir (varsayilan C:\mlops-hands)
#  - Sadece KOPYALAR, E:'deki hicbir seyi silmez.
#  - .venv, tools, .cache kopyalanmaz; hedefte setup.ps1 ile yeniden kurulur.
#  Calistirma (Docker Desktop kapaliyken):
#     powershell -ExecutionPolicy Bypass -File E:\mlops-hands\scripts\tasi.ps1
#     powershell -ExecutionPolicy Bypass -File E:\mlops-hands\scripts\tasi.ps1 -Hedef F:\mlops-hands
#  Secenekler:
#     -MinGB 5        sadece kodu tasimak icin (Docker/kind yeri olmadan)
#     -KurulumYapma   sadece kopyala, setup betiklerini calistirma
# =====================================================================
param([string]$Hedef = "C:\mlops-hands", [int]$MinGB = 35, [switch]$KurulumYapma)
$ErrorActionPreference = "Stop"
$Kaynak = Split-Path $PSScriptRoot -Parent
if ((Resolve-Path $Kaynak).Path.TrimEnd("\") -eq $Hedef.TrimEnd("\")) { throw "Kaynak ve hedef ayni." }

# --- 1) Yer kontrolu ---
$drv = (Split-Path $Hedef -Qualifier).TrimEnd(":")
$free = [math]::Round((Get-PSDrive -Name $drv).Free / 1GB, 1)
Write-Host "Kaynak : $Kaynak"
Write-Host "Hedef  : $Hedef  ($($drv): $free GB bos)"
if ($free -lt $MinGB) {
  Write-Host "Yetersiz yer: en az $MinGB GB gerekli (ortam ~3 GB + Docker/kind ~25-30 GB)." -ForegroundColor Red
  Write-Host "Sadece kodu tasimak icin: -MinGB 5  (Docker icin yer sonra acilabilir)"
  exit 1
}

# --- 2) Kopyala (bozuk sektorde takilmaz: 1 deneme, 1 sn bekleme) ---
$log = Join-Path $env:TEMP "mlops-tasima.log"
Write-Host "`n[1/3] Kopyalaniyor... (gunluk: $log)" -ForegroundColor Cyan
robocopy $Kaynak $Hedef /E /R:1 /W:1 /XJ /XD .venv tools .cache __pycache__ .pytest_cache .ruff_cache /NP /NFL /NDL /LOG:$log
if ($LASTEXITCODE -ge 8) {
  Write-Host "Bazi dosyalar kopyalanamadi (muhtemelen bozuk sektor). Gunlukte 'HATA' / 'ERROR' satirlarina bak: $log" -ForegroundColor Yellow
} else { Write-Host "  Kopyalama tamam." -ForegroundColor Green }

# --- 3) PATH'ten eski E: yolunu cikar ---
$oldBin = Join-Path $Kaynak "tools\bin"
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath) {
  $parts = $userPath -split ";" | Where-Object { $_ -and ($_ -ne $oldBin) }
  [Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
}

if ($KurulumYapma) {
  Write-Host "`nKopyalandi. Kurulum icin: cd $Hedef ; .\setup.ps1 ; .\scripts\setup-platform.ps1"
  exit 0
}

# --- 4) Hedefte yeniden kur (onbellek ve ortam degiskenleri yeni yere ayarlanir) ---
Write-Host "`n[2/3] Python ortami kuruluyor (setup.ps1)..." -ForegroundColor Cyan
Set-Location $Hedef
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Hedef "setup.ps1")
if ($LASTEXITCODE -ne 0) { throw "setup.ps1 basarisiz" }

Write-Host "`n[3/3] Platform araclari kuruluyor (setup-platform.ps1)..." -ForegroundColor Cyan
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Hedef "scripts\setup-platform.ps1")

Write-Host ""
Write-Host "TASIMA TAMAM: $Hedef" -ForegroundColor Green
Write-Host "Simdi:"
Write-Host "  1) Docker Desktop > Settings > Resources > Advanced > Disk image location = $($drv):\DockerWSL"
Write-Host "  2) Yeni PowerShell ac:  cd $Hedef ; .\scripts\doctor.ps1 -Tests"
Write-Host "  3) Her sey OK ise:      .\scripts\platform-up.ps1 -Gpu"
Write-Host "E:\mlops-hands silinmedi; yeni kurulum calisinca istersen kendin silebilirsin."
