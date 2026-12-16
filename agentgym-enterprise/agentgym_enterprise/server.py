from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .api_v1 import create_v1_router
from .config import load_environment
from .demo import RUNS_DIR, RuntimeFactory, _default_runtime, create_demo_router
from .manager import EnvironmentManager
from .pack import PackRegistry
from .packs import default_registry


class CreateRequest(BaseModel):
    pack_id: str


class ResetRequest(BaseModel):
    id: int
    data_idx: int


class ActionRequest(BaseModel):
    id: int
    action: str


class IdRequest(BaseModel):
    id: int


def create_app(
    registry: PackRegistry | None = None,
    *,
    demo_runs_dir: Path = RUNS_DIR,
    demo_runtime_factory: RuntimeFactory = _default_runtime,
    demo_replay_delay: float = 0.08,
    v1_runtime_factory: RuntimeFactory | None = None,
) -> FastAPI:
    """Build the FastAPI server wired to a PackRegistry, /v1/ API, and demo viewer."""
    load_environment()
    active_registry = registry if registry is not None else default_registry()
    manager = EnvironmentManager(active_registry)
    app = FastAPI(title="AgentGym Enterprise")
    app.include_router(
        create_v1_router(
            active_registry,
            runtime_factory=v1_runtime_factory or demo_runtime_factory,
            runs_dir=demo_runs_dir,
        )
    )
    app.include_router(
        create_demo_router(
            active_registry,
            runtime_factory=demo_runtime_factory,
            runs_dir=demo_runs_dir,
            replay_delay=demo_replay_delay,
        )
    )

    @app.get("/")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "agentgym-enterprise"}

    @app.get("/packs")
    def list_packs() -> list[dict[str, object]]:
        return active_registry.list_packs()

    @app.get("/tasks")
    def list_tasks(pack_id: str) -> list[dict[str, object]]:
        try:
            pack = active_registry.get(pack_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return [
            {
                "task_id": task.task_id,
                "split": task.split,
                "max_turns": task.max_turns,
                "allowed_access": task.allowed_access,
            }
            for task in pack.tasks()
        ]

    @app.post("/create")
    def create_environment(body: CreateRequest) -> dict[str, int | str]:
        try:
            return manager.create(body.pack_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/reset")
    def reset_environment(body: ResetRequest) -> dict[str, object]:
        try:
            return manager.reset(body.id, body.data_idx)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (IndexError, RuntimeError, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/observation")
    def get_observation(id: int) -> dict[str, object]:
        try:
            return manager.observe(id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/step")
    def step_environment(body: ActionRequest) -> dict[str, object]:
        try:
            return manager.step(body.id, body.action)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (RuntimeError, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/close")
    def close_environment(body: IdRequest) -> dict[str, bool]:
        return manager.close(body.id)

    return app


app = create_app()
