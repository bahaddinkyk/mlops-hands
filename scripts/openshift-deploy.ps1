# =====================================================================
#  OpenShift'e dagitim (Developer Sandbox ya da kurum kumesi) - yerelde Docker GEREKMEZ
#    1) Imajlari OpenShift derler: BuildConfig (Docker stratejisi, binary kaynak)
#    2) Uygulamalar: oc apply -k platform\k8s\overlays\openshift  (Deployment, Service, Route...)
#    3) Duman testi: Route uzerinden HTTPS ile Gateway -> wine-api
#  On kosul: oc login (konsol > kullanici adi > Copy login command)
#  Calistirma:  .\scripts\openshift-deploy.ps1
#  Silmek icin: .\scripts\openshift-deploy.ps1 -Sil
#  Imajlar zaten derlendiyse: .\scripts\openshift-deploy.ps1 -DerlemeAtla
# =====================================================================
param([switch]$Sil, [switch]$DerlemeAtla)
$ErrorActionPreference = "Continue"
$Root = Split-Path $PSScriptRoot -Parent
$env:Path = "$(Join-Path $Root 'tools\bin');$env:Path"
Set-Location $Root

function Run([string]$Exe, [string[]]$Arguments) {
  & $Exe @Arguments
  if ($LASTEXITCODE -ne 0) { throw "Komut basarisiz: $Exe $($Arguments -join ' ')" }
}

$me = oc whoami 2>$null
if ($LASTEXITCODE -ne 0) { throw "Once giris yap: oc login --token=... --server=..." }
$ns = "$(oc project -q 2>$null)".Trim()
if (-not $ns) {
  # Sandbox girisinde proje secili gelmeyebiliyor: "-dev" ile biten projeni sec
  $ns = (oc projects -q 2>$null | Where-Object { $_ -like "*-dev" } | Select-Object -First 1)
  if (-not $ns) { throw "Proje bulunamadi: oc projects ; oc project <ad>" }
  Run oc @("project", $ns)
}
Write-Host "Kullanici: $me   Proje: $ns" -ForegroundColor Cyan

if ($Sil) {
  oc delete -k platform\k8s\overlays\openshift --ignore-not-found
  oc delete bc,is -l app.kubernetes.io/part-of=mlops-hands --ignore-not-found
  Write-Host "Silindi." -ForegroundColor Green
  exit 0
}
if (-not (Test-Path "models\model.joblib")) { throw "Model yok - once: dvc repro" }

# --- 1) Derleme baglamlarini kucuk tut (.venv, tools gibi GB'lik klasorler gitmesin) ---
$stage = Join-Path $env:TEMP "mlops-oc-build"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
$wine = Join-Path $stage "wine-api"; $gw = Join-Path $stage "ai-gateway"
New-Item -ItemType Directory -Force -Path $wine, $gw | Out-Null
Copy-Item Dockerfile $wine
Copy-Item src -Destination $wine -Recurse
Copy-Item models -Destination $wine -Recurse
Get-ChildItem -Path $wine -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
Copy-Item "platform\gateway\*" $gw -Recurse

# --- 2) BuildConfig'ler ve derleme ---
$i = 0
if (-not $DerlemeAtla) {
foreach ($b in @(@{Name = "wine-api"; Dir = $wine }, @{Name = "ai-gateway"; Dir = $gw })) {
  $i++
  Write-Host "[$i/2] $($b.Name) imaji OpenShift'te derleniyor..." -ForegroundColor Cyan
  oc get bc $b.Name *> $null
  if ($LASTEXITCODE -ne 0) {
    Run oc @("new-build", "--name", $b.Name, "--binary", "--strategy", "docker",
             "-l", "app.kubernetes.io/part-of=mlops-hands")
  }
  Run oc @("start-build", $b.Name, "--from-dir", $b.Dir, "--follow", "--wait")
}
} else { Write-Host "Derleme atlandi (mevcut imajlar kullanilacak)" -ForegroundColor DarkGray }
Run oc @("set", "image-lookup", "wine-api", "ai-gateway")

# --- 3) Uygulamalar ---
Write-Host "Uygulamalar uygulaniyor (overlay: openshift)..." -ForegroundColor Cyan
# Gateway ayarlarini Secret olarak yukle (anahtar ozetleri burada; duz anahtar degil)
oc create secret generic gateway-config --from-file=config.yaml=platform\gateway\config.example.yaml --dry-run=client -o yaml | oc apply -f -
if ($LASTEXITCODE -ne 0) { throw "gateway-config Secret'i olusturulamadi" }
Run oc @("apply", "-k", "platform\k8s\overlays\openshift")
Run oc @("rollout", "restart", "deploy/wine-api", "deploy/ai-gateway")
Run oc @("rollout", "status", "deploy/wine-api", "--timeout=300s")
Run oc @("rollout", "status", "deploy/ai-gateway", "--timeout=300s")

# --- 4) Duman testi (Route uzerinden HTTPS) ---
$routeHost = (oc get route ai-gateway -o "jsonpath={.spec.host}").Trim()
$url = "https://$routeHost/v1/models/wine-classifier/predict"
$sample = '[{"alcohol":13.2,"malic_acid":1.78,"ash":2.14,"alcalinity_of_ash":11.2,"magnesium":100,"total_phenols":2.65,"flavanoids":2.76,"nonflavanoid_phenols":0.26,"proanthocyanins":1.28,"color_intensity":4.38,"hue":1.05,"od280_od315_of_diluted_wines":3.4,"proline":1050}]'
Write-Host "Duman testi: $url" -ForegroundColor Cyan
$ok = $false
for ($t = 0; $t -lt 10 -and -not $ok; $t++) {
  try {
    $r = Invoke-RestMethod $url -Method Post -ContentType "application/json" -Body $sample `
         -Headers @{ Authorization = "Bearer demo-predict-key" }
    Write-Host ("  Tahmin: " + ($r.predictions -join ",")) -ForegroundColor Green
    $ok = $true
  } catch { Start-Sleep -Seconds 5 }
}
if (-not $ok) { Write-Host "  Yanit yok: oc get pods ; oc logs deploy/ai-gateway ; oc logs deploy/wine-api" -ForegroundColor Yellow }

Write-Host ""
Write-Host "OPENSHIFT'TE YAYINDA" -ForegroundColor Green
Write-Host "  Gateway (HTTPS): https://$routeHost/docs"
Write-Host "  Pod'lar        : oc get pods"
Write-Host "  Konsol         : Topology gorunumunde wine-api ve ai-gateway"
