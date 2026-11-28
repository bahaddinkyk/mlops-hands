# =====================================================================
#  MLOps Hands-On ortami kurulum betigi
#  Her sey bu klasorun altina kurulur (onbellekler dahil).
#  Calistirma (PowerShell):
#     cd C:\mlops-hands
#     powershell -ExecutionPolicy Bypass -File .\setup.ps1
# =====================================================================
$ErrorActionPreference = "Stop"
$Root  = $PSScriptRoot
$Tools = Join-Path $Root "tools"
$Cache = Join-Path $Root ".cache"
New-Item -ItemType Directory -Force -Path $Tools, $Cache | Out-Null

# --- Tum onbellekleri ve kurulum yollarini bu klasore yonlendir ---
$envVars = @{
  "UV_INSTALL_DIR"         = (Join-Path $Tools "uv")
  "UV_CACHE_DIR"           = (Join-Path $Cache "uv")
  "UV_PYTHON_INSTALL_DIR"  = (Join-Path $Tools "python")
  "PIP_CACHE_DIR"          = (Join-Path $Cache "pip")
}
# Eski oturumdan kalmis dosya tabanli MLflow ayari varsa kaldir (train.py SQLite kullanir)
[Environment]::SetEnvironmentVariable("MLFLOW_TRACKING_URI", $null, "User")
Remove-Item Env:MLFLOW_TRACKING_URI -ErrorAction SilentlyContinue
foreach ($k in $envVars.Keys) {
  Set-Item -Path "Env:$k" -Value $envVars[$k]
  [Environment]::SetEnvironmentVariable($k, $envVars[$k], "User")   # kalici
}
Write-Host "[1/5] Onbellek ve kurulum yollari $Root altina ayarlandi." -ForegroundColor Cyan

# --- uv (hizli Python/paket yoneticisi) ---
$uv = Join-Path $Tools "uv\uv.exe"
if (-not (Test-Path $uv)) {
  Write-Host "[2/5] uv indiriliyor..." -ForegroundColor Cyan
  $env:UV_NO_MODIFY_PATH = "1"
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
} else { Write-Host "[2/5] uv zaten kurulu." -ForegroundColor Cyan }

# --- Python 3.11 + sanal ortam (.venv) ---
Write-Host "[3/5] Python 3.11 ve .venv olusturuluyor..." -ForegroundColor Cyan
Push-Location $Root
& $uv python install 3.11
if (-not (Test-Path ".venv")) { & $uv venv --python 3.11 .venv }

# --- Paketler ---
Write-Host "[4/5] Paketler kuruluyor (MLflow, DVC, sklearn, FastAPI...)..." -ForegroundColor Cyan
& $uv pip install --python .venv\Scripts\python.exe -r requirements.txt

# --- Git + DVC baslangici ---
Write-Host "[5/5] Git / DVC hazirlaniyor ve ilk model egitiliyor..." -ForegroundColor Cyan
if (Get-Command git -ErrorAction SilentlyContinue) {
  if (-not (Test-Path ".git")) { git init -q }
  if (-not (Test-Path ".dvc")) { .venv\Scripts\dvc.exe init -q }
} else {
  Write-Host "  ! Git bulunamadi. DVC icin Git gerekli: winget install Git.Git" -ForegroundColor Yellow
}
.venv\Scripts\python.exe src\prepare_data.py
.venv\Scripts\python.exe src\train.py
.venv\Scripts\python.exe -m pytest -q
Pop-Location

Write-Host ""
Write-Host "KURULUM TAMAM." -ForegroundColor Green
Write-Host "  Ortami etkinlestir : $Root\.venv\Scripts\Activate.ps1"
Write-Host "  MLflow arayuzu     : .\scripts\mlflow_ui.ps1   ->  http://127.0.0.1:5050"
Write-Host "  Model API          : .\scripts\serve.ps1       ->  http://127.0.0.1:8000/docs"
