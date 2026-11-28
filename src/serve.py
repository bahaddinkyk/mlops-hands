"""Model servisi (FastAPI). Calistir: uvicorn src.serve:app --reload"""
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel

MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "model.joblib"
app = FastAPI(title="Wine Classifier API")
_model = None


def get_model():
    global _model
    if _model is None:
        _model = joblib.load(MODEL_PATH)
    return _model


class Wine(BaseModel):
    alcohol: float
    malic_acid: float
    ash: float
    alcalinity_of_ash: float
    magnesium: float
    total_phenols: float
    flavanoids: float
    nonflavanoid_phenols: float
    proanthocyanins: float
    color_intensity: float
    hue: float
    od280_od315_of_diluted_wines: float
    proline: float


@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": MODEL_PATH.exists()}


@app.post("/predict")
def predict(items: list[Wine]):
    df = pd.DataFrame([i.model_dump() for i in items])
    df.columns = [c.replace("od280_od315", "od280/od315") for c in df.columns]
    return {"predictions": get_model().predict(df).tolist()}
