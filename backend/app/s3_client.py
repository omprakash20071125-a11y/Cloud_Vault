
import logging

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings


logger = logging.getLogger(__name__)

BUCKET_NAME = settings.S3_BUCKET_NAME


s3_client = boto3.client(
    "s3",
    endpoint_url=settings.S3_ENDPOINT_URL,
    aws_access_key_id=settings.S3_ACCESS_KEY_ID,
    aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
    region_name=settings.S3_REGION,
    config=Config(
        signature_version="s3v4",
        s3={
            "addressing_style": "path",
        },
        connect_timeout=5,
        read_timeout=30,
        retries={
            "max_attempts": 3,
            "mode": "standard",
        },
    ),
)


def check_storage_connection() -> bool:
    """
    Check whether the configured object-storage bucket is accessible.
    """

    try:
        s3_client.head_bucket(Bucket=BUCKET_NAME)

        logger.info("Object storage connection successful")

        return True

    except (BotoCoreError, ClientError):
        logger.exception("Object storage connection failed")
        return False
