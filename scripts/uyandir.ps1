# Developer Sandbox, 12 saat calisan pod'lari otomatik olarak 0'a indirir (idling).
# Hicbir sey silinmez: Deployment'lar, modeller, PVC'ler, Secret'lar yerinde kalir.
# Bu betik hepsini eski replika sayisina geri getirir ve modellerin hazir olmasini bekler.
# Kullanim (once oc login):   .\scripts\uyandir.ps1
$ErrorActionPreference = "Continue"
$me = oc whoami 2>$null
if (-not $me -or $me -eq "system:anonymous") { Write-Host "Once oc login yap." -ForegroundColor Red; exit 1 }

Write-Host "`nUyumadan once:" -ForegroundColor Cyan
oc get deploy

$hedef = [ordered]@{
    "minio" = 1; "wine-api" = 2; "ai-gateway" = 1
    "wine-sklearn-predictor" = 1; "qwen-predictor" = 1; "genai-pgvector" = 1
}
foreach ($d in $hedef.Keys) {
    if (oc get deploy $d --ignore-not-found -o name) { oc scale "deploy/$d" --replicas=$($hedef[$d]) | Out-Host }
}

Write-Host "`nHazir olmalari bekleniyor (qwen ~2-3 dk surer)..." -ForegroundColor Cyan
foreach ($d in $hedef.Keys) {
    if (oc get deploy $d --ignore-not-found -o name) { oc rollout status "deploy/$d" --timeout=300s | Out-Host }
}
oc get isvc
oc get pods
Write-Host "`nTest: SENARYOLAR.md -> Senaryo 1" -ForegroundColor Green
