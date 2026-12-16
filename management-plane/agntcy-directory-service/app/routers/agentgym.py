# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
AgentGym Enterprise evaluation & prompt-optimization router.

Endpoints
---------
GET  /agentgym/config                        — integration status and AgentGym reachability
GET  /agentgym/packs                         — list environment packs exposed by AgentGym
POST /agentgym/auto-select                   — auto-detect the best AgentGym environment for an agent
POST /agentgym/runs                          — send an agent to AgentGym for evaluation/optimization
GET  /agentgym/runs                          — list stored AgentGym runs in Agncy Zeep
GET  /agentgym/runs/{run_id}                 — fetch (and optionally refresh) a run and its optimized agent
POST /agentgym/webhook                       — webhook receiver storing results + optimized OASF agent
GET  /agentgym/agents/{agent_ref}/optimized  — retrieve the latest optimized agent returned from AgentGym
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.agentgym_service import (
    AgentGymServiceError,
    get_agncy_zeep_key_status,
    get_latest_optimized_agent,
    request_agentgym,
    resolve_agent_profile,
    seed_demo_agents,
    sync_and_finalize_run,
    wait_for_agentgym_run,
)
from app.config import get_settings
from app.storage import get_agentgym_run, list_agentgym_runs

router = APIRouter(prefix="/agentgym", tags=["AgentGym Evaluation & Optimization"])


class AgentGymAutoSelectRequest(BaseModel):
    agent_id: str | None = Field(default=None, description="Foundry agent ID or Directory CID in Agncy Zeep.")
    agent_name: str | None = Field(default=None, description="Agent name in Agncy Zeep.")
    description: str | None = None
    instructions: str | None = None
    tools: list[str] | None = None
    allow_general_fallback: bool = True


class AgentGymRunRequest(BaseModel):
    agent_id: str | None = Field(default=None, description="Foundry agent ID or Directory CID in Agncy Zeep.")
    agent_name: str | None = Field(default=None, description="Agent name in Agncy Zeep.")
    pack_id: str | None = Field(
        default="auto",
        description="Environment pack ID, or 'auto'/null to auto-detect the best matching environment.",
    )
    mode: Literal["evaluate", "optimize"] = "optimize"
    iterations: int = Field(default=1, ge=0, le=3)
    splits: list[Literal["train", "validation", "final_test"]] | None = None
    prompt: str | None = None
    description: str | None = None
    tools: list[str] | None = None
    allow_general_fallback: bool = True
    callback_url: str | None = None
    use_callback: bool = True
    wait: bool = False
    wait_timeout_seconds: float | None = Field(default=None, gt=0, le=300)


def _raise_http_for_service_error(exc: AgentGymServiceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/config", summary="Get AgentGym Enterprise integration status and masked API key info")
async def get_agentgym_config() -> dict[str, Any]:
    settings = get_settings()
    reachable = False
    pack_count = 0
    llm_config: dict[str, Any] | None = None
    error: str | None = None
    if settings.agentgym_enabled:
        try:
            packs_resp = await asyncio.to_thread(request_agentgym, "GET", "/v1/packs", settings=settings)
            reachable = True
            pack_count = len(packs_resp.get("packs", []))
            llm_config = await asyncio.to_thread(request_agentgym, "GET", "/v1/config-status", settings=settings)
        except AgentGymServiceError as exc:
            error = str(exc)

    return {
        "enabled": settings.agentgym_enabled,
        "base_url": settings.agentgym_base_url,
        "timeout_seconds": settings.agentgym_timeout_seconds,
        "pass_threshold": settings.agentgym_pass_threshold,
        "reachable": reachable,
        "pack_count": pack_count,
        "error": error,
        "llm_config": llm_config,
        "agncy_zeep_keys": get_agncy_zeep_key_status(settings),
    }


@router.get("/packs", summary="List environment packs from AgentGym Enterprise")
async def list_agentgym_packs() -> dict[str, Any]:
    try:
        return await asyncio.to_thread(request_agentgym, "GET", "/v1/packs")
    except AgentGymServiceError as exc:
        raise _raise_http_for_service_error(exc) from exc


@router.get("/packs/{pack_id}", summary="Inspect environment database, tools, and scenarios for a pack")
async def get_agentgym_pack_detail(pack_id: str) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(request_agentgym, "GET", f"/v1/packs/{pack_id}")
    except AgentGymServiceError as exc:
        raise _raise_http_for_service_error(exc) from exc


@router.post("/auto-select", summary="Auto-detect the best AgentGym environment for an agent")
async def auto_select_environment(body: AgentGymAutoSelectRequest, request: Request) -> dict[str, Any]:
    try:
        profile = await asyncio.to_thread(
            resolve_agent_profile,
            agent_id=body.agent_id,
            agent_name=body.agent_name,
            prompt=body.instructions,
            description=body.description,
            tools=body.tools,
            app_state=request.app.state,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    payload = {
        "agent_name": profile["agent_name"],
        "description": profile["description"],
        "instructions": profile["instructions"],
        "tools": profile["tools"],
        "allow_general_fallback": body.allow_general_fallback,
    }
    try:
        selection = await asyncio.to_thread(
            request_agentgym,
            "POST",
            "/v1/packs/auto-select",
            json_body=payload,
        )
    except AgentGymServiceError as exc:
        raise _raise_http_for_service_error(exc) from exc

    return {
        "agent": {
            "agent_id": profile["agent_id"],
            "agent_name": profile["agent_name"],
            "source_cid": profile["source_cid"],
            "tools": profile["tools"],
        },
        **selection,
    }


@router.post("/runs", summary="Send an Agncy Zeep agent to AgentGym for evaluation or optimization")
async def create_agentgym_run(body: AgentGymRunRequest, request: Request) -> dict[str, Any]:
    try:
        profile = await asyncio.to_thread(
            resolve_agent_profile,
            agent_id=body.agent_id,
            agent_name=body.agent_name,
            prompt=body.prompt,
            description=body.description,
            tools=body.tools,
            app_state=request.app.state,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    resolved_callback: str | None = body.callback_url.strip() if body.callback_url else None
    if not resolved_callback and body.use_callback:
        resolved_callback = f"{str(request.base_url).rstrip('/')}/agentgym/webhook"

    gym_payload: dict[str, Any] = {
        "pack_id": body.pack_id or "auto",
        "agent_id": profile["agent_id"],
        "agent_name": profile["agent_name"],
        "description": profile["description"],
        "prompt": profile["instructions"] or None,
        "tools": profile["tools"],
        "mode": body.mode,
        "iterations": body.iterations,
        "splits": body.splits,
        "allow_general_fallback": body.allow_general_fallback,
        "callback_url": resolved_callback,
    }

    try:
        started = await asyncio.to_thread(
            request_agentgym,
            "POST",
            "/v1/eval/runs",
            json_body=gym_payload,
        )
    except AgentGymServiceError as exc:
        raise _raise_http_for_service_error(exc) from exc

    local_context = {
        "agent_id": profile["agent_id"],
        "agent_name": profile["agent_name"],
        "description": profile["description"],
        "tools": profile["tools"],
        "source_cid": profile["source_cid"],
        "source_oasf_record": profile["source_oasf_record"],
        "original_prompt": profile["instructions"],
    }
    saved = await asyncio.to_thread(sync_and_finalize_run, started, local_context=local_context)

    if body.wait:
        saved = await asyncio.to_thread(
            wait_for_agentgym_run,
            saved["run_id"],
            timeout_seconds=body.wait_timeout_seconds,
        )
    return saved


@router.get("/runs", summary="List AgentGym evaluation and optimization runs")
async def get_runs(
    agent_id: str | None = Query(default=None),
    agent_name: str | None = Query(default=None),
    pack_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    runs = list_agentgym_runs(agent_id=agent_id, agent_name=agent_name, pack_id=pack_id, limit=limit)
    return {"runs": runs, "total": len(runs)}


@router.get("/runs/{run_id}", summary="Get a single AgentGym run and materialize its optimized agent")
async def get_run_detail(
    run_id: str,
    refresh: bool = Query(default=True, description="Fetch latest status from AgentGym if still running."),
) -> dict[str, Any]:
    stored = get_agentgym_run(run_id)
    if stored is None or (refresh and stored.get("status") == "running"):
        try:
            remote = await asyncio.to_thread(request_agentgym, "GET", f"/v1/eval/runs/{run_id}")
            return await asyncio.to_thread(sync_and_finalize_run, remote)
        except AgentGymServiceError as exc:
            if stored is None:
                raise _raise_http_for_service_error(exc) from exc
    if stored is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown AgentGym run.")
    return stored


@router.post("/webhook", summary="Receive completion callback from AgentGym Enterprise")
async def agentgym_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    if not payload.get("run_id"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Missing run_id in webhook payload.")
    saved = await asyncio.to_thread(sync_and_finalize_run, payload)
    return {
        "status": "received",
        "run_id": saved["run_id"],
        "run_status": saved.get("status"),
        "optimized_cid": saved.get("optimized_cid"),
    }


@router.get("/agents/{agent_ref}/optimized", summary="Get the latest optimized agent returned from AgentGym")
async def get_optimized_agent(agent_ref: str) -> dict[str, Any]:
    optimized = get_latest_optimized_agent(agent_ref)
    if optimized is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No AgentGym-optimized record found for '{agent_ref}'.",
        )
    return optimized


@router.post("/seed-demo-agents", summary="Seed sample agents into Agncy Zeep for local AgentGym testing")
async def seed_sample_agents() -> dict[str, Any]:
    return await asyncio.to_thread(seed_demo_agents)
