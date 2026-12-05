
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth.dependencies import get_current_user
from app.auth.models import User

from app.search.schema import SearchResponse
from app.search.controller import global_search


router = APIRouter(
    prefix="/search",
    tags=["Search"],
)


@router.get(
    "/",
    response_model=SearchResponse,
)
def global_search_route(
    q: str = Query(min_length=1, max_length=255),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    file_type: str | None = Query(default=None, max_length=100),
    min_size: int | None = Query(default=None, ge=0),
    max_size: int | None = Query(default=None, ge=0),
    sort_by: str = Query(
        default="created_at",
        pattern="^(name|size|created_at|updated_at)$",
    ),
    sort_order: str = Query(
        default="desc",
        pattern="^(asc|desc)$",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not q.strip():
        raise HTTPException(
            status_code=400,
            detail="Search query cannot be empty",
        )

    if file_type is not None and not file_type.strip():
        raise HTTPException(
            status_code=400,
            detail="file_type cannot be empty",
        )

    if min_size is not None and max_size is not None:
        if min_size > max_size:
            raise HTTPException(
                status_code=400,
                detail="min_size cannot be greater than max_size",
            )

    return global_search(
        db=db,
        current_user=current_user,
        query=q,
        limit=limit,
        offset=offset,
        file_type=file_type,
        min_size=min_size,
        max_size=max_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )
