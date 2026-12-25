from typing import List
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.entities import Task, User, Workspace, WorkspaceMember
from app.models.enums import UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

def get_current_user(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    user_id = payload.get("sub")
    if not user_id:
        raise credentials_exception

    auth_source = payload.get("_auth_source", "taskflow")
    user = None

    if auth_source == "supabase":
        user = db.query(User).filter(User.supabase_auth_id == user_id).first()
        if user is None:
            email = payload.get("email")
            if email:
                user = db.query(User).filter(User.email.ilike(email)).first()
                if user is not None and not user.supabase_auth_id:
                    user.supabase_auth_id = user_id
                    db.commit()
    else:
        user = db.query(User).filter(User.id == user_id).first()

    if user is None:
        raise credentials_exception
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account",
        )
    # Attach verified JWT metadata for downstream MFA/step-up checks.
    user._auth_claims = {
        "auth_source": auth_source,
        "aal": payload.get("aal"),
    }
    return user

def require_roles(allowed_roles: List[UserRole]):
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Operation not permitted for your role.",
            )
        return current_user
    return role_checker

def require_admin(current_user: User = Depends(get_current_user)) -> User:
    user = require_roles([UserRole.ADMIN])(current_user)
    if settings.ENVIRONMENT in ("staging", "production") and settings.REQUIRE_ADMIN_MFA:
        claims = getattr(user, "_auth_claims", None) or {}
        if claims.get("auth_source") == "supabase" and claims.get("aal") != "aal2":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrator access requires MFA (aal2) verification.",
            )
    return user

def require_manager_or_admin(current_user: User = Depends(get_current_user)) -> User:
    return require_roles([UserRole.ADMIN, UserRole.MANAGER])(current_user)

# --- Resource-Level Authorization Guards ---

def is_task_assignee(task: Task, user: User) -> bool:
    return any(a.user_id == user.id for a in (task.assignees or []))

def ensure_task_access(
    task: Task,
    current_user: User,
    db: Session,
    allow_workspace_members: bool = False,
) -> None:
    """
    Ensures the caller is authorized to view/act on a task:
    - Admins & Managers have access (workspace-scoped when tenant model lands in Phase 3.1).
    - Employees must be assigned to the task, the creator, or (when allowed) a member of its workspace.
    """
    if current_user.role in (UserRole.ADMIN, UserRole.MANAGER):
        return
    if task.creator_id == current_user.id or is_task_assignee(task, current_user):
        return
    if allow_workspace_members and task.workspace_id:
        is_member = (
            db.query(WorkspaceMember)
            .filter(
                WorkspaceMember.workspace_id == task.workspace_id,
                WorkspaceMember.user_id == current_user.id,
            )
            .first()
            is not None
        )
        if is_member:
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this task.",
    )

def ensure_workspace_access(
    workspace: Workspace,
    current_user: User,
    db: Session,
    require_owner_or_admin: bool = False,
) -> None:
    """
    Enforces workspace membership or ownership/admin privileges.
    """
    if current_user.role == UserRole.ADMIN:
        return
    membership = (
        db.query(WorkspaceMember)
        .filter(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == current_user.id,
        )
        .first()
    )
    if require_owner_or_admin:
        if workspace.owner_id == current_user.id or (membership and membership.role in ("owner", "admin")):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace owners or administrators can perform this action.",
        )
    if workspace.owner_id == current_user.id or membership is not None:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not a member of this workspace.",
    )
