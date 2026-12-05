
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.auth.models import User
from app.files.models import File
from app.folders.models import Folder
from app.recycle_bin.schema import (
    RecycleBinResponse,
    RestoreResponse,
    PermanentDeleteResponse,
)
from app.activity.controller import record_activity
from app.s3_client import s3_client, BUCKET_NAME


S3_DELETE_BATCH_SIZE = 1000


# --------------------------------------------------
# Helpers
# --------------------------------------------------

def delete_s3_objects(object_keys: list[str]) -> None:
    """
    Delete S3 objects in batches of at most 1000.

    Missing objects are treated as successfully deleted because
    S3 DeleteObjects is idempotent for ordinary object keys.
    S3 can return HTTP success while reporting individual errors,
    so inspect the Errors field explicitly.
    """

    for start in range(0, len(object_keys), S3_DELETE_BATCH_SIZE):
        batch = object_keys[start:start + S3_DELETE_BATCH_SIZE]

        response = s3_client.delete_objects(
            Bucket=BUCKET_NAME,
            Delete={
                "Objects": [{"Key": key} for key in batch],
                "Quiet": True,
            },
        )

        errors = response.get("Errors", [])

        if errors:
            failed_keys = [
                item.get("Key", "unknown")
                for item in errors[:5]
            ]

            raise RuntimeError(
                f"S3 failed to delete {len(errors)} object(s). "
                f"Example failed keys: {failed_keys}"
            )


def get_deleted_file(
    db: Session,
    file_id: UUID,
    user_id: UUID,
) -> File:
    file = db.scalar(
        select(File)
        .where(
            File.id == file_id,
            File.owner_id == user_id,
            File.deleted_at.is_not(None),
        )
        .with_for_update()
    )

    if file is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deleted file not found",
        )

    return file


def get_deleted_folder(
    db: Session,
    folder_id: UUID,
    user_id: UUID,
) -> Folder:
    folder = db.scalar(
        select(Folder)
        .where(
            Folder.id == folder_id,
            Folder.owner_id == user_id,
            Folder.deleted_at.is_not(None),
        )
        .with_for_update()
    )

    if folder is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deleted folder not found",
        )

    return folder


# --------------------------------------------------
# 1. List recycle bin
# --------------------------------------------------

def list_recycle_bin(
    db: Session,
    current_user: User,
) -> RecycleBinResponse:

    folders = db.scalars(
        select(Folder)
        .where(
            Folder.owner_id == current_user.id,
            Folder.deleted_at.is_not(None),
        )
        .order_by(
            Folder.deleted_at.desc(),
            Folder.id.desc(),
        )
    ).all()

    files = db.scalars(
        select(File)
        .where(
            File.owner_id == current_user.id,
            File.deleted_at.is_not(None),
        )
        .order_by(
            File.deleted_at.desc(),
            File.id.desc(),
        )
    ).all()

    return RecycleBinResponse(
        folders=folders,
        files=files,
    )


# --------------------------------------------------
# 2. Restore file
# --------------------------------------------------

def restore_file(
    file_id: UUID,
    db: Session,
    current_user: User,
) -> RestoreResponse:

    file = get_deleted_file(
        db=db,
        file_id=file_id,
        user_id=current_user.id,
    )

    if file.folder_id is not None:
        parent = db.scalar(
            select(Folder).where(
                Folder.id == file.folder_id,
                Folder.owner_id == current_user.id,
            )
        )

        if parent is None or parent.deleted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Restore the parent folder before restoring this file"
                ),
            )

    file_name = file.original_filename

    try:
        file.deleted_at = None
        file.deletion_batch_id = None
        file.updated_at = datetime.now(timezone.utc)

        record_activity(
            db=db,
            user_id=current_user.id,
            action="restore",
            entity_type="file",
            entity_id=file.id,
            entity_name=file_name,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return RestoreResponse(
        message="File restored successfully",
        item_id=file_id,
    )


# --------------------------------------------------
# 3. Restore folder deletion batch
# --------------------------------------------------

def restore_folder(
    folder_id: UUID,
    db: Session,
    current_user: User,
) -> RestoreResponse:

    folder = get_deleted_folder(
        db=db,
        folder_id=folder_id,
        user_id=current_user.id,
    )

    batch_id = folder.deletion_batch_id

    if batch_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Folder has no deletion batch",
        )

    folder_name = folder.name

    # A folder can only be restored if its parent is either active
    # already or belongs to the same deletion batch.
    if folder.parent_id is not None:
        parent = db.scalar(
            select(Folder).where(
                Folder.id == folder.parent_id,
                Folder.owner_id == current_user.id,
            )
        )

        if parent is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Parent folder no longer exists",
            )

        if (
            parent.deleted_at is not None
            and parent.deletion_batch_id != batch_id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Restore the parent folder first",
            )

    now = datetime.now(timezone.utc)

    try:
        restored_folders = db.execute(
            update(Folder)
            .where(
                Folder.owner_id == current_user.id,
                Folder.deletion_batch_id == batch_id,
                Folder.deleted_at.is_not(None),
            )
            .values(
                deleted_at=None,
                deletion_batch_id=None,
                updated_at=now,
            )
        )

        restored_files = db.execute(
            update(File)
            .where(
                File.owner_id == current_user.id,
                File.deletion_batch_id == batch_id,
                File.deleted_at.is_not(None),
            )
            .values(
                deleted_at=None,
                deletion_batch_id=None,
                updated_at=now,
            )
        )

        record_activity(
            db=db,
            user_id=current_user.id,
            action="restore",
            entity_type="folder",
            entity_id=folder_id,
            entity_name=folder_name,
            details={
                "deletion_batch_id": str(batch_id),
                "restored_folder_count": restored_folders.rowcount,
                "restored_file_count": restored_files.rowcount,
            },
        )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return RestoreResponse(
        message="Folder and its deletion batch restored successfully",
        item_id=folder_id,
    )


# --------------------------------------------------
# 4. Permanently delete file
# --------------------------------------------------

def permanently_delete_file(
    file_id: UUID,
    db: Session,
    current_user: User,
) -> PermanentDeleteResponse:

    file = get_deleted_file(
        db=db,
        file_id=file_id,
        user_id=current_user.id,
    )

    file_name = file.original_filename
    file_size = file.size_bytes
    object_key = file.object_key

    # Delete the object before deleting its database metadata.
    try:
        delete_s3_objects([object_key])

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Object storage deletion failed. "
                "File metadata was retained; retry deletion."
            ),
        )

    try:
        record_activity(
            db=db,
            user_id=current_user.id,
            action="permanent_delete",
            entity_type="file",
            entity_id=file_id,
            entity_name=file_name,
            details={
                "size_bytes": file_size,
            },
        )

        db.delete(file)
        db.commit()

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "The storage object was deleted, but database cleanup "
                "failed. Retry deletion."
            ),
        )

    return PermanentDeleteResponse(
        message="File permanently deleted",
        item_id=file_id,
    )


# --------------------------------------------------
# 5. Permanently delete folder hierarchy
# --------------------------------------------------

def permanently_delete_folder(
    folder_id: UUID,
    db: Session,
    current_user: User,
) -> PermanentDeleteResponse:

    folder = get_deleted_folder(
        db=db,
        folder_id=folder_id,
        user_id=current_user.id,
    )

    folder_name = folder.name

    try:
        # Lock this user's folder rows while determining the hierarchy.
        all_folders = db.scalars(
            select(Folder)
            .where(Folder.owner_id == current_user.id)
            .with_for_update()
        ).all()

        children_map: dict[UUID | None, list[UUID]] = {}

        for item in all_folders:
            children_map.setdefault(item.parent_id, []).append(item.id)

        # Traverse the complete subtree.
        folder_ids: set[UUID] = set()
        stack = [folder.id]

        while stack:
            current_id = stack.pop()

            if current_id in folder_ids:
                continue

            folder_ids.add(current_id)
            stack.extend(children_map.get(current_id, []))

        # Every folder in the subtree must already be deleted.
        active_folders = [
            item
            for item in all_folders
            if item.id in folder_ids and item.deleted_at is None
        ]

        if active_folders:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Folder hierarchy contains active folders. "
                    "Delete them first."
                ),
            )

        # Lock files belonging to the subtree.
        files = db.scalars(
            select(File)
            .where(
                File.owner_id == current_user.id,
                File.folder_id.in_(folder_ids),
            )
            .with_for_update()
        ).all()

        active_files = [
            item for item in files
            if item.deleted_at is None
        ]

        if active_files:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Folder hierarchy contains active files. "
                    "Delete them first."
                ),
            )

        file_ids = [item.id for item in files]
        object_keys = [item.object_key for item in files]

        folder_count = len(folder_ids)
        file_count = len(files)

        # Delete storage objects first. If this partially succeeds and
        # then fails, the database metadata remains for a safe retry.
        try:
            delete_s3_objects(object_keys)

        except Exception:
            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    "Object storage deletion failed. "
                    "Database records were retained; retry deletion."
                ),
            )

        # Delete file metadata before folder metadata because files
        # reference folders through folder_id.
        if file_ids:
            db.execute(
                delete(File)
                .where(
                    File.id.in_(file_ids),
                    File.owner_id == current_user.id,
                )
                .execution_options(synchronize_session=False)
            )

        db.execute(
            delete(Folder)
            .where(
                Folder.id.in_(folder_ids),
                Folder.owner_id == current_user.id,
            )
            .execution_options(synchronize_session=False)
        )

        record_activity(
            db=db,
            user_id=current_user.id,
            action="permanent_delete",
            entity_type="folder",
            entity_id=folder_id,
            entity_name=folder_name,
            details={
                "deleted_folder_count": folder_count,
                "deleted_file_count": file_count,
            },
        )

        db.commit()

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Storage objects may have been deleted, but database "
                "cleanup failed. Retry deletion."
            ),
        )

    return PermanentDeleteResponse(
        message="Folder hierarchy permanently deleted",
        item_id=folder_id,
    )
