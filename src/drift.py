"""Veri drift tespiti (O4): egitim dagilimi ile canli dagilimi karsilastirir.

Ozellik basina PSI (Population Stability Index) ve KS testi hesaplar.
  PSI < 0.1 : degisim yok | 0.1-0.2 : hafif | > 0.2 ve KS p < 0.05 : anlamli drift (alarm)
Cikti: JSON rapor + Prometheus metin bicimi (node-exporter textfile ya da Pushgateway icin).

Kullanim:
  python src/drift.py                       # referans = train.csv, canli = test.csv
  python src/drift.py --simulate 0.3        # canli veriye %30 kayma ekleyerek alarmi dene
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

ROOT = Path(__file__).resolve().parents[1]


def psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Referansin yuzdelik dilimlerine gore PSI.

    Kucuk orneklemde (or. 36 satirlik test seti) bos dilimler PSI'yi yapay olarak sisirir. Bu yuzden
    dilim sayisi orneklemle sinirlanir (en az ~10 gozlem/dilim) ve sayimlara +0.5 yumusatma eklenir.
    """
    bins = max(3, min(bins, len(actual) // 10, len(expected) // 10))
    edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    e_cnt = np.histogram(expected, edges)[0] + 0.5
    a_cnt = np.histogram(actual, edges)[0] + 0.5
    e, a = e_cnt / e_cnt.sum(), a_cnt / a_cnt.sum()
    return float(np.sum((a - e) * np.log(a / e)))


def drift_report(ref: pd.DataFrame, cur: pd.DataFrame, threshold: float = 0.2) -> dict:
    features = [c for c in ref.columns if c != "target" and c in cur.columns]
    rows = {}
    for f in features:
        r, c = ref[f].to_numpy(float), cur[f].to_numpy(float)
        rows[f] = {"psi": round(psi(r, c), 4), "ks_p": round(float(ks_2samp(r, c).pvalue), 4)}
        # Iki kosul birden: PSI esigi asildi VE fark istatistiksel olarak anlamli (KS p < 0.05).
        # Kucuk orneklemde PSI tek basina yanlis alarm uretebilir.
        rows[f]["drift"] = rows[f]["psi"] > threshold and rows[f]["ks_p"] < 0.05
    drifted = [f for f, v in rows.items() if v["drift"]]
    score = max((v["psi"] for v in rows.values()), default=0.0)
    return {"features": rows, "drifted": drifted, "drift_score": round(score, 4),
            "alarm": bool(drifted), "threshold": threshold}


def to_prometheus(report: dict, model: str = "wine-classifier") -> str:
    lines = ["# HELP model_drift_score En yuksek ozellik PSI degeri",
             "# TYPE model_drift_score gauge",
             f'model_drift_score{{model="{model}"}} {report["drift_score"]}',
             "# HELP model_feature_psi Ozellik basina PSI", "# TYPE model_feature_psi gauge"]
    lines += [f'model_feature_psi{{model="{model}",feature="{f}"}} {v["psi"]}'
              for f, v in report["features"].items()]
    return "\n".join(lines) + "\n"


def simulate_shift(df: pd.DataFrame, strength: float, seed: int = 0) -> pd.DataFrame:
    """Canli verinin bozuldugu bir senaryo: bazi ozellikler kayar, gurultu artar."""
    rng = np.random.default_rng(seed)
    out = df.copy()
    for col in ["alcohol", "color_intensity", "proline"]:
        out[col] = out[col] * (1 + strength) + rng.normal(0, out[col].std() * strength, len(out))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default=str(ROOT / "data/processed/train.csv"))
    ap.add_argument("--cur", default=str(ROOT / "data/processed/test.csv"))
    ap.add_argument("--simulate", type=float, default=0.0, help="canli veriye kayma (0.3 = %%30)")
    ap.add_argument("--threshold", type=float, default=0.2)
    a = ap.parse_args()
    ref, cur = pd.read_csv(a.ref), pd.read_csv(a.cur)
    if a.simulate:
        cur = simulate_shift(cur, a.simulate)
    rep = drift_report(ref, cur, a.threshold)
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    (out / "drift.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False))
    (out / "drift.prom").write_text(to_prometheus(rep))
    print(f"drift_score={rep['drift_score']} alarm={rep['alarm']} kayan={rep['drifted']}")
    print(f"rapor: {out / 'drift.json'}  metrik: {out / 'drift.prom'}")


if __name__ == "__main__":
    main()
