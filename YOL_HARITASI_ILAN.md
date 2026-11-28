# İlana Göre MLOps Yol Haritası (OpenShift · Model Sunumu · GPU · AI Gateway)

Bu dosya, incelediğin iki kurumsal ilanın (on-prem/hibrit ML ve LLM platformu) önceliklerine göre hazırlandı. `EGZERSIZLER.md` temeli (deney takibi, DVC, test) verir; bu dosya ise ilandaki **platform** becerilerini hedefler. Önerilen yol: EGZERSIZLER Seviye 0–2'yi bitir, sonra buraya geç. İki dosya paralel de yürüyebilir.

## Bu dizüstünün gerçekleri

| Durum | Sonuç |
|---|---|
| NVIDIA GPU **yok** (yalnızca Intel tümleşik) | GPU konuları: yerelde **sahte GPU** (zamanlama, kota, operatör mantığı), gerçek CUDA/vLLM/TensorRT için **Colab/Kaggle** (ücretsiz T4) veya **Developer Sandbox** |
| E: diskinde ~38 GB boş | Triton (~15 GB) ve vLLM imajlarını **yerelde çekme**. Her hafta `.\scripts\platform-down.ps1 -Prune` çalıştır. E:'de `Windows.old` klasörü var; Disk Temizleme → "Önceki Windows yüklemeleri" ile yer açabilirsin |
| OpenShift yerelde ağır | Gerçek OpenShift ve OpenShift AI için ücretsiz **Red Hat Developer Sandbox** (30 gün, yenilenebilir). Yerelde aynı kavramları **kind** üzerinde öğren |

## Yeni gelenler (bu klasörde)

```
platform/
  gateway/                 AI Gateway (FastAPI): API anahtarı, rol, model izni, hız sınırı,
                           yönlendirme (klasik ML + OpenAI uyumlu LLM), Prometheus metrikleri, denetim kaydı
  k8s/kind-config.yaml     2 düğümlü yerel küme (worker = sahte GPU düğümü)
  k8s/base/                wine-api + gateway: Deployment, Service, PDB, HPA, NetworkPolicy, Secret
  k8s/overlays/kind/       yerel: namespace (restricted PSS) + NodePort 8080
  k8s/overlays/openshift/  OpenShift: Route (TLS), rastgele UID uyumu, quay.io imajları
  k8s/kserve/              KServe InferenceService (sklearn, RawDeployment) + model PVC
  k8s/gpu/                 sahte GPU operatörü, GPU isteyen pod, MIG örneği, vLLM (gerçek GPU için)
  docker-compose.platform.yml  Kubernetes'siz yığın: wine-api, gateway, Prometheus, Grafana, OTel, Qdrant
  observability/           Prometheus kuralları (alarm), Grafana panosu, OTel Collector
  iac/terraform/           kind kümesi + metrics-server + sahte GPU (kod olarak altyapı)
  iac/ansible/             Linux/GPU düğümü ön hazırlık playbook'u
.gitlab-ci.yml             lint → test → CT (sürekli eğitim) → imaj → OpenShift'e onaylı dağıtım
scripts/setup-platform.ps1 kubectl, kind, helm, terraform, oc, k9s → tools\bin (E: diski)
scripts/doctor.ps1         ortam denetimi (donanım, disk, Docker, araçlar, portlar, küme, Ollama)
scripts/platform-up.ps1    kind kümesi (varsayılan tek düğüm) + imajlar + uygulamalar + duman testi  (-Gpu: sahte GPU, -TwoNodes: 2 düğüm)
scripts/platform-down.ps1  her şeyi kapatır  (-Prune: disk açar)
tests/test_gateway.py      gateway için 13 test (ağ gerektirmez)
```

## İlk kurulum (bir kez, ~20 dk)

```powershell
cd C:\mlops-hands
powershell -ExecutionPolicy Bypass -File .\scripts\setup-platform.ps1
# Yeni bir PowerShell aç (PATH güncellensin)
.\scripts\doctor.ps1 -Tests        # HATA satırı kalmayana kadar düzelt
ollama pull qwen2.5:0.5b           # LLM alıştırmaları için küçük model (~400 MB)
```
Docker Desktop yoksa: `winget install Docker.DockerDesktop`, sonra Settings → Resources → Advanced → Disk image location = `E:\DockerWSL`.

**Kaynak kuralı:** RAM'in kısıtlıysa kind kümesi ile compose yığınını aynı anda açma. Birini kapatıp diğerini aç.

---

## 1 · OpenShift ve Kurumsal Kubernetes — ilanın 1 numaralı eleme kriteri

**OS1 — Yerel küme ve temel nesneler**
`.\scripts\platform-up.ps1` çalıştır, sonra `k9s -n mlops` ile incele. Her nesnenin (Deployment, ReplicaSet, Pod, Service, PDB, HPA, NetworkPolicy, Secret) ne işe yaradığını tek cümleyle yaz. Bir pod'u sil ve kendiliğinden yeniden oluşmasını izle. `kubectl -n mlops scale deploy/wine-api --replicas=0` ile gateway'in nasıl 502 döndüğünü gör.
- **Bitti sayılır:** `doctor.ps1` küme, pod'lar ve gateway için OK veriyor ve yukarıdaki kesintiyi bir alarmla açıklayabiliyorsun.

**OS2 — Güvenlik ve dayanıklılık**
NetworkPolicy'yi test et: geçici bir pod'dan (`kubectl run tmp --rm -it --image=busybox:1.36 -n mlops -- wget -qO- wine-api:8000/health`) wine-api'ye erişim engellenmeli, gateway'den erişim açık olmalı. Engellenmiyorsa nedenini (CNI desteği) araştır. HPA'yı yük altında izle (`kubectl get hpa -w`). Rolling update sırasında PDB'nin etkisini gözle.
- **Bitti sayılır:** "Restricted Pod Security" kurallarının her birini (`runAsNonRoot`, `drop ALL`, `seccomp`, `readOnlyRootFilesystem`) manifestte gösterip neden gerektiğini açıklayabiliyorsun.

**OS3 — Gerçek OpenShift (Developer Sandbox)**
developers.redhat.com/developer-sandbox üzerinden hesap aç. İmajları quay.io'ya push et, `overlays/openshift/kustomization.yaml` içindeki `KULLANICI_ADIN` değerini değiştir. Sonra `oc login` ve `oc apply -k platform\k8s\overlays\openshift` çalıştır. Route üzerinden HTTPS ile gateway'e istek at.
- **Bitti sayılır:** OpenShift'in Kubernetes'ten farklarını kendi deneyiminle anlatabiliyorsun: Route ve Ingress, SCC ve rastgele UID, Project ve Namespace, ImageStream, `oc new-app`/S2I.

**OS4 — OpenShift AI**
Sandbox'ta OpenShift AI panosunu aç. Bir Workbench (Jupyter) oluştur, `wine` modelini orada eğit, bir **Data Science Pipeline** ile `prepare → train` akışını kur ve modeli **model serving** ile yayınla.
- **Bitti sayılır:** Aynı model hem senin kind kümende (KServe) hem OpenShift AI'da servis ediliyor ve iki kurulumu karşılaştıran bir sayfa notun var.

**OS5 — Yüksek erişilebilirlik (kavramsal ve kâğıt üstünde)**
3 control-plane + N worker'lık on-prem bir OpenShift kümesi çiz: etcd quorum, ingress/router, depolama (ODF), GPU worker havuzu, yedekleme. Kind'da `kind-config.yaml`'a 3 control-plane ekleyip bir tanesini durdurarak (`docker stop mlops-control-plane2`) API'nin çalışmaya devam ettiğini gör.
- **Bitti sayılır:** "Bir GPU düğümü çökerse ne olur?" sorusuna adım adım cevap verebiliyorsun.

**Sertifika (tercih sebebi):** İlanda adı geçen sertifika *Red Hat Certified Specialist in OpenShift Administration* (EX280). OpenShift AI için de ayrı bir uzmanlık sınavı var. Sınav kodlarını ve içeriklerini başvurmadan önce redhat.com'dan kontrol et.

---

## 2 · Model Sunumu, Model Registry, Düşük Gecikmeli API

**K1 — Gecikme bütçesi**
Gateway üzerinden yük testi yap (`.\scripts\paket_ekle.ps1 locust`) ve p50/p95/p99 değerlerini Grafana'dan oku. wine-api'ye toplu (batch) istek ile tekil istek arasındaki farkı ölç. uvicorn worker sayısını değiştirip etkisini gör.
- **Bitti sayılır:** "10 eşzamanlı kullanıcıda p95 < 100 ms" gibi bir hedef koydun, ölçtün ve sağlayan ayarı belgeledin.

**K2 — KServe**
KServe'i kind kümene **RawDeployment** modunda kur. Kurulum komutları sürüme göre değiştiği için kserve.github.io'daki güncel "Quickstart / Raw deployment" adımlarını izle. Önce cert-manager gerekir. Sonra `platform/k8s/kserve/` dosyalarını uygula ve modeli PVC'ye kopyala (dosyadaki yorumlarda yazıyor).
Muhtemel tuzak: KServe sklearn sunucusunun scikit-learn sürümü seninkiyle uyuşmayabilir. Hata mesajını oku ve modeli uyumlu sürümle yeniden eğit ya da kendi container'ınla servis et.
- **Bitti sayılır:** Gateway config'ine `wine-kserve` arka ucunu ekledin ve aynı istek iki farklı sunucudan aynı tahmini veriyor. KServe'in V1 ve V2 (Open Inference Protocol) protokollerini karşılaştırabiliyorsun.

**K3 — Model Registry ve sunumu bağlama**
MLflow'daki `@champion` alias'ı değiştiğinde yeni modelin kümeye otomatik çıkmasını sağla. İmaj etiketi model versiyonu olsun; CI/CD ile `kubectl set image` ya da KServe `storageUri` güncellemesi yap. Geri dönüş (rollback) tek komut olmalı.
- **Bitti sayılır:** "Hangi pod hangi model versiyonunu servis ediyor?" sorusunu `/health` yanıtından ve etiketlerden cevaplayabiliyorsun.

**K4 — vLLM (gerçek GPU'da: Colab ya da Kaggle)**
Colab'da T4 GPU seç. `pip install vllm` ile kurup `Qwen/Qwen2.5-0.5B-Instruct` modelini OpenAI uyumlu sunucu olarak başlat. Eşzamanlı 1, 8 ve 32 istekte throughput ve TTFT (ilk token gecikmesi) ölç. `--gpu-memory-utilization` ve `--max-model-len` ayarlarının etkisini tabloya dök. Aynı ölçümü yerelde Ollama ile yap ve karşılaştır.
- **Bitti sayılır:** "vLLM neden hızlı?" sorusuna PagedAttention ve continuous batching ile cevap verebiliyorsun ve elinde kendi ölçüm tablon var.

**K5 — Triton (gerçek GPU'da)**
Colab'da Triton Inference Server ile bir ONNX modeli servis et (wine modelini `skl2onnx` ile ONNX'e çevirebilirsin). **Dynamic batching** ve **model repository** yapısını öğren, `perf_analyzer` ile ölç.
- **Bitti sayılır:** vLLM, Triton, KServe ve FastAPI'nin hangisinin ne zaman seçileceğini anlatan 1 sayfalık bir karar tablon var.

---

## 3 · On-Prem GPU Altyapısı ve NVIDIA Yığını

**G1 — GPU zamanlama (yerel, sahte GPU)**
`.\scripts\platform-up.ps1 -Gpu` çalıştır, sonra `kubectl apply -n mlops -f platform\k8s\gpu\gpu-test-pod.yaml`. Önce 4, sonra 5 GPU isteyen pod'lar oluştur ve 5.'nin `Pending` kaldığını gör. Namespace'e `ResourceQuota` ile `requests.nvidia.com/gpu: 2` sınırı koy.
- **Bitti sayılır:** Device plugin, node allocatable ve extended resource kavramlarını açıklayabiliyorsun. Taint/toleration ile GPU düğümüne yalnızca GPU iş yüklerinin gitmesini sağladın.

**G2 — GPU Operator mimarisi (okuma ve çizim)**
NVIDIA GPU Operator'ün bileşenlerini (driver, container toolkit, device plugin, DCGM exporter, MIG manager, GFD) bir diyagramda göster. Sahte operatörün bunlardan hangilerini taklit ettiğini, hangilerini etmediğini yaz.
- **Bitti sayılır:** "Sürücü, CUDA ve GPU Operator uyumsuzluğu" sorununu nasıl teşhis edeceğini adım adım anlatabiliyorsun (`nvidia-smi`, `kubectl describe node`, operator pod logları).

**G3 — MIG ve kapasite planlama (kâğıt üstünde ve hesapla)**
A100 80 GB için MIG profillerini (1g.10gb … 7g.80gb) ve hangi kombinasyonların birlikte kullanılabildiğini çıkar. Bir senaryoyu hesapla: "8 küçük model + 1 adet 7B LLM, p95 < 300 ms". FP16, INT8 ve INT4 için bellek ihtiyacını (parametre × bayt + KV cache) bir Python betiğiyle hesapla.
- **Bitti sayılır:** Bir donanım öneri dokümanın var: kaç GPU, hangi MIG bölümlemesi, gerekçe, maliyet.

**G4 — TensorRT (Colab)**
Küçük bir modeli (örneğin ResNet ya da bir BERT) ONNX → TensorRT'ye çevir, FP32/FP16/INT8 gecikmelerini karşılaştır.
- **Bitti sayılır:** Hızlanma oranlarını ve doğruluk kaybını gösteren bir tablon var.

---

## 4 · AI Gateway, Güvenli Erişim, İleri Python/Linux

Başlangıç noktası: `platform/gateway/app.py` (çalışıyor, 13 testi var). Önce kodu baştan sona oku.

**A1 — Gateway'i tanı**
Compose yığınını aç: `docker compose -f platform\docker-compose.platform.yml up -d --build`. `make_key.py` ile yeni bir ekip anahtarı üret ve config'e ekle. Yetkisiz model, yanlış rol, hız sınırı ve büyük batch senaryolarını `/docs` üzerinden dene, sonuçları Grafana'da gör.
- **Bitti sayılır:** Her HTTP kodunun (401/403/404/413/429/502) hangi kod satırından geldiğini gösterebiliyorsun.

**A2 — Kurumsal kimlik doğrulama**
API anahtarına ek olarak **JWT/OIDC** desteği ekle. Yerelde Keycloak container'ı kullan. Rolleri token'daki claim'lerden al. Kubernetes'te anahtarları Secret'tan okuyup (gerçek ortamda Vault ya da External Secrets) imaja gömme.
- **Bitti sayılır:** Keycloak'tan alınan token ile `chat` rolü olan kullanıcı LLM'e erişiyor, olmayan 403 alıyor ve bunun testi var.

**A3 — Çoklu replika**
Hız sınırlayıcıyı Redis'e taşı (Lua script ya da atomik INCR + EXPIRE), gateway'i 3 replikaya çıkar.
- **Bitti sayılır:** 3 replikada toplam limit doğru uygulanıyor (yük testiyle kanıtla).

**A1+ — Hızlı hata ve devre kesici** ✅ *(yapıldı)*
`timeout_s: 3` ve `circuit` ayarı (3 hata → 15 sn açık → tek deneme isteği). Metrikler: `gateway_circuit_open`, `gateway_circuit_rejected_total`. Testleri: `tests/test_gateway.py` içindeki `test_devre_*`.

**A4 — LLM'e özel gateway özellikleri**
Streaming (SSE) desteği, ekip başına **token kotası** (yanıttaki `usage` alanından), istem (prompt) içinde kişisel veri (TCKN, e-posta, telefon) maskeleme, model yedeği (fallback: vLLM düşerse Ollama).
- **Bitti sayılır:** Her özelliğin testi var ve denetim kaydında prompt içeriği hiç görünmüyor.

**A5 — Linux ve shell**
WSL'de (Ubuntu) `doctor.ps1`'in Linux eşdeğerini bash ile yaz: `set -euo pipefail`, `trap`, fonksiyonlar, renkli çıktı, çıkış kodları. `systemd` servis dosyası ile gateway'i WSL'de servis olarak çalıştır.
- **Bitti sayılır:** `shellcheck` hiç uyarı vermiyor ve servis yeniden başlatmada otomatik ayağa kalkıyor.

---

## 5 · CI/CD/CT ve Kod Olarak Altyapı

**C1 — GitLab CI**
gitlab.com'da ücretsiz bir proje aç ve depoyu push et. `.gitlab-ci.yml` hattının yeşile döndüğünü gör. `params.yaml` değiştiğinde `continuous-training` işinin tetiklendiğini doğrula, ayrıca zamanlanmış (schedule) bir CT çalıştırması ekle.
- **Bitti sayılır:** Model kalitesi eşiğin altına düşen bir değişiklik hattı durduruyor.

**C2 — GitHub Actions ve Argo Workflows / Kubeflow Pipelines**
Aynı hattı GitHub Actions'a taşı. Ardından eğitimi kind kümesinde **Argo Workflows** ile (ya da OpenShift AI'da Data Science Pipelines ile, ki o da KFP tabanlı) bir DAG olarak çalıştır.
- **Bitti sayılır:** CI aracının neyi, iş akışı motorunun neyi yaptığını ayırt edebiliyorsun.

**I1 — Terraform**
`platform\iac\terraform` içinde `terraform init` ve `terraform apply` çalıştır (`mlops-tf` adlı ikinci bir küme kurar, RAM'e dikkat et). `terraform plan` çıktısını oku, `enable_fake_gpu=false` ile farkı gör ve `destroy` et. State dosyasının ne olduğunu ve neden paylaşılan bir backend'de tutulduğunu öğren.
- **Bitti sayılır:** `platform-up.ps1`'in yaptığı her şey (uygulama manifestleri dahil) Terraform'da tanımlı ve "neden immutable altyapı?" sorusuna cevabın var.

**I2 — GitOps (Argo CD)**
Argo CD'yi kind'a kur ve `overlays/kind` dizinini Git'ten senkronize et. Elle yapılan `kubectl edit` değişikliğinin geri alındığını (drift düzeltme) gözle.
- **Bitti sayılır:** Dağıtım artık `kubectl apply` ile değil, `git push` ile oluyor.

**I3 — Ansible**
WSL'de `ansible-galaxy collection install -r requirements.yml`, ardından `ansible-playbook -i inventory.ini gpu-node.yml --check --diff` çalıştır. Playbook'u role yapısına çevir (`roles/k8s_node`), idempotent olduğunu iki kez çalıştırarak kanıtla.
- **Bitti sayılır:** İkinci çalıştırmada `changed=0` görüyorsun.

---

## 6 · Gözlemlenebilirlik, Data Drift, Model Bozulması

**O1 — Metrikler ve alarmlar**
Grafana'daki "AI Gateway" panosunu yük altında izle. `alerts.yml`'deki kuralları tetikle (wine-api'yi durdur) ve Prometheus → Alerts sayfasında gör. Alertmanager ekle.
- **Bitti sayılır:** Her alarmın bir runbook'u var: ne demek, nasıl teşhis edilir, nasıl düzeltilir.

**O2 — Kaynak izleme**
Kind'da kube-prometheus-stack kur ve pod CPU/bellek kullanımını gör. Kaynak isteklerini (`requests`/`limits`) ölçümlere göre yeniden ayarla. Gerçek GPU'da DCGM exporter'ın hangi metrikleri verdiğini (kullanım oranı, bellek, sıcaklık) dokümandan çıkar.
- **Bitti sayılır:** "Bu pod'a neden 512Mi verdim?" sorusunu ölçümle cevaplayabiliyorsun.

**O3 — OpenTelemetry**
Gateway'e OpenTelemetry enstrümantasyonu ekle (`opentelemetry-instrumentation-fastapi` ve `-httpx`), izleri compose'daki collector'a gönder, sonra Jaeger ya da Tempo ekle. Bir isteğin gateway → wine-api yolunu tek bir trace'te gör.
- **Bitti sayılır:** `x-request-id` ile trace id ilişkilendirilmiş durumda.

**O4 — Drift ve model bozulması**
Gateway'den geçen istekleri (özellik değerlerini) kaydet. Evidently ile eğitim dağılımına karşı drift raporu üret. Drift'i simüle et ve bir Prometheus metriğine (`model_drift_score`) çevirip alarm bağla. Gerçek etiket geldiğinde doğruluğu yeniden ölçen (model decay) bir iş yaz.
- **Bitti sayılır:** Drift alarmı → CT hattı → yeni challenger zinciri uçtan uca bir kez çalıştı.

---

## 7 · GenAI Veri Katmanı (RAG)

**R1 — Vektör veritabanı**
Compose'daki Qdrant'ı kullan. Kendi notlarını ya da bu repodaki `.md` dosyalarını parçala (chunking), Ollama embedding modeliyle (`ollama pull nomic-embed-text`) vektörleştir ve Qdrant'a yaz.
- **Bitti sayılır:** Bir soruya en alakalı 3 parçayı skorlarıyla döndüren bir betiğin var.

**R2 — RAG servisi gateway arkasında**
Bir `rag-api` servisi yaz: soru → Qdrant'tan bağlam → gateway üzerinden LLM. Gateway'e `rag` rolü ekle. Kaynak dokümanları DVC ile versiyonla, böylece hangi indeksin hangi doküman sürümünden üretildiği belli olsun.
- **Bitti sayılır:** Bir yanıtın hangi dokümanlardan üretildiği gösteriliyor ve doküman güncellenince indeks yeniden üretiliyor.

**R3 — Feature store (kavramsal ve küçük deneme)**
Feast'i yerelde kur. Wine özelliklerini offline/online store'a yaz ve online servis sırasında çek. Training-serving skew'u feature store'un nasıl çözdüğünü açıkla.
- **Bitti sayılır:** Feature store ile vektör veritabanının farkını anlatabiliyorsun.

---

## 8 · Fark Yaratanlar (düşük öncelik)

- **Yönetilen bulut:** AWS SageMaker, Azure ML ya da Vertex AI'ın ücretsiz katmanında aynı wine modelini eğitip endpoint olarak yayınla. EKS/AKS/GKE ile kind arasındaki farkları not et.
- **Huawei Cloud / Ascend:** ModelArts ve CANN mimarisini dokümandan oku. CUDA ile kavram eşlemesi yapan bir tablo hazırla.
- **Dağıtık fine-tuning:** Kaggle'da 2×T4 ile küçük bir modelde DeepSpeed ZeRO-2 ile LoRA fine-tuning yap. Megatron-LM'in tensor ve pipeline paralelliğini kavramsal olarak açıkla.

---

## 12 haftalık plan (haftada ~10 saat)

| Hafta | Odak | Alıştırmalar |
|---|---|---|
| 1 | Kurulum + temel | setup-platform, doctor, EGZERSIZLER S0–S1 |
| 2 | Kubernetes temeli | OS1, OS2, A1 |
| 3 | OpenShift | OS3, OS4 (Sandbox) |
| 4 | Model sunumu I | K1, K2 |
| 5 | Model sunumu II | K3, K4 (Colab) |
| 6 | GPU | G1, G2, G3 |
| 7 | AI Gateway güvenliği | A2, A3 |
| 8 | LLM gateway | A4, A5 |
| 9 | CI/CD/CT | C1, C2 |
| 10 | IaC + GitOps | I1, I2, I3 |
| 11 | Gözlemlenebilirlik | O1, O3, O4 |
| 12 | RAG + portfolyo | R1, R2, portfolyo README'si |

**Portfolyo:** Bu repoyu GitHub/GitLab'da herkese açık tut. README'ye bir mimari diyagram, `doctor.ps1` çıktısı, Grafana ekran görüntüsü, vLLM ölçüm tablosu ve GPU kapasite dokümanını koy. Mülakatta "OpenShift'te ne yaptın?" sorusuna bu repo üzerinden somut cevap verebilirsin.

Bir alıştırmayı bitirdiğinde ya da takıldığında "OS2'yi bitirdim, kontrol et" diye yazman yeterli.
