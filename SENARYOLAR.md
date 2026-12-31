# Senaryo Kitabı — Kurulu Ortamı Kendin Yönet

Bu dosya, sandbox'ta kurulu MLOps platformunu **senin** çalıştırman, bozman, düzeltmen ve gözlemlemen için hazırlandı. Her senaryo bir operasyon görevidir: ne yapacağın, ne görmen gerektiği, sorun çıkarsa nereye bakacağın ve mülakatta nasıl anlatacağın.

> Tüm senaryoları bitirdiğinde şunu dürüstçe söyleyebilirsin: "OpenShift AI üzerinde model sunumu, AI Gateway ve LLM servisi işlettim; ölçekledim, sürüm çıkardım, geri aldım, arıza giderdim, kotayı ve maliyeti izledim."

## 0. Ortama giriş (her oturumda)

| Ne | Nerede |
|---|---|
| OpenShift konsolu | https://console-openshift-console.apps.rm3.7wse.p1.openshiftapps.com → Developer → Topology (proje `rhelbt34-dev`) |
| OpenShift AI panosu | https://rh-ai.apps.rm3.7wse.p1.openshiftapps.com → Projects → `rhelbt34-dev` → Deployments |
| AI Gateway (HTTPS) | https://ai-gateway-rhelbt34-dev.apps.rm3.7wse.p1.openshiftapps.com/docs |
| Komut satırı | Konsol → sağ üst kullanıcı adı → **Copy login command** → **Display Token** → PowerShell'e yapıştır |
| Ortam uyuyorsa | `oc get deploy` hepsi `0/0` gösteriyorsa önce `.\scripts\uyandir.ps1` (sandbox 12 saatte bir pod'ları 0'a indirir) |

```powershell
cd C:\mlops-hands
oc project rhelbt34-dev
oc get pods                      # hepsi Running / Completed olmali
oc get isvc                      # wine-sklearn ve qwen READY=True
$GW = "https://" + (oc get route ai-gateway -o jsonpath='{.spec.host}')
```
Oturum sonunda: `oc logout` (token bir şifre gibidir).

**Bileşenler:** `wine-api` (kendi FastAPI servisimiz, HPA 2–5), `ai-gateway` (tek giriş noktası), `wine-sklearn` (OpenShift AI / KServe + MLServer), `qwen` (OpenShift AI / vLLM, LLM), `minio` (S3 uyumlu depo, rclone), `model-wine` ve `model-qwen` (model diskleri, PVC).

Demo anahtarlar: `demo-predict-key` (tahmin), `demo-chat-key` (sohbet), `demo-admin-key` (hepsi). Bunlar sadece demo içindir; gerçek ekip anahtarını Senaryo 9'da üreteceksin.

---

## 1. Sağlık kontrolü ve ilk istekler (ısınma)
1. Tarayıcıda `$GW/docs` aç. **Authorize** düğmesine `demo-predict-key` yaz.
2. `POST /v1/models/wine-sklearn/predict` ile şu gövdeyi gönder:
   `[{"alcohol":14.23,"malic_acid":1.71,"ash":2.43,"alcalinity_of_ash":15.6,"magnesium":127,"total_phenols":2.8,"flavanoids":3.06,"nonflavanoid_phenols":0.28,"proanthocyanins":2.29,"color_intensity":5.64,"hue":1.04,"od280_od315_of_diluted_wines":3.92,"proline":1065}]`
3. Aynı gövdeyi `wine-classifier` modeline de gönder.
- **Beklenen:** İkisi de `{"predictions":[0]}`. Yanıt başlığında bir `x-request-id` var.
- **Anlat:** "İstemci modelin nerede çalıştığını bilmiyor. Gateway, isteği kendi FastAPI servisimize ya da KServe V2 protokolüyle OpenShift AI'a yönlendiriyor."

## 2. Ölçekleme, rate limit ve HPA
```powershell
oc get hpa wine-api -w            # ayri pencerede izle
oc delete job load-test --ignore-not-found ; oc apply -f platform/openshift-ai/load-test-job.yaml ; oc logs -f job/load-test
```
Job üç aşamada çalışır (toplam ~5 dk):
1. **Gateway üzerinden** `demo-predict-key` ile 10 eşzamanlı istek → isteklerin çoğu **429** alır. Bu anahtarın sınırı dakikada 120 istek (`config.example.yaml` → `rate_per_min`). Gateway arka ucu korudu.
2. **Doğrudan `wine-api` Service'ine** (gateway yok) 20 eşzamanlı istek, 3 dakika → pod CPU'su %70'i geçer, HPA replika sayısını 2'den yukarı çıkarır.
3. **LLM** (qwen) kısa ölçüm → gecikme ve token/sn.
- **Beklenen:** 1. aşamada `durum kodlari: {'200': ~180, '429': ~1900}`. 2. aşamada `oc get hpa` penceresinde REPLICAS 2 → 3 → 4… Yük bitince ~5 dk içinde 2'ye iner.
- **Sandbox'a özel durum:** HPA 5 pod isteyebilir ama bazıları oluşmayabilir. `oc get events --sort-by=.lastTimestamp` → `exceeded quota: compute-deploy`. Sebep: projede CPU request kotası 3 çekirdek ve Gen AI Playground pod'ları bunun çoğunu tutuyor. Bu, Senaryo 10'un canlı örneği.
- **Bozuk durum:** HPA hedefi `<unknown>` gösteriyorsa metrics-server veriyi henüz toplamamıştır, 1–2 dakika bekle.
- **Anlat:** Rate limit (kiracı bazında koruma) ile otomatik ölçekleme (kapasite) farklı sorunları çözer. requests/limits, HPA hedefi, scale-down stabilization, kota ile HPA çatışması.
- **Ölçülen (31.12.2026):** 1. aşama 6.359 istekten 179'u 200, 6.180'i 429. 2. aşamada CPU %333'e çıktı, HPA 2 → 4 → 5 istedi; 5. pod `exceeded quota` ile oluşamadı (4 pod çalıştı), 48 RPS, p95 668 ms, hata %0. LLM ~15,5 token/sn.
- **Kendi bilgisayarından:** `.venv\Scripts\python src\loadtest.py --gateway $GW --key demo-admin-key --model wine-sklearn -c 2 -d 20` (ölçülen: ~13 RPS, p95 ~165 ms).

## 3. Kendi kendini iyileştirme ve PDB
1. Konsolda Topology'den `wine-api` pod'larından birini sil (Actions → Delete Pod).
2. `oc get pods -w` ile yeni pod'un geldiğini izle.
3. `oc adm drain` sandbox'ta yasak. Bunun yerine `oc get pdb wine-api` çıktısında **ALLOWED DISRUPTIONS** değerini oku ve nedenini açıkla.
- **Anlat:** ReplicaSet istenen sayıyı korur; PDB planlı bakımda en az 1 pod'un ayakta kalmasını garanti eder.

## 4. Arıza: arka uç çöktü → devre kesici
```powershell
oc scale deploy/wine-api --replicas=0
oc patch hpa wine-api --type=merge -p '{\"spec\":{\"minReplicas\":1}}'   # HPA geri acmasin diye once
```
Swagger'dan `wine-classifier` modeline 4–5 kez istek at.
- **Beklenen:** İlk 3 istek **502**, sonrakiler hemen **503** ve `Retry-After` başlığı gelir (devre açık). `wine-sklearn` bu sırada çalışmaya devam eder (arıza izole).
- Metrik: `curl $GW/metrics | findstr circuit` → `gateway_circuit_open{model="wine-classifier"} 1.0`
- **Düzelt:** `oc scale deploy/wine-api --replicas=2` ve `oc patch hpa wine-api --type=merge -p '{\"spec\":{\"minReplicas\":2}}'`. 15 saniye sonra devre yarı açık duruma geçer, ilk başarılı istekte kapanır.
- **Anlat:** Hızlı hata (3 sn zaman aşımı), devre kesici durumları, arızanın yayılmasını önleme.

## 5. Yeni model sürümü, kontrol ve geri alma (rollback)
1. `params.yaml` içinde `n_estimators: 50` yap (bilinçli olarak daha zayıf bir model).
2. Eğitim işini yeniden çalıştır: `oc delete job wine-train-sklearn ; oc apply -f platform/openshift-ai/wine-train-job.yaml` (iş GitHub'dan kod çeker; önce değişikliği commit edip push et).
3. Modeli diske kopyala: `oc delete job model-sync-pvc ; oc apply -f platform/openshift-ai/model-sync-pvc-job.yaml`
4. Sunucunun modeli yeniden yüklemesi için pod'u yeniden başlat: `oc delete pod -l serving.kserve.io/inferenceservice=wine-sklearn`
5. Testi çalıştır: `oc delete job gateway-e2e-test ; oc apply -f platform/openshift-ai/gateway-e2e-test-job.yaml ; oc logs -f job/gateway-e2e-test`
6. **Geri al:** `params.yaml` değişikliğini `git revert` ile geri al ve 2–5. adımları tekrarla.
- **Anlat:** Model sürümü kodla (Git) ve veriyle (DVC) izlenir. Geri alma "eski sürümü yeniden üret ve yayınla" demektir. Bir sonraki seviye: canary (L7).

## 6. LLM: yönlendirme, önbellek, token ve maliyet (L2, L5)
Swagger'da **Authorize** → `demo-chat-key`. `POST /v1/chat/completions` ile:
```json
{"model":"auto","temperature":0,"messages":[{"role":"user","content":"What is MLOps?"}]}
```
- Yanıt başlıklarına bak (tarayıcıda F12 → Network): `x-gateway-model` gateway'in seçtiği model, `x-cache` ise `MISS`.
- Aynı isteği tekrar gönder: `x-cache: HIT` olmalı, yanıt milisaniyeler içinde gelir.
- İstemin içine "analiz" kelimesini ekle: yönlendirici büyük modeli seçer. Sandbox'ta iki seçenek de `qwen`, ama karar metriğe yazılır.
- `curl $GW/metrics | findstr "gateway_tokens_total gateway_cost gateway_cache gateway_route"`
- **Anlat:** Model yönlendirme, deterministik isteklerde önbellek, ekip bazında token ve maliyet takibi (chargeback).

## 7. RAG: dokümanlardan soru cevaplama (R2, L10)
```powershell
.venv\Scripts\python src\rag.py --eval                     # getirme kalitesi: hit@3, MRR
$env:RAG_API_KEY="demo-chat-key"
.venv\Scripts\python src\rag.py "Sandbox 30 gun bitince ne yapacagiz?" --gateway $GW
```
Cluster içinden çalıştırmak için: `oc apply -f platform/openshift-ai/rag-demo-job.yaml ; oc logs -f job/rag-demo`
- **Beklenen:** Cevap ve kullanılan kaynakların listesi (dosya > başlık).
- **Deney:** `src/rag.py` içinde parça boyutunu (`size`) 900'den 400'e indir ve `--eval` sonucunu karşılaştır.
- **Anlat:** Parçalama, BM25 ile getirme, sonraki adım olarak embedding + Qdrant ile hibrit arama; değerlendirme setiyle ölçmeden iyileştirme olmaz.
- **Alıştırma (gerçek gözlem):** `rag-demo` Job'unda "Sandbox 30 gün bitince ne yapmalıyım?" sorusu "Dokümanlarda yok" cevabı aldı. BM25 bu bölümü (soru örneği burada geçtiği için) REHBER'deki asıl plandan önde getirdi. Getirme sırasını incele, `-k 5` ile daha çok parça getir ya da başlıklara ağırlık ver; `--eval` skorunun düşmediğini kontrol et.

## 8. Drift alarmı (O4)
```powershell
.venv\Scripts\python src\drift.py                 # normal: alarm=False
.venv\Scripts\python src\drift.py --simulate 0.3  # bozulmus canli veri: alarm=True
type reports\drift.prom
```
- **Anlat:** Özellik başına PSI ve KS testi, 0,2 eşiği, metriğin Prometheus'a aktarılması. Alarmın tetikleyeceği adım: yeniden eğitim (Senaryo 5).

## 9. Güvenlik: yeni ekip anahtarı ve anahtar döndürme
```powershell
.venv\Scripts\python platform\gateway\make_key.py ekip-yeni
```
1. Çıktıdaki `sha256` değerini `platform/gateway/config.example.yaml` dosyasındaki `keys` listesine ekle. Rol `predict`, model `wine-sklearn` olsun.
2. Secret'ı güncelle ve gateway'i yeniden başlat:
   `oc create secret generic gateway-config --from-file=config.yaml=platform\gateway\config.example.yaml --dry-run=client -o yaml | oc apply -f - ; oc rollout restart deploy/ai-gateway`
3. Yeni anahtarla `wine-sklearn` → 200, `wine-classifier` → **403**.
4. **Döndürme:** Yeni anahtar üret, eskisini listeden sil, 2. adımı tekrarla. Eski anahtar artık 401 almalı.
- **Anlat:** Anahtarlar düz metin değil özet (hash) olarak saklanır; en az yetki ilkesi; döndürme sırasında kesintiyi önlemek için bir süre iki anahtarı birden tutmak.

## 10. Kota ve kaynak sorunları (gerçek hayatta en sık arıza)
```powershell
oc describe quota compute-deploy
oc get pods -o custom-columns=AD:.metadata.name,LIMIT_MEM:.spec.containers[*].resources.limits.memory
```
- **Senaryo:** `oc scale deploy/wine-api --replicas=10` → bazı pod'lar oluşmaz. `oc get events --sort-by=.lastTimestamp | Select-Object -Last 5` ile `exceeded quota` mesajını bul, sonra eski hâline getir.
- **Anlat:** Bu projede yaşanan gerçek olay: KServe'in model indirme container'ının 24 GiB limiti kotayı doldurdu; PVC'ye geçince 26 GiB'tan 9 GiB'a indi (`YOL_HARITASI_ILAN.md` → OS4 dersleri).

## 11. GPU kapasite planı (G3, kâğıt üstünde)
```powershell
.venv\Scripts\python src\gpu_capacity.py
.venv\Scripts\python src\gpu_capacity.py --params 8 --layers 32 --kv-heads 8 --head-dim 128 --ctx 8192 --conc 16
```
- **Görev:** "8 küçük model + 1 adet 8B LLM, 16 eşzamanlı kullanıcı" için A100'leri MIG ile nasıl bölersin? Tabloya bakarak bir paragraf yaz.

## 12. Felaket kurtarma tatbikatı (sandbox sıfırlanınca)
Sandbox süresi dolduğunda ya da sıfırlandığında bütün kurulum depodan geri gelir:
```powershell
.\scripts\openshift-deploy.ps1     # wine-api + gateway
.\scripts\os4-serve.ps1            # S3 + eğitim + MLServer
.\scripts\llm-serve.ps1            # LLM + PVC
```
- **Ölç:** Baştan sona ne kadar sürdü? Bu senin RTO (kurtarma süresi) değerin. Model dosyaları S3'te ve depoda yeniden üretilebilir olduğu için RPO pratikte sıfır.

---

## Takılırsan
| Belirti | İlk bakılacak yer |
|---|---|
| Pod `Pending` | `oc describe pod <ad>` → Events: kota mı, disk mi? |
| `ImagePullBackOff` | İmaj adı/etiketi; quay.io/minio gibi kaldırılmış imajlar |
| `CrashLoopBackOff` | `oc logs <pod> --previous` |
| Gateway 502 | Arka uç pod'u ayakta mı? `oc get pods`, devre kesici metriği |
| Gateway 401/403 | Anahtar doğru mu, rolü ve model izni var mı? (`config.example.yaml` → keys) |
| isvc READY=False | `oc describe isvc <ad>`, `oc logs <pod> -c kserve-container` |
| `system:anonymous` | Token süresi doldu → yeniden `oc login` |
| Bütün pod'lar yok, Deployment'lar `0/0` | Sandbox 12 saatte bir pod'ları uyutur (idling), hiçbir şey silinmez → `.\scripts\uyandir.ps1` |
