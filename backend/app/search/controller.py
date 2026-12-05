
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fastapi import HTTPException, status

from app.auth.models import User
from app.files.models import File
from app.folders.models import Folder


FILE_SORT_FIELDS = {
    "name": File.original_filename,
    "size": File.size_bytes,
    "created_at": File.created_at,
    "updated_at": File.updated_at,
}

FOLDER_SORT_FIELDS = {
    "name": Folder.name,
    "created_at": Folder.created_at,
    "updated_at": Folder.updated_at,
}


def _escape_like(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def global_search(
    db: Session,
    current_user: User,
    query: str,
    limit: int = 50,
    offset: int = 0,
    file_type: str | None = None,
    min_size: int | None = None,
    max_size: int | None = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
):
    search_term = query.strip()

    if not search_term:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty",
        )

    if sort_by not in FILE_SORT_FIELDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid sort field",
        )

    if sort_order not in ("asc", "desc"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid sort order",
        )

    term = _escape_like(search_term)

    file_filters = [
        File.owner_id == current_user.id,
        File.deleted_at.is_(None),
        File.original_filename.ilike(
            f"%{term}%",
            escape="\\",
        ),
    ]

    if file_type:
        escaped_file_type = _escape_like(file_type.strip())

        file_filters.append(
            File.content_type.ilike(
                f"{escaped_file_type}%",
                escape="\\",
            )
        )

    if min_size is not None:
        file_filters.append(File.size_bytes >= min_size)

    if max_size is not None:
        file_filters.append(File.size_bytes <= max_size)

    folder_filters = [
        Folder.owner_id == current_user.id,
        Folder.deleted_at.is_(None),
        Folder.name.ilike(
            f"%{term}%",
            escape="\\",
        ),
    ]

    # Count matching records independently.
    files_total = db.scalar(
        select(func.count())
        .select_from(File)
        .where(*file_filters)
    ) or 0

    folders_total = db.scalar(
        select(func.count())
        .select_from(Folder)
        .where(*folder_filters)
    ) or 0

    file_sort_column = FILE_SORT_FIELDS[sort_by]

    # Folders do not have a size field. For size-based searches,
    # keep folder ordering by creation date.
    folder_sort_column = (
        FOLDER_SORT_FIELDS.get(sort_by, Folder.created_at)
    )

    if sort_order == "asc":
        file_order = (
            file_sort_column.asc(),
            File.id.asc(),
        )
        folder_order = (
            folder_sort_column.asc(),
            Folder.id.asc(),
        )
    else:
        file_order = (
            file_sort_column.desc(),
            File.id.desc(),
        )
        folder_order = (
            folder_sort_column.desc(),
            Folder.id.desc(),
        )

    files = db.scalars(
        select(File)
        .where(*file_filters)
        .order_by(*file_order)
        .offset(offset)
        .limit(limit)
    ).all()

    folders = db.scalars(
        select(Folder)
        .where(*folder_filters)
        .order_by(*folder_order)
        .offset(offset)
        .limit(limit)
    ).all()

    return {
        "query": search_term,
        "files": files,
        "files_total": files_total,
        "folders": folders,
        "folders_total": folders_total,
        "limit": limit,
        "offset": offset,
        "files_has_more": offset + len(files) < files_total,
        "folders_has_more": offset + len(folders) < folders_total,
    }
