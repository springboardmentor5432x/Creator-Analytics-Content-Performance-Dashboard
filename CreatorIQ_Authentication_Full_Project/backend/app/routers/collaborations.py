"""Collaboration tracker: each creator manages only their own records."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import CREATOR_ROLE, Collaboration, User
from app.schemas import CollaborationCreate, CollaborationPublic, CollaborationUpdate

router = APIRouter(prefix="/api/collaborations", tags=["Collaborations"])

current_creator = require_roles(CREATOR_ROLE)


def _own(db: Session, user: User, collab_id: int) -> Collaboration:
    # Filtering by user_id means other users' records are simply "not found".
    row = db.scalar(
        select(Collaboration).where(
            Collaboration.id == collab_id, Collaboration.user_id == user.id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Collaboration not found.")
    return row


def _commit(db: Session):
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not save because of a database error.")


@router.get("", response_model=list[CollaborationPublic])
def list_collaborations(db: Session = Depends(get_db), user: User = Depends(current_creator)):
    return list(
        db.scalars(
            select(Collaboration)
            .where(Collaboration.user_id == user.id)
            .order_by(Collaboration.updated_at.desc())
        )
    )


@router.post("", response_model=CollaborationPublic, status_code=status.HTTP_201_CREATED)
def create_collaboration(
    payload: CollaborationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    row = Collaboration(user_id=user.id, **payload.model_dump())
    db.add(row)
    _commit(db)
    db.refresh(row)
    return row


@router.patch("/{collab_id}", response_model=CollaborationPublic)
def update_collaboration(
    collab_id: int,
    payload: CollaborationUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    row = _own(db, user, collab_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key in {"brand_name", "status", "currency"} and value is None:
            continue
        setattr(row, key, value)
    _commit(db)
    db.refresh(row)
    return row


@router.delete("/{collab_id}")
def delete_collaboration(
    collab_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_creator),
):
    db.delete(_own(db, user, collab_id))
    _commit(db)
    return {"deleted": True}
