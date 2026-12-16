from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol, Sequence

ToolAccess = Literal["read", "write"]
TaskAccess = Literal["read", "read_write"]
TaskSplit = Literal["train", "validation", "final_test"]


@dataclass(frozen=True)
class ToolSpec:
    """Declarative specification for a tool exposed by an environment pack."""

    name: str
    description: str
    parameters: dict[str, Any]
    access: ToolAccess = "read"

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("ToolSpec requires a non-empty name")
        if self.parameters.get("type") != "object":
            raise ValueError(f"Tool '{self.name}' parameters must be a JSON Schema object")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ToolResult:
    """Structured outcome returned by a pack's tool handler."""

    ok: bool
    data: Any = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "data": self.data, "error": self.error}


@dataclass(frozen=True)
class ScenarioTask:
    """One evaluation scenario inside an environment pack."""

    task_id: str
    prompt: str
    split: TaskSplit = "train"
    max_turns: int = 8
    allowed_access: TaskAccess = "read"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.task_id.strip():
            raise ValueError("ScenarioTask requires a task_id")
        if not self.prompt.strip():
            raise ValueError("ScenarioTask requires a non-empty prompt")
        if self.max_turns < 1:
            raise ValueError("max_turns must be at least 1")


@dataclass(frozen=True)
class TraceStep:
    """Single recorded step in an agent episode."""

    turn: int
    kind: Literal["tool_call", "final_answer", "error"]
    tool_name: str | None = None
    arguments: dict[str, Any] | None = None
    result: ToolResult | None = None
    content: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"turn": self.turn, "kind": self.kind, "content": self.content}
        if self.tool_name is not None:
            payload["tool_name"] = self.tool_name
        if self.arguments is not None:
            payload["arguments"] = self.arguments
        if self.result is not None:
            payload["result"] = self.result.to_dict()
        return payload


@dataclass(frozen=True)
class CheckResult:
    """One deterministic or trajectory check produced by a pack grader."""

    name: str
    passed: bool
    weight: float = 1.0
    reason: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("CheckResult requires a name")
        if self.weight <= 0:
            raise ValueError("CheckResult weight must be positive")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GradeReport:
    """Aggregated grade for a completed scenario episode."""

    score: float
    checks: tuple[CheckResult, ...]
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def passed_checks(self) -> list[str]:
        return [check.name for check in self.checks if check.passed]

    @property
    def failed_checks(self) -> list[str]:
        return [check.name for check in self.checks if not check.passed]

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "passed": self.passed,
            "checks": [check.to_dict() for check in self.checks],
            "passed_checks": self.passed_checks,
            "failed_checks": self.failed_checks,
            "details": self.details,
        }


def weighted_grade(checks: Sequence[CheckResult], details: dict[str, Any] | None = None) -> GradeReport:
    """Compute a normalized [0, 1] GradeReport from weighted CheckResult entries."""
    if not checks:
        raise ValueError("At least one CheckResult is required")
    total_weight = sum(check.weight for check in checks)
    passed_weight = sum(check.weight for check in checks if check.passed)
    return GradeReport(
        score=passed_weight / total_weight,
        checks=tuple(checks),
        details=dict(details or {}),
    )


class EnvironmentPack(Protocol):
    """Plugin contract implemented by every domain or client environment pack."""

    pack_id: str
    description: str

    def tasks(self) -> tuple[ScenarioTask, ...]: ...

    def tools(self, task: ScenarioTask) -> tuple[ToolSpec, ...]: ...

    def reset(self, task: ScenarioTask) -> dict[str, Any]: ...

    def call_tool(
        self,
        state: dict[str, Any],
        name: str,
        arguments: dict[str, Any],
    ) -> ToolResult: ...

    def grade(
        self,
        task: ScenarioTask,
        state: dict[str, Any],
        trace: Sequence[TraceStep],
        final_answer: str,
    ) -> GradeReport: ...


class PackRegistry:
    """In-memory registry of available EnvironmentPack instances."""

    def __init__(self) -> None:
        self._packs: dict[str, EnvironmentPack] = {}

    def register(self, pack: EnvironmentPack) -> None:
        if not pack.pack_id.strip():
            raise ValueError("pack_id cannot be empty")
        if pack.pack_id in self._packs:
            raise ValueError(f"Duplicate pack_id: {pack.pack_id}")
        self._packs[pack.pack_id] = pack

    def get(self, pack_id: str) -> EnvironmentPack:
        try:
            return self._packs[pack_id]
        except KeyError as error:
            raise KeyError(f"Unknown environment pack: {pack_id}") from error

    def list_packs(self) -> list[dict[str, object]]:
        return [
            {
                "pack_id": pack.pack_id,
                "description": pack.description,
                "task_count": len(pack.tasks()),
            }
            for pack in self._packs.values()
        ]
