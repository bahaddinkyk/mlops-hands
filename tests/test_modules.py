"""Cevrimdisi modul testleri: veri kalitesi (D4), drift (O4), GPU kapasite (G3), RAG (R1/L10)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from sklearn.datasets import load_wine

from src import drift, gpu_capacity, rag
from src.validate_data import DataQualityError, validate

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def wine() -> pd.DataFrame:
    return load_wine(as_frame=True).frame


# ----------------------------------------------------------------- D4 veri kalitesi
def test_temiz_veri_gecer(wine):
    assert validate(wine)["rows"] == 178


@pytest.mark.parametrize("bozma,mesaj", [
    (lambda d: d.assign(alcohol=d["alcohol"].where(d.index > 2)), "bos deger"),
    (lambda d: d.assign(proline=d["proline"] * 10), "aralik disi"),
    (lambda d: pd.concat([d, d.head(5)]), "tekrarlanan"),
    (lambda d: d.assign(target=0), "dengesizligi"),
    (lambda d: d.drop(columns=["hue"]), "eksik kolon"),
])
def test_bozuk_veri_durdurulur(wine, bozma, mesaj):
    with pytest.raises(DataQualityError, match=mesaj):
        validate(bozma(wine.copy()))


# ----------------------------------------------------------------- O4 drift
def test_ayni_dagilimda_drift_yok(wine):
    ref, cur = wine.sample(frac=0.5, random_state=1), wine.sample(frac=0.5, random_state=2)
    assert drift.drift_report(ref, cur)["alarm"] is False


def test_kaydirilmis_veride_alarm(wine):
    rep = drift.drift_report(wine, drift.simulate_shift(wine, 0.3))
    assert rep["alarm"] is True and "proline" in rep["drifted"]
    assert 'model_drift_score{model="wine-classifier"}' in drift.to_prometheus(rep)


def test_psi_sinir_degerleri():
    x = np.random.default_rng(0).normal(size=5000)
    assert drift.psi(x, x) < 0.01
    assert drift.psi(x, x + 2) > 0.5


# ----------------------------------------------------------------- G3 GPU kapasite
def test_8b_fp16_agirliklari_16gb():
    m = gpu_capacity.Model("8b", 8.0, 32, 8, 128)
    assert gpu_capacity.weights_gb(m, "fp16") == pytest.approx(16.0)
    assert gpu_capacity.weights_gb(m, "int4") == pytest.approx(4.0)


def test_kv_cache_ve_mig_secimi():
    m = gpu_capacity.Model("8b", 8.0, 32, 8, 128)
    # 2 * 32 * 8 * 128 * 2 bayt = 131072 bayt/token -> 4096 * 8 token = ~4.29 GB
    assert gpu_capacity.kv_cache_gb(m, 4096, 8) == pytest.approx(4.295, rel=1e-3)
    need = gpu_capacity.total_gb(m, "fp16", 4096, 8)
    assert gpu_capacity.smallest_mig(need) == "3g.40gb"
    assert gpu_capacity.smallest_mig(500) is None


# ----------------------------------------------------------------- R1 / L10 RAG
def test_parcalama_basliklari_korur():
    md = "# Baslik A\n\nparagraf bir\n\n## Baslik B\n\n" + ("kelime " * 300)
    chunks = rag.chunk_markdown("x.md", md, size=500)
    assert chunks[0].heading == "Baslik A"
    assert all(c.heading == "Baslik B" for c in chunks[1:]) and len(chunks) >= 3


def test_bm25_ilgili_parcayi_bulur():
    chunks = [rag.Chunk("a.md", "kota", "storage initializer bellek limiti kotayi doldurdu"),
              rag.Chunk("b.md", "drift", "psi ve ks testi ile dagilim kaymasi")]
    hits = rag.BM25(chunks).search("kota bellek limiti", k=1)
    assert hits[0][1].source == "a.md"


def test_rag_degerlendirme_seti_esik_ustunde():
    qa = yaml.safe_load((ROOT / "rag_eval.yaml").read_text(encoding="utf-8"))
    res = rag.evaluate(rag.load_index(), qa, k=3)
    assert res["hit_at_k"] >= 0.8, res["detay"]


def test_istem_kaynak_numaralari_icerir():
    msgs = rag.build_messages("soru?", [(1.0, rag.Chunk("a.md", "h", "metin"))])
    assert "[1] (a.md - h)" in msgs[1]["content"] and msgs[0]["role"] == "system"
