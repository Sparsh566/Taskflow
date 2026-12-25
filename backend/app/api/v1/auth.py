import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.security import verify_password, create_access_token, get_password_hash, generate_random_password
from app.models.entities import User, Department
from app.models.enums import UserRole
from app.schemas.api_schemas import (
    LoginRequest, PersonaSwitchRequest, GoogleLoginRequest, Token, UserRead
)
from app.api.deps import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/login", response_model=Token)
def login(login_data: LoginRequest, db: Session = Depends(get_db)):
    req_email = login_data.email.strip().lower()
    user = db.query(User).filter(User.email.ilike(req_email)).first()

    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    access_token = create_access_token(subject=user.id)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user,
    }

@router.post("/google", response_model=Token)
def google_login(payload: GoogleLoginRequest, db: Session = Depends(get_db)):
    """
    Legacy email-only Google login is disabled outside the isolated demo environment.
    In staging/production, authenticate through Supabase Auth Google OAuth and pass
    the verified Supabase JWT as Authorization: Bearer <token>.
    """
    if not settings.is_demo:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Legacy client-email Google login is disabled. Use Supabase Auth OAuth.",
        )

    user_email = payload.email.strip().lower()
    existing_admin = db.query(User).filter(
        User.email.ilike(user_email), User.role == UserRole.ADMIN
    ).first()
    if existing_admin or (
        settings.INITIAL_ADMIN_EMAIL and user_email == settings.INITIAL_ADMIN_EMAIL.lower()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed.",
        )

    user = db.query(User).filter(User.email.ilike(user_email)).first()
    if not user:
        default_dept = db.query(Department).first()
        user = User(
            email=user_email,
            full_name=payload.full_name or user_email.split("@")[0].capitalize(),
            hashed_password=get_password_hash(generate_random_password()),
            role=UserRole.EMPLOYEE,
            department_id=default_dept.id if default_dept else None,
            avatar_url=payload.avatar_url or f"https://api.dicebear.com/7.x/avataaars/svg?seed={uuid.uuid4().hex}",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    access_token = create_access_token(subject=user.id)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user,
    }

@router.post("/switch-persona", response_model=Token)
def switch_persona(data: PersonaSwitchRequest, db: Session = Depends(get_db)):
    """
    Demo-only persona switcher. Strictly disabled unless ENVIRONMENT=demo
    and ENABLE_DEMO_PERSONA_SWITCH=true.
    """
    if not settings.demo_persona_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not found",
        )

    req_email = data.email.strip().lower()
    user = db.query(User).filter(User.email.ilike(req_email)).first()

    # Never allow persona switching into an admin account.
    if not user or user.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Persona not found",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    access_token = create_access_token(subject=user.id)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user,
    }

@router.post("/logout")
def logout(current_user: User = Depends(get_current_user)):
    """
    Signals client logout. Full server-side token revocation list will be backed
    by persistent storage/Redis in Phase 3.1.
    """
    return {"status": "logged_out"}

@router.get("/me", response_model=UserRead)
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    return current_user
