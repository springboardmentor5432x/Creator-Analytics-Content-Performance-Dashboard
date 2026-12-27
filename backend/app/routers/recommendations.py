from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import CreatorProfile, User
from app.recommendation_service import build_recommendations

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("")
def get_recommendations(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("creator")),
):
    """Data-grounded recommendations for the signed-in creator.

    Suggestions come only from the creator's own stored records; missing
    inputs are reported as unavailable rather than invented.
    """
    profile = db.query(CreatorProfile).filter_by(user_id=user.id).first()

    if profile is None:
        raise HTTPException(status_code=404, detail="Creator profile not found.")

    return build_recommendations(db, profile)
