import json
from pathlib import Path

from fastapi.testclient import TestClient

from src.serve import app

ROOT = Path(__file__).resolve().parents[1]

SAMPLE = {
    "alcohol": 13.2, "malic_acid": 1.78, "ash": 2.14, "alcalinity_of_ash": 11.2,
    "magnesium": 100.0, "total_phenols": 2.65, "flavanoids": 2.76,
    "nonflavanoid_phenols": 0.26, "proanthocyanins": 1.28, "color_intensity": 4.38,
    "hue": 1.05, "od280_od315_of_diluted_wines": 3.4, "proline": 1050.0,
}


def test_model_quality():
    metrics = json.loads((ROOT / "metrics.json").read_text())
    assert metrics["accuracy"] > 0.85


def test_api_predict():
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    r = client.post("/predict", json=[SAMPLE])
    assert r.status_code == 200
    assert r.json()["predictions"][0] in (0, 1, 2)
