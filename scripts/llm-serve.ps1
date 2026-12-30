# L1: Kucuk bir LLM'i (Qwen2.5-0.5B-Instruct) OpenShift AI'da vLLM (CPU) ile sunar ve
# wine-sklearn'u de diskten (PVC) sunacak sekilde ayarlar. Onkosul: os4-serve.ps1 bir kez calismis olmali
# (S3 deposu + minio-models baglantisi + wine-sklearn modeli S3'te).
# Kullanim (once oc login):   .\scripts\llm-serve.ps1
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
    oc logs "job/$ad" --tail=15 | Out-Host
    return $ok
}

$me = oc whoami 2>$null
if (-not $me -or $me -eq "system:anonymous") { Write-Host "Once oc login yap." -ForegroundColor Red; exit 1 }

Adim "1/5 LLM'i Hugging Face'ten indirip S3'e koy"
if (-not (JobCalistir "llm-download-qwen" "$Dir\llm-download-job.yaml" "900s")) { exit 1 }

Adim "2/5 Model diskleri (PVC) ve S3 -> PVC kopyasi"
oc apply -f "$Dir\model-pvcs.yaml"
if (-not (JobCalistir "model-sync-pvc" "$Dir\model-sync-pvc-job.yaml" "900s")) { exit 1 }

Adim "3/5 vLLM runtime + qwen InferenceService, wine-sklearn diskten"
oc apply -f "$Dir\vllm-cpu-runtime.yaml"
oc apply -f "$Dir\qwen-isvc.yaml"
oc apply -f "$Dir\wine-sklearn-isvc.yaml"
oc wait --for=condition=Ready isvc/qwen --timeout=900s
if ($LASTEXITCODE -ne 0) {
    oc get isvc qwen; oc get pods -l serving.kserve.io/inferenceservice=qwen
    oc logs -l serving.kserve.io/inferenceservice=qwen -c kserve-container --tail=30
    exit 1
}

Adim "4/5 Gateway'i LLM'e bagla"
oc set env deploy/ai-gateway LLM_BACKEND_URL=http://qwen-predictor/v1 LLM_MODELS=qwen
oc rollout status deploy/ai-gateway --timeout=180s

Adim "5/5 Uctan uca test (Route -> gateway -> vLLM)"
JobCalistir "llm-e2e-test" "$Dir\llm-e2e-test-job.yaml" "300s" | Out-Null
Write-Host "`nL1 tamam. Panoda: OpenShift AI -> Projects -> $(oc project -q) -> Deployments -> qwen" -ForegroundColor Green
