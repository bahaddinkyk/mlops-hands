# OS4: MinIO'yu OpenShift projesine kurar/gunceller ve durumunu kontrol eder.
# Kullanim (once oc login):  .\scripts\os4-minio.ps1
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$me = oc whoami 2>$null
if (-not $me -or $me -eq "system:anonymous") { Write-Host "Once oc login yap." -ForegroundColor Red; exit 1 }
$proj = oc project -q 2>$null
if ($proj -notlike "*-dev") {
    $dev = (oc projects -q 2>$null) | Where-Object { $_ -like "*-dev" } | Select-Object -First 1
    if ($dev) { oc project $dev | Out-Null; $proj = $dev }
}
Write-Host "Kullanici: $me  Proje: $proj" -ForegroundColor Cyan

oc get secret minio-root 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    $pw = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
    oc create secret generic minio-root --from-literal=MINIO_ROOT_USER=minio --from-literal=MINIO_ROOT_PASSWORD=$pw | Out-Null
    Write-Host "Yeni MinIO sifresi olusturuldu (Connection 'minio-models' Secret key alanina gir): $pw" -ForegroundColor Yellow
} else {
    Write-Host "Secret minio-root zaten var, sifre degismedi." -ForegroundColor Green
}

oc apply -f platform\openshift-ai\minio.yaml
oc rollout status deploy/minio --timeout=240s
if ($LASTEXITCODE -ne 0) {
    Write-Host "MinIO hazir olmadi. Son olaylar:" -ForegroundColor Red
    oc get pods -l app=minio
    oc get events --sort-by=.lastTimestamp | Select-Object -Last 8
    exit 1
}
oc get pods -l app=minio
oc get endpoints minio 2>$null
Write-Host "MinIO hazir. Jupyter terminalinde yukleme komutunu tekrar calistirabilirsin." -ForegroundColor Green
