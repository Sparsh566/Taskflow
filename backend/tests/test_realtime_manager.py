import asyncio
import unittest
from unittest.mock import AsyncMock

from app.services.realtime_manager import RealtimeManager


class TestRealtimeManager(unittest.TestCase):
    def test_workspace_broadcast_isolated_per_room(self):
        mgr = RealtimeManager()
        ws_a = AsyncMock()
        ws_b = AsyncMock()

        async def run():
            await mgr.connect(ws_a, "user-a", workspace_ids=["ws-1"])
            await mgr.connect(ws_b, "user-b", workspace_ids=["ws-2"])
            sent = await mgr.broadcast_to_workspace("ws-1", "TASK_UPDATED", {"id": "t1"})
            self.assertEqual(sent, 1)
            ws_a.send_json.assert_awaited_once()
            ws_b.send_json.assert_not_awaited()

        asyncio.run(run())

    def test_event_includes_unique_id_and_timestamp(self):
        e1 = RealtimeManager.build_event("TASK_UPDATED", {"id": "1"})
        e2 = RealtimeManager.build_event("TASK_UPDATED", {"id": "1"})
        self.assertNotEqual(e1["event_id"], e2["event_id"])
        self.assertIn("timestamp", e1)
        self.assertEqual(e1["type"], "TASK_UPDATED")

    def test_dead_socket_pruned_on_broadcast_failure(self):
        mgr = RealtimeManager()
        bad_sock = AsyncMock()
        bad_sock.send_json.side_effect = RuntimeError("closed")

        async def run():
            await mgr.connect(bad_sock, "user-x", workspace_ids=["ws-9"])
            sent = await mgr.broadcast_to_workspace("ws-9", "PING", {})
            self.assertEqual(sent, 0)
            self.assertNotIn("ws-9", mgr.workspace_rooms)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
