from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re
from statistics import mean
from typing import Any, Callable, Sequence

from .client import EnvClient
from .llm import ChatModel
from .pack import EnvironmentPack

EventCallback = Callable[[dict[str, object]], None]
ClientFactory = Callable[[], EnvClient]

_FENCED_JSON_RE = re.compile(r"^```(?:json)?[ \t]*\r?\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)


def split_indices(pack: EnvironmentPack) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    """Return (train, validation, final_test) task index tuples for an EnvironmentPack."""
    tasks = pack.tasks()
    if len(tasks) < 2:
        raise ValueError(f"Pack '{pack.pack_id}' needs at least 2 tasks")

    def indices_for(split: str) -> tuple[int, ...]:
        return tuple(idx for idx, task in enumerate(tasks) if task.split == split)

    return indices_for("train"), indices_for("validation"), indices_for("final_test")


def format_tool_protocol(tools: Sequence[dict[str, Any]], allowed_access: str) -> str:
    """Build the fixed host tool-calling protocol appended after editable agent instructions."""
    return (
        "Fixed environment protocol (not optimizer-editable):\n"
        f"Task access level: {allowed_access}.\n"
        "On each turn, reply with exactly one JSON object and no surrounding prose:\n"
        '- To call a tool: {"type": "tool_call", "name": "<tool_name>", "arguments": {...}}\n'
        '- When ready to answer the user: {"type": "final_answer", "content": "<your response>"}\n'
        "Available tools:\n"
        + json.dumps(list(tools), indent=2)
    )


def normalize_model_action(raw_text: str) -> str:
    """Unwrap a single fenced JSON block if the model wrapped its JSON action in Markdown."""
    stripped = raw_text.strip()
    match = _FENCED_JSON_RE.fullmatch(stripped)
    return match.group(1).strip() if match else stripped


@dataclass(frozen=True)
class TaskEvaluation:
    """Recorded result for one multi-step scenario evaluation."""

    task_id: str
    score: float
    passed: bool
    turns: int
    final_answer: str
    passed_checks: tuple[str, ...]
    failed_checks: tuple[str, ...]
    checks: tuple[dict[str, Any], ...]
    trace: tuple[dict[str, Any], ...]
    observation: str = ""
    max_turns_reached: bool = False


@dataclass(frozen=True)
class EvaluationReport:
    """Aggregated evaluation report across a task split."""

    task_results: tuple[TaskEvaluation, ...]
    score: float

    def to_dict(self) -> dict[str, object]:
        return {
            "score": self.score,
            "task_results": [asdict(result) for result in self.task_results],
        }


class MultiStepEvaluator:
    """Runs an agent across multi-turn environment episodes and returns an EvaluationReport."""

    def __init__(
        self,
        agent: ChatModel,
        client_factory: ClientFactory,
        task_indices: Sequence[int] | None = None,
        split: str = "",
        on_event: EventCallback | None = None,
    ) -> None:
        self.agent = agent
        self.client_factory = client_factory
        self.task_indices = tuple(task_indices) if task_indices is not None else None
        self.split = split
        self.on_event = on_event

    def _emit(self, event: dict[str, object]) -> None:
        if self.on_event is not None:
            self.on_event({"split": self.split, **event})

    def evaluate(self, prompt: str) -> EvaluationReport:
        if not prompt.strip():
            raise ValueError("Agent prompt cannot be empty")
        client = self.client_factory()
        try:
            indices = (
                self.task_indices
                if self.task_indices is not None
                else tuple(range(len(client)))
            )
            if not indices:
                raise ValueError("At least one task index is required")
            if any(idx < 0 or idx >= len(client) for idx in indices):
                raise IndexError("Evaluation task index is outside the pack task set")

            results = [self._run_task(client, prompt, idx) for idx in indices]
            return EvaluationReport(
                task_results=tuple(results),
                score=mean(result.score for result in results),
            )
        finally:
            client.close()

    def _run_task(self, client: EnvClient, prompt: str, task_index: int) -> TaskEvaluation:
        initial = client.reset(task_index)
        task_id = str(initial.get("task_id", task_index))
        tools = initial.get("tools", ())
        allowed_access = str(initial.get("allowed_access", "read"))
        max_turns = int(initial.get("max_turns", 8))
        task_prompt = str(initial.get("observation", ""))

        system_prompt = prompt.rstrip() + "\n\n" + format_tool_protocol(tools, allowed_access)
        conversation: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": task_prompt},
        ]
        self._emit(
            {
                "type": "task_started",
                "task_id": task_id,
                "task_prompt": task_prompt,
                "max_turns": max_turns,
            }
        )

        step_output: dict[str, Any] = {"done": False, "reward": 0.0, "turn": 0, "info": {}}
        for _ in range(max_turns + 1):
            if step_output.get("done"):
                break
            self._emit({"type": "worker_called", "task_id": task_id, "turn": int(step_output.get("turn", 0)) + 1})
            raw_reply, _ = self.agent.generate(conversation)
            action = normalize_model_action(raw_reply)
            step_output = client.step(action)

            conversation.append({"role": "assistant", "content": action})
            if not step_output.get("done"):
                step_info = step_output.get("info", {}).get("step", {})
                self._emit(
                    {
                        "type": "tool_step",
                        "task_id": task_id,
                        "turn": int(step_output.get("turn", 0)),
                        "step": step_info,
                    }
                )
                conversation.append(
                    {
                        "role": "user",
                        "content": f"Tool observation: {step_output['observation']}",
                    }
                )

        info = step_output.get("info", {})
        trace = tuple(info.get("trace", ()))
        final_answer = ""
        if trace and trace[-1].get("kind") == "final_answer":
            final_answer = str(trace[-1].get("content", ""))

        evaluation = TaskEvaluation(
            task_id=task_id,
            score=float(step_output.get("reward", 0.0)),
            passed=bool(info.get("passed", False)),
            turns=int(step_output.get("turn", len(trace))),
            final_answer=final_answer,
            passed_checks=tuple(info.get("passed_checks", ())),
            failed_checks=tuple(info.get("failed_checks", ())),
            checks=tuple(info.get("checks", ())),
            trace=trace,
            observation=task_prompt,
            max_turns_reached=bool(info.get("max_turns_reached", False)),
        )
        self._emit(
            {
                "type": "task_scored",
                "task_id": task_id,
                "score": evaluation.score,
                "passed": evaluation.passed,
                "turns": evaluation.turns,
                "final_answer": evaluation.final_answer,
                "passed_checks": list(evaluation.passed_checks),
                "failed_checks": list(evaluation.failed_checks),
                "checks": list(evaluation.checks),
                "trace": list(evaluation.trace),
            }
        )
        return evaluation

    def __call__(self, prompt: str) -> float:
        return self.evaluate(prompt).score
