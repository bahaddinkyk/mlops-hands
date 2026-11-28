# =====================================================================
#  Ortam denetimi: donanim, disk, Docker, araclar, Python, portlar, kume, Ollama
#  Calistirma:  .\scripts\doctor.ps1          (hizli)
#               .\scripts\doctor.ps1 -Tests   (pytest de calistirir)
#  Cikis kodu: herhangi bir HATA varsa 1
# =====================================================================
param([switch]$Tests)
$ErrorActionPreference = "Continue"
$Root = Split-Path $PSScriptRoot -Parent
$Bin  = Join-Path $Root "tools\bin"
$env:Path = "$Bin;$env:Path"
$script:counts = @{ OK = 0; UYARI = 0; HATA = 0; BILGI = 0 }

function Report([string]$Level, [string]$Area, [string]$Msg) {
  $script:counts[$Level]++
  $color = @{ OK = "Green"; UYARI = "Yellow"; HATA = "Red"; BILGI = "Cyan" }[$Level]
  Write-Host ("[{0,-5}] {1,-18} {2}" -f $Level, $Area, $Msg) -ForegroundColor $color
}
function Tool-Version([string]$Exe, [string[]]$VersionArgs) {
  $cmd = Get-Command $Exe -ErrorAction SilentlyContinue
  if (-not $cmd) { return $null }
  $out = & $cmd.Source @VersionArgs 2>&1 | Select-Object -First 1
  return ("$out").Trim()
}

Write-Host "`n=== MLOps ortam denetimi ($Root) ===`n"

# --- Donanim ---
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
if ($ramGb -ge 16) { Report OK "RAM" "$ramGb GB" }
elseif ($ramGb -ge 8) { Report UYARI "RAM" "$ramGb GB - kind + izleme yigini ayni anda zorlanabilir; birini kapatarak calis" }
else { Report HATA "RAM" "$ramGb GB - yerel Kubernetes icin yetersiz; Developer Sandbox kullan" }

$cores = (Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfLogicalProcessors -Sum).Sum
if ($cores -ge 4) { Report OK "CPU" "$cores mantiksal cekirdek" } else { Report UYARI "CPU" "$cores cekirdek" }

$drive = Get-PSDrive -Name ($Root.Substring(0, 1))
$freeGb = [math]::Round($drive.Free / 1GB, 1)
if ($freeGb -ge 30) { Report OK "Disk ($($drive.Name):)" "$freeGb GB bos" }
elseif ($freeGb -ge 15) { Report UYARI "Disk ($($drive.Name):)" "$freeGb GB bos - buyuk imajlardan (Triton, vLLM) kacin; 'docker system prune' ile yer ac" }
else { Report HATA "Disk ($($drive.Name):)" "$freeGb GB bos - once yer ac" }

try {
  $diskNo = (Get-Partition -DriveLetter $drive.Name -ErrorAction Stop).DiskNumber
  $media = (Get-PhysicalDisk | Where-Object { $_.DeviceId -eq "$diskNo" } | Select-Object -First 1).MediaType
  if ("$media" -eq "HDD") { Report UYARI "Disk turu" "HDD - etcd/kind yavas calisir, kubeadm zaman asimina dusebilir; tek dugumlu kume kullan" }
  elseif ("$media" -eq "SSD") { Report OK "Disk turu" "SSD" }
  else { Report BILGI "Disk turu" "belirlenemedi ($media)" }
} catch { Report BILGI "Disk turu" "okunamadi" }

$gpus = (Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }) -join ", "
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { Report OK "GPU" "NVIDIA bulundu: $gpus" }
else { Report BILGI "GPU" "NVIDIA yok ($gpus) -> GPU konulari: sahte GPU (kind) + Colab/Kaggle/Sandbox" }

# --- Docker / WSL ---
wsl.exe --status *> $null
if ($LASTEXITCODE -eq 0) { Report OK "WSL2" "hazir" } else { Report UYARI "WSL2" "bulunamadi: wsl --install" }

if (Get-Command docker -ErrorAction SilentlyContinue) {
  $ver = docker info --format '{{.ServerVersion}}' 2>$null
  if ($LASTEXITCODE -eq 0 -and $ver) {
    $memGb = [math]::Round([double](docker info --format '{{.MemTotal}}') / 1GB, 1)
    if ($memGb -ge 6) { Report OK "Docker" "motor $ver, $memGb GB bellek" }
    else { Report UYARI "Docker" "motor $ver, yalnizca $memGb GB bellek - .wslconfig ile artir (memory=8GB)" }
    $running = @(docker ps --format "{{.Names}}" 2>$null | Where-Object { $_ })
    $others = @($running | Where-Object { $_ -notlike "mlops-*" })
    if ($others.Count -gt 0) { Report BILGI "Docker konteyner" ("calisan diger: " + ($others -join ", ")) }
    $broken = @(docker ps -a --filter "label=io.x-k8s.kind.cluster=mlops" --format "{{.Names}}:{{.State}}" 2>$null |
                Where-Object { $_ -and $_ -notmatch ":running$" })
    if ($broken.Count -gt 0) { Report UYARI "kind dugumleri" ("calismayan: " + ($broken -join ", ") + " -> kind delete cluster --name mlops") }
  } else { Report HATA "Docker" "kurulu ama calismiyor - Docker Desktop'i ac (gerekirse: wsl --shutdown)" }
} else { Report HATA "Docker" "kurulu degil: winget install Docker.DockerDesktop" }

# --- Araclar ---
$checks = [ordered]@{
  "git"       = @("--version")
  "kubectl"   = @("version", "--client=true")
  "kind"      = @("version")
  "helm"      = @("version", "--short")
  "terraform" = @("version")
  "oc"        = @("version", "--client")
  "k9s"       = @("version", "--short")
}
foreach ($t in $checks.Keys) {
  $v = Tool-Version $t $checks[$t]
  if ($v) { Report OK $t $v }
  elseif ($t -in @("k9s", "oc")) { Report UYARI $t "yok -> .\scripts\setup-platform.ps1" }
  else { Report HATA $t "yok -> .\scripts\setup-platform.ps1" }
}

# --- Python ortami ---
$py = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path $py) {
  $mods = "mlflow,dvc,sklearn,fastapi,httpx,prometheus_client,qdrant_client"
  $missing = & $py -c "import importlib.util as u;print(','.join(m for m in '$mods'.split(',') if u.find_spec(m) is None))"
  if ($missing) { Report UYARI "Python paketleri" "eksik: $missing -> .\scripts\setup-platform.ps1" }
  else { Report OK "Python paketleri" ($mods -replace ",", ", ") }
} else { Report HATA "Python" ".venv yok -> .\setup.ps1" }

if (Test-Path (Join-Path $Root "models\model.joblib")) { Report OK "Model" "models\model.joblib var" }
else { Report UYARI "Model" "egitilmis model yok -> dvc repro" }

# --- Portlar ---
$ports = [ordered]@{ "5050" = "MLflow"; "8000" = "Wine API"; "8080" = "Gateway (kind)"; "8081" = "Gateway (compose)";
                     "9090" = "Prometheus"; "3001" = "Grafana"; "6333" = "Qdrant"; "11434" = "Ollama" }
foreach ($p in $ports.Keys) {
  $c = Get-NetTCPConnection -State Listen -LocalPort ([int]$p) -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($c) {
    $proc = (Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    Report BILGI "Port $p" "dolu ($proc) - $($ports[$p]) icin ayrilmis"
  }
}

# --- Kubernetes kumesi ---
if (Get-Command kind -ErrorAction SilentlyContinue) {
  $clusters = kind get clusters 2>$null
  if ($clusters -contains "mlops") {
    $ready = (kubectl --context kind-mlops get nodes --no-headers 2>$null | Select-String " Ready ").Count
    Report OK "kind kumesi" "mlops: $ready dugum Ready"
    $gpu = (kubectl --context kind-mlops get nodes -o "jsonpath={range .items[*]}{.metadata.name}={.status.allocatable.nvidia\.com/gpu} {end}" 2>$null) -split " " |
           Where-Object { $_ -match "=\d+$" }
    if ($gpu) { Report OK "Sahte GPU" (($gpu -join ", ") + " x nvidia.com/gpu") }
    else { Report BILGI "Sahte GPU" "kurulu degil -> .\scripts\platform-up.ps1 -Gpu" }
    $pods = kubectl --context kind-mlops -n mlops get pods --no-headers 2>$null
    if ($pods) {
      $bad = @($pods | Where-Object { $_ -notmatch "Running|Completed" })
      if ($bad.Count -eq 0) { Report OK "mlops pod'lari" "hepsi calisiyor" }
      else { Report UYARI "mlops pod'lari" ("sorunlu: " + (($bad | ForEach-Object { ($_ -split "\s+")[0] }) -join ", ")) }
    }
  } else { Report BILGI "kind kumesi" "yok -> .\scripts\platform-up.ps1" }
}

# --- Ollama (yerel LLM) ---
try {
  $tags = Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3
  $names = @($tags.models | ForEach-Object { $_.name })
  if ($names -contains "qwen2.5:0.5b") { Report OK "Ollama" ("modeller: " + ($names -join ", ")) }
  else { Report UYARI "Ollama" "calisiyor ama qwen2.5:0.5b yok -> ollama pull qwen2.5:0.5b" }
} catch { Report UYARI "Ollama" "erisilemedi (http://127.0.0.1:11434) - LLM alistirmalari icin Ollama'yi baslat" }

# --- Testler ---
if ($Tests) {
  Push-Location $Root
  & $py -m pytest -q 2>&1 | Select-Object -Last 3 | ForEach-Object { Write-Host "    $_" }
  if ($LASTEXITCODE -eq 0) { Report OK "pytest" "tum testler gecti" } else { Report HATA "pytest" "basarisiz test var" }
  Pop-Location
}

Write-Host ("`nOzet: {0} OK, {1} uyari, {2} hata`n" -f $counts.OK, $counts.UYARI, $counts.HATA)
if ($counts.HATA -gt 0) { exit 1 } else { exit 0 }
