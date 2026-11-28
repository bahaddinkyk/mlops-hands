# =====================================================================
#  OS2 - Ag guvenligi ve otomatik olcekleme testleri (OpenShift)
#    1) NetworkPolicy: etiketsiz pod wine-api'ye ULASAMAMALI
#    2) NetworkPolicy: gateway pod'u wine-api'ye ULASABILMELI
#    3) Ders: "tier=gateway" etiketini tasiyan HERHANGI bir pod da ulasir
#    4) HPA: yuk altinda wine-api replika sayisinin artmasini izle
#  On kosul: oc login + oc project <proje>     Sure: ~6-7 dk
#  Calistirma:  .\scripts\os2-test.ps1          Sadece ag testi: -SadeceAg
# =====================================================================
param([switch]$SadeceAg, [int]$YukSaniye = 240)
$ErrorActionPreference = "Continue"
$img = "registry.access.redhat.com/ubi9/ubi"

oc whoami *> $null
if ($LASTEXITCODE -ne 0) { throw "Once oc login yap" }
Write-Host ("Proje: " + (oc project -q)) -ForegroundColor Cyan
oc delete pod nettest-a nettest-c yuk --ignore-not-found --wait=false *> $null

function Sonuc([string]$Ad, [bool]$Beklenen, [bool]$Gercek) {
  $durum = if ($Gercek) { "ULASTI" } else { "ENGELLENDI" }
  if ($Beklenen -eq $Gercek) { Write-Host ("  [GECTI] {0,-45} -> {1}" -f $Ad, $durum) -ForegroundColor Green }
  else { Write-Host ("  [KALDI] {0,-45} -> {1}" -f $Ad, $durum) -ForegroundColor Red }
}

# NetworkPolicy'ler TOPLANIR: "ayni namespace'teki herkes" diyen bir politika varsa bizim kural etkisiz kalir.
$genis = oc get networkpolicy allow-same-namespace --ignore-not-found -o name 2>$null
$beklenen1 = $false
Write-Host "`n[1/4] Etiketsiz gecici pod -> wine-api:8000" -ForegroundColor Cyan
if ($genis) {
  $beklenen1 = $true
  Write-Host "  [BILGI] 'allow-same-namespace' politikasi var (Developer Sandbox ekliyor): ayni namespace'teki" -ForegroundColor Yellow
  Write-Host "          tum pod'lara izin verir. Politikalar toplandigi icin 'models-only-from-gateway' burada" -ForegroundColor Yellow
  Write-Host "          etkisiz kalir -> beklenen sonuc ULASTI. Gercek izolasyon: modeller ayri namespace + default-deny." -ForegroundColor Yellow
}
$out = oc run nettest-a --rm -i --restart=Never --image=$img --command -- curl -s -m 5 http://wine-api:8000/health 2>&1
Sonuc "etiketsiz pod -> wine-api" $beklenen1 (($out -join " ") -match '"status"')

Write-Host "`n[2/4] Gateway pod'u -> wine-api:8000 (beklenen: ULASTI)" -ForegroundColor Cyan
$out = oc exec deploy/ai-gateway -- python -c "import urllib.request as u; print(u.urlopen('http://wine-api:8000/health', timeout=5).read())" 2>&1
Sonuc "ai-gateway -> wine-api" $true (($out -join " ") -match 'status')

Write-Host "`n[3/4] 'tier=gateway' etiketli yabanci pod -> wine-api (politika bunu ayirt edemez)" -ForegroundColor Cyan
$out = oc run nettest-c --rm -i --restart=Never --image=$img --labels=tier=gateway --command -- curl -s -m 5 http://wine-api:8000/health 2>&1
$c = (($out -join " ") -match '"status"')
Write-Host ("  [DERS ] etiketli yabanci pod -> wine-api                 -> " + $(if ($c) { "ULASTI" } else { "ENGELLENDI" })) -ForegroundColor Yellow
Write-Host "          NetworkPolicy etikete guvenir. Gercek ortamda pod olusturma yetkisi (RBAC) ve" -ForegroundColor Yellow
Write-Host "          ayri ServiceAccount / namespace ile 'kim bu etiketi tasiyabilir' sinirlanir." -ForegroundColor Yellow

if ($SadeceAg) { exit 0 }

Write-Host "`n[4/4] HPA testi: $YukSaniye sn boyunca wine-api'ye yuk (8 paralel dongu)" -ForegroundColor Cyan
$body = '[{"alcohol":13.2,"malic_acid":1.78,"ash":2.14,"alcalinity_of_ash":11.2,"magnesium":100,"total_phenols":2.65,"flavanoids":2.76,"nonflavanoid_phenols":0.26,"proanthocyanins":1.28,"color_intensity":4.38,"hue":1.05,"od280_od315_of_diluted_wines":3.4,"proline":1050}]'
$bash = @"
B='$body'
for w in 1 2 3 4 5 6 7 8; do
  ( end=`$((SECONDS+$YukSaniye)); while [ `$SECONDS -lt `$end ]; do curl -s -o /dev/null -X POST -H 'Content-Type: application/json' -d "`$B" http://wine-api:8000/predict; done ) &
done
wait
"@
# Windows PowerShell 5.1 ic tirnaklari bozdugu icin betigi base64 ile gonderiyoruz
$b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($bash -replace "`r", "")))
oc run yuk --restart=Never --image=$img --labels=tier=gateway --command -- bash -c "echo $b64 | base64 -d | bash" | Out-Null

Write-Host "  zaman    HPA (CPU kullanimi/hedef)            replika"
$t0 = Get-Date; $maxRep = 0
while (((Get-Date) - $t0).TotalSeconds -lt ($YukSaniye + 30)) {
  Start-Sleep -Seconds 15
  $cpu = oc get hpa wine-api -o "jsonpath={.status.currentMetrics[0].resource.current.averageUtilization}" 2>$null
  $hpa = if ($cpu) { "cpu %$cpu / hedef %70" } else { "metrik bekleniyor" }
  $rep = @(oc get pods -l app=wine-api --no-headers 2>$null | Select-String "Running").Count
  if ($rep -gt $maxRep) { $maxRep = $rep }
  Write-Host ("  {0,4}s   {1,-36} {2}" -f [int]((Get-Date) - $t0).TotalSeconds, $hpa, $rep)
}
oc delete pod yuk --ignore-not-found --wait=false | Out-Null

Write-Host ""
if ($maxRep -gt 2) { Write-Host "  [GECTI] HPA olcekledi: 2 -> $maxRep replika" -ForegroundColor Green }
else { Write-Host "  [BILGI] Replika 2'de kaldi. 'oc describe hpa wine-api' ile nedenine bak (metrik yok / kota / yuk az)." -ForegroundColor Yellow }
Write-Host "  Yuk bitti. HPA ~5 dk sonra replikayi tekrar 2'ye indirir (scale-down stabilizasyonu)."
Write-Host "  Izlemek icin: oc get hpa wine-api -w"
