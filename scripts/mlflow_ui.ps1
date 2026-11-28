$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$db = "sqlite:///" + ((Join-Path $Root "mlflow.db") -replace '\\','/')
& .venv\Scripts\mlflow.exe ui --backend-store-uri $db --port 5050
