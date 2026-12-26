import unittest
from unittest.mock import MagicMock

from fastapi import HTTPException

from app.models.entities import Task, User
from app.models.enums import TaskStatus, UserRole
from app.services.task_workflow_service import TaskWorkflowService


class TestTaskWorkflowService(unittest.TestCase):
    def _user(self, role: UserRole) -> User:
        u = MagicMock(spec=User)
        u.role = role
        return u

    def test_valid_employee_transition_allowed(self):
        emp = self._user(UserRole.EMPLOYEE)
        TaskWorkflowService.validate_transition(
            TaskStatus.PENDING, TaskStatus.IN_PROGRESS, emp, is_assignee=True
        )
        TaskWorkflowService.validate_transition(
            TaskStatus.IN_PROGRESS, TaskStatus.UNDER_REVIEW, emp, is_assignee=True
        )

    def test_invalid_transition_raises_409(self):
        mgr = self._user(UserRole.MANAGER)
        with self.assertRaises(HTTPException) as ctx:
            TaskWorkflowService.validate_transition(
                TaskStatus.PENDING, TaskStatus.COMPLETED, mgr, is_assignee=False
            )
        self.assertEqual(ctx.exception.status_code, 409)

    def test_employee_cannot_complete_or_reject(self):
        emp = self._user(UserRole.EMPLOYEE)
        for target in (TaskStatus.COMPLETED, TaskStatus.REJECTED):
            with self.assertRaises(HTTPException) as ctx:
                TaskWorkflowService.validate_transition(
                    TaskStatus.UNDER_REVIEW, target, emp, is_assignee=True
                )
            self.assertEqual(ctx.exception.status_code, 403)

    def test_manager_cannot_self_complete_assigned_task(self):
        mgr = self._user(UserRole.MANAGER)
        with self.assertRaises(HTTPException) as ctx:
            TaskWorkflowService.validate_transition(
                TaskStatus.UNDER_REVIEW, TaskStatus.COMPLETED, mgr, is_assignee=True
            )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_optimistic_concurrency_conflict_raises_409(self):
        task = MagicMock(spec=Task)
        task.row_version = 3
        with self.assertRaises(HTTPException) as ctx:
            TaskWorkflowService.check_optimistic_concurrency(task, expected_row_version=2)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_optimistic_concurrency_matching_version_passes(self):
        task = MagicMock(spec=Task)
        task.row_version = 3
        TaskWorkflowService.check_optimistic_concurrency(task, expected_row_version=3)

    def test_self_dependency_cycle_detected(self):
        db = MagicMock()
        self.assertTrue(TaskWorkflowService.has_dependency_cycle(db, "a", "a"))

    def test_indirect_dependency_cycle_detected(self):
        db = MagicMock()
        # Existing edges: A -> B, B -> C. Adding C -> A must fail.
        db.query().all.return_value = [("A", "B"), ("B", "C")]
        self.assertTrue(TaskWorkflowService.has_dependency_cycle(db, "C", "A"))
        # Adding A -> C is safe (no cycle).
        self.assertFalse(TaskWorkflowService.has_dependency_cycle(db, "A", "C"))


if __name__ == "__main__":
    unittest.main()
