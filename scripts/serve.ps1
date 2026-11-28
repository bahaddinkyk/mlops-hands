$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
& .venv\Scripts\uvicorn.exe src.serve:app --reload --port 8000
