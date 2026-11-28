# =====================================================================
#  Yerel Kubernetes platformunu ayaga kaldirir (kind):
#    kume -> imajlar -> metrics-server -> wine-api + AI Gateway -> duman testi
#  Secenekler:
#    -Gpu       sahte NVIDIA GPU operatorunu kurar (4 x A100 simulasyonu)
#    -TwoNodes  1 control-plane + 1 worker (daha fazla RAM/disk ister). Varsayilan: tek dugum
#  Calistirma:  .\scripts\platform-up.ps1 [-Gpu] [-TwoNodes]
#  Kapatma   :  .\scripts\platform-down.ps1
# =====================================================================
param([switch]$Gpu, [switch]$TwoNodes)
# Not: "Continue" bilerek secildi; Windows PowerShell 5.1 stderr yazan araclari (kind, helm)
# hata sayabiliyor. Basarisizlik Run icinde cikis koduyla yakalanir.
$ErrorActionPreference = "Continue"
$Root = Split-Path $PSScriptRoot -Parent
$env:Path = "$(Join-Path $Root 'tools\bin');$env:Path"
Set-Location $Root

function Run([string]$Exe, [string[]]$Arguments) {
  & $Exe @Arguments
  if ($LASTEXITCODE -ne 0) { throw "Komut basarisiz: $Exe $($Arguments -join ' ')" }
}

foreach ($t in "docker", "kind", "kubectl", "helm") {
  if (-not (Get-Command $t -ErrorAction SilentlyContinue)) { throw "$t yok -> .\scripts\setup-platform.ps1" }
}
docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker calismiyor - Docker Desktop'i ac" }
if (-not (Test-Path "models\model.joblib")) { throw "Model yok - once: dvc repro" }

if ($TwoNodes) { $kindConfig = "platform\k8s\kind-config.yaml"; $gpuNode = "mlops-worker" }
else { $kindConfig = "platform\k8s\kind-config.single.yaml"; $gpuNode = "mlops-control-plane" }

# Ayni anda calisan baska konteynerler kumeyi yavaslatir (kubeadm zaman asimi)
$others = @(docker ps --format "{{.Names}}" 2>$null | Where-Object { $_ -and $_ -notlike "mlops-*" })
if ($others.Count -gt 0) {
  Write-Host ("  Uyari: calisan diger konteynerler: " + ($others -join ", ") + " - RAM/disk yetmezse durdur: docker stop <ad>") -ForegroundColor Yellow
}

Write-Host "[1/6] kind kumesi..." -ForegroundColor Cyan
$exists = (kind get clusters 2>$null) -contains "mlops"
if ($exists) {
  kubectl --context kind-mlops get nodes --request-timeout=10s *> $null
  if ($LASTEXITCODE -ne 0) {
    Write-Host "  mlops kumesi var ama yanit vermiyor -> silinip yeniden kurulacak" -ForegroundColor Yellow
    kind delete cluster --name mlops
    $exists = $false
  } else { Write-Host "  mlops kumesi zaten var ve calisiyor" }
}
if (-not $exists) {
  # Onceki basarisiz denemeden kalan dugum konteynerlerini temizle
  $left = @(docker ps -a --filter "label=io.x-k8s.kind.cluster=mlops" --format "{{.Names}}" 2>$null | Where-Object { $_ })
  if ($left.Count -gt 0) { docker rm -f @left *> $null }
  & kind create cluster --config $kindConfig --wait 5m
  if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Kume kurulamadi. Sirayla dene:" -ForegroundColor Yellow
    Write-Host "  1) kind delete cluster --name mlops"
    Write-Host "  2) Diger konteynerleri durdur (docker ps) ve: wsl --shutdown  -> Docker Desktop'i yeniden ac"
    Write-Host "  3) .\scripts\doctor.ps1  (disk turu ve Docker bellegi satirlarina bak)"
    Write-Host "  4) Tekrar: .\scripts\platform-up.ps1"
    throw "kind create cluster basarisiz"
  }
}
Run kubectl @("config", "use-context", "kind-mlops")

Write-Host "[2/6] Imajlar derleniyor ve kumeye yukleniyor..." -ForegroundColor Cyan
Run docker @("build", "-t", "mlops/wine-api:dev", ".")
Run docker @("build", "-t", "mlops/gateway:dev", "platform\gateway")
Run kind @("load", "docker-image", "mlops/wine-api:dev", "mlops/gateway:dev", "--name", "mlops")

Write-Host "[3/6] metrics-server (HPA icin)..." -ForegroundColor Cyan
Run helm @("repo", "add", "metrics-server", "https://kubernetes-sigs.github.io/metrics-server/", "--force-update")
Run helm @("upgrade", "-i", "metrics-server", "metrics-server/metrics-server", "-n", "kube-system",
           "--set", "args={--kubelet-insecure-tls}", "--wait")

Write-Host "[4/6] Uygulamalar (kustomize overlay: kind)..." -ForegroundColor Cyan
kubectl create namespace mlops --dry-run=client -o yaml | kubectl apply -f -
kubectl -n mlops create secret generic gateway-config --from-file=config.yaml=platform\gateway\config.example.yaml --dry-run=client -o yaml | kubectl apply -f -
if ($LASTEXITCODE -ne 0) { throw "gateway-config Secret'i olusturulamadi" }
Run kubectl @("apply", "-k", "platform\k8s\overlays\kind")
# Yeni imajla yeniden baslat (ayni etiket :dev kullanildigi icin)
Run kubectl @("-n", "mlops", "rollout", "restart", "deploy/wine-api", "deploy/ai-gateway")
Run kubectl @("-n", "mlops", "rollout", "status", "deploy/wine-api", "--timeout=180s")
Run kubectl @("-n", "mlops", "rollout", "status", "deploy/ai-gateway", "--timeout=180s")

if ($Gpu) {
  Write-Host "[5/6] Sahte GPU operatoru..." -ForegroundColor Cyan
  Run helm @("repo", "add", "fake-gpu-operator", "https://runai.jfrog.io/artifactory/api/helm/fake-gpu-operator-charts-prod", "--force-update")
  Run helm @("upgrade", "-i", "gpu-operator", "fake-gpu-operator/fake-gpu-operator", "-n", "gpu-operator",
             "--create-namespace", "-f", "platform\k8s\gpu\fake-gpu-values.yaml", "--wait")
  Run kubectl @("label", "node", $gpuNode, "run.ai/simulated-gpu-node-pool=default", "--overwrite")
} else { Write-Host "[5/6] Sahte GPU atlandi (-Gpu ile kurulur)" -ForegroundColor DarkGray }

Write-Host "[6/6] Duman testi: Gateway -> wine-api" -ForegroundColor Cyan
$sample = '[{"alcohol":13.2,"malic_acid":1.78,"ash":2.14,"alcalinity_of_ash":11.2,"magnesium":100,"total_phenols":2.65,"flavanoids":2.76,"nonflavanoid_phenols":0.26,"proanthocyanins":1.28,"color_intensity":4.38,"hue":1.05,"od280_od315_of_diluted_wines":3.4,"proline":1050}]'
$ok = $false
for ($i = 0; $i -lt 10 -and -not $ok; $i++) {
  try {
    $r = Invoke-RestMethod "http://127.0.0.1:8080/v1/models/wine-classifier/predict" -Method Post `
         -Headers @{ Authorization = "Bearer demo-predict-key" } -ContentType "application/json" -Body $sample
    Write-Host ("  Tahmin: " + ($r.predictions -join ",")) -ForegroundColor Green
    $ok = $true
  } catch { Start-Sleep -Seconds 3 }
}
if (-not $ok) { Write-Host "  Gateway yanit vermedi: kubectl -n mlops get pods ; kubectl -n mlops logs deploy/ai-gateway" -ForegroundColor Yellow }

Write-Host ""
Write-Host "PLATFORM HAZIR" -ForegroundColor Green
Write-Host "  Gateway   : http://127.0.0.1:8080/docs   (anahtar: demo-predict-key)"
Write-Host "  Izle      : k9s -n mlops"
Write-Host "  Denetim   : .\scripts\doctor.ps1"
