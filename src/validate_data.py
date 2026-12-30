"""Veri kalitesi kontrolleri (DataOps, D4). Ek bagimlilik yok: pandas yeterli.

Egitimden once calisir; kural ihlalinde DataQualityError firlatir ve pipeline durur.
"""
from __future__ import annotations

import pandas as pd

FEATURES = [
    "alcohol", "malic_acid", "ash", "alcalinity_of_ash", "magnesium", "total_phenols", "flavanoids",
    "nonflavanoid_phenols", "proanthocyanins", "color_intensity", "hue",
    "od280/od315_of_diluted_wines", "proline",
]
# Fiziksel olarak anlamli araliklar (wine veri setinin genis bir zarfi)
RANGES = {"alcohol": (8, 16), "magnesium": (50, 200), "proline": (200, 2000), "hue": (0.2, 2.5)}


class DataQualityError(ValueError):
    pass


def validate(df: pd.DataFrame, min_rows: int = 50, max_class_share: float = 0.6) -> dict:
    """Kontrolleri calistirir; sorun yoksa ozet doner, varsa hepsini tek hatada toplar."""
    problems: list[str] = []
    missing = [c for c in FEATURES + ["target"] if c not in df.columns]
    if missing:
        raise DataQualityError(f"eksik kolon: {missing}")
    if len(df) < min_rows:
        problems.append(f"satir sayisi az: {len(df)} < {min_rows}")
    nulls = df[FEATURES + ["target"]].isna().sum()
    if nulls.any():
        problems.append(f"bos deger: {nulls[nulls > 0].to_dict()}")
    if df.duplicated().sum():
        problems.append(f"tekrarlanan satir: {int(df.duplicated().sum())}")
    for col, (lo, hi) in RANGES.items():
        bad = int(((df[col] < lo) | (df[col] > hi)).sum())
        if bad:
            problems.append(f"{col} aralik disi ({lo}-{hi}): {bad} satir")
    share = df["target"].value_counts(normalize=True)
    if share.max() > max_class_share:
        problems.append(f"sinif dengesizligi: en buyuk sinif %{share.max() * 100:.0f}")
    if set(df["target"].unique()) - {0, 1, 2}:
        problems.append(f"beklenmeyen etiket: {sorted(set(df['target'].unique()) - {0, 1, 2})}")
    if problems:
        raise DataQualityError("; ".join(problems))
    return {"rows": len(df), "classes": share.round(3).to_dict()}
