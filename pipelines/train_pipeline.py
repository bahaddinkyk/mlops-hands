"""Surekli egitim (CT) hatti - OpenShift AI Data Science Pipelines (Kubeflow Pipelines v2), C3.

Adimlar: veri kalitesi + egitim + degerlendirme -> kalite kapisi (f1 >= esik) -> S3'e yukleme.
Kapidan gecemeyen model yayina cikmaz. Zamanlanmis calistirma (ornegin haftalik) panodan eklenir.

Derleme (kfp gerekir: pip install kfp):
  python pipelines/train_pipeline.py            # -> pipelines/train_pipeline.yaml
OpenShift AI: Develop & train -> Pipelines -> Import pipeline -> train_pipeline.yaml
On kosul: projede bir "Pipeline server" (DataSciencePipelinesApplication) olmali. Sandbox'ta
CPU kotasi dar oldugu icin once Playground pod'larini kaldirmak gerekebilir.
"""
from kfp import compiler, dsl

REPO = "https://codeload.github.com/bahaddinkyk/mlops-hands/tar.gz/refs/heads/main"


@dsl.component(base_image="python:3.11-slim",
               packages_to_install=["scikit-learn==1.9.0", "pandas", "pyyaml", "mlflow", "joblib", "scipy"])
def train_and_evaluate(repo_url: str, model: dsl.Output[dsl.Model], metrics: dsl.Output[dsl.Metrics]) -> float:
    import io
    import json
    import os
    import shutil
    import subprocess
    import tarfile
    import urllib.request

    tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(repo_url).read())).extractall("/tmp/src")
    root = next(p for p in (os.path.join("/tmp/src", d) for d in os.listdir("/tmp/src")) if os.path.isdir(p))
    env = {**os.environ, "MLFLOW_TRACKING_URI": "sqlite:////tmp/mlflow.db"}
    for step in ("src/prepare_data.py", "src/train.py"):  # prepare_data veri kalitesini de kontrol eder
        subprocess.run(["python", step], cwd=root, env=env, check=True)
    m = json.load(open(os.path.join(root, "metrics.json")))
    for k, v in m.items():
        metrics.log_metric(k, float(v))
    os.makedirs(model.path, exist_ok=True)
    shutil.copy(os.path.join(root, "models", "model.joblib"), os.path.join(model.path, "model.joblib"))
    return float(m["f1_macro"])


@dsl.component(base_image="python:3.11-slim", packages_to_install=["boto3"])
def upload_to_s3(model: dsl.Input[dsl.Model], prefix: str):
    import json
    import os

    import boto3

    s3 = boto3.client("s3", endpoint_url=os.environ["AWS_S3_ENDPOINT"], region_name="us-east-1",
                      aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
                      aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"])
    bucket = os.environ["AWS_S3_BUCKET"]
    s3.upload_file(os.path.join(model.path, "model.joblib"), bucket, f"{prefix}/model.joblib")
    settings = {"name": "wine-sklearn", "implementation": "mlserver_sklearn.SKLearnModel",
                "parameters": {"uri": "./model.joblib", "version": "1"}}
    s3.put_object(Bucket=bucket, Key=f"{prefix}/model-settings.json", Body=json.dumps(settings).encode())


@dsl.pipeline(name="wine-ct", description="Veri kalitesi -> egitim -> kalite kapisi -> S3")
def wine_ct(repo_url: str = REPO, f1_threshold: float = 0.9, s3_prefix: str = "wine-sklearn"):
    trained = train_and_evaluate(repo_url=repo_url)
    with dsl.If(trained.outputs["Output"] >= f1_threshold, name="kalite-kapisi"):
        up = upload_to_s3(model=trained.outputs["model"], prefix=s3_prefix)
        # minio-models baglantisinin bilgileri ortam degiskeni olarak verilir
        from kfp import kubernetes
        kubernetes.use_secret_as_env(up, secret_name="minio-models", secret_key_to_env={
            k: k for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_S3_ENDPOINT", "AWS_S3_BUCKET")})


if __name__ == "__main__":
    compiler.Compiler().compile(wine_ct, "pipelines/train_pipeline.yaml")
    print("derlendi: pipelines/train_pipeline.yaml")
