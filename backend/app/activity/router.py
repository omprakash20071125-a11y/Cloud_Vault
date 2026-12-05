
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User

from app.activity.controller import list_activities
from app.activity.schema import ActivityListResponse


router = APIRouter(
    prefix="/activity",
    tags=["Activity"],
)


@router.get(
    "/",
    response_model=ActivityListResponse,
)
def list_activities_route(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None, max_length=50),
    entity_type: str | None = Query(default=None, max_length=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_activities(
        db=db,
        current_user=current_user,
        limit=limit,
        offset=offset,
        action=action,
        entity_type=entity_type,
    )
