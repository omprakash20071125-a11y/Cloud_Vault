
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User

from app.folders.schema import (
    FolderCreate,
    FolderRename,
    FolderMove,
    FolderResponse,
    FolderDetailResponse,
    FolderActionResponse,
    FolderListResponse,
)

from app.folders.controller import (
    create_folder,
    list_folders,
    get_folder_details,
    rename_folder,
    move_folder,
    delete_folder,
    restore_folder,
)


router = APIRouter(tags=["Folders"])


@router.post(
    "/folders/",
    response_model=FolderResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_folder_route(
    data: FolderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_folder(db, current_user, data)


@router.get(
    "/folders/",
    response_model=FolderListResponse,
)
def list_folders_route(
    parent_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_folders(
        db=db,
        current_user=current_user,
        parent_id=parent_id,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/folders/{folder_id}",
    response_model=FolderDetailResponse,
)
def get_folder_route(
    folder_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_folder_details(db, current_user, folder_id)


@router.patch(
    "/folders/{folder_id}",
    response_model=FolderResponse,
)
def rename_folder_route(
    folder_id: UUID,
    data: FolderRename,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return rename_folder(db, current_user, folder_id, data)


@router.patch(
    "/folders/{folder_id}/move",
    response_model=FolderResponse,
)
def move_folder_route(
    folder_id: UUID,
    data: FolderMove,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return move_folder(db, current_user, folder_id, data)


@router.delete(
    "/folders/{folder_id}",
    response_model=FolderActionResponse,
)
def delete_folder_route(
    folder_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return delete_folder(db, current_user, folder_id)


@router.post(
    "/folders/{folder_id}/restore",
    response_model=FolderActionResponse,
)
def restore_folder_route(
    folder_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return restore_folder(db, current_user, folder_id)
