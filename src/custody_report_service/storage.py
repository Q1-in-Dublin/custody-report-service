from functools import lru_cache

import boto3
from botocore.exceptions import ClientError

from custody_report_service.config import get_settings


@lru_cache
def get_s3_client():
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.storage_endpoint,
        aws_access_key_id=settings.storage_access_key,
        aws_secret_access_key=settings.storage_secret_key.get_secret_value(),
    )


def ensure_bucket() -> None:
    client = get_s3_client()
    bucket = get_settings().storage_bucket
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code not in ("404", "NoSuchBucket"):
            raise
        client.create_bucket(Bucket=bucket)


def put_object(key: str, data: bytes) -> None:
    settings = get_settings()
    get_s3_client().put_object(Bucket=settings.storage_bucket, Key=key, Body=data)


def get_object(key: str) -> bytes:
    settings = get_settings()
    response = get_s3_client().get_object(Bucket=settings.storage_bucket, Key=key)
    return response["Body"].read()
