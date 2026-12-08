
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas import RegisterRequest, TokenResponse, UserPublic
from app.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.services.admin_activity import log_activity


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
):
    email = str(payload.email).lower().strip()

    existing = db.scalar(
        select(User).where(User.email == email)
    )

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    # RegisterRequest permits only public roles:
    # creator, agency, marketing_team.
    user = User(
        full_name=payload.full_name,
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    try:
        log_activity(
            db,
            action="user_register",
            actor_id=user.id,
            actor_name=user.full_name,
            target_type="user",
            target_id=user.id,
            target_name=user.full_name,
            details=f"New {user.role} account registered.",
            ip_address=None,
        )
    except Exception:
        db.rollback()

    return user


@router.post("/login", response_model=TokenResponse)
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    # OAuth2 form uses "username"; this project accepts email here.
    email = form.username.lower().strip()

    user = db.scalar(
        select(User).where(User.email == email)
    )

    if not user or not verify_password(
        form.password,
        user.password_hash,
    ):
        try:
            log_activity(
                db,
                action="user_login_failed",
                actor_name=email,
                target_type="user",
                target_name=email,
                details="Failed login attempt (incorrect email or password).",
                ip_address=None,
            )
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        try:
            log_activity(
                db,
                action="user_login_blocked",
                actor_id=user.id,
                actor_name=user.full_name,
                target_type="user",
                target_id=user.id,
                target_name=user.full_name,
                details="Login attempt on disabled account.",
                ip_address=None,
            )
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been disabled.",
        )

    token = create_access_token(user.id, user.role)

    try:
        log_activity(
            db,
            action="user_login",
            actor_id=user.id,
            actor_name=user.full_name,
            target_type="user",
            target_id=user.id,
            target_name=user.full_name,
            details="Successful sign in.",
            ip_address=None,
        )
    except Exception:
        pass

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user,
    }


@router.get("/me", response_model=UserPublic)
def me(
    user: User = Depends(get_current_user),
):
    return user
