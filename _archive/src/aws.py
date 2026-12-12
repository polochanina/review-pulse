"""boto3 clients. Locally AWS_ENDPOINT_URL points at LocalStack; on AWS it is unset and IAM roles apply."""

from __future__ import annotations

import json
from functools import lru_cache

import boto3

from reviewpulse.config import get_settings


def _client(service: str):
    s = get_settings()
    return boto3.client(service, region_name=s.aws_region, endpoint_url=s.aws_endpoint_url)


@lru_cache
def sqs():
    return _client("sqs")


@lru_cache
def s3():
    return _client("s3")


@lru_cache
def queue_url(name: str | None = None) -> str:
    return sqs().get_queue_url(QueueName=name or get_settings().reviews_queue)["QueueUrl"]


def put_raw(key: str, payload: object) -> str:
    """Archive raw source payloads to S3 so the pipeline can be replayed."""
    bucket = get_settings().raw_bucket
    s3().put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8"),
        ContentType="application/json",
    )
    return f"s3://{bucket}/{key}"


def send_message(body: str) -> None:
    sqs().send_message(QueueUrl=queue_url(), MessageBody=body)
