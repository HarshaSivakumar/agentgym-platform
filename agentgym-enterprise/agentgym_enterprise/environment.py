from __future__ import annotations

import json
from typing import Any

from .pack import EnvironmentPack, ScenarioTask, ToolResult, TraceStep
from .tool_router import execute_tool_step, parse_action


class GenericGymEnvironment:
    """Client-agnostic episode runner bound to a single EnvironmentPack."""

    def __init__(self, pack: EnvironmentPack) -> None:
        tasks = pack.tasks()
        if not tasks:
            raise ValueError(f"Pack '{pack.pack_id}' must define at least one task")
        self._pack = pack
        self._tasks: tuple[ScenarioTask, ...] = tasks
        self._task: ScenarioTask | None = None
        self._state: dict[str, Any] = {}
        self._trace: list[TraceStep] = []
        self._turn = 0
        self._observation = "Environment has not been reset."
        self._done = True

    def __len__(self) -> int:
        return len(self._tasks)

    @property
    def pack_id(self) -> str:
        return self._pack.pack_id

    def reset(self, task_index: int) -> dict[str, object]:
        if not 0 <= task_index < len(self._tasks):
            raise IndexError(f"Task index out of range: {task_index}")

        task = self._tasks[task_index]
        self._task = task
        self._state = self._pack.reset(task)
        self._trace = []
        self._turn = 0
        self._done = False
        self._observation = task.prompt

        return {
            "pack_id": self._pack.pack_id,
            "task_id": task.task_id,
            "split": task.split,
            "allowed_access": task.allowed_access,
            "observation": self._observation,
            "tools": [tool.to_dict() for tool in self._pack.tools(task)],
            "max_turns": task.max_turns,
            "turn": self._turn,
            "reward": 0.0,
            "done": False,
        }

    def observe(self) -> dict[str, object]:
        if self._task is None:
            raise RuntimeError("Reset the environment before observing")
        return {
            "pack_id": self._pack.pack_id,
            "task_id": self._task.task_id,
            "split": self._task.split,
            "allowed_access": self._task.allowed_access,
            "observation": self._observation,
            "tools": [tool.to_dict() for tool in self._pack.tools(self._task)],
            "max_turns": self._task.max_turns,
            "turn": self._turn,
            "reward": 0.0,
            "done": self._done,
        }

    def _finalize(self, final_answer: str, *, max_turns_reached: bool = False) -> dict[str, object]:
        assert self._task is not None
        report = self._pack.grade(self._task, self._state, tuple(self._trace), final_answer)
        self._done = True
        self._observation = (
            "Max turns reached without a final answer." if max_turns_reached else "Task complete."
        )
        return {
            "pack_id": self._pack.pack_id,
            "task_id": self._task.task_id,
            "observation": self._observation,
            "reward": report.score,
            "done": True,
            "turn": self._turn,
            "info": {
                **report.to_dict(),
                "max_turns_reached": max_turns_reached,
                "trace": [step.to_dict() for step in self._trace],
            },
        }

    def step(self, action: str) -> dict[str, object]:
        """Execute one agent turn (tool call or final answer) and update episode state."""
        if self._task is None:
            raise RuntimeError("Reset the environment before stepping")
        if self._done:
            raise RuntimeError("Task is complete; reset before stepping again")

        parsed = parse_action(action)
        self._turn += 1

        if parsed.kind == "final_answer":
            self._trace.append(TraceStep(turn=self._turn, kind="final_answer", content=parsed.content))
            return self._finalize(parsed.content, max_turns_reached=False)

        if parsed.kind == "error":
            step_record = TraceStep(
                turn=self._turn,
                kind="error",
                result=ToolResult(ok=False, error=parsed.error),
                content=parsed.error,
            )
        else:
            step_record = execute_tool_step(
                pack=self._pack,
                task=self._task,
                state=self._state,
                turn=self._turn,
                name=parsed.tool_name,
                arguments=parsed.arguments or {},
            )

        self._trace.append(step_record)
        if self._turn >= self._task.max_turns:
            return self._finalize("", max_turns_reached=True)

        observation = json.dumps(
            step_record.result.to_dict() if step_record.result is not None else {"ok": False}
        )
        self._observation = observation
        return {
            "pack_id": self._pack.pack_id,
            "task_id": self._task.task_id,
            "observation": self._observation,
            "reward": 0.0,
            "done": False,
            "turn": self._turn,
            "info": {
                "step": step_record.to_dict(),
                "remaining_turns": self._task.max_turns - self._turn,
            },
        }

    def close(self) -> None:
        self._task = None
        self._state = {}
        self._trace = []
        self._turn = 0
        self._observation = "Environment has not been reset."
        self._done = True
