
from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User

from app.files.schema import (
    FileMoveRequest,
    FileUploadInit,
    FileUploadInitResponse,
    FileUploadComplete,
    FileRenameRequest,
    FileResponse,
    FileListResponse,
)

from app.files import controller


router = APIRouter(
    prefix="/files",
    tags=["Files"],
)


@router.post(
    "/upload/init",
    response_model=FileUploadInitResponse,
)
def upload_init(
    data: FileUploadInit,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.init_file_upload(
        data,
        current_user,
        db,
    )


@router.post(
    "/upload/complete",
    response_model=FileResponse,
)
def upload_complete(
    data: FileUploadComplete,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.complete_file_upload(
        data,
        current_user,
        db,
    )


@router.get("/", response_model=FileListResponse)
def get_files(
    folder_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.list_files(
        folder_id=folder_id,
        search=search,
        limit=limit,
        offset=offset,
        current_user=current_user,
        db=db,
    )

@router.get(
    "/{file_id}",
    response_model=FileResponse,
)
def get_file(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.get_file_details(
        file_id,
        current_user,
        db,
    )


@router.get("/{file_id}/download")
def download_file(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.generate_download_url(
        file_id,
        current_user,
        db,
    )


@router.patch(
    "/{file_id}",
    response_model=FileResponse,
)
def rename_file(
    file_id: UUID,
    data: FileRenameRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.rename_file(
        file_id,
        data,
        current_user,
        db,
    )


@router.delete(
    "/{file_id}",
    status_code=status.HTTP_200_OK,
)
def delete_file(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.delete_file(
        file_id,
        current_user,
        db,
    )


@router.patch(
    "/{file_id}/move",
    response_model=FileResponse,
)
def move_file(
    file_id: UUID,
    data: FileMoveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return controller.move_file(
        file_id,
        data,
        current_user,
        db,
    )
