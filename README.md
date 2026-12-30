# MLOps Hands-On Ortamı (C:\mlops-hands)

Her şey bu klasörün içine kurulur. Python, paketler, önbellekler ve deney kayıtları C: diskine yazılmaz.

> **Ortamı kendin işletmek için:** [`SENARYOLAR.md`](SENARYOLAR.md) — OpenShift'te 12 uygulamalı senaryo
> (ölçekleme, arıza, rollback, LLM yönlendirme, RAG, drift, anahtar rotasyonu, DR).
> Diğer dokümanlar: [`YOL_HARITASI_ILAN.md`](YOL_HARITASI_ILAN.md) · [`KAPASITE_PLANI.md`](KAPASITE_PLANI.md) · [`BULUT_ESLEME.md`](BULUT_ESLEME.md)

## Kurulum (bir kez)
PowerShell aç:
```powershell
cd C:\mlops-hands
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
Betik şunları yapar:
1. `uv` aracını `tools\uv` içine indirir.
2. Python 3.11'i `tools\python` içine kurar.
3. `.venv` sanal ortamını oluşturup paketleri kurar.
4. Git/DVC'yi başlatır, ilk modeli eğitir ve testleri çalıştırır.

> DVC için Git gerekir. Git yüklü değilse: `winget install Git.Git`

## Günlük kullanım
```powershell
C:\mlops-hands\.venv\Scripts\Activate.ps1   # ortamı aç
python src\prepare_data.py                  # veriyi hazırla
python src\train.py                         # eğit + MLflow'a kaydet
dvc repro                                   # tüm pipeline'ı (prepare -> train) çalıştır
pytest                                      # model kalitesi + API testleri
.\scripts\mlflow_ui.ps1                     # http://127.0.0.1:5050
.\scripts\serve.ps1                         # http://127.0.0.1:8000/docs
```
`params.yaml` içindeki değerleri değiştirip `dvc repro` çalıştır. Sonra MLflow'da deneyleri karşılaştırabilirsin.

## Docker (isteğe bağlı)
Docker Desktop açıkken:
```powershell
docker compose up --build
```
Bu komut MLflow sunucusunu (5050) ve model API'sini (8000) container olarak başlatır.

## Klasör yapısı
| Yol | İçerik |
|---|---|
| `src/` | prepare_data.py, train.py, serve.py |
| `tests/` | pytest testleri |
| `data/` | ham ve işlenmiş veri (DVC ile takip edilir) |
| `models/` | eğitilmiş model |
| `mlruns/` | MLflow deney kayıtları |
| `params.yaml`, `dvc.yaml` | pipeline parametreleri ve aşamaları |
| `tools/`, `.cache/` | uv, Python ve paket önbellekleri |

## Platform katmani (ilan odakli)
Kurumsal MLOps ilanlarina gore eklenen katman: OpenShift/Kubernetes, KServe, sahte GPU, AI Gateway,
Prometheus/Grafana/OTel, Qdrant, Terraform, Ansible, GitLab CI. Ayrinti ve alistirmalar: `YOL_HARITASI_ILAN.md`.
```powershell
.\scripts\setup-platform.ps1     # kubectl, kind, helm, terraform, oc, k9s -> tools\bin
.\scripts\doctor.ps1 -Tests      # ortam denetimi
.\scripts\platform-up.ps1 -Gpu   # yerel kind kumesi + uygulamalar + sahte GPU
.\scripts\platform-down.ps1      # kapat
```
