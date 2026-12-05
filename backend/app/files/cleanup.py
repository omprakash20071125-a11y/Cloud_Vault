
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.files.models import File
from app.s3_client import s3_client, BUCKET_NAME


logger = logging.getLogger(__name__)

DEFAULT_BATCH_SIZE = 100


def cleanup_expired_uploads(
    db: Session,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> dict:
    """
    Delete expired pending uploads from S3 and PostgreSQL.

    Locks and processes one row per transaction.
    Failed deletions remain in the database for retry.
    """

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    deleted_count = 0
    failed_count = 0
    failed_ids: set[UUID] = set()

    for _ in range(batch_size):
        now = datetime.now(timezone.utc)

        query = (
            db.query(File)
            .filter(
                File.status == "pending_upload",
                File.expires_at.is_not(None),
                File.expires_at <= now,
            )
        )

        if failed_ids:
            query = query.filter(~File.id.in_(failed_ids))

        file = (
            query
            .order_by(File.expires_at.asc())
            .with_for_update(skip_locked=True)
            .first()
        )

        if file is None:
            break

        try:
            s3_client.delete_object(
                Bucket=BUCKET_NAME,
                Key=file.object_key,
            )

            db.delete(file)
            db.commit()

            deleted_count += 1

        except Exception:
            db.rollback()
            failed_ids.add(file.id)
            failed_count += 1

            logger.exception(
                "Failed to clean up expired upload %s",
                file.id,
            )

    return {
        "processed": deleted_count + failed_count,
        "deleted": deleted_count,
        "failed": failed_count,
    }


def run_cleanup_job() -> dict:
    """
    Create and close a database session for a cleanup run.
    """

    db = SessionLocal()

    try:
        return cleanup_expired_uploads(db)
    finally:
        db.close()
