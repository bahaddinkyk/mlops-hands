"""Veri hazirlama: ornek veri setini indirir, train/test olarak ayirir."""
from pathlib import Path

import yaml
from sklearn.datasets import load_wine
from sklearn.model_selection import train_test_split

try:  # python src/prepare_data.py ile de, src.prepare_data olarak da calissin
    from validate_data import validate
except ImportError:  # pragma: no cover
    from src.validate_data import validate

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def main() -> None:
    params = yaml.safe_load((ROOT / "params.yaml").read_text())["data"]
    df = load_wine(as_frame=True).frame
    summary = validate(df)  # D4: kalite kurali bozuksa burada durur, egitim baslamaz
    print(f"Veri kalitesi OK: {summary}")

    (DATA / "raw").mkdir(parents=True, exist_ok=True)
    (DATA / "processed").mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA / "raw" / "wine.csv", index=False)

    train, test = train_test_split(
        df, test_size=params["test_size"], random_state=params["random_state"],
        stratify=df["target"],
    )
    train.to_csv(DATA / "processed" / "train.csv", index=False)
    test.to_csv(DATA / "processed" / "test.csv", index=False)
    print(f"Veri hazir: train={len(train)} test={len(test)}")


if __name__ == "__main__":
    main()
