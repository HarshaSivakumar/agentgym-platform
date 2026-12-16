# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Observability and Evaluation API Router.

Endpoints
---------
GET    /observability/sessions          — List monitored multi-agent sessions
GET    /observability/sessions/{id}     — Get session trace, spans, and evaluation
GET    /observability/metrics           — Get aggregate evaluation metrics and KPIs
GET    /observability/topology          — Get multi-agent communication topology (IoA mesh)
POST   /observability/execute          — Trigger live multi-agent execution & telemetry
POST   /observability/evaluate          — Run evaluation engine on arbitrary telemetry
DELETE /observability/sessions          — Clear session telemetry history
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.evaluation import evaluate_session_telemetry
from app.observability import (
    clear_sessions,
    execute_production_agent_workflow,
    get_all_sessions,
    get_session_by_id,
    get_topology,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/observability", tags=["Observability & Evaluation"])


# --------------------------------------------------------------------------- #
# Request & Response Models
# --------------------------------------------------------------------------- #

class ExecuteWorkflowRequest(BaseModel):
    input_task: str = Field(
        default="Verify, sign, and publish autonomous portfolio rebalancing agent to enterprise directory.",
        description="The real enterprise task prompt to execute across agents.",
    )
    workflow_name: str = Field(
        default="Enterprise Production Workflow",
        description="Descriptive name of the enterprise workflow.",
    )
    agents: list[str] | None = Field(
        default=None,
        description="Optional ordered list of agents to participate in execution.",
    )


class EvaluateRequest(BaseModel):
    session_id: str | None = None
    telemetry_data: dict[str, Any] | None = None


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #

@router.get(
    "/sessions",
    summary="List all observed multi-agent sessions",
    description="Returns recorded MAS sessions with timings, agent count, loop alerts, and evaluation scores.",
)
async def list_sessions(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    sessions = get_all_sessions(limit=limit)
    return {
        "total": len(sessions),
        "sessions": [
            {
                "session_id": s["session_id"],
                "workflow_name": s["workflow_name"],
                "status": s["status"],
                "start_time": s["start_time"],
                "end_time": s["end_time"],
                "duration_ms": s["duration_ms"],
                "agents": s["agents"],
                "loop_count": len(s.get("evaluation", {}).get("loops_detected", [])),
                "overall_score": s.get("evaluation", {}).get("overall_score", 0.0),
                "grade": s.get("evaluation", {}).get("grade", "UNKNOWN"),
            }
            for s in sessions
        ],
    }


@router.get(
    "/sessions/{session_id}",
    summary="Get detailed session trace and evaluation scorecard",
    description="Fetches full session details including spans tree, handoff sequence, events, and dimensional evaluation.",
)
async def get_session(session_id: str) -> dict[str, Any]:
    session = get_session_by_id(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found.",
        )
    return session


@router.get(
    "/metrics",
    summary="Get aggregate evaluation and observability metrics",
    description="Returns system-wide MAS metrics: average efficiency, loop detection rate, token consumption, and cost.",
)
async def get_aggregate_metrics() -> dict[str, Any]:
    sessions = get_all_sessions(limit=200)
    total_sessions = len(sessions)

    if total_sessions == 0:
        return {
            "total_sessions": 0,
            "average_efficiency": 100.0,
            "average_quality_score": 100.0,
            "loop_incident_rate_pct": 0.0,
            "total_tokens_consumed": 0,
            "total_cost_usd": 0.0,
            "avg_duration_ms": 0.0,
            "status": "Awaiting initial sessions",
        }

    total_duration = sum(s.get("duration_ms", 0.0) for s in sessions)
    total_tokens = sum(s.get("prompt_tokens", 0) + s.get("completion_tokens", 0) for s in sessions)
    total_cost = sum(s.get("evaluation", {}).get("metrics", {}).get("estimated_cost_usd", 0.0) for s in sessions)

    efficiency_scores = [s.get("evaluation", {}).get("dimensions", {}).get("efficiency", 90.0) for s in sessions]
    quality_scores = [s.get("evaluation", {}).get("overall_score", 90.0) for s in sessions]
    sessions_with_loops = sum(1 for s in sessions if len(s.get("evaluation", {}).get("loops_detected", [])) > 0)

    return {
        "total_sessions": total_sessions,
        "average_efficiency": round(sum(efficiency_scores) / total_sessions, 1),
        "average_quality_score": round(sum(quality_scores) / total_sessions, 1),
        "loop_incident_rate_pct": round((sessions_with_loops / total_sessions) * 100.0, 1),
        "total_tokens_consumed": total_tokens,
        "total_cost_usd": round(total_cost, 4),
        "avg_duration_ms": round(total_duration / total_sessions, 1),
        "status": "Operational",
    }


@router.get(
    "/topology",
    summary="Get multi-agent communication topology",
    description="Returns nodes (agents & infrastructure) and directed handoff edges with communication frequencies.",
)
async def get_mas_topology() -> dict[str, Any]:
    return get_topology()


@router.post(
    "/execute",
    summary="Execute Enterprise Multi-Agent System (MAS) Workflow",
    description=(
        "Executes a genuine production multi-agent workflow with user-specified task prompt, "
        "recording real-time spans, events, dynamic IoA handoffs, and computing evaluation metrics. "
        "Persists the session to PostgreSQL and Redis."
    ),
)
async def execute_mas_workflow(body: ExecuteWorkflowRequest) -> dict[str, Any]:
    try:
        session = execute_production_agent_workflow(
            input_task=body.input_task,
            workflow_name=body.workflow_name,
            agents=body.agents,
        )
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        )
    return {
        "message": "Production multi-agent workflow executed, evaluated, and persisted successfully.",
        "session": session,
    }


@router.post(
    "/evaluate",
    summary="Evaluate a session or custom telemetry data",
    description="Runs the evaluation engine against telemetry data or an existing session ID.",
)
async def evaluate_telemetry(body: EvaluateRequest) -> dict[str, Any]:
    if body.session_id:
        sess = get_session_by_id(body.session_id)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        return evaluate_session_telemetry(sess)

    if body.telemetry_data:
        return evaluate_session_telemetry(body.telemetry_data)

    raise HTTPException(status_code=400, detail="Provide either session_id or telemetry_data.")


@router.delete(
    "/sessions",
    summary="Clear recorded sessions and traces",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def clear_all_sessions() -> None:
    clear_sessions()

