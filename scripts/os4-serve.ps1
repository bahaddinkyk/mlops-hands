# OS4 uctan uca (30.12.2026'da sandbox'ta calistirilip dogrulanan akis):
#   S3 deposu (rclone, "minio" adiyla) -> baglanti Secret'i -> cluster icinde egitim Job'u
#   -> MLServer ServingRuntime -> InferenceService (wine-sklearn) -> V2 tahmin testi.
# Bu bilgisayarda Python ya da Jupyter gerekmez; her sey cluster'da calisir.
# Kullanim (once oc login):   .\scripts\os4-serve.ps1
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Dir = "platform\openshift-ai"

function Adim($m) { Write-Host "`n=== $m ===" -ForegroundColor Cyan }
function JobCalistir($ad, $dosya, $sure) {
    oc delete job $ad --ignore-not-found 2>$null | Out-Null
    oc apply -f $dosya | Out-Host
    oc wait --for=condition=complete "job/$ad" --timeout=$sure | Out-Host
    $ok = ($LASTEXITCODE -eq 0)
    oc logs "job/$ad" -c (oc get job $ad -o jsonpath='{.spec.template.spec.containers[0].name}') --tail=40 | Out-Host
    return $ok
}

# 0) Giris ve proje
$me = oc whoami 2>$null
if (-not $me -or $me -eq "system:anonymous") { Write-Host "Once oc login yap." -ForegroundColor Red; exit 1 }
$proj = oc project -q 2>$null
if ($proj -notlike "*-dev") {
    $dev = (oc projects -q 2>$null) | Where-Object { $_ -like "*-dev" } | Select-Object -First 1
    if ($dev) { oc project $dev | Out-Null; $proj = $dev }
}
Write-Host "Kullanici: $me  Proje: $proj"

# 1) S3 deposu
Adim "1/6 S3 deposu (rclone serve s3, 'minio' adiyla)"
& "$PSScriptRoot\os4-minio.ps1"
if ($LASTEXITCODE -ne 0) { Write-Host "S3 deposu hazir degil, duruyorum." -ForegroundColor Red; exit 1 }

# 2) Baglanti Secret'i (OpenShift AI panosunda 'minio-models' olarak gorunur) + ServiceAccount
Adim "2/6 Baglanti (minio-models) + wine-sa"
$pwB64 = oc get secret minio-root -o jsonpath='{.data.MINIO_ROOT_PASSWORD}'
$pw = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($pwB64))
@"
apiVersion: v1
kind: Secret
metadata:
  name: minio-models
  labels:
    opendatahub.io/dashboard: "true"
  annotations:
    opendatahub.io/connection-type-ref: s3
    openshift.io/display-name: minio-models
    serving.kserve.io/s3-endpoint: minio.$proj.svc.cluster.local:9000
    serving.kserve.io/s3-usehttps: "0"
    serving.kserve.io/s3-region: us-east-1
    serving.kserve.io/s3-useanoncredential: "false"
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: minio
  AWS_SECRET_ACCESS_KEY: "$pw"
  AWS_S3_ENDPOINT: http://minio.$proj.svc.cluster.local:9000
  AWS_S3_BUCKET: models
  AWS_DEFAULT_REGION: us-east-1
---
apiVersion: v1
kind: ServiceAccount
metadata:
  name: wine-sa
secrets:
  - name: minio-models
"@ | oc apply -f -
$pw = $null

# 3) Egitim + yukleme (cluster icinde)
Adim "3/6 Egitim Job'u (MLServer ile ayni scikit-learn surumu) + yukleme"
if (-not (JobCalistir "wine-train-sklearn" "$Dir\wine-train-job.yaml" "900s")) {
    Write-Host "Egitim Job'u basarisiz. Yukaridaki loga bak." -ForegroundColor Red; exit 1
}

# 4) Runtime + 5) InferenceService
Adim "4/6 MLServer ServingRuntime"
oc apply -f "$Dir\wine-mlserver-runtime.yaml"
Adim "5/6 InferenceService wine-sklearn"
oc apply -f "$Dir\wine-sklearn-isvc.yaml"
oc wait --for=condition=Ready isvc/wine-sklearn --timeout=480s
if ($LASTEXITCODE -ne 0) {
    Write-Host "InferenceService hazir olmadi. Teshis:" -ForegroundColor Red
    oc get isvc wine-sklearn
    oc get pods -l serving.kserve.io/inferenceservice=wine-sklearn
    $p = oc get pods -l serving.kserve.io/inferenceservice=wine-sklearn -o jsonpath='{.items[0].metadata.name}' 2>$null
    if ($p) {
        oc logs $p -c storage-initializer --tail=20 2>$null
        oc logs $p -c kserve-container --tail=30 2>$null
    }
    exit 1
}
oc get isvc wine-sklearn

# 6) Test
Adim "6/6 Tahmin testi (cluster icinden, V2 protokolu)"
JobCalistir "wine-sklearn-test" "$Dir\wine-sklearn-test-job.yaml" "180s" | Out-Null
Write-Host "`nOS4 tamam. Panoda: OpenShift AI -> Projects -> $proj -> Deployments -> wine-sklearn" -ForegroundColor Green
