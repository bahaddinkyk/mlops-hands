# MLOps Hands-On — Çalışma Rehberi ve 30 Gün Sonrası Planı

Bu rehber şimdiye kadar kurduğumuz her şeyi, nerede durduğunu ve **Developer Sandbox süresi bitince
ortamı nasıl geri kuracağını** anlatır. Kısa yol: her şey Git'te ve betiklerde; sandbox biterse
**yeni hesap + `oc login` + tek komut = ~10 dakikada aynı yer.**

> **Ortamı kendin işletmek için:** [`SENARYOLAR.md`](SENARYOLAR.md) — OpenShift'te 12 uygulamalı senaryo
> (ölçekleme, arıza, rollback, LLM yönlendirme, RAG, drift, anahtar rotasyonu, DR).
> Diğer dokümanlar: [`YOL_HARITASI_ILAN.md`](YOL_HARITASI_ILAN.md) · [`KAPASITE_PLANI.md`](KAPASITE_PLANI.md) · [`BULUT_ESLEME.md`](BULUT_ESLEME.md)

---

## 1. Şu anki durum (28 Kasım 2026)

| Ne | Nerede | Durum |
|---|---|---|
| Proje | `C:\mlops-hands` (SSD) | ✅ Çalışıyor, Git'te |
| Python 3.11 + paketler | `C:\mlops-hands\tools\python`, `.venv` | ✅ |
| Araçlar (oc, kubectl, kind, helm, terraform, k9s) | `C:\mlops-hands\tools\bin` | ✅ PATH'te |
| Model (wine-classifier) | `models\model.joblib`, MLflow sürüm 2 | ✅ |
| Testler | `tests\` | ✅ 19/19 geçiyor |
| AI Gateway (yerel) | `platform\gateway` → http://127.0.0.1:8081 | ✅ Devre kesici dahil |
| **OpenShift (Sandbox)** | Proje `rhelbt34-dev` | ✅ **Yayında:** https://ai-gateway-rhelbt34-dev.apps.rm3.7wse.p1.openshiftapps.com/docs |
| Sandbox hesabı | sandbox.redhat.com (kullanıcı `rhelbt34`) | ⏳ ~28 Aralık 2026'da biter |
| Eski kopya | `E:\mlops-hands` | ⚠️ E diski arızalı (bozuk blok); kullanma |
| Docker Desktop verisi | `E:\DockerWSL` | ⚠️ Arızalı diskte; taşınana kadar Docker'ı açma |

**Git geçmişi:** `15298ff` ilk kurulum → `5245892` gateway: zaman aşımı + devre kesici + ekip anahtarı
→ (sıradaki commit) OpenShift dağıtımı + bu rehber.

---

## 2. Mimari (ne kurduk?)

```
 İstemci ──HTTPS──▶ Route (TLS) ──▶ ai-gateway (FastAPI) ──HTTP──▶ wine-api (FastAPI + sklearn)
                                       │  API anahtarı (sha256), rol, model izni
                                       │  hız sınırı, 3 sn zaman aşımı, devre kesici
                                       └─ /metrics (Prometheus)
 NetworkPolicy: wine-api'ye yalnızca gateway erişir.   HPA: wine-api 2–5 replika.
```

| Dosya / klasör | Görevi |
|---|---|
| `src/` | Veri hazırlama, eğitim (MLflow'a kayıt), model API |
| `platform/gateway/` | AI Gateway kodu, `config.example.yaml` (anahtar özetleri, zaman aşımı, devre kesici) |
| `platform/k8s/base/` | Ortak Kubernetes manifestleri (Deployment, Service, PDB, HPA, NetworkPolicy) |
| `platform/k8s/overlays/openshift/` | OpenShift'e özel: Route (TLS), rastgele UID uyumu, ImageStream imajları |
| `platform/k8s/overlays/kind/` | Yerel kind kümesi için: namespace, NodePort 8080 |
| `scripts/openshift-deploy.ps1` | **OpenShift'e tek komutla dağıtım** (Docker gerekmez) |
| `scripts/doctor.ps1` | Ortam denetimi |
| `EGZERSIZLER.md`, `YOL_HARITASI_ILAN.md` | Alıştırmalar |

---

## 3. Günlük kullanım — yerel (Docker gerekmez)

```powershell
cd C:\mlops-hands
.\.venv\Scripts\Activate.ps1                     # ortamı aç

# Model API (pencere 1)  -> http://127.0.0.1:8000/docs
.\scripts\serve.ps1
# Gateway (pencere 2)    -> http://127.0.0.1:8081/docs
.\.venv\Scripts\uvicorn.exe app:app --app-dir platform\gateway --port 8081
# MLflow                 -> http://127.0.0.1:5050
.\scripts\mlflow_ui.ps1

python -m pytest -q                              # testler
dvc repro                                        # veri + eğitim hattı
```

**Kapatırken:** pencerede `Ctrl+C` ya da pencereyi X ile kapat. `Stop-Process` ile tek PID öldürme —
`--reload` modunda işçi süreç sahipsiz kalıp portu tutar (bkz. Sorun Giderme).

Anahtarlar: `demo-predict-key`, `demo-chat-key`, `demo-admin-key` (sadece yerel deneme) ve kendi
`ekip-bahaddin` anahtarın. Yeni anahtar: `python platform\gateway\make_key.py <isim>` → çıktıdaki
`sha256` değerini `config.example.yaml`'a ekle. **Düz anahtarı asla Git'e koyma.**

---

## 4. OpenShift — günlük kullanım

```powershell
cd C:\mlops-hands
# 1) Giriş (token birkaç saat/1 gün geçerli; süresi dolunca yenisini al)
#    Konsol > sağ üst "rhelbt34" > Copy login command > Display Token > satırı OLDUĞU GİBİ yapıştır
oc login --token=<TOKEN> --server=https://api.rm3.7wse.p1.openshiftapps.com:6443
oc project rhelbt34-dev

# 2) Dağıtım
.\scripts\openshift-deploy.ps1                # kod/model değiştiyse: imajları yeniden derler (~3 dk)
.\scripts\openshift-deploy.ps1 -DerlemeAtla   # sadece manifest/ayar değiştiyse
.\scripts\openshift-deploy.ps1 -Sil           # her şeyi kaldır

# 3) Durum ve hata ayıklama
oc get pods
oc get route ai-gateway
oc logs deploy/ai-gateway        # denetim kaydı (JSON satırları)
oc logs deploy/wine-api
oc describe pod <pod-adi>        # Pending / CrashLoop nedenleri
oc get builds                    # derleme geçmişi

# 4) İş bitince
oc logout                        # token'ı anında geçersiz kılar
```

**Gateway ayarı değişince** (yeni anahtar, zaman aşımı...): `openshift-deploy.ps1 -DerlemeAtla`
Secret'ı yeniler ve pod'ları yeniden başlatır.

**Konsolda bak:** Workloads → Topology (bağlantılar), Builds → Builds (derleme günlükleri),
Networking → Routes (HTTPS adresi), Observe → Metrics.

---

## 5. ⏳ 30 gün bitince ne yapacağız?

### Bitmeden önce (son hafta)
1. **Her şey Git'te mi?** `git status` temiz olmalı. Sandbox'ta elle yapılıp betiğe/manifeste
   yazılmayan bir değişiklik varsa önce dosyaya geçir. *(Kural: kümede elle bir şey değiştirme;
   değişikliği dosyada yap, betikle uygula.)*
2. **GitHub'a yedekle** (henüz yapılmadıysa — E diski arızalı, C'de yer az, tek kopya riskli):
   ```powershell
   git branch -M main
   git remote add origin https://github.com/bahaddinkyk/mlops-hands.git
   git push -u origin main
   ```
3. **Süre uzatma iste** — Red Hat bazı kullanıcılar için süreyi uzatabiliyor. `devsandbox@redhat.com`
   adresine kısa bir e-posta:
   > Subject: Developer Sandbox extension request – rhelbt34
   > Hello, I'm a student preparing for MLOps roles that require OpenShift / OpenShift AI.
   > I'm using my sandbox (user: rhelbt34) to deploy an ML model behind an AI gateway with
   > BuildConfig, Routes and NetworkPolicies (repo: github.com/bahaddinkyk/mlops-hands).
   > Could you please extend my trial? Thank you, Bahaddin Kayak
4. Red Hat bitişten **3 gün önce** e-posta atar. Sandbox'taki veriler süre bitince silinir — ama
   bizde dışa aktarılacak bir şey yok: imajlar betikle yeniden derlenir, ayarlar Git'te.

### Bittikten sonra — Seçenek A: Yeni sandbox (ücretsiz, ~10 dk)
Sandbox'a yeniden kaydolmanın bir sınırı yok.
1. https://sandbox.redhat.com → yeniden kaydol / OpenShift → **Try it**
   (Elle onay isterse "account is ready" e-postasını bekle — ilk seferde birkaç dakika sürdü.)
2. Konsol → sağ üst kullanıcı adı → **Copy login command** → **Display Token**
3. PowerShell:
   ```powershell
   cd C:\mlops-hands
   oc login --token=<TOKEN> --server=<YENİ SUNUCU>     # sunucu adresi değişebilir!
   .\scripts\openshift-deploy.ps1                       # imajlar sıfırdan derlenir (~5-10 dk)
   ```
   Betik projeyi kendisi bulur (`*-dev`). Proje adı/Route adresi değişirse sadece adres değişir;
   hiçbir dosyayı düzenlemen gerekmez.
4. Kontrol: betiğin sonunda **"Tahmin: 0"** ve **"OPENSHIFT'TE YAYINDA"**.

### Seçenek B: OpenShift Local (kendi bilgisayarında, süresiz, ücretsiz)
Şartlar: **35 GB boş disk**, **~10,5 GB boş RAM** (32 GB RAM yeterli), Windows **Home olmayan** sürüm.
Önce yeni bir SSD (önerilen) ya da C'de yer gerekir.
```powershell
# console.redhat.com/openshift/create/local -> crc indir + "pull secret" dosyasını kaydet
crc config set memory 12288
crc config set disk-size 60
crc setup
crc start                                   # pull secret'i ister
oc login -u developer -p developer https://api.crc.testing:6443
oc new-project mlops-dev
.\scripts\openshift-deploy.ps1              # aynı betik çalışır
```
Avantajı: kümenin **yöneticisi** olursun — GPU Operator, Operator kurulumu, SCC, kotalar gibi
ilandaki yönetici işlerini deneyebilirsin (sandbox'ta yönetici yetkisi yok).

### Seçenek C: Yerel kind (Docker ile, OpenShift'siz Kubernetes)
Docker'ın verisi sağlam diske taşındıktan sonra (bkz. Bölüm 7):
```powershell
.\scripts\doctor.ps1
.\scripts\platform-up.ps1 -Gpu      # tek düğümlü kind + uygulamalar + sahte GPU -> http://127.0.0.1:8080
.\scripts\platform-down.ps1         # kapat
```
Aynı `base` manifestleri kullanılır; fark sadece overlay'de (Route yerine NodePort).

### Seçenek D: Red Hat Academy (öğrenci)
Üniversiten Red Hat Academy üyesiyse OpenShift kursları (DO101, DO180), lab ortamları ve indirimli
sertifika sınavları (EX280) oradan gelir. Bölüm başkanlığına / bilgi işleme sor.

---

## 6. Sorun giderme — bugüne kadar yaşadıklarımız

| Belirti | Neden | Çözüm |
|---|---|---|
| Gateway `502`, istekler ~30 sn sürüyor | Model API kapalı; eski 30 sn zaman aşımı | Model API'yi başlat. Zaman aşımı artık 3 sn |
| Gateway `503` + `Retry-After` | **Devre kesici açık** (arka uç üst üste 3 hata verdi) | Normal. Arka ucu düzelt, 15 sn sonra kendiliğinden kapanır |
| `Errno 10048` (port kullanımda) | Eski süreç portu tutuyor | `Get-NetTCPConnection -LocalPort 8081 -State Listen` → sahibini kapat |
| Model API'yi kapattım ama cevap vermeye devam ediyor | `--reload` işçisi sahipsiz kaldı | Gateway hariç proje süreçlerini kapat: `Get-CimInstance Win32_Process \| ? { $_.ExecutablePath -like "C:\mlops-hands\*" -and $_.CommandLine -notmatch "app:app" } \| % { Stop-Process -Id $_.ProcessId -Force }` |
| `oc login`: token invalid | Örnekteki `sha256~...` aynen yazıldı / süresi doldu | Token sayfasındaki satırı **olduğu gibi** yapıştır; gerekirse yeni token al |
| `Using project ""` | Sandbox projeyi seçmedi | `oc project rhelbt34-dev` (betik artık otomatik seçiyor) |
| Kustomize: `is not in or below` | Kustomize klasörü dışındaki dosyayı okuyamaz | Düzeltildi: Secret'ı betik oluşturuyor |
| Konteynerde model yüklenmiyor | scikit-learn sürüm farkı (pickle) | `Dockerfile`'da `scikit-learn==1.9.1` sabit; modeli farklı sürümle eğitirsen burayı da güncelle |
| kind kurulumu zaman aşımı, Docker "read-only file system" | **E diski arızalı** (USB HDD, bozuk blok) | Docker verisini sağlam diske taşı; o zamana kadar Docker'ı açma |
| `doctor.ps1` "E sürücüsü yok" | E diski bağlantıyı kaybetti | Aynı: E'ye güvenme |
| `oc get pods`: `User "system:anonymous"` | `oc logout` sonrası yeniden giriş yapılmadı | Yeni token al, `oc login` |
| NetworkPolicy etkisiz: etiketsiz pod wine-api'ye ulaşıyor | Sandbox'ın `allow-same-namespace` politikası; politikalar **toplanır** | Sandbox'ta çözümü yok (yönetilen politika). Gerçek ortamda: modeller ayrı namespace + `default-deny`. Test: `scripts\os2-test.ps1` |

---

## 7. Yarım kalan işler (öncelik sırasıyla)

1. **GitHub'a push** — tek kopya riskini kaldırır (Bölüm 5, madde 2).
2. **Sanal bellek E'den kaldır:** `sysdm.cpl` → Gelişmiş → Performans → Sanal bellek → E: "yok",
   C: özel 4096 MB → yeniden başlat.
3. **C'de yer aç** (`powercfg /h off`, `Dism /Online /Cleanup-Image /StartComponentCleanup`) ya da
   **harici SSD al** → sonra Docker Desktop → Settings → Resources → Advanced →
   Disk image location = yeni disk.
4. **E diskindeki önemli dosyaları yedekle** (sertifikalar, notlar, projeler) — disk her an
   tamamen gidebilir.
5. **OpenShift alıştırmaları** (`YOL_HARITASI_ILAN.md`): OS2 (NetworkPolicy/HPA testleri),
   OS4 (OpenShift AI — `sandbox-shared-models` projesine bak), A4 (gateway'i sandbox'taki
   paylaşılan LLM'e bağla).

---

## 8. Mülakatta anlatabileceklerin (şimdiden yapılmış olanlar)

- Bir ML modelini **Docker'sız**, OpenShift'in **BuildConfig + ImageStream** mekanizmasıyla derleyip
  **TLS'li Route** arkasında yayınladım; `restricted` güvenlik profiline uygun (root olmayan kullanıcı,
  `drop ALL`, salt okunur dosya sistemi, rastgele UID uyumu).
- Modellerin önüne **AI Gateway** koydum: SHA-256 özetli API anahtarları, rol ve model bazlı yetki,
  ekip başına hız sınırı, JSON denetim kaydı, Prometheus metrikleri.
- Bir arıza sırasında 30 sn'lik bekleyişleri **metriklerden** teşhis ettim; zaman aşımını kısaltıp
  **devre kesici** ekledim ve davranışı testlerle (19 test) kanıtladım.
- **NetworkPolicy**'yi yazmakla yetinmeyip **test ettim**: Sandbox'ın kendi `allow-same-namespace` politikası yüzünden
  etkisiz kaldığını buldum (politikalar toplanır). Doğru tasarım: modeller ayrı namespace + `default-deny`.
- **HPA**'yı yük altında doğruladım: 2 → 5 replika ~50 saniyede.
- Kubernetes manifestlerini **Kustomize base/overlay** ile hem kind hem OpenShift için tek kaynaktan yönettim.
- Arızalı bir diskten ortamı **betikle** sağlam diske taşıdım (altyapının kodla yeniden üretilebilirliği).
