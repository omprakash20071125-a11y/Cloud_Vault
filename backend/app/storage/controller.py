
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.models import User
from app.files.models import File
from app.storage.schema import StorageUsageResponse


def get_used_storage_bytes(
    db: Session,
    user_id: UUID,
) -> int:
    statement = select(
        func.coalesce(func.sum(File.size_bytes), 0)
    ).where(
        File.owner_id == user_id,
        File.deleted_at.is_(None),
        File.status.in_(["pending_upload", "ready"]),
    )

    used_storage = db.scalar(statement)

    return int(used_storage or 0)


def get_storage_usage(
    current_user: User,
    db: Session,
) -> StorageUsageResponse:

    quota = current_user.storage_quota_bytes

    used = get_used_storage_bytes(
        db=db,
        user_id=current_user.id,
    )

    available = max(quota - used, 0)

    percentage = (
        (used / quota) * 100
        if quota > 0
        else 0.0
    )

    return StorageUsageResponse(
        storage_quota_bytes=quota,
        storage_used_bytes=used,
        storage_available_bytes=available,
        usage_percentage=round(percentage, 2),
    )
