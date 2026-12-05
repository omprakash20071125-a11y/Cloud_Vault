
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.activity.models import Activity
from app.auth.models import User


def record_activity(
    db: Session,
    user_id: UUID,
    action: str,
    entity_type: str,
    entity_id: UUID | None = None,
    entity_name: str | None = None,
    details: dict | None = None,
) -> Activity:
    """
    Add an activity record to the current database transaction.

    The caller controls commit and rollback so activity history
    remains consistent with the operation being recorded.
    """

    activity = Activity(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        entity_name=entity_name,
        details=details,
    )

    db.add(activity)

    return activity


def list_activities(
    db: Session,
    current_user: User,
    limit: int = 50,
    offset: int = 0,
    action: str | None = None,
    entity_type: str | None = None,
):
    filters = [
        Activity.user_id == current_user.id,
    ]

    if action:
        filters.append(Activity.action == action)

    if entity_type:
        filters.append(Activity.entity_type == entity_type)

    total = db.scalar(
        select(func.count())
        .select_from(Activity)
        .where(*filters)
    ) or 0

    items = db.scalars(
        select(Activity)
        .where(*filters)
        .order_by(
            Activity.created_at.desc(),
            Activity.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }
