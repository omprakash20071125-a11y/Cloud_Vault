
import hashlib
from datetime import datetime, timezone, timedelta
from uuid import uuid4, UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.auth.models import User
from app.files.models import File
from app.files.schema import (
    FileMoveRequest,
    FileUploadInit,
    FileUploadInitResponse,
    FileUploadComplete,
    FileRenameRequest,
    FileResponse,
)
from app.activity.controller import record_activity
from app.folders.models import Folder
from app.s3_client import s3_client, BUCKET_NAME
from app.storage.controller import get_used_storage_bytes


MAX_FILE_SIZE = 100 * 1024 * 1024
UPLOAD_URL_EXPIRY = 600
DOWNLOAD_URL_EXPIRY = 600
PENDING_UPLOAD_EXPIRY_MINUTES = 30
CHECKSUM_CHUNK_SIZE = 1024 * 1024


# --------------------------------------------------
# Common helpers
# --------------------------------------------------

def get_owned_file(
    file_id: UUID,
    current_user: User,
    db: Session,
):
    file = db.query(File).filter(
        File.id == file_id,
        File.owner_id == current_user.id,
        File.deleted_at.is_(None),
    ).first()

    if not file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    return file


def validate_upload_folder(
    folder_id: UUID | None,
    current_user: User,
    db: Session,
):
    if folder_id is None:
        return None

    folder = db.query(Folder).filter(
        Folder.id == folder_id,
        Folder.owner_id == current_user.id,
        Folder.deleted_at.is_(None),
    ).first()

    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )

    return folder


def calculate_s3_sha256(object_key: str) -> str:
    """
    Download an S3 object in chunks and calculate its SHA-256 checksum.
    This avoids loading the entire file into memory.
    """

    response = s3_client.get_object(
        Bucket=BUCKET_NAME,
        Key=object_key,
    )

    body = response["Body"]
    sha256 = hashlib.sha256()

    try:
        for chunk in body.iter_chunks(
            chunk_size=CHECKSUM_CHUNK_SIZE
        ):
            if chunk:
                sha256.update(chunk)
    finally:
        body.close()

    return sha256.hexdigest()


# --------------------------------------------------
# 1. Initialize upload
# --------------------------------------------------

def init_file_upload(
    data: FileUploadInit,
    current_user: User,
    db: Session,
):
    if data.size_bytes <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size must be greater than zero",
        )

    if data.size_bytes > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Maximum file size is 100 MB",
        )

    try:
        locked_user = db.query(User).filter(
            User.id == current_user.id
        ).with_for_update().first()

        if not locked_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        validate_upload_folder(
            folder_id=data.folder_id,
            current_user=locked_user,
            db=db,
        )

        used_storage = get_used_storage_bytes(
            db=db,
            user_id=locked_user.id,
        )

        available_storage = (
            locked_user.storage_quota_bytes - used_storage
        )

        if data.size_bytes > available_storage:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Storage quota exceeded",
            )

        now = datetime.now(timezone.utc)

        object_key = (
            f"users/{locked_user.id}/{uuid4().hex}"
        )

        new_file = File(
            owner_id=locked_user.id,
            folder_id=data.folder_id,
            original_filename=data.filename,
            object_key=object_key,
            content_type=data.content_type,
            size_bytes=data.size_bytes,
            checksum_sha256=data.checksum_sha256,
            status="pending_upload",
            expires_at=(
                now + timedelta(
                    minutes=PENDING_UPLOAD_EXPIRY_MINUTES
                )
            ),
        )

        db.add(new_file)
        db.flush()

        upload_url = s3_client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": BUCKET_NAME,
                "Key": object_key,
                "ContentType": data.content_type,
            },
            ExpiresIn=UPLOAD_URL_EXPIRY,
            HttpMethod="PUT",
        )

        db.commit()
        db.refresh(new_file)

        return FileUploadInitResponse(
            file_id=new_file.id,
            upload_url=upload_url,
            object_key=new_file.object_key,
            expires_in=UPLOAD_URL_EXPIRY,
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initialize upload",
        )


# --------------------------------------------------
# 2. Complete upload and verify object in Silo
# --------------------------------------------------

def complete_file_upload(
    data: FileUploadComplete,
    current_user: User,
    db: Session,
):
    try:
        file = db.query(File).filter(
            File.id == data.file_id,
            File.owner_id == current_user.id,
            File.deleted_at.is_(None),
        ).with_for_update().first()

        if not file:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found",
            )

        if file.status == "ready":
            return FileResponse.model_validate(file)

        if file.status != "pending_upload":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="File is not awaiting upload",
            )

        now = datetime.now(timezone.utc)

        if file.expires_at is not None and file.expires_at <= now:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="Upload session has expired. Initialize a new upload.",
            )

        object_info = s3_client.head_object(
            Bucket=BUCKET_NAME,
            Key=file.object_key,
        )

        actual_size = object_info["ContentLength"]
        actual_content_type = object_info.get("ContentType")

        if actual_size != file.size_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file size does not match",
            )

        if actual_content_type != file.content_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded content type does not match",
            )

        if file.checksum_sha256 is not None:
            actual_checksum = calculate_s3_sha256(
                file.object_key
            )

            expected_checksum = file.checksum_sha256.lower()

            if actual_checksum != expected_checksum:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded file checksum does not match",
                )

        file.status = "ready"
        file.expires_at = None

        record_activity(
            db=db,
            user_id=current_user.id,
            action="upload",
            entity_type="file",
            entity_id=file.id,
            entity_name=file.original_filename,
            details={
                "size_bytes": file.size_bytes,
                "content_type": file.content_type,
            },
        )

        db.commit()
        db.refresh(file)

        return FileResponse.model_validate(file)

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify uploaded file in storage",
        )


# --------------------------------------------------
# 3. List current user's files
# --------------------------------------------------

def list_files(
    current_user: User,
    db: Session,
    folder_id: UUID | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    if folder_id is not None:
        validate_upload_folder(
            folder_id=folder_id,
            current_user=current_user,
            db=db,
        )

    query = db.query(File).filter(
        File.owner_id == current_user.id,
        File.deleted_at.is_(None),
    )

    if folder_id is None:
        query = query.filter(File.folder_id.is_(None))
    else:
        query = query.filter(File.folder_id == folder_id)

    if search and search.strip():
        term = (
            search.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )

        query = query.filter(
            File.original_filename.ilike(
                f"%{term}%",
                escape="\\",
            )
        )

    total = query.count()

    items = (
        query
        .order_by(File.created_at.desc(), File.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }


# --------------------------------------------------
# 4. Get individual file details
# --------------------------------------------------

def get_file_details(
    file_id: UUID,
    current_user: User,
    db: Session,
):
    return get_owned_file(
        file_id,
        current_user,
        db,
    )


# --------------------------------------------------
# 5. Generate download URL
# --------------------------------------------------

def generate_download_url(
    file_id: UUID,
    current_user: User,
    db: Session,
):
    file = get_owned_file(
        file_id,
        current_user,
        db,
    )

    if file.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="File is not ready for download",
        )

    try:
        download_url = s3_client.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": BUCKET_NAME,
                "Key": file.object_key,
            },
            ExpiresIn=DOWNLOAD_URL_EXPIRY,
            HttpMethod="GET",
        )

        record_activity(
            db=db,
            user_id=current_user.id,
            action="download",
            entity_type="file",
            entity_id=file.id,
            entity_name=file.original_filename,
        )

        db.commit()

        return {
            "download_url": download_url,
            "expires_in": DOWNLOAD_URL_EXPIRY,
        }

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not generate download URL",
        )


# --------------------------------------------------
# 6. Rename file
# --------------------------------------------------

def rename_file(
    file_id: UUID,
    data: FileRenameRequest,
    current_user: User,
    db: Session,
):
    file = get_owned_file(
        file_id,
        current_user,
        db,
    )

    old_name = file.original_filename

    file.original_filename = data.filename

    try:
        record_activity(
            db=db,
            user_id=current_user.id,
            action="rename",
            entity_type="file",
            entity_id=file.id,
            entity_name=file.original_filename,
            details={
                "old_name": old_name,
                "new_name": file.original_filename,
            },
        )

        db.commit()
        db.refresh(file)

        return FileResponse.model_validate(file)

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not rename file",
        )


# --------------------------------------------------
# 7. Delete file (soft delete)
# --------------------------------------------------

def delete_file(
    file_id: UUID,
    current_user: User,
    db: Session,
):
    file = get_owned_file(
        file_id,
        current_user,
        db,
    )

    try:
        file.deleted_at = datetime.now(timezone.utc)
        file.deletion_batch_id = uuid4()

        record_activity(
            db=db,
            user_id=current_user.id,
            action="delete",
            entity_type="file",
            entity_id=file.id,
            entity_name=file.original_filename,
        )

        db.commit()
        db.refresh(file)

        return {
            "message": "File moved to recycle bin",
            "file_id": str(file.id),
        }

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not move file to recycle bin",
        )


# --------------------------------------------------
# 8. Move file
# --------------------------------------------------

def move_file(
    file_id: UUID,
    data: FileMoveRequest,
    current_user: User,
    db: Session,
):
    file = get_owned_file(
        file_id,
        current_user,
        db,
    )

    if data.folder_id is not None:
        folder = db.query(Folder).filter(
            Folder.id == data.folder_id,
            Folder.owner_id == current_user.id,
            Folder.deleted_at.is_(None),
        ).first()

        if not folder:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Destination folder not found",
            )

    old_folder_id = file.folder_id

    try:
        file.folder_id = data.folder_id

        record_activity(
            db=db,
            user_id=current_user.id,
            action="move",
            entity_type="file",
            entity_id=file.id,
            entity_name=file.original_filename,
            details={
                "old_folder_id": (
                    str(old_folder_id) if old_folder_id else None
                ),
                "new_folder_id": (
                    str(file.folder_id) if file.folder_id else None
                ),
            },
        )

        db.commit()
        db.refresh(file)

        return file

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not move file",
        )
