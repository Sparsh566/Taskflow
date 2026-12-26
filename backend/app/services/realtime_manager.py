import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket


class RealtimeManager:
    """
    Tenant- and workspace-scoped WebSocket connection manager.
    Enforces strict room isolation, attaches unique event IDs for client-side
    deduplication, and prunes dead sockets automatically.
    """

    def __init__(self) -> None:
        self.user_rooms: Dict[str, Set[WebSocket]] = defaultdict(set)
        self.workspace_rooms: Dict[str, Set[WebSocket]] = defaultdict(set)

    async def connect(
        self,
        websocket: WebSocket,
        user_id: str,
        workspace_ids: Optional[List[str]] = None,
    ) -> None:
        await websocket.accept()
        self.user_rooms[user_id].add(websocket)
        for ws_id in workspace_ids or []:
            self.workspace_rooms[ws_id].add(websocket)

    def disconnect(self, websocket: WebSocket, user_id: str) -> None:
        if user_id in self.user_rooms:
            self.user_rooms[user_id].discard(websocket)
            if not self.user_rooms[user_id]:
                del self.user_rooms[user_id]
        empty_ws = []
        for ws_id, sockets in self.workspace_rooms.items():
            sockets.discard(websocket)
            if not sockets:
                empty_ws.append(ws_id)
        for ws_id in empty_ws:
            del self.workspace_rooms[ws_id]

    @staticmethod
    def build_event(event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "event_id": str(uuid.uuid4()),
            "type": event_type,
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    async def send_to_user(
        self, user_id: str, event_type: str, data: Dict[str, Any]
    ) -> int:
        sockets = list(self.user_rooms.get(user_id, ()))
        if not sockets:
            return 0
        payload = self.build_event(event_type, data)
        delivered = 0
        for sock in sockets:
            try:
                await sock.send_json(payload)
                delivered += 1
            except Exception:
                self.disconnect(sock, user_id)
        return delivered

    async def broadcast_to_workspace(
        self, workspace_id: str, event_type: str, data: Dict[str, Any]
    ) -> int:
        sockets = list(self.workspace_rooms.get(workspace_id, ()))
        if not sockets:
            return 0
        payload = self.build_event(event_type, data)
        delivered = 0
        for sock in sockets:
            try:
                await sock.send_json(payload)
                delivered += 1
            except Exception:
                self.workspace_rooms[workspace_id].discard(sock)
        if not self.workspace_rooms.get(workspace_id):
            self.workspace_rooms.pop(workspace_id, None)
        return delivered


realtime_manager = RealtimeManager()
