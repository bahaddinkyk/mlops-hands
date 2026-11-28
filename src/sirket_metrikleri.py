"""Ajan sirketi metriklerini MLflow'a yazar (experiment: ajan-sirketi). Gunluk calisir."""
import glob
import json
import os
import time
import urllib.request

import mlflow

PAY = r"C:\AjanSirketi\paylasim"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mlflow.set_tracking_uri("sqlite:///" + os.path.join(_ROOT, "mlflow.db").replace("\\", "/"))
mlflow.set_experiment("ajan-sirketi")


def say(pat):
    return len(glob.glob(pat))


def get(url):
    try:
        return json.loads(urllib.request.urlopen(url, timeout=5).read())
    except Exception:
        return None


roller = [d for d in os.listdir(os.path.join(PAY, "egitim"))] if os.path.isdir(os.path.join(PAY, "egitim")) else []
with mlflow.start_run(run_name=time.strftime("%Y-%m-%d-%H%M")):
    toplam = 0
    for r in roller:
        n = say(os.path.join(PAY, "egitim", r, "ders-*.md"))
        mlflow.log_metric("ders_" + r.replace("-", "_"), n)
        toplam += n
    mlflow.log_metric("ders_toplam", toplam)
    mlflow.log_metric("rol_sayisi", len(roller))
    yol_haritasi = sum(os.path.exists(os.path.join(PAY, "egitim", r, "YOL-HARITASI.md")) for r in roller)
    mlflow.log_metric("yol_haritasi_olan_rol", yol_haritasi)
    mlflow.log_metric("onay_bekleyen_dosya", say(os.path.join(PAY, "ONAY-BEKLEYEN", "**", "*")) )
    mlflow.log_metric("rapor_dosyasi", say(os.path.join(PAY, "RAPOR", "*.md")))
    mlflow.log_metric("gateway_ayakta", 1 if get("http://127.0.0.1:4100/health") else 0)
    a = get("http://127.0.0.1:4200/saglik") or {}
    mlflow.log_metric("arac_servisi_ayakta", 1 if a else 0)
    for k, v in a.items():
        if isinstance(v, bool):
            mlflow.log_metric("arac_" + k, int(v))
    sonuc = {"ders_toplam": toplam, "roller": len(roller)}
    print(json.dumps(sonuc))
