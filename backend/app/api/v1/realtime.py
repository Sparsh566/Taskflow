from typing import List

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models.entities import User, Workspace, WorkspaceMember
from app.models.enums import UserRole
from app.services.realtime_manager import realtime_manager

router = APIRouter(prefix="/realtime", tags=["Realtime"])


def _extract_ws_token(websocket: WebSocket) -> str | None:
    token = websocket.query_params.get("token")
    if token:
        return token
    auth_header = websocket.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return None


@router.websocket("/ws")
async def realtime_websocket(websocket: WebSocket):
    """
    Authenticated, workspace-scoped WebSocket endpoint.
    Verifies JWT on handshake and validates workspace membership before subscribing.
    """
    token = _extract_ws_token(websocket)
    payload = decode_access_token(token) if token else None
    if not payload or not payload.get("sub"):
        await websocket.close(code=1008)
        return

    requested_ws_id = websocket.query_params.get("workspace_id")
    allowed_workspaces: List[str] = []

    db = SessionLocal()
    try:
        sub = payload.get("sub")
        if payload.get("_auth_source") == "supabase":
            user = db.query(User).filter(User.supabase_auth_id == sub).first()
            if not user and payload.get("email"):
                user = db.query(User).filter(User.email.ilike(payload["email"])).first()
        else:
            user = db.query(User).filter(User.id == sub).first()

        if not user or not user.is_active:
            await websocket.close(code=1008)
            return

        if requested_ws_id:
            if user.role == UserRole.ADMIN:
                allowed_workspaces.append(requested_ws_id)
            else:
                ws = db.query(Workspace).filter(Workspace.id == requested_ws_id).first()
                is_member = (
                    db.query(WorkspaceMember)
                    .filter(
                        WorkspaceMember.workspace_id == requested_ws_id,
                        WorkspaceMember.user_id == user.id,
                    )
                    .first()
                    is not None
                )
                if not ws or (ws.owner_id != user.id and not is_member):
                    await websocket.close(code=1008)
                    return
                allowed_workspaces.append(requested_ws_id)

        user_id = user.id
    finally:
        db.close()

    await realtime_manager.connect(websocket, user_id, allowed_workspaces)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json(realtime_manager.build_event("pong", {}))
    except WebSocketDisconnect:
        realtime_manager.disconnect(websocket, user_id)
    except Exception:
        realtime_manager.disconnect(websocket, user_id)
