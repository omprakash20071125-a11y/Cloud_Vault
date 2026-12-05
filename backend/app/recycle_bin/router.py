
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.database import get_db

from app.recycle_bin.schema import (
    RecycleBinResponse,
    RestoreResponse,
    PermanentDeleteResponse,
)

from app.recycle_bin.controller import (
    list_recycle_bin,
    restore_file,
    restore_folder,
    permanently_delete_file,
    permanently_delete_folder,
)

router = APIRouter(
    prefix="/recycle-bin",
    tags=["Recycle Bin"],
)


@router.get(
    "/",
    response_model=RecycleBinResponse,
)
def get_recycle_bin(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_recycle_bin(db, current_user)


@router.post(
    "/files/{file_id}/restore",
    response_model=RestoreResponse,
)
def restore_deleted_file(
    file_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return restore_file(file_id, db, current_user)


@router.post(
    "/folders/{folder_id}/restore",
    response_model=RestoreResponse,
)
def restore_deleted_folder(
    folder_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return restore_folder(folder_id, db, current_user)


@router.delete(
    "/files/{file_id}",
    response_model=PermanentDeleteResponse,
)
def permanently_delete_deleted_file(
    file_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return permanently_delete_file(file_id, db, current_user)


@router.delete(
    "/folders/{folder_id}",
    response_model=PermanentDeleteResponse,
)
def permanently_delete_deleted_folder(
    folder_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return permanently_delete_folder(folder_id, db, current_user)
