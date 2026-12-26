from collections import defaultdict, deque
from typing import Dict, List, Set

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.entities import Task, TaskDependency, User
from app.models.enums import TaskStatus, UserRole

# Explicit server-enforced task lifecycle transitions.
ALLOWED_TRANSITIONS: Dict[TaskStatus, Set[TaskStatus]] = {
    TaskStatus.PENDING: {TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED},
    TaskStatus.IN_PROGRESS: {
        TaskStatus.BLOCKED,
        TaskStatus.UNDER_REVIEW,
        TaskStatus.PENDING,
    },
    TaskStatus.BLOCKED: {TaskStatus.IN_PROGRESS, TaskStatus.PENDING},
    TaskStatus.UNDER_REVIEW: {
        TaskStatus.COMPLETED,
        TaskStatus.REJECTED,
        TaskStatus.IN_PROGRESS,
    },
    TaskStatus.REJECTED: {TaskStatus.IN_PROGRESS, TaskStatus.UNDER_REVIEW},
    TaskStatus.COMPLETED: {TaskStatus.UNDER_REVIEW},  # Dispute / admin reopen only
}

EMPLOYEE_ALLOWED_TARGETS: Set[TaskStatus] = {
    TaskStatus.IN_PROGRESS,
    TaskStatus.BLOCKED,
    TaskStatus.UNDER_REVIEW,
}

PRIVILEGED_ONLY_TARGETS: Set[TaskStatus] = {
    TaskStatus.COMPLETED,
    TaskStatus.REJECTED,
}


class TaskWorkflowService:
    """
    Server-enforced task state machine, optimistic concurrency checks,
    and Directed Acyclic Graph (DAG) dependency validation.
    """

    @staticmethod
    def validate_transition(
        current_status: TaskStatus,
        target_status: TaskStatus,
        actor: User,
        is_assignee: bool,
    ) -> None:
        if current_status == target_status:
            return

        # 1. Role authorization check
        if actor.role == UserRole.EMPLOYEE and target_status not in EMPLOYEE_ALLOWED_TARGETS:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Contributors cannot approve, reject, or complete tasks directly.",
            )

        if target_status in PRIVILEGED_ONLY_TARGETS and actor.role == UserRole.EMPLOYEE:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only reviewers or administrators can approve or reject tasks.",
            )

        # 2. Prevent self-approval / self-completion
        if (
            target_status == TaskStatus.COMPLETED
            and is_assignee
            and actor.role != UserRole.ADMIN
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot mark a task assigned to yourself as completed.",
            )

        # 3. Reopening a completed task is restricted to admins or dispute flow
        if (
            current_status == TaskStatus.COMPLETED
            and target_status == TaskStatus.UNDER_REVIEW
            and actor.role not in (UserRole.ADMIN, UserRole.MANAGER)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only managers or administrators can reopen a completed task.",
            )

        # 4. State transition matrix check
        allowed = ALLOWED_TRANSITIONS.get(current_status, set())
        if target_status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Invalid transition from '{current_status.value}' "
                    f"to '{target_status.value}'."
                ),
            )

    @staticmethod
    def check_optimistic_concurrency(task: Task, expected_row_version: int | None) -> None:
        if expected_row_version is None:
            return
        current_version = getattr(task, "row_version", 1) or 1
        if current_version != expected_row_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Task was modified concurrently (expected version "
                    f"{expected_row_version}, current version {current_version}). "
                    "Refresh and try again."
                ),
            )

    @staticmethod
    def has_dependency_cycle(
        db: Session, blocking_task_id: str, dependent_task_id: str
    ) -> bool:
        """
        Returns True if adding edge (blocking_task_id -> dependent_task_id)
        introduces a cycle in the task dependency graph.
        """
        if blocking_task_id == dependent_task_id:
            return True

        edges = db.query(TaskDependency.blocking_task_id, TaskDependency.dependent_task_id).all()
        graph: Dict[str, List[str]] = defaultdict(list)
        for src, dst in edges:
            graph[src].append(dst)

        # If blocking_task_id is already reachable from dependent_task_id, adding
        # blocking -> dependent creates a cycle.
        visited: Set[str] = set()
        queue = deque([dependent_task_id])
        while queue:
            node = queue.popleft()
            if node == blocking_task_id:
                return True
            if node in visited:
                continue
            visited.add(node)
            for nxt in graph.get(node, ()):
                if nxt not in visited:
                    queue.append(nxt)
        return False

    @staticmethod
    def get_unresolved_blocking_tasks(db: Session, task_id: str) -> List[Task]:
        return (
            db.query(Task)
            .join(TaskDependency, TaskDependency.blocking_task_id == Task.id)
            .filter(
                TaskDependency.dependent_task_id == task_id,
                Task.status != TaskStatus.COMPLETED,
            )
            .all()
        )
