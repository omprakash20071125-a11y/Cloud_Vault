
import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.auth.models import User
from app.files.models import File
from app.folders.models import Folder
from app.folders.schema import FolderCreate, FolderRename, FolderMove
from app.activity.controller import record_activity


# --------------------------------------------------
# Common helpers
# --------------------------------------------------

def get_active_folder(
    db: Session,
    folder_id: UUID,
    user_id: UUID,
) -> Folder:
    """Get an active folder belonging to the specified user."""

    folder = db.query(Folder).filter(
        Folder.id == folder_id,
        Folder.owner_id == user_id,
        Folder.deleted_at.is_(None),
    ).first()

    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Folder not found",
        )

    return folder


def validate_folder_name(name: str) -> str:
    """Normalize and validate a folder name."""

    name = name.strip()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Folder name cannot be empty",
        )

    if len(name) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Folder name cannot exceed 255 characters",
        )

    return name


def validate_parent_folder(
    db: Session,
    parent_id: UUID | None,
    user_id: UUID,
):
    """Validate that a destination parent folder is active and owned by the user."""

    if parent_id is None:
        return None

    return get_active_folder(
        db=db,
        folder_id=parent_id,
        user_id=user_id,
    )


def get_folder_tree_ids(
    db: Session,
    root_folder_id: UUID,
    user_id: UUID,
) -> list[UUID]:
    """
    Get a folder and all its descendants.

    Includes deleted descendants because this helper is also
    used to prevent moving a folder into its own subtree.
    """

    folders = db.query(
        Folder.id,
        Folder.parent_id,
    ).filter(
        Folder.owner_id == user_id,
    ).all()

    children_map = {}

    for folder_id, parent_id in folders:
        children_map.setdefault(parent_id, []).append(folder_id)

    result = []
    stack = [root_folder_id]
    visited = set()

    while stack:
        current_id = stack.pop()

        if current_id in visited:
            continue

        visited.add(current_id)
        result.append(current_id)

        stack.extend(children_map.get(current_id, []))

    return result


# --------------------------------------------------
# Create folder
# --------------------------------------------------

def create_folder(
    db: Session,
    current_user: User,
    data: FolderCreate,
):
    name = validate_folder_name(data.name)

    validate_parent_folder(
        db=db,
        parent_id=data.parent_id,
        user_id=current_user.id,
    )

    folder = Folder(
        owner_id=current_user.id,
        parent_id=data.parent_id,
        name=name,
    )

    try:
        db.add(folder)
        db.flush()

        record_activity(
            db=db,
            user_id=current_user.id,
            action="create",
            entity_type="folder",
            entity_id=folder.id,
            entity_name=folder.name,
            details={
                "parent_folder_id": (
                    str(folder.parent_id)
                    if folder.parent_id else None
                ),
            },
        )

        db.commit()
        db.refresh(folder)

        return folder

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# List folders
# --------------------------------------------------

def list_folders(
    db: Session,
    current_user: User,
    parent_id: UUID | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
):
    validate_parent_folder(
        db=db,
        parent_id=parent_id,
        user_id=current_user.id,
    )

    query = db.query(Folder).filter(
        Folder.owner_id == current_user.id,
        Folder.parent_id == parent_id,
        Folder.deleted_at.is_(None),
    )

    if search and search.strip():
        term = (
            search.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )

        query = query.filter(
            Folder.name.ilike(
                f"%{term}%",
                escape="\\",
            )
        )

    total = query.count()

    items = (
        query
        .order_by(Folder.created_at.desc(), Folder.id.desc())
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
# Get folder details
# --------------------------------------------------

def get_folder_details(
    db: Session,
    current_user: User,
    folder_id: UUID,
):
    folder = get_active_folder(
        db=db,
        folder_id=folder_id,
        user_id=current_user.id,
    )

    children = db.query(Folder).filter(
        Folder.owner_id == current_user.id,
        Folder.parent_id == folder.id,
        Folder.deleted_at.is_(None),
    ).order_by(
        Folder.created_at.desc()
    ).all()

    files = db.query(File).filter(
        File.owner_id == current_user.id,
        File.folder_id == folder.id,
        File.deleted_at.is_(None),
    ).order_by(
        File.created_at.desc()
    ).all()

    return {
        "id": folder.id,
        "owner_id": folder.owner_id,
        "parent_id": folder.parent_id,
        "name": folder.name,
        "created_at": folder.created_at,
        "updated_at": folder.updated_at,
        "children": children,
        "files": files,
    }


# --------------------------------------------------
# Rename folder
# --------------------------------------------------

def rename_folder(
    db: Session,
    current_user: User,
    folder_id: UUID,
    data: FolderRename,
):
    folder = get_active_folder(
        db=db,
        folder_id=folder_id,
        user_id=current_user.id,
    )

    old_name = folder.name
    new_name = validate_folder_name(data.name)

    try:
        folder.name = new_name

        record_activity(
            db=db,
            user_id=current_user.id,
            action="rename",
            entity_type="folder",
            entity_id=folder.id,
            entity_name=folder.name,
            details={
                "old_name": old_name,
                "new_name": new_name,
            },
        )

        db.commit()
        db.refresh(folder)

        return folder

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Move folder
# --------------------------------------------------

def move_folder(
    db: Session,
    current_user: User,
    folder_id: UUID,
    data: FolderMove,
):
    folder = get_active_folder(
        db=db,
        folder_id=folder_id,
        user_id=current_user.id,
    )

    new_parent_id = data.parent_id

    if new_parent_id == folder.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A folder cannot be moved inside itself",
        )

    validate_parent_folder(
        db=db,
        parent_id=new_parent_id,
        user_id=current_user.id,
    )

    if new_parent_id is not None:
        descendants = get_folder_tree_ids(
            db=db,
            root_folder_id=folder.id,
            user_id=current_user.id,
        )

        if new_parent_id in descendants:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A folder cannot be moved inside its descendant",
            )

    old_parent_id = folder.parent_id

    try:
        folder.parent_id = new_parent_id

        record_activity(
            db=db,
            user_id=current_user.id,
            action="move",
            entity_type="folder",
            entity_id=folder.id,
            entity_name=folder.name,
            details={
                "old_parent_id": (
                    str(old_parent_id) if old_parent_id else None
                ),
                "new_parent_id": (
                    str(new_parent_id) if new_parent_id else None
                ),
            },
        )

        db.commit()
        db.refresh(folder)

        return folder

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Move file
# --------------------------------------------------

def move_file(
    db: Session,
    current_user: User,
    file_id: UUID,
    parent_id: UUID | None,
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

    validate_parent_folder(
        db=db,
        parent_id=parent_id,
        user_id=current_user.id,
    )

    old_parent_id = file.folder_id

    try:
        file.folder_id = parent_id

        record_activity(
            db=db,
            user_id=current_user.id,
            action="move",
            entity_type="file",
            entity_id=file.id,
            entity_name=file.original_filename,
            details={
                "old_folder_id": (
                    str(old_parent_id) if old_parent_id else None
                ),
                "new_folder_id": (
                    str(parent_id) if parent_id else None
                ),
            },
        )

        db.commit()
        db.refresh(file)

        return file

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Delete folder (Soft Delete)
# --------------------------------------------------

def delete_folder(
    db: Session,
    current_user: User,
    folder_id: UUID,
):
    """
    Move an active folder and its active descendants
    into the Recycle Bin.

    Files and folders already deleted in an earlier
    operation retain their original deletion batch.
    """

    folder = get_active_folder(
        db=db,
        folder_id=folder_id,
        user_id=current_user.id,
    )

    all_folder_ids = get_folder_tree_ids(
        db=db,
        root_folder_id=folder.id,
        user_id=current_user.id,
    )

    batch_id = uuid.uuid4()
    deleted_at = datetime.now(timezone.utc)

    try:
        active_folder_ids = [
            row[0]
            for row in db.query(Folder.id).filter(
                Folder.id.in_(all_folder_ids),
                Folder.owner_id == current_user.id,
                Folder.deleted_at.is_(None),
            ).all()
        ]

        if not active_folder_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No active folders found",
            )

        db.query(Folder).filter(
            Folder.id.in_(active_folder_ids),
            Folder.owner_id == current_user.id,
            Folder.deleted_at.is_(None),
        ).update(
            {
                Folder.deleted_at: deleted_at,
                Folder.deletion_batch_id: batch_id,
                Folder.updated_at: deleted_at,
            },
            synchronize_session=False,
        )

        db.query(File).filter(
            File.folder_id.in_(active_folder_ids),
            File.owner_id == current_user.id,
            File.deleted_at.is_(None),
        ).update(
            {
                File.deleted_at: deleted_at,
                File.deletion_batch_id: batch_id,
                File.updated_at: deleted_at,
            },
            synchronize_session=False,
        )

        record_activity(
            db=db,
            user_id=current_user.id,
            action="delete",
            entity_type="folder",
            entity_id=folder.id,
            entity_name=folder.name,
            details={
                "deletion_batch_id": str(batch_id),
                "folder_count": len(active_folder_ids),
            },
        )

        db.commit()

        return {
            "message": "Folder and its active contents moved to Recycle Bin",
            "folder_id": folder.id,
        }

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Restore folder
# --------------------------------------------------

def restore_folder(
    db: Session,
    current_user: User,
    folder_id: UUID,
):
    """
    Restore a folder and all files/folders that were
    moved to the Recycle Bin in the same deletion batch.
    """

    folder = db.query(Folder).filter(
        Folder.id == folder_id,
        Folder.owner_id == current_user.id,
        Folder.deleted_at.is_not(None),
    ).first()

    if not folder:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deleted folder not found",
        )

    batch_id = folder.deletion_batch_id

    if batch_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This folder has no restorable deletion batch",
        )

    if folder.parent_id is not None:
        parent = db.query(Folder).filter(
            Folder.id == folder.parent_id,
            Folder.owner_id == current_user.id,
        ).first()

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

    try:
        db.query(Folder).filter(
            Folder.owner_id == current_user.id,
            Folder.deletion_batch_id == batch_id,
            Folder.deleted_at.is_not(None),
        ).update(
            {
                Folder.deleted_at: None,
                Folder.deletion_batch_id: None,
                Folder.updated_at: datetime.now(timezone.utc),
            },
            synchronize_session=False,
        )

        db.query(File).filter(
            File.owner_id == current_user.id,
            File.deletion_batch_id == batch_id,
            File.deleted_at.is_not(None),
        ).update(
            {
                File.deleted_at: None,
                File.deletion_batch_id: None,
                File.updated_at: datetime.now(timezone.utc),
            },
            synchronize_session=False,
        )

        record_activity(
            db=db,
            user_id=current_user.id,
            action="restore",
            entity_type="folder",
            entity_id=folder.id,
            entity_name=folder.name,
            details={
                "deletion_batch_id": str(batch_id),
            },
        )

        db.commit()

        return {
            "message": "Folder and its deletion batch restored successfully",
            "folder_id": folder.id,
        }

    except Exception:
        db.rollback()
        raise
