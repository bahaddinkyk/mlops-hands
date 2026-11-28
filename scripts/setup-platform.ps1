# =====================================================================
#  Platform araclarini C:\mlops-hands\tools\bin icine kurar (C: diskine yazmaz)
#  kubectl, kind, helm, terraform, oc (OpenShift CLI), k9s + Python ek paketleri
#  Calistirma (PowerShell):
#     cd C:\mlops-hands
#     powershell -ExecutionPolicy Bypass -File .\scripts\setup-platform.ps1
#  Tekrar calistirmak guvenlidir: kurulu olanlari atlar. Guncellemek icin: -Force
# =====================================================================
param([switch]$Force)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root  = Split-Path $PSScriptRoot -Parent
$Bin   = Join-Path $Root "tools\bin"
$Cache = Join-Path $Root ".cache"
$Dl    = Join-Path $Cache "downloads"
New-Item -ItemType Directory -Force -Path $Bin, $Dl | Out-Null

# --- Onbellekleri E: diskine yonlendir (kalici) ---
$envVars = @{
  "HELM_CACHE_HOME"     = (Join-Path $Cache "helm\cache")
  "HELM_CONFIG_HOME"    = (Join-Path $Cache "helm\config")
  "HELM_DATA_HOME"      = (Join-Path $Cache "helm\data")
  "TF_PLUGIN_CACHE_DIR" = (Join-Path $Cache "terraform-plugins")
}
foreach ($k in $envVars.Keys) {
  New-Item -ItemType Directory -Force -Path $envVars[$k] | Out-Null
  Set-Item -Path "Env:$k" -Value $envVars[$k]
  [Environment]::SetEnvironmentVariable($k, $envVars[$k], "User")
}

# --- tools\bin'i kullanici PATH'ine ekle (kalici) ---
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (-not $userPath) { $userPath = "" }
if (($userPath -split ";") -notcontains $Bin) {
  [Environment]::SetEnvironmentVariable("Path", "$Bin;$userPath", "User")
  Write-Host "PATH'e eklendi: $Bin (yeni acilan terminallerde gecerli)" -ForegroundColor Cyan
}
$env:Path = "$Bin;$env:Path"

function Get-LatestTag([string]$Repo) {
  (Invoke-RestMethod "https://api.github.com/repos/$Repo/releases/latest" -Headers @{ "User-Agent" = "mlops-hands" }).tag_name
}
function Save-Url([string]$Url, [string]$Out) {
  Invoke-WebRequest -Uri $Url -OutFile $Out -UseBasicParsing
}
function Install-Zip([string]$Url, [string]$ExeName) {
  $zip = Join-Path $Dl ([IO.Path]::GetFileName($Url))
  $dir = Join-Path $Dl ([IO.Path]::GetFileNameWithoutExtension($Url))
  Save-Url $Url $zip
  if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
  Expand-Archive -Path $zip -DestinationPath $dir -Force
  $exe = Get-ChildItem -Path $dir -Recurse -Filter $ExeName | Select-Object -First 1
  if (-not $exe) { throw "$ExeName arsivde bulunamadi" }
  Copy-Item $exe.FullName (Join-Path $Bin $ExeName) -Force
}

$tools = [ordered]@{
  "kubectl.exe"   = {
    $v = (Invoke-RestMethod "https://dl.k8s.io/release/stable.txt").Trim()
    Save-Url "https://dl.k8s.io/release/$v/bin/windows/amd64/kubectl.exe" (Join-Path $Bin "kubectl.exe")
  }
  "kind.exe"      = {
    $t = Get-LatestTag "kubernetes-sigs/kind"
    Save-Url "https://github.com/kubernetes-sigs/kind/releases/download/$t/kind-windows-amd64" (Join-Path $Bin "kind.exe")
  }
  "helm.exe"      = {
    $t = Get-LatestTag "helm/helm"
    Install-Zip "https://get.helm.sh/helm-$t-windows-amd64.zip" "helm.exe"
  }
  "terraform.exe" = {
    $v = (Invoke-RestMethod "https://checkpoint-api.hashicorp.com/v1/check/terraform").current_version
    Install-Zip "https://releases.hashicorp.com/terraform/$v/terraform_${v}_windows_amd64.zip" "terraform.exe"
  }
  "oc.exe"        = {
    Install-Zip "https://mirror.openshift.com/pub/openshift-v4/clients/ocp/stable/openshift-client-windows.zip" "oc.exe"
  }
  "k9s.exe"       = {
    $t = Get-LatestTag "derailed/k9s"
    Install-Zip "https://github.com/derailed/k9s/releases/download/$t/k9s_Windows_amd64.zip" "k9s.exe"
  }
}

$failed = @()
$i = 0
foreach ($name in $tools.Keys) {
  $i++
  $target = Join-Path $Bin $name
  if ((Test-Path $target) -and -not $Force) {
    Write-Host "[$i/$($tools.Count)] $name zaten kurulu" -ForegroundColor DarkGray
    continue
  }
  Write-Host "[$i/$($tools.Count)] $name indiriliyor..." -ForegroundColor Cyan
  try { & $tools[$name] }
  catch {
    Write-Host "  ! $name kurulamadi: $($_.Exception.Message)" -ForegroundColor Yellow
    $failed += $name
  }
}

# --- Python ek paketleri (.venv icine) ---
Write-Host "Python ek paketleri kuruluyor (prometheus-client, qdrant-client)..." -ForegroundColor Cyan
$env:UV_CACHE_DIR = Join-Path $Cache "uv"
& (Join-Path $Root "tools\uv\uv.exe") pip install --python (Join-Path $Root ".venv\Scripts\python.exe") prometheus-client qdrant-client
if ($LASTEXITCODE -ne 0) { $failed += "python-paketleri" }

# --- Docker Desktop kontrolu ---
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Host ""
  Write-Host "Docker Desktop bulunamadi. Kur:  winget install Docker.DockerDesktop" -ForegroundColor Yellow
  Write-Host "Kurduktan sonra: Settings > Resources > Advanced > Disk image location = E:\DockerWSL" -ForegroundColor Yellow
}

Write-Host ""
if ($failed.Count -gt 0) {
  Write-Host ("Kurulamayanlar: " + ($failed -join ", ") + "  -> betigi tekrar calistir") -ForegroundColor Yellow
} else {
  Write-Host "PLATFORM ARACLARI TAMAM." -ForegroundColor Green
}
Write-Host "Simdi ortami denetle:  .\scripts\doctor.ps1"
