"""Model egitimi: MLflow ile parametre, metrik ve modeli kaydeder."""
import json
import os
from pathlib import Path

import joblib
import mlflow
import mlflow.sklearn
import pandas as pd
import yaml
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    params = yaml.safe_load((ROOT / "params.yaml").read_text())
    tp, mp = params["train"], params["mlflow"]

    train = pd.read_csv(ROOT / "data" / "processed" / "train.csv")
    test = pd.read_csv(ROOT / "data" / "processed" / "test.csv")
    X_train, y_train = train.drop(columns="target"), train["target"]
    X_test, y_test = test.drop(columns="target"), test["target"]

    if not os.environ.get("MLFLOW_TRACKING_URI"):
        mlflow.set_tracking_uri(f"sqlite:///{(ROOT / 'mlflow.db').as_posix()}")
    # Deneyin artefakt klasorunu acikca proje icindeki mlruns/ yap. Aksi halde yol veritabanina
    # ilk olusturuldugu makinenin mutlak yolu olarak yazilir (ornek: E:/...), proje tasininca bozulur.
    if mlflow.get_experiment_by_name(mp["experiment"]) is None:
        mlflow.create_experiment(mp["experiment"], artifact_location=(ROOT / "mlruns").as_uri())
    mlflow.set_experiment(mp["experiment"])
    with mlflow.start_run():
        model = RandomForestClassifier(**tp).fit(X_train, y_train)
        preds = model.predict(X_test)
        metrics = {
            "accuracy": accuracy_score(y_test, preds),
            "f1_macro": f1_score(y_test, preds, average="macro"),
        }
        mlflow.log_params(tp)
        mlflow.log_metrics(metrics)
        mlflow.sklearn.log_model(
            model, name="model", input_example=X_test.head(2),
            registered_model_name=mp["registered_model"],
            skops_trusted_types=["sklearn.tree._tree.Tree"],
        )

    (ROOT / "models").mkdir(exist_ok=True)
    joblib.dump(model, ROOT / "models" / "model.joblib")
    (ROOT / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print("Egitim tamam:", metrics)


if __name__ == "__main__":
    main()
