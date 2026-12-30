# İlana Göre MLOps Yol Haritası (OpenShift · Model Sunumu · GPU · AI Gateway)

Bu dosya, incelediğin kurumsal ilanların (on-prem/hibrit ML, LLM platformu, hibrit/çoklu bulut GPU platformu, on-prem agent platformu, AI veri mimarisi ve GenAI mühendisliği) önceliklerine göre hazırlandı. `EGZERSIZLER.md` temeli (deney takibi, DVC, test) verir; bu dosya ise ilandaki **platform** becerilerini hedefler. Önerilen yol: EGZERSIZLER Seviye 0–2'yi bitir, sonra buraya geç. İki dosya paralel de yürüyebilir.

## Bu dizüstünün gerçekleri

| Durum | Sonuç |
|---|---|
| NVIDIA GPU **yok** (yalnızca Intel tümleşik) | GPU konuları: yerelde **sahte GPU** (zamanlama, kota, operatör mantığı), gerçek CUDA/vLLM/TensorRT için **Colab/Kaggle** (ücretsiz T4) veya **Developer Sandbox** |
| E: diskinde ~38 GB boş | Triton (~15 GB) ve vLLM imajlarını **yerelde çekme**. Her hafta `.\scripts\platform-down.ps1 -Prune` çalıştır. E:'de `Windows.old` klasörü var; Disk Temizleme → "Önceki Windows yüklemeleri" ile yer açabilirsin |
| OpenShift yerelde ağır | Gerçek OpenShift ve OpenShift AI için ücretsiz **Red Hat Developer Sandbox** (30 gün, yenilenebilir). Yerelde aynı kavramları **kind** üzerinde öğren |

## İlerleme durumu (Kasım 2026)

| Alan | Durum | Kanıt |
|---|---|---|
| Temel ML yaşam döngüsü | ✅ | `src/`, MLflow registry, DVC, pytest, ruff |
| AI Gateway + devre kesici (A1, A1+) | ✅ | `platform/gateway/`, 17 gateway testi |
| GitHub Actions CI | ✅ | `.github/workflows/ci.yml` (yeşil) |
| OpenShift dağıtımı (OS3) | ✅ | `scripts/openshift-deploy.ps1`, Route + TLS |
| NetworkPolicy + HPA testi (OS2) | ✅ | `scripts/os2-test.ps1`, HPA 2→5 |
| OpenShift AI workbench'te eğitim | ✅ | `wine-wb`, accuracy 1.0 |
| ONNX dönüşümü | ✅ | `src/export_onnx.py` (uyum 1.0) |
| Model serving (OS4) | ✅ 30.12.2026 | `scripts/os4-serve.ps1`, `platform/openshift-ai/` — S3 (rclone) + cluster içi eğitim Job'u + MLServer `wine-sklearn`, test `predict [0, 1, 2]` ~32 ms |
| Gateway → OpenShift AI modeli (KServe V2) | ✅ 30.12.2026 | `v2_backends` (gateway), `gateway-e2e-test-job.yaml`: Route → gateway → `wine-classifier` + `wine-sklearn`, ikisi de `[0, 1, 2]` |
| LLM serving (L1, CPU) | ✅ 30.12.2026 | `scripts/llm-serve.ps1`, `qwen-isvc.yaml`: Qwen2.5-0.5B-Instruct, vLLM (CPU) + gateway `/v1/chat/completions`, ~12–15 token/sn, Gen AI studio'da AI asset olarak listeleniyor; Playground (Tech Preview) sohbeti sandbox'ta HTTP 500 veriyor, istek Llama Stack'e ulaşmadan panonun arka ucunda düşüyor |
| LLM yönlendirme + önbellek + token/maliyet (L2, L5-metrik) | ✅ 31.12.2026 | `model: auto` → kısa/uzun/anahtar kelimeye göre model; `x-cache` MISS 2,6 sn → HIT 0,5 sn; `gateway_tokens_total`, `gateway_cost_usd_total`, `gateway_route_total` canlıda doğrulandı |
| Retry + fallback (L9) | ✅ 31.12.2026 | Bağlantı hatasında jitter'lı yeniden deneme, 502/503'te yedek model (`x-gateway-fallback`), 30 gateway testi |
| Yük testi (K1, L6) | ✅ 31.12.2026 | `src/loadtest.py`: sklearn 12,9 RPS p95 164 ms · LLM ~14 token/sn · demo anahtarında rate limit 429'u gözlendi |
| Drift tespiti (O4) | ✅ 31.12.2026 | `src/drift.py` (PSI + KS) → `reports/drift.prom` (`model_drift_score`); simülasyonda alcohol/color_intensity/proline alarmı |
| Veri kalitesi kapısı (D4) | ✅ 31.12.2026 | `src/validate_data.py`, `prepare_data.py` her çalıştırmada kontrol eder |
| GPU kapasite planı (G3) | ✅ 31.12.2026 | `src/gpu_capacity.py` + `KAPASITE_PLANI.md` (MIG dilim seçimi) |
| RAG + değerlendirme (R1, R2, L10) | ✅ 31.12.2026 | `src/rag.py` (BM25) + `rag_eval.yaml`: hit@3 = 1,0, MRR = 0,95; canlıda gateway üzerinden Qwen ile cevap + kaynak |
| CT pipeline tanımı (C3) | 🟡 31.12.2026 | `pipelines/train_pipeline.py` → derlenmiş `train_pipeline.yaml` (kalite kapısı f1 ≥ 0,9). Sandbox'ta çalıştırmak için Pipeline server gerekli; CPU kotası Playground pod'larıyla dolu |
| Bulut eşleme (M2) | ✅ 31.12.2026 | `BULUT_ESLEME.md` (SageMaker / Azure ML / Vertex / ModelArts + Ascend↔NVIDIA) |
| Kendi başına işletme senaryoları | ✅ 31.12.2026 | `SENARYOLAR.md`: 12 senaryo (ölçekleme, self-healing, devre kesici, rollback, LLM, RAG, drift, anahtar rotasyonu, kota, DR) |
| Diğer her şey | ⏳ | L3/L4 (MCP + agent), L7 canary, L8 golden path, O3 OTel, D1 Kafka, I4 bulut IaC |

**OS4'ten çıkan dersler (mülakatta anlat):**
- **MinIO artık imaj yayınlamıyor:** `quay.io/minio/minio` ve `docker.io/minio/minio` çekilemedi. Aynı servis adı ve portta `rclone serve s3` ile S3 uyumlu depo kuruldu; bağlantı ve kod değişmedi.
- **OVMS ağaç modellerini çalıştıramıyor:** skl2onnx çıktısındaki `ai.onnx.ml.TreeEnsembleClassifier` operatörünün OpenVINO'da dönüşüm kuralı yok. Doğru araç, sklearn/XGBoost/LightGBM için **MLServer** runtime'ı. OVMS derin öğrenme modelleri içindir.
- **Pickle sürüm uyumu:** Model, sunucu imajındaki scikit-learn sürümüyle (1.9.0) eğitildi. Bunun için Job'un initContainer'ı sürümü sunucu imajından okuyor.
- **Sihirbazın arkası:** Panodaki "Deploy model" bir `ServingRuntime` (şablondan kopya) ve bir `InferenceService` oluşturuyor. Bağlantı ise etiketli bir `Secret`; KServe S3 anotasyonlarıyla aynı Secret model indirmede de kullanılabiliyor.
- **Tek giriş noktası, farklı sunucular:** Gateway, istemcinin gönderdiği JSON listesini KServe V2 tensörüne çeviriyor. İstemci, modelin kendi FastAPI servisimizde mi yoksa OpenShift AI'da (MLServer) mı çalıştığını bilmiyor; aynı anahtar, aynı gövde, aynı yanıt biçimi. İlk ölçümde MLServer ~47 ms, wine-api ilk (soğuk) istekte ~2,3 sn (model ilk istekte yükleniyor; "warm-up" ya da başlangıçta yükleme ile düzelir).
- **OpenShift rastgele UID:** Gateway imajı ilk denemede `Permission denied: /app/app.py` ile çöktü; dosyalar yalnızca sahibine okunabilirdi. Dockerfile'a `RUN chmod -R a+rX /app` eklendi.
- **Görünmeyen kota tüketicisi:** KServe'in model indirme container'ına (storage-initializer) bu cluster'da 24 GiB bellek limiti veriliyor. Init container limiti pod'un kota hesabına girdiği için küçük bir sklearn modeli 30 GiB'lık kotanın 24 GiB'ını tüketti, LLM pod'u `exceeded quota` aldı. Modeller PVC'ye taşınıp `pvc://` ile sunulunca init container kalktı, kullanım 26 GiB → 9 GiB'a indi. Ders: kota sorunlarında `oc describe quota` + pod başına `limits` dökümü (init container'lar dahil).
- **Dar kotada RollingUpdate takılır:** Yeni pod, eskisi kapanmadan kota istediği için açılamadı. LLM için `deploymentStrategy: Recreate` (kısa kesinti) ya da kota planında "surge" payı bırakmak gerekiyor.
- **Playground bağlantısı = bir etiket:** "Add as AI asset endpoint" kutusu, InferenceService'e `opendatahub.io/genai-asset: "true"` etiketi koyuyor (panonun kodundan bulundu).
- **0.5B model sınırları:** İngilizce cevaplar makul, Türkçe cevaplar zayıf. Model seçimi (L2: yönlendirme) ve GPU'da daha büyük model ihtiyacı burada somutlaşıyor.
- **Sandbox sıfırlanır:** Süre dolup yeniden başlayınca proje boşaltıldı. Her şeyin script ve YAML olarak depoda olması, kurulumu dakikalar içinde geri getirdi.

## İlan 3 eşleştirmesi (hibrit OpenShift + çoklu bulut + NVIDIA GPU)

| İlan maddesi | Bu repoda karşılığı | Kapatan alıştırma |
|---|---|---|
| OpenShift + EKS/AKS/GKE/CCE | OS1–OS4 | **I4** (bulut K8s modülleri, yalnızca `plan`) |
| CUDA, TensorRT, MIG | G1–G4 | **G3** kapasite dokümanı, **G4** TensorRT |
| SageMaker / Azure ML / Vertex / ModelArts | — | **M1** (Azure ML), **M2** (kavram eşlemesi) |
| MLflow, Kubeflow, Argo, GitLab CI | MLflow ✅, GitHub Actions ✅ | **C1** GitLab CI, **C3** Data Science Pipelines |
| Triton, vLLM, KServe, FastAPI | FastAPI ✅, KServe/OVMS 🔄 | **K6** Triton (OpenShift AI, CPU), K4 vLLM |
| Prometheus, Grafana, OTel, drift | metrikler ✅ | **O3** OTel tracing, **O4** drift |
| Terraform / Ansible / Pulumi | iskelet ✅ | I1, I3, **I4** |
| DVC, feature store, vektör DB | DVC ✅, Qdrant 🟡 | R1, **R3** (OpenShift AI içinde Feast) |
| EX280 sertifikası | — | Red Hat Academy (öğrenci indirimi) |

Dürüst sınırlar: fiziksel çoklu GPU kümesi, Ascend NPU ve 3–6 yıl deneyim laboratuvarda kanıtlanamaz. Bunlar için mülakatta kavramsal bilgi (G2, G3, M2) ve mevcut ops deneyimini "ağır iş yüklerini destekleyen DevOps" olarak anlatmak gerekir.

## İlan 4–6 eşleştirmesi

**İlan 4 — Agent platformu / LLMOps (on-prem, regüle sektör).** Şimdiye kadarki en uygun ilan: gateway, devre kesici, audit log, OpenShift ve gözlemlenebilirlik çalışmaları doğrudan bu ilanın diliyle örtüşüyor.

| İlan maddesi | Karşılığı | Kapatan alıştırma |
|---|---|---|
| Agent'ları üretime almak: rollout, rollback, DR | HPA, PDB, rollout restart ✅ | **L7** canary + rollback + yedekleme |
| vLLM: GPU, batching, quantization, LoRA, çoklu model | — | K4, **L1** |
| Yük, stres ve soak testi; TTFT, ITL, kapasite planı | — | K1, **L6** (k6/Locust + GuideLLM) |
| Token, maliyet, agent/tool-call trace telemetrisi | gateway metrikleri ✅ | O3, **L5** (Langfuse/Phoenix + OTel GenAI) |
| Timeout, retry/backoff, devre kesici, kademeli bozulma | timeout + devre kesici ✅ | **L9** retry + fallback |
| Agent/MCP kimlik doğrulama, secret, ağ izolasyonu, audit, PII | anahtar/rol, NetworkPolicy, audit ✅ | A2, A4, **L3** |
| Agent runtime: tool calling, MCP, hafıza, guardrail, sandbox | — | **L3**, **L4** |
| Golden path, SDK, CLI, düşük kodlu arayüz | script'ler 🟡 | **L8** |
| Python + test, Helm/Operator, GPU scheduling | Python/pytest ✅, Kustomize ✅ | **L8** Helm, G1, G3 |
| PostgreSQL, Redis, Kafka, async, gRPC | async FastAPI/httpx ✅ | A3 (Redis), **D1** (Kafka + Postgres) |
| Artı puanlar: Langflow/Dify/n8n, air-gapped, Tekton/ArgoCD, chaos | — | L8, I2, **L7** (chaos) |

**İlan 5 — AI veri mimarisi (Hadoop/Spark, gerçek zamanlı).** Bu ilan veri mühendisliği ağırlıklı ve 6 yıl Hadoop deneyimi istiyor. Laboratuvar bu açığı kapatamaz, ama MLOps/DataOps ve olay güdümlü mimari tarafı gösterilebilir.

| İlan maddesi | Karşılığı | Kapatan alıştırma |
|---|---|---|
| Gerçek zamanlı, olay güdümlü mimari | — | **D1** Kafka |
| Airflow / iş akışı yönetimi | DVC, KFP (C3) | **D2** Airflow |
| Spark, Hive/Impala, Cloudera | — | **D3** (PySpark + kavramsal) |
| Veri kalitesi, maliyet, SLA | — | **D4** veri kalitesi |
| Docker/K8s, hibrit bulut, mikroservis | ✅ | — |
| Java/Scala, GAN/RL | — | Laboratuvar dışı |

**İlan 6 — GenAI mühendisi (Oredata).** LLM uygulaması geliştirme ağırlıklı.

| İlan maddesi | Karşılığı | Kapatan alıştırma |
|---|---|---|
| LLM serving (vLLM/Triton/HF), GPU bellek, gecikme, eşzamanlılık | — | K4, K6, **L1**, G3 |
| Quantization, batching, caching, model seçimi | — | **L1**, **L2** |
| RAG: doküman işleme, embedding, arama, getirme kalitesi | Qdrant 🟡 | R1, R2, **L10** (RAG değerlendirme) |
| Model seçimi ve yönlendirme (routing) | gateway yönlendirmesi ✅ | **L2** |
| Agent, tool calling, dış sistem entegrasyonu | — | **L3**, **L4** |
| Python, API, test, Git, CI/CD | ✅ | — |

**Altı ilanın ortak çekirdeği:** OpenShift/Kubernetes, LLM serving (vLLM), RAG + vektör DB, gözlemlenebilirlik ve CI/CD. Sıralamada bunlara öncelik ver. Agent/MCP (İlan 4 ve 6) ikinci büyük kümeyi oluşturuyor.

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

**K6 — Triton (OpenShift AI, CPU)**
OS4'teki ONNX modelini (`models/onnx/wine/1/model.onnx`) aynı MinIO bucket'ından Triton ile de sun. OpenShift AI'da hazır bir Triton runtime yoksa `ServingRuntime` nesnesini kendin tanımla (Triton imajı, `--model-repository=/mnt/models`). Triton, model klasöründe `config.pbtxt` ister: `platform: "onnxruntime_onnx"`, girdi `X` (FP32, [-1, 13]), çıktılar `label` ve `probabilities`. Dynamic batching'i aç.
- **Bitti sayılır:** Aynı istek OVMS, Triton ve FastAPI'den aynı sınıfı döndürüyor ve üçünün p95 gecikmesi bir tabloda.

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

**C3 — Data Science Pipelines (OpenShift AI)**
`prepare → train → export_onnx → upload` adımlarını KFP v2 SDK ile bir pipeline olarak yaz ve OpenShift AI'a yükle. Bu pipeline'lar arka planda Argo Workflows ile çalışıyor. Haftalık bir zamanlanmış çalıştırma (CT) ekle. Bir kalite eşiği koy: f1 değeri eşiğin altındaysa upload adımı çalışmasın.
- **Bitti sayılır:** Pipeline çalıştırması yeni bir model sürümünü MinIO'ya koyuyor ve deploy edilmiş model bunu yeniden yükleyince otomatik güncelleniyor.

**I4 — Bulut Kubernetes modülleri (para harcamadan)**
`platform/iac/terraform/cloud/` altında EKS (AWS) ve AKS (Azure) için küçük modüller yaz: VPC/VNet, node grubu, ayrı bir GPU node havuzu (taint ile), kayıt deposu (ECR/ACR). Sadece `terraform init`, `validate` ve `plan` çalıştır; `apply` yok. `tflint` ve `checkov` ile tara.
- **Bitti sayılır:** Aynı uygulamanın on-prem (OpenShift) ve bulut (EKS/AKS) dağıtım farklarını tek sayfada gösterebiliyorsun.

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
Feast'i yerelde ya da OpenShift AI'ın kendi feature store bileşeniyle (Feast tabanlı, panoda varsa) kur. Wine özelliklerini offline/online store'a yaz ve online servis sırasında çek. Training-serving skew'u feature store'un nasıl çözdüğünü açıkla.
- **Bitti sayılır:** Feature store ile vektör veritabanının farkını anlatabiliyorsun.

---

## 8 · Fark Yaratanlar (düşük öncelik)

**M1 — Azure ML (Azure for Students)**
Öğrenci hesabıyla (kredi kartı gerekmez) Azure ML çalışma alanı aç. Wine modelini MLflow formatında kaydet ve bir **managed online endpoint** olarak yayınla. Gateway config'ine `wine-azure` arka ucunu ekle. İş bitince endpoint'i sil (kredi tüketir).
- **Bitti sayılır:** Aynı istek gateway üzerinden OpenShift'e ve Azure'a yönlendirilebiliyor. Bu, hibrit topolojinin küçük bir kanıtı.

**M2 — Bulut AI servisleri kavram eşlemesi**
SageMaker, Azure ML, Vertex AI ve Huawei ModelArts için tek bir tablo hazırla: deney takibi, registry, eğitim işi, online/batch endpoint, pipeline, izleme. Her satırda OpenShift AI karşılığını da yaz. Ascend için CANN ↔ CUDA ve MindSpore/torch_npu ↔ PyTorch eşlemesini ekle.
- **Bitti sayılır:** "Bu modeli Huawei Cloud'a taşısak neler değişir?" sorusuna yapılandırılmış bir cevabın var.

- **Yönetilen bulut:** AWS SageMaker, Azure ML ya da Vertex AI'ın ücretsiz katmanında aynı wine modelini eğitip endpoint olarak yayınla. EKS/AKS/GKE ile kind arasındaki farkları not et.
- **Huawei Cloud / Ascend:** ModelArts ve CANN mimarisini dokümandan oku. CUDA ile kavram eşlemesi yapan bir tablo hazırla.
- **Dağıtık fine-tuning:** Kaggle'da 2×T4 ile küçük bir modelde DeepSpeed ZeRO-2 ile LoRA fine-tuning yap. Megatron-LM'in tensor ve pipeline paralelliğini kavramsal olarak açıkla.

---

## 9 · LLMOps ve Agent Platformu (İlan 4 ve 6)

Kaynak notu: Yerelde Docker kullanılamıyor (E: diski arızalı). Bu bölüm Colab/Kaggle (GPU), OpenShift Sandbox (Redis, Postgres, MCP sunucusu, agent pod'ları) ve yerel Python (`uv`) üzerinde yürür.

**L1 — vLLM derinleşme (Colab T4)**
K4'ün devamı. Aynı modelin FP16 ve AWQ/GPTQ (4-bit) sürümlerini karşılaştır. `--max-num-seqs` ve `--enable-prefix-caching` ayarlarının etkisini ölç. Bir temel modele iki LoRA adaptörü yükleyip (`--enable-lora`) tek sunucudan iki "model" sun. Ölçümü **GuideLLM** ile yap.
- **Bitti sayılır:** Quantization, batching ve prefix caching için "throughput / TTFT / bellek" tablon var ve "hangi durumda hangisi" sorusuna cevap verebiliyorsun.

**L2 — Model yönlendirme ve önbellek (gateway)**
Gateway'e kural tabanlı **router** ekle: kısa/basit istek küçük modele, uzun ya da "analiz" içeren istek büyük modele gitsin; ekip başına izinli modeller korunsun. Büyük model düşerse küçük modele **fallback** yapsın. Aynı istem için Redis'te TTL'li **yanıt önbelleği** tut.
- **Bitti sayılır:** Router kararları `gateway_route_total{model,reason}` metriğinde görünüyor ve önbellek isabet oranı ölçülüyor.

**L3 — MCP sunucusu (güvenli)**
Python MCP SDK ile iki araç sunan bir MCP sunucusu yaz: `wine_predict` (gateway üzerinden) ve `runbook_search` (Qdrant). Bearer token ile kimlik doğrulama ekle. Her araç çağrısını audit log'a yaz; parametrelerdeki PII maskelensin. OpenShift'te ayrı bir pod olarak çalıştır ve NetworkPolicy ile yalnızca agent pod'larının erişmesine izin ver.
- **Bitti sayılır:** Yetkisiz bir istemci 401 alıyor, yetkili agent aracı çağırabiliyor ve audit kaydında maskelenmiş parametreler görünüyor.

**L4 — Agent runtime (LangGraph)**
LangGraph ile bir agent yaz: LLM gateway üzerinden çağrılsın, araçları MCP'den gelsin (L3). Konuşma durumunu Postgres'te ya da Redis'te tutan bir checkpointer kullan. Giriş/çıkış guardrail'leri ekle (PII, yasaklı konu, araç izin listesi). Güvenilmeyen kod çalıştıran bir araç için ağı kapalı, kaynak sınırlı, kısa ömürlü bir Kubernetes Job kullan; mümkünse gVisor/Kata Containers kavramlarını not et.
- **Bitti sayılır:** Agent'ın bir isteği hangi adımlarla, hangi araçlarla çözdüğü tek bir trace'te görünüyor (L5) ve guardrail testleri var.

**L5 — LLM gözlemlenebilirliği**
Langfuse'u (ya da Arize Phoenix'i) OpenShift'te self-hosted kur. Gateway ve agent'tan **OTel GenAI semantic conventions** ile span gönder: model, input/output token, süre, araç çağrıları. Gateway'e `gateway_tokens_total{team,model,direction}` ve token başına birim fiyatla `gateway_cost_total` metriklerini ekle. Logları JSON yapısında Loki'ye gönder.
- **Bitti sayılır:** "Hangi ekip bu ay ne kadar token harcadı, en yavaş araç hangisi?" sorusunu bir Grafana panosundan cevaplayabiliyorsun.

**L6 — Uçtan uca yük, stres ve soak testi**
k6 (ya da Locust) ile senaryo yaz: agent → MCP → Qdrant → LLM. Üç profil çalıştır: yük (hedef RPS), stres (kırılma noktası) ve soak (1 saat sabit yük; bellek sızıntısı, bağlantı havuzu). TTFT ve ITL için GuideLLM sonuçlarını ekle. Darboğazı bul (GPU mu, vektör DB mi, gateway mi).
- **Bitti sayılır:** "X eşzamanlı kullanıcı için Y GPU, Z replika gerekir" diyen bir kapasite planı dokümanın var.

**L7 — Sıfır kesintili sürüm, geri alma, felaket kurtarma, chaos**
Model/agent sürümleri için canary uygula: KServe `canaryTrafficPercent` ya da iki Deployment + ağırlıklı yönlendirme. Hata oranı eşiği aşılırsa otomatik rollback yapılsın (Argo Rollouts kavramı). MinIO bucket'ını ve MLflow veritabanını yedekleyip başka bir namespace'e geri yükle (Velero kavramı). Chaos denemesi: LLM pod'unu öldür; devre kesici, fallback ve PDB'nin davranışını gözle.
- **Bitti sayılır:** RTO/RPO hedefi yazılı ve bir geri yükleme tatbikatıyla ölçülmüş.

**L8 — Platform golden path**
Ekiplerin yeni bir agent'ı tek komutla çıkarabilmesi için bir **Helm chart** (agent + MCP + NetworkPolicy + ServiceMonitor) ve `typer` ile bir `mlops` CLI yaz (`mlops agent new`, `mlops agent deploy`). İş birimleri için düşük kodlu bir arayüz dene: Langflow ya da Dify, gateway arkasında. Kısa bir "AI Engineer onboarding" dokümanı ekle.
- **Bitti sayılır:** Sıfırdan bir agent 15 dakikada, güvenlik ayarları hazır olarak OpenShift'e çıkıyor.

**L9 — Dayanıklılık tamamlama (gateway)**
Devre kesiciye ek olarak jitter'lı üstel **retry** ekle; yalnızca idempotent çağrılar ve 502/503/timeout için çalışsın, toplam süre bütçesine saygı duysun. Kademeli bozulma ekle: LLM yoksa önbellekten ya da "şu an yanıt veremiyorum" şablonundan dön. Her davranış için test yaz.
- **Bitti sayılır:** Arka uç %30 hata verirken istemci tarafı hata oranı ölçülebilir şekilde düşüyor.

**L10 — RAG kalite değerlendirmesi**
R2'deki RAG için bir soru-cevap test seti hazırla (20–50 soru). Getirme kalitesini (hit@k, MRR) ve cevap kalitesini (RAGAS ya da Langfuse eval) ölç. Chunk boyutu, hibrit arama (BM25 + vektör) ve reranker değişikliklerinin etkisini tabloya dök. Değerlendirmeyi CI'a bağla: kalite düşerse hat dursun.
- **Bitti sayılır:** Bir değişikliğin RAG kalitesini iyileştirdiğini sayıyla kanıtlayabiliyorsun.

---

## 10 · Veri Mimarisi ve Gerçek Zamanlı İşleme (İlan 5)

**D1 — Kafka ile olay güdümlü tahmin kaydı**
OpenShift'te hafif bir Kafka çalıştır (Redpanda tek pod, ya da operatör varsa Strimzi). Gateway her tahmini bir `predictions` topic'ine yazsın. Bir tüketici bunları Postgres'e kaydetsin; drift işi (O4) buradan okusun.
- **Bitti sayılır:** Gateway, Kafka kapalıyken de çalışmaya devam ediyor (asenkron, kayıpsız tampon ya da açıkça kabul edilmiş kayıp) ve tüketici gecikmesi (lag) metrik olarak izleniyor.

**D2 — Airflow**
Airflow'u yerelde (`uv` ile, standalone) kur. `prepare → validate → train → export_onnx → upload` DAG'ını yaz. KFP (C3) ile karşılaştır: hangisi veri işleri, hangisi ML işleri için daha uygun?
- **Bitti sayılır:** İki orkestratörü artı ve eksileriyle anlatan bir karar notun var.

**D3 — Spark ve Hadoop ekosistemi**
PySpark'ı yerel modda çalıştır. Büyük bir açık veri setiyle (ör. NYC Taxi'nin bir ayı) özellik çıkar, Parquet olarak yaz ve partition stratejisini dene. Hive, Impala, HDFS ve YARN rollerini ve Cloudera mimarisini kavramsal olarak bir diyagramda göster.
- **Bitti sayılır:** "Petabayt ölçeğinde bu iş nasıl ölçeklenir?" sorusuna partition, dosya formatı ve kaynak yönetimi üzerinden cevap verebiliyorsun.

**D4 — Veri kalitesi (DataOps)**
`prepare_data.py` çıktısına şema ve kalite kontrolleri ekle (pandera ya da Great Expectations): boş değer, aralık, dağılım. Kontrol başarısız olursa pipeline dursun ve kalite metriği Prometheus'a gitsin.
- **Bitti sayılır:** Bozuk bir veri dosyası eğitimi durduruyor ve bunu gösteren bir testin var.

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

**Devam planı (13–20. haftalar, İlan 4–6 için):**

| Hafta | Odak | Alıştırmalar |
|---|---|---|
| 13 | LLM serving derinleşme | L1, L2 |
| 14 | MCP + agent | L3, L4 |
| 15 | LLM gözlemlenebilirliği | L5, O3 |
| 16 | Performans ve kapasite | L6 |
| 17 | Sürüm, DR, chaos, dayanıklılık | L7, L9 |
| 18 | RAG kalitesi | L10 |
| 19 | Veri katmanı | D1, D4 (D2/D3 opsiyonel) |
| 20 | Golden path + portfolyo | L8, mimari diyagram, demo videosu |

**Portfolyo:** Bu repoyu GitHub/GitLab'da herkese açık tut. README'ye bir mimari diyagram, `doctor.ps1` çıktısı, Grafana ekran görüntüsü, vLLM ölçüm tablosu ve GPU kapasite dokümanını koy. Mülakatta "OpenShift'te ne yaptın?" sorusuna bu repo üzerinden somut cevap verebilirsin.

Bir alıştırmayı bitirdiğinde ya da takıldığında "OS2'yi bitirdim, kontrol et" diye yazman yeterli.
