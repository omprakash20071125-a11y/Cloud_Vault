
import logging

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings


logger = logging.getLogger(__name__)

BUCKET_NAME = settings.S3_BUCKET_NAME


# --------------------------------------------------
# S3 CLIENT
# --------------------------------------------------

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


# --------------------------------------------------
# STORAGE CONNECTION
# --------------------------------------------------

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


# --------------------------------------------------
# INSPECT BUCKET CORS
# --------------------------------------------------

def inspect_bucket_cors():
    """
    Retrieve the S3-Compatible API CORS configuration.
    """
    try:
        response = s3_client.get_bucket_cors(
            Bucket=BUCKET_NAME
        )

        rules = response.get("CORSRules", [])

        logger.info("Bucket CORS rules: %s", rules)

        return rules

    except ClientError as exc:
        error_code = exc.response.get("Error", {}).get("Code")

        logger.error(
            "Unable to retrieve bucket CORS rules: %s",
            error_code,
        )

        return None

    except BotoCoreError:
        logger.exception("Boto3 error while inspecting bucket CORS")
        return None


# --------------------------------------------------
# CONFIGURE S3 CORS
# --------------------------------------------------

def configure_bucket_cors():
    """
    Configure CORS for direct browser uploads to B2
    using presigned S3-compatible URLs.
    """

    cors_configuration = {
        "CORSRules": [
            {
                "AllowedOrigins": [
                    "https://cloudvault-frontend-ten.vercel.app"
                ],
                "AllowedMethods": [
                    "GET",
                    "HEAD",
                    "PUT",
                ],
                "AllowedHeaders": [
                    "*"
                ],
                "ExposeHeaders": [
                    "ETag"
                ],
                "MaxAgeSeconds": 3600,
            }
        ]
    }

    try:
        s3_client.put_bucket_cors(
            Bucket=BUCKET_NAME,
            CORSConfiguration=cors_configuration,
        )

        logger.info(
            "S3-compatible bucket CORS configuration updated"
        )

        return True

    except (BotoCoreError, ClientError):
        logger.exception(
            "Failed to configure S3-compatible bucket CORS"
        )
        raise
