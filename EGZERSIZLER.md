# MLOps Hands-On: Sıfırdan Uzmana Alıştırma Yolu

Her alıştırma bu projenin (`C:\mlops-hands`) üzerine kuruludur. Sırayla git; her seviye bir öncekinin üstüne inşa edilir.

## Çalışma düzeni
- Her alıştırmaya yeni bir Git dalı aç: `git checkout -b s1-parametre-tarama`
- Bitince: `ruff check .` → `pytest` → `git commit`. "Bitti sayılır" maddelerinin hepsi sağlanmadan geçme.
- Takıldığında ya da bitirince Claude'a "S2.3'ü bitirdim, kontrol et" de; kodu inceleyip geri bildirim verir.
- Yeni paket gerekirse: `.\scripts\paket_ekle.ps1 paket_adi` (C: diskine yazmaz). Sonra `requirements.txt`'ye de ekle.
- Ortamı açmak için her yeni PowerShell'de: `C:\mlops-hands\.venv\Scripts\Activate.ps1`

## Kurulu olanlar
| Araç | Ne işe yarar |
|---|---|
| Python 3.11 (`tools\python`) + `.venv` | İzole çalışma ortamı |
| uv | Çok hızlı paket/Python yöneticisi |
| scikit-learn, pandas, numpy | Veri ve modelleme |
| MLflow 3.18 | Deney takibi, model kayıt defteri (registry) → http://127.0.0.1:5050 |
| DVC 3.67 | Veri/model versiyonlama, `dvc.yaml` pipeline'ı, `dvc exp` deneyleri |
| FastAPI + uvicorn | Modeli REST API olarak sunma → http://127.0.0.1:8000/docs |
| pytest, ruff | Test ve kod kalitesi |
| JupyterLab | Keşifsel analiz (`jupyter lab`) |
| Dockerfile + docker-compose | API ve MLflow'u container olarak çalıştırma |

---

## Seviye 0 — Ortamı tanı (1 gün)

**S0.1 Uçtan uca tur**
1. `dvc repro` çalıştır. Hiçbir şey değişmediği için "up to date" demeli. Bunun nedenini `dvc.lock` dosyasına bakarak açıkla.
2. `.\scripts\mlflow_ui.ps1` → `wine-quality` deneyinde run'ı aç. Parametreleri, metrikleri ve model artefaktını bul. *Models* sekmesinde `wine-classifier` modelini gör.
3. `.\scripts\serve.ps1` → `/docs` sayfasından `/predict`'e örnek istek at.
- **Bitti sayılır:** Bir verinin `prepare → train → registry → API` yolunu kendi cümlelerinle 5 satırda yazabiliyorsun.

**S0.2 Versiyon kontrolü**
- İlk commit'i at: `git add . ; git commit -m "ilk kurulum"`. Ardından `dvc status` ve `git status` çıktılarını karşılaştır. Hangi dosyayı Git, hangisini DVC takip ediyor?
- **Bitti sayılır:** `data/processed` klasörünün neden Git'te değil de DVC'de olduğunu açıklayabiliyorsun.

---

## Seviye 1 — Başlangıç: Deney takibi ve tekrarlanabilirlik

**S1.1 Parametre taraması**
- `params.yaml`'da `max_depth` değerini sırayla 1, 2, 4, 8 yapıp her seferinde `dvc repro` çalıştır. MLflow'da 4 run'ı seçip **Compare** ile karşılaştır.
- **Bitti sayılır:** Accuracy'nin `max_depth`'e göre değişimini gösteren bir grafik MLflow'da görünüyor ve en iyi değeri gerekçesiyle seçtin.

**S1.2 DVC deneyleri**
- Dosyayı elle değiştirmek yerine `dvc exp run -S train.max_depth=3 -S train.n_estimators=50` kullan. Sonra `dvc exp show` ile tabloya bak, en iyisini `dvc exp apply` ile uygula.
- **Bitti sayılır:** `dvc exp run`, `dvc repro` ve MLflow run'ı arasındaki farkı biliyorsun.

**S1.3 Daha zengin kayıt**
- `train.py`'ye precision/recall ekle. Confusion matrix'i matplotlib ile çizip `mlflow.log_figure` ile kaydet. Feature importance'ı da CSV olarak `mlflow.log_artifact` ile kaydet.
- **Bitti sayılır:** MLflow run sayfasında grafik ve CSV artefakt olarak görünüyor.

**S1.4 Model seçilebilir olsun**
- `params.yaml`'a `train.model_type: random_forest | logistic_regression | gradient_boosting` ekle. `train.py` bu ayara göre model kursun, model tipi MLflow'a tag olarak yazılsın.
- **Bitti sayılır:** Tek satır değiştirip `dvc repro` ile üç modeli de denedin ve MLflow'da tag'e göre filtreleyebiliyorsun.

---

## Seviye 2 — Orta: Gerçek veri, doğrulama, test

**S2.1 Gerçek ve zor veri**
- Wine veri seti çok kolay (1.0 skor veriyor). UCI **Wine Quality (red)** CSV'sini indir (~1600 satır, kalite puanı 3–8), `data/raw/` altına koy ve `dvc add data/raw/winequality-red.csv` çalıştır. `prepare_data.py`'yi bu dosyayı okuyacak şekilde değiştir. Hedef olarak kaliteyi 3 sınıfa indir (düşük/orta/yüksek).
- **Bitti sayılır:** Skor artık gerçekçi (~0.6–0.75). `dvc.yaml`'da ham veri bir bağımlılık (deps) olarak tanımlı. Veriyi değiştirince `dvc repro` yalnızca gereken aşamaları çalıştırıyor.

**S2.2 Veri doğrulama**
- `paket_ekle.ps1 pandera` ile pandera'yı kur. Ham veri için şema yaz: sütunlar, tipler, aralıklar (ör. pH 2–5), eksik değer kuralı. Şema `prepare` aşamasında çalışsın; bozuk veri gelirse pipeline dursun.
- **Bitti sayılır:** CSV'ye bilerek negatif alkol değeri koyduğunda `dvc repro` anlaşılır bir hata ile duruyor.

**S2.3 Test piramidi**
- Unit testler: `prepare_data` sınıf dağılımını koruyor mu (stratify)?
- API testleri: eksik alan veya metin gönderilince 422 dönüyor mu? Boş liste gelince ne oluyor?
- Model regresyon testi: yeni model, kaydedilmiş referans skordan %2'den fazla kötüyse test başarısız olsun.
- **Bitti sayılır:** En az 8 test var ve `pytest --cov=src` ile kapsam %80'in üzerinde (`paket_ekle.ps1 pytest-cov`).

**S2.4 Kod kalitesi otomasyonu**
- `pyproject.toml`'a ruff ayarlarını ekle. `pre-commit` kur: commit öncesi ruff ve pytest otomatik çalışsın.
- **Bitti sayılır:** Kötü formatlı bir dosyayı commit'lemeye çalıştığında commit engelleniyor.

**S2.5 Tek parça model**
- Ölçekleme ve modeli `sklearn.pipeline.Pipeline` içinde birleştir; ön işleme train ve serve tarafında birebir aynı olsun. `serve.py`'deki sütun adı düzeltme hilesini (`od280/od315`) kaldır.
- **Bitti sayılır:** Eğitim ile servis arasında kopyalanmış tek bir ön işleme satırı kalmadı ("training-serving skew" yok).

---

## Seviye 3 — İleri: Registry, servis, container

**S3.1 Model kayıt defteri ile servis**
- MLflow alias'larını kullan: en iyi model `champion`, yeni aday `challenger` olsun. `serve.py` modeli `joblib` dosyasından değil, `mlflow.pyfunc.load_model("models:/wine-classifier@champion")` ile yüklesin.
- **Bitti sayılır:** MLflow arayüzünden alias'ı başka bir versiyona taşıyıp API'yi yeniden başlattığında yeni model kullanılıyor ve `/health` model versiyonunu döndürüyor.

**S3.2 Otomatik terfi (promotion)**
- `src/promote.py` yaz: `challenger`'ı test setinde `champion` ile karşılaştırsın; daha iyiyse ve testler geçiyorsa alias'ı taşısın, değilse nedenini yazdırsın. `dvc.yaml`'a `evaluate` ve `promote` aşamalarını ekle.
- **Bitti sayılır:** Kötü bir parametreyle eğitilen model otomatik olarak reddediliyor.

**S3.3 Hiperparametre optimizasyonu**
- `paket_ekle.ps1 optuna` ile Optuna'yı kur. 30 denemelik bir arama yap; her deneme MLflow'da ana run'ın altında **nested run** olarak görünsün.
- **Bitti sayılır:** En iyi parametreler otomatik olarak `params.yaml`'a yazılıyor ve sonuç S1.1'deki elle seçimden iyi.

**S3.4 API'yi sağlamlaştır**
- Pydantic `Field` ile değer aralıkları ekle. Batch sınırı koy (en fazla 100 kayıt). Yanıta `model_version` ve `latency_ms` ekle. İstekleri yapılandırılmış (JSON) logla. `/predict_proba` endpoint'i ekle.
- **Bitti sayılır:** Bu davranışların her biri için bir test var.

**S3.5 Container**
- Docker Desktop'ı aç ve `docker compose up --build` çalıştır. API container'ı modeli MLflow container'ından çeksin (`MLFLOW_TRACKING_URI=http://mlflow:5000`). İmajı multi-stage build ile küçült ve `HEALTHCHECK` ekle.
- **Bitti sayılır:** İmaj 500 MB'ın altında, `docker compose ps` çıktısında iki servis de "healthy" görünüyor.

---

## Seviye 4 — Uzman: Üretim operasyonu

**S4.1 CI/CD**
- Projeyi GitHub'a yükle. GitHub Actions iş akışı yaz: her PR'da ruff, pytest ve `dvc repro` çalışsın. CML ile metrik farkı (eski/yeni) PR'a yorum olarak düşsün. `main` dalına merge'de Docker imajı GHCR'a push edilsin.
- **Bitti sayılır:** Skoru düşüren bir PR kırmızıya dönüyor ve yorumda farkı gösteriyor.

**S4.2 Tahmin kaydı ve drift izleme**
- API her isteği ve tahmini bir yere kaydetsin (SQLite ya da parquet). `paket_ekle.ps1 evidently` ile Evidently'yi kur. Eğitim verisi ile son 1 günün istekleri arasında **data drift** raporu (HTML) üret. Drift'i simüle et: alkol değerlerini +2 kaydırıp 500 istek gönderen bir betik yaz.
- **Bitti sayılır:** Simüle edilen drift raporda yakalanıyor ve eşik aşılınca betik uyarı veriyor.

**S4.3 Gözlemlenebilirlik**
- `prometheus-fastapi-instrumentator` ekle. docker-compose'a Prometheus ve Grafana servislerini ekle. Dashboard'da istek sayısı, p95 gecikme, hata oranı ve tahmin edilen sınıf dağılımı görünsün.
- **Bitti sayılır:** Yük testi sırasında (`locust` ya da basit bir döngü) grafikler canlı değişiyor ve p95 gecikme için bir alarm kuralı var.

**S4.4 Otomatik yeniden eğitim**
- Prefect (ya da basit bir zamanlanmış görev) ile şu akışı kur: drift kontrolü → drift varsa yeni veriyle yeniden eğitim → challenger → testler → promote → bildirim.
- **Bitti sayılır:** Akış bir kez uçtan uca otomatik koştu ve her adım loglandı. Başarısız bir adım sonraki adımları durduruyor.

**S4.5 Dağıtım stratejileri**
- Docker Desktop'ta Kubernetes'i aç (ya da `kind` kullan). API için Deployment ve Service yaz. İki model versiyonuyla **canary** (trafiğin %10'u yeni modele) ya da **shadow** (yeni model tahmin yapar ama sonucu kullanıcıya dönmez, sadece loglanır) kur.
- **Bitti sayılır:** Rollback tek komutla yapılabiliyor ve canary/shadow karşılaştırmasını loglardan raporlayabiliyorsun.

**S4.6 Bitirme projesi**
- Kendi seçtiğin bir problemi (ör. müşteri kaybı/churn, Türkçe metin sınıflandırma, talep tahmini) sıfırdan aynı olgunlukta kur: veri versiyonlama, doğrulama, deney takibi, registry, API, container, CI/CD, izleme, yeniden eğitim. Ek olarak **model card** (amaç, veri, metrikler, sınırlar, adalet/bias kontrolü) ve **runbook** ("drift alarmı gelirse ne yaparım") yaz.
- **Bitti sayılır:** Başka biri yalnızca README'yi okuyarak projeyi kurup çalıştırabiliyor.

---

## İlerleme tablosu
| Seviye | Alıştırmalar | Tahmini süre | Tamam |
|---|---|---|---|
| 0 | S0.1–S0.2 | 1 gün | [ ] |
| 1 | S1.1–S1.4 | 1 hafta | [ ] |
| 2 | S2.1–S2.5 | 2 hafta | [ ] |
| 3 | S3.1–S3.5 | 2–3 hafta | [ ] |
| 4 | S4.1–S4.6 | 4–6 hafta | [ ] |
