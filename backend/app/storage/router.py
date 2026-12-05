from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User

from app.storage.controller import get_storage_usage
from app.storage.schema import StorageUsageResponse


router = APIRouter(
    prefix="/storage",
    tags=["Storage"]
)


@router.get(
    "/usage",
    response_model=StorageUsageResponse
)
def storage_usage_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return get_storage_usage(
        current_user=current_user,
        db=db
    )