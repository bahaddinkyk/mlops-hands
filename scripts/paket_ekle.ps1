# Kullanim:  .\scripts\paket_ekle.ps1 optuna evidently
# Paketi .venv icine kurar, onbellegi E: diskinde tutar.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Paketler)
$Root = Split-Path $PSScriptRoot -Parent
$env:UV_CACHE_DIR = Join-Path $Root ".cache\uv"
& (Join-Path $Root "tools\uv\uv.exe") pip install --python (Join-Path $Root ".venv\Scripts\python.exe") @Paketler
