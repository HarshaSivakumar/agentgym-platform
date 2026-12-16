from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
import threading
from typing import Any, Callable, Literal, Sequence
import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
import requests

from .client import InProcessEnvClient
from .config import build_chat_model, describe_runtime_config
from .evaluation import EvaluationReport, MultiStepEvaluator, split_indices
from .llm import ChatModel
from .optimize import resolve_state_path, run_optimization, starter_prompt_for
from .pack import EnvironmentPack, PackRegistry

PASS_CHECK_THRESHOLD = 0.75
MAX_ITERATIONS = 3
RUNS_DIR = Path(__file__).resolve().parents[1] / "runs"

RuntimeFactory = Callable[[], tuple[ChatModel, ChatModel]]

_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "your",
    "agent", "assistant", "pack", "sample", "fictional", "mock", "data",
    "tools", "tool", "tasks", "task", "scenarios", "handling", "policies",
    "bookings", "using", "you", "are", "help", "check", "available",
})


def _default_runtime() -> tuple[ChatModel, ChatModel]:
    return (
        build_chat_model(temperature=0.1, optimizer=False),
        build_chat_model(temperature=0.7, optimizer=True),
    )


def _extract_keywords(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]{3,}", text.casefold())
    return {tok for tok in tokens if tok not in _STOPWORDS}


def _pack_keywords(pack: EnvironmentPack) -> set[str]:
    describe = getattr(pack, "describe_environment", None)
    details = describe() if callable(describe) else {}
    domain_text = str(details.get("domain", "")) if isinstance(details, dict) else ""
    tasks = pack.tasks()
    tool_names = " ".join(tool.name.replace("_", " ") for tool in pack.tools(tasks[0])) if tasks else ""
    return _extract_keywords(f"{pack.pack_id.replace('_', ' ')} {pack.description} {domain_text} {tool_names}")


def check_pack_compatibility(
    pack: EnvironmentPack,
    *,
    agent_name: str = "",
    description: str = "",
    instructions: str = "",
    tools: Sequence[str] = (),
) -> dict[str, Any]:
    """Check whether an agent's metadata and tools match an EnvironmentPack."""
    tasks = pack.tasks()
    pack_tool_names = {tool.name.casefold() for tool in pack.tools(tasks[0])} if tasks else set()
    agent_tools = [str(name).strip() for name in tools if str(name).strip()]
    agent_tool_set = {name.casefold() for name in agent_tools}

    matched_tools = sorted(agent_tool_set & pack_tool_names)
    unmatched_tools = sorted(agent_tool_set - pack_tool_names)

    pack_kw = _pack_keywords(pack)
    agent_kw = _extract_keywords(f"{agent_name} {description} {instructions}")
    matched_keywords = sorted(pack_kw & agent_kw)

    if matched_tools or len(matched_keywords) >= 2:
        status: Literal["good_match", "general_agent", "mismatch"] = "good_match"
        reason = "Agent tools or domain keywords align with this environment pack."
    elif unmatched_tools and not matched_keywords:
        status = "mismatch"
        reason = (
            f"Agent declares tools ({', '.join(unmatched_tools)}) that do not exist in '{pack.pack_id}' "
            "and shows no domain overlap."
        )
    elif not agent_tools and not agent_kw:
        status = "general_agent"
        reason = "General or minimal agent profile; can be tested using the pack's provided tools."
    else:
        status = "general_agent"
        reason = "No domain conflict detected; agent can be evaluated as a general tool-using assistant."

    return {
        "status": status,
        "compatible": status != "mismatch",
        "reason": reason,
        "matched_tools": matched_tools,
        "unmatched_agent_tools": unmatched_tools,
        "matched_keywords": matched_keywords[:10],
    }


def auto_select_pack(
    registry: PackRegistry,
    *,
    agent_name: str = "",
    description: str = "",
    instructions: str = "",
    tools: Sequence[str] = (),
    allow_general_fallback: bool = True,
) -> dict[str, Any]:
    """Score every registered environment pack and pick the best match for an agent."""
    candidates: list[dict[str, Any]] = []
    for entry in registry.list_packs():
        pack = registry.get(str(entry["pack_id"]))
        compat = check_pack_compatibility(
            pack,
            agent_name=agent_name,
            description=description,
            instructions=instructions,
            tools=tools,
        )
        status = compat["status"]
        tier = 2 if status == "good_match" else (1 if status == "general_agent" and allow_general_fallback else 0)
        score_key = (
            tier,
            len(compat["matched_tools"]),
            len(compat["matched_keywords"]),
            -len(compat["unmatched_agent_tools"]),
        )
        candidates.append({"pack_id": pack.pack_id, "_score": score_key, **compat})

    candidates.sort(key=lambda item: (item["_score"], item["pack_id"]), reverse=True)
    best = candidates[0] if candidates else None
    public_candidates = [{k: v for k, v in item.items() if k != "_score"} for item in candidates]

    if best and best["_score"][0] > 0:
        best_compat = {k: v for k, v in best.items() if k not in {"_score", "pack_id"}}
        return {
            "selected_pack_id": best["pack_id"],
            "compatible": True,
            "status": best["status"],
            "reason": best["reason"],
            "compatibility": {**best_compat, "auto_detected": True},
            "candidates": public_candidates,
        }

    return {
        "selected_pack_id": None,
        "compatible": False,
        "status": "no_match",
        "reason": "No matching environment pack found for this agent's tools or domain.",
        "compatibility": None,
        "candidates": public_candidates,
    }


def _task_meets_threshold(task_result: dict[str, Any], threshold: float = PASS_CHECK_THRESHOLD) -> bool:
    checks = task_result.get("checks") or ()
    if checks:
        passed = sum(1 for c in checks if c.get("passed"))
        return (passed / len(checks)) >= threshold
    return float(task_result.get("score", 0.0)) >= threshold


def _summarize_results(task_results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    total = len(task_results)
    passed_threshold = sum(1 for item in task_results if _task_meets_threshold(item))
    strict_passed = sum(1 for item in task_results if item.get("passed"))
    avg_score = (sum(float(item.get("score", 0.0)) for item in task_results) / total) if total else 0.0
    pass_rate = (passed_threshold / total) if total else 0.0
    return {
        "passed_tasks": passed_threshold,
        "strict_passed_tasks": strict_passed,
        "total_tasks": total,
        "pass_rate": round(pass_rate, 4),
        "meets_threshold": total > 0 and pass_rate >= PASS_CHECK_THRESHOLD,
        "average_score": round(avg_score, 4),
        "threshold": PASS_CHECK_THRESHOLD,
    }


@dataclass
class V1EvalRun:
    run_id: str
    pack_id: str
    agent_name: str
    mode: Literal["evaluate", "optimize"]
    compatibility: dict[str, Any]
    original_prompt: str
    agent_id: str | None = None
    status: Literal["running", "finished", "failed"] = "running"
    selected_prompt: str = ""
    accepted: bool | None = None
    summary: dict[str, Any] = field(default_factory=dict)
    baseline_summary: dict[str, Any] = field(default_factory=dict)
    final_assessment: dict[str, Any] | None = None
    task_results: list[dict[str, Any]] = field(default_factory=list)
    baseline_task_results: list[dict[str, Any]] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    callback_url: str | None = None
    callback_status: Literal["not_configured", "pending", "delivered", "failed"] = "not_configured"
    callback_error: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class V1EvalManager:
    """Manages asynchronous /v1/ evaluation and optimization runs for Control Plane clients."""

    def __init__(
        self,
        registry: PackRegistry,
        runtime_factory: RuntimeFactory = _default_runtime,
        runs_dir: Path = RUNS_DIR,
    ) -> None:
        self._registry = registry
        self._runtime_factory = runtime_factory
        self._runs_dir = runs_dir
        self._runs: dict[str, V1EvalRun] = {}
        self._lock = threading.Lock()

    def get(self, run_id: str) -> V1EvalRun | None:
        with self._lock:
            return self._runs.get(run_id)

    def start_run(
        self,
        *,
        pack_id: str | None,
        agent_id: str | None = None,
        agent_name: str,
        description: str,
        prompt: str | None,
        tools: Sequence[str],
        mode: Literal["evaluate", "optimize"],
        iterations: int,
        splits: Sequence[str] | None,
        allow_general_fallback: bool = True,
        callback_url: str | None = None,
    ) -> V1EvalRun:
        raw_prompt = prompt.strip() if isinstance(prompt, str) else ""
        cleaned_pack_id = pack_id.strip() if isinstance(pack_id, str) else ""
        is_auto = not cleaned_pack_id or cleaned_pack_id.casefold() == "auto"

        if is_auto:
            selection = auto_select_pack(
                self._registry,
                agent_name=agent_name,
                description=description,
                instructions=raw_prompt,
                tools=tools,
                allow_general_fallback=allow_general_fallback,
            )
            if not selection["selected_pack_id"]:
                raise ValueError(selection["reason"])
            pack = self._registry.get(selection["selected_pack_id"])
            compatibility = selection["compatibility"]
        else:
            pack = self._registry.get(cleaned_pack_id)
            compatibility = {
                **check_pack_compatibility(
                    pack,
                    agent_name=agent_name,
                    description=description,
                    instructions=raw_prompt,
                    tools=tools,
                ),
                "auto_detected": False,
            }

        if mode == "evaluate" and splits and not any(task.split in splits for task in pack.tasks()):
            raise ValueError(f"No tasks in pack '{pack.pack_id}' match splits {list(splits)}")
        resolved_prompt = raw_prompt or starter_prompt_for(pack)
        cleaned_callback = callback_url.strip() if isinstance(callback_url, str) and callback_url.strip() else None
        run = V1EvalRun(
            run_id=uuid.uuid4().hex[:12],
            pack_id=pack.pack_id,
            agent_id=agent_id,
            agent_name=agent_name.strip() or "unnamed-agent",
            mode=mode,
            compatibility=compatibility,
            original_prompt=resolved_prompt,
            selected_prompt=resolved_prompt,
            callback_url=cleaned_callback,
            callback_status="pending" if cleaned_callback else "not_configured",
        )
        with self._lock:
            self._runs[run.run_id] = run
        threading.Thread(
            target=self._execute,
            args=(run, pack, iterations, tuple(splits) if splits else None),
            daemon=True,
        ).start()
        return run

    def _execute(
        self,
        run: V1EvalRun,
        pack: EnvironmentPack,
        iterations: int,
        splits: tuple[str, ...] | None,
    ) -> None:
        try:
            worker, optimizer_model = self._runtime_factory()
            if run.mode == "evaluate":
                all_tasks = pack.tasks()
                indices = (
                    tuple(idx for idx, task in enumerate(all_tasks) if task.split in splits)
                    if splits
                    else tuple(range(len(all_tasks)))
                )
                evaluator = MultiStepEvaluator(
                    agent=worker,
                    client_factory=lambda: InProcessEnvClient(pack),
                    task_indices=indices,
                    split=",".join(splits) if splits else "all",
                )
                report: EvaluationReport = evaluator.evaluate(run.original_prompt)
                report_dict = report.to_dict()
                results = list(report_dict["task_results"])
                run.task_results = results
                run.summary = _summarize_results(results)
                run.baseline_task_results = list(results)
                run.baseline_summary = dict(run.summary)
                run.selected_prompt = run.original_prompt
                run.accepted = None
                self._deliver_callback(run, final_status="finished")
                run.status = "finished"
                return

            self._runs_dir.mkdir(parents=True, exist_ok=True)
            state_path = resolve_state_path(str(self._runs_dir / f"v1-{run.run_id}.json"), pack.pack_id)
            opt_result = run_optimization(
                pack=pack,
                worker=worker,
                optimizer_model=optimizer_model,
                initial_prompt=run.original_prompt,
                iterations=iterations,
                state_path=state_path,
            )
            train_results = list((opt_result.best_train_report or {}).get("task_results", []))
            val_results = list((opt_result.best_validation_report or {}).get("task_results", []))
            combined = [*train_results, *val_results]
            final_dict = opt_result.final_assessment
            if isinstance(final_dict, dict):
                sel_rep = final_dict.get("selected_report") or {}
                orig_rep = final_dict.get("original_report") or {}
                final_dict = {
                    **final_dict,
                    "original_summary": _summarize_results(orig_rep.get("task_results", [])),
                    "selected_summary": _summarize_results(sel_rep.get("task_results", [])),
                }

            base_entry = opt_result.history[0] if opt_result.history else {}
            base_train_results = list((base_entry.get("train_report") or {}).get("task_results", []))
            base_val_results = list((base_entry.get("validation_report") or {}).get("task_results", []))
            baseline_combined = [*base_train_results, *base_val_results]

            run.selected_prompt = opt_result.best_prompt
            run.accepted = opt_result.best_prompt != run.original_prompt
            run.task_results = combined
            run.summary = _summarize_results(combined)
            run.baseline_task_results = baseline_combined
            run.baseline_summary = _summarize_results(baseline_combined)
            run.final_assessment = final_dict
            run.history = [
                {
                    "iteration": entry.get("iteration"),
                    "train_score": entry.get("train_score"),
                    "validation_score": entry.get("validation_score"),
                    "accepted": entry.get("accepted"),
                    "reason": entry.get("reason"),
                }
                for entry in opt_result.history
            ]
            final_status: Literal["finished", "failed"] = "finished"
        except Exception as exc:
            run.error = f"{type(exc).__name__}: {str(exc)[:400]}"
            final_status = "failed"
        self._deliver_callback(run, final_status=final_status)
        run.status = final_status

    @staticmethod
    def _deliver_callback(run: V1EvalRun, *, final_status: Literal["finished", "failed"]) -> None:
        if not run.callback_url:
            return
        payload = {**run.to_dict(), "status": final_status}
        try:
            response = requests.post(run.callback_url, json=payload, timeout=10.0)
            response.raise_for_status()
            run.callback_status = "delivered"
        except Exception as exc:
            run.callback_status = "failed"
            run.callback_error = f"{type(exc).__name__}: {str(exc)[:300]}"


class CheckFitRequest(BaseModel):
    agent_name: str = ""
    description: str = ""
    instructions: str = ""
    tools: list[str] = Field(default_factory=list)


class AutoSelectRequest(CheckFitRequest):
    allow_general_fallback: bool = True


class V1EvalRunRequest(BaseModel):
    pack_id: str | None = "auto"
    agent_id: str | None = None
    agent_name: str = "unnamed-agent"
    description: str = ""
    prompt: str | None = None
    tools: list[str] = Field(default_factory=list)
    mode: Literal["evaluate", "optimize"] = "evaluate"
    iterations: int = Field(default=1, ge=0, le=MAX_ITERATIONS)
    splits: list[Literal["train", "validation", "final_test"]] | None = None
    allow_general_fallback: bool = True
    callback_url: str | None = None

    @field_validator("callback_url")
    @classmethod
    def _validate_callback_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("callback_url must start with http:// or https://")
        return cleaned


def create_v1_router(
    registry: PackRegistry,
    *,
    runtime_factory: RuntimeFactory = _default_runtime,
    runs_dir: Path = RUNS_DIR,
) -> APIRouter:
    """Create the Control Plane integration (/v1/) API router."""
    router = APIRouter(prefix="/v1", tags=["Control Plane Integration"])
    manager = V1EvalManager(registry=registry, runtime_factory=runtime_factory, runs_dir=runs_dir)

    @router.get("/config-status")
    def get_config_status() -> dict[str, Any]:
        return describe_runtime_config()

    @router.get("/packs")
    def list_packs() -> dict[str, Any]:
        packs = []
        for entry in registry.list_packs():
            pack = registry.get(str(entry["pack_id"]))
            tasks = pack.tasks()
            train_idx, val_idx, final_idx = split_indices(pack)
            tools = [tool.to_dict() for tool in pack.tools(tasks[0])] if tasks else []
            packs.append(
                {
                    **entry,
                    "splits": {"train": len(train_idx), "validation": len(val_idx), "final_test": len(final_idx)},
                    "tool_count": len(tools),
                    "tools": tools,
                }
            )
        return {"packs": packs}

    @router.get("/packs/{pack_id}")
    def get_pack(pack_id: str) -> dict[str, Any]:
        try:
            pack = registry.get(pack_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        tasks = pack.tasks()
        describe = getattr(pack, "describe_environment", None)
        return {
            "pack_id": pack.pack_id,
            "description": pack.description,
            "starter_prompt": starter_prompt_for(pack),
            "environment_details": describe() if callable(describe) else {},
            "tools": [tool.to_dict() for tool in pack.tools(tasks[0])] if tasks else [],
            "tasks": [
                {
                    "task_id": task.task_id,
                    "split": task.split,
                    "allowed_access": task.allowed_access,
                    "max_turns": task.max_turns,
                    "prompt": task.prompt,
                }
                for task in tasks
            ],
        }

    @router.post("/packs/auto-select")
    def auto_select(body: AutoSelectRequest) -> dict[str, Any]:
        return auto_select_pack(
            registry,
            agent_name=body.agent_name,
            description=body.description,
            instructions=body.instructions,
            tools=body.tools,
            allow_general_fallback=body.allow_general_fallback,
        )

    @router.post("/packs/{pack_id}/check-fit")
    def check_fit(pack_id: str, body: CheckFitRequest) -> dict[str, Any]:
        try:
            pack = registry.get(pack_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {
            "pack_id": pack.pack_id,
            **check_pack_compatibility(
                pack,
                agent_name=body.agent_name,
                description=body.description,
                instructions=body.instructions,
                tools=body.tools,
            ),
        }

    @router.post("/eval/runs")
    def start_eval_run(body: V1EvalRunRequest) -> dict[str, Any]:
        try:
            run = manager.start_run(
                pack_id=body.pack_id,
                agent_id=body.agent_id,
                agent_name=body.agent_name,
                description=body.description,
                prompt=body.prompt,
                tools=body.tools,
                mode=body.mode,
                iterations=body.iterations,
                splits=body.splits,
                allow_general_fallback=body.allow_general_fallback,
                callback_url=body.callback_url,
            )
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return {
            "run_id": run.run_id,
            "status": run.status,
            "pack_id": run.pack_id,
            "mode": run.mode,
            "compatibility": run.compatibility,
            "callback_status": run.callback_status,
        }

    @router.get("/eval/runs/{run_id}")
    def get_eval_run(run_id: str) -> dict[str, Any]:
        run = manager.get(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Unknown eval run")
        return run.to_dict()

    return router
