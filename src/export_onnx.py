"""model.joblib -> ONNX (OpenVINO Model Server klasor yapisi: <ad>/1/model.onnx)."""

from pathlib import Path

import joblib
import numpy as np
import onnxruntime as ort
from skl2onnx import to_onnx
from sklearn.datasets import load_wine

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    model = joblib.load(ROOT / "models" / "model.joblib")
    clf = model.steps[-1][1] if hasattr(model, "steps") else model

    X = load_wine().data.astype(np.float32)
    assert X.shape[1] == model.n_features_in_, "ozellik sayisi uyusmuyor"

    onx = to_onnx(
        model,
        X[:1],
        options={id(clf): {"zipmap": False}},
        target_opset={"": 17, "ai.onnx.ml": 3},
    )
    out = ROOT / "models" / "onnx" / "wine" / "1" / "model.onnx"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(onx.SerializeToString())

    sess = ort.InferenceSession(str(out))
    inp = sess.get_inputs()[0].name
    onnx_pred = sess.run(None, {inp: X})[0]
    skl_pred = model.predict(X)
    print("Girdi adi:", inp, "| ciktilar:", [o.name for o in sess.get_outputs()])
    print("sklearn ile uyum:", (onnx_pred == skl_pred).mean())
    print("Kaydedildi:", out, out.stat().st_size, "bayt")


if __name__ == "__main__":
    main()
