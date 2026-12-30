"""models/onnx/wine/1/model.onnx dosyasini S3 uyumlu depoya (MinIO) yukler.

Ortam degiskenleri: AWS_S3_ENDPOINT, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,
AWS_S3_BUCKET (varsayilan: models), AWS_DEFAULT_REGION (varsayilan: us-east-1).
"""

import os
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    s3 = boto3.client(
        "s3",
        endpoint_url=os.environ["AWS_S3_ENDPOINT"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )
    bucket = os.environ.get("AWS_S3_BUCKET", "models")
    if bucket not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
        s3.create_bucket(Bucket=bucket)
    src = ROOT / "models" / "onnx" / "wine" / "1" / "model.onnx"
    s3.upload_file(str(src), bucket, "wine/1/model.onnx")
    keys = [o["Key"] for o in s3.list_objects_v2(Bucket=bucket).get("Contents", [])]
    print("Bucket icerigi:", keys)


if __name__ == "__main__":
    main()
