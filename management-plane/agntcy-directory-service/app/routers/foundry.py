# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Microsoft Azure AI Foundry sync router.

Endpoints
---------
POST  /foundry/sync          — manual sync (run now)
GET   /foundry/sync/status   — auto-sync scheduler status
POST  /foundry/sync/start    — enable / reconfigure auto-sync
POST  /foundry/sync/stop     — disable auto-sync
POST  /foundry/sync/pause    — pause auto-sync without removing the job
POST  /foundry/sync/resume   — resume a paused auto-sync job
GET   /foundry/sync/ledger   — view what has already been synced
DELETE /foundry/sync/ledger  — clear ledger (force full re-sync next run)
GET   /foundry/agents        — list agents currently available in Foundry
GET   /foundry/config        — get configuration status (.env)
"""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.config import get_settings
from app.dependencies import DirClient
from app.foundry_sync import (
    clear_sync_ledger,
    ensure_foundry_synced,
    get_sync_ledger,
    reconcile_foundry_agents,
    sync_foundry_agents,
)
from app.scheduler import (
    get_auto_sync_status,
    pause_auto_sync,
    resume_auto_sync,
    start_auto_sync,
    stop_auto_sync,
)
from app.storage import (
    clear_foundry_audit_events,
    list_foundry_audit_events,
    record_foundry_audit_event,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/foundry", tags=["Microsoft Foundry Sync"])


# =========================================================================== #
# Helpers / deps
# =========================================================================== #

def _get_foundry_config(request: Request) -> tuple[str, Any]:
    """
    Returns (project_endpoint, azure_credential) from app.state.
    Raises 503 if not configured.
    """
    endpoint: str | None = getattr(request.app.state, "foundry_project_endpoint", None)
    cred = getattr(request.app.state, "azure_credential", None)
    if not endpoint or not cred:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Azure AI Foundry is not configured. Set FOUNDRY_PROJECT_ENDPOINT "
                "and FOUNDRY_ACCESS_TOKEN in your .env file."
            ),
        )
    return endpoint, cred


FoundryConfig = Annotated[tuple[str, Any], Depends(_get_foundry_config)]


# =========================================================================== #
# Pydantic models
# =========================================================================== #

class ManualSyncRequest(BaseModel):
    publish_to_routing: bool = Field(
        default=True,
        description="Publish newly pushed CIDs to the routing layer after sync.",
    )
    force: bool = Field(
        default=False,
        description="Re-push all agents even if their content has not changed.",
    )


class AutoSyncStartRequest(BaseModel):
    interval_seconds: int | None = Field(
        default=None,
        ge=5,
        le=86400,
        description="How often (in seconds) to automatically sync from Azure AI Foundry.",
    )
    interval_minutes: int | None = Field(
        default=None,
        ge=1,
        le=1440,
        description="Legacy interval (in minutes) used if interval_seconds is omitted.",
    )
    publish_to_routing: bool = Field(default=True)


class SyncSummaryResponse(BaseModel):
    total_fetched: int
    pushed: int
    created: int = 0
    updated: int = 0
    deleted: int = 0
    skipped_unchanged: int
    errors: list[str]
    cids: list[str]
    deleted_cids: list[str] = Field(default_factory=list)
    deleted_agent_ids: list[str] = Field(default_factory=list)
    synced_at: str


class AutoSyncStatusResponse(BaseModel):
    enabled: bool
    status: str
    next_run: str | None = None
    job_id: str | None = None
    job_name: str | None = None
    interval_seconds: int | None = None
    last_sync_at: str | None = None


class FoundryConfigResponse(BaseModel):
    configured: bool
    project_endpoint: str | None = None
    auth_mode: str = "token"
    message: str | None = None


class FoundryAgent(BaseModel):
    id: str
    name: str
    version: str | None = None
    kind: str | None = None
    model: str
    description: str | None = None
    instructions: str | None = None
    tools: list[str] = Field(default_factory=list)
    tool_descriptors: list[dict[str, Any]] = Field(default_factory=list)
    foundry_skills: list[dict[str, Any]] = Field(default_factory=list)
    foundry_skill_labels: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    temperature: float | None = None
    top_p: float | None = None
    tool_choice: Any = None
    reasoning: Any = None
    harness: Any = None
    state: str | None = None
    configuration_state: str | None = None
    state_source: str | None = None
    status: str | None = None
    draft: bool | None = None
    agent_guid: str | None = None
    digital_worker_type: str | None = None
    agent_endpoint: dict[str, Any] | None = None
    agent_card: dict[str, Any] | None = None
    cpu: str | None = None
    memory: str | None = None
    workflow: str | None = None
    otel_agent_id: str | None = None
    created_at: int | None = None
    created_at_iso: str | None = None
    raw_details: dict[str, Any] | None = None


class ListFoundryAgentsResponse(BaseModel):
    agents: list[FoundryAgent]
    total: int


class FoundryAuditEvent(BaseModel):
    audit_id: str
    timestamp: str
    action: str
    trigger: str
    status: str
    agent_id: str | None = None
    agent_name: str | None = None
    cid: str | None = None
    previous_cid: str | None = None
    summary: str
    changes: dict[str, Any] = Field(default_factory=dict)
    details: dict[str, Any] = Field(default_factory=dict)


class ListFoundryAuditResponse(BaseModel):
    events: list[FoundryAuditEvent]
    total: int


# =========================================================================== #
# Endpoints
# =========================================================================== #

# --------------------------------------------------------------------------- #
# Configuration Status (loaded from .env)
# --------------------------------------------------------------------------- #

@router.get(
    "/config",
    response_model=FoundryConfigResponse,
    summary="Get current Azure AI Foundry configuration status",
)
async def get_foundry_config(request: Request) -> FoundryConfigResponse:
    endpoint = getattr(request.app.state, "foundry_project_endpoint", None)
    cred = getattr(request.app.state, "azure_credential", None)
    return FoundryConfigResponse(
        configured=bool(endpoint and cred),
        project_endpoint=endpoint,
        auth_mode="token" if cred else "none",
        message="Azure AI Foundry is configured and ready." if (endpoint and cred) else "Azure AI Foundry is not configured.",
    )


# --------------------------------------------------------------------------- #
# Manual sync
# --------------------------------------------------------------------------- #

@router.post(
    "/sync",
    response_model=SyncSummaryResponse,
    summary="Manually trigger a Foundry → Directory sync",
    description=(
        "Fetches all agents from the configured Azure AI Foundry project, converts "
        "them to OASF records, and pushes new/changed records to the Directory store. "
        "Only agents whose content has changed since the last sync are re-pushed "
        "(unless `force=true`)."
    ),
)
async def manual_sync(
    body: ManualSyncRequest,
    request: Request,
    dir_client: DirClient,
    foundry: FoundryConfig,
) -> SyncSummaryResponse:
    project_endpoint, azure_credential = foundry
    # Update routing preference in state so auto-sync picks it up too
    request.app.state.foundry_publish_to_routing = body.publish_to_routing

    summary = await asyncio.to_thread(
        sync_foundry_agents,
        dir_client,
        project_endpoint,
        azure_credential,
        publish_to_routing=body.publish_to_routing,
        force=body.force,
        trigger="manual",
    )
    return SyncSummaryResponse(**summary)


# --------------------------------------------------------------------------- #
# Webhook (Event-driven auto-sync)
# --------------------------------------------------------------------------- #

@router.post(
    "/webhook",
    summary="Event-driven webhook for Azure Event Grid / external triggers",
    description=(
        "Receives event notifications (such as Azure Event Grid or CI/CD pipelines) "
        "when agents are updated in Foundry, triggering an immediate sync."
    ),
)
async def foundry_webhook(
    request: Request,
    dir_client: DirClient,
    foundry: FoundryConfig,
) -> dict[str, Any]:
    project_endpoint, azure_credential = foundry

    # Handle Azure Event Grid subscription validation handshake
    if request.headers.get("aeg-event-type") == "SubscriptionValidation":
        try:
            body = await request.json()
            if isinstance(body, list) and body and "validationCode" in body[0].get("data", {}):
                return {"validationResponse": body[0]["data"]["validationCode"]}
        except Exception:
            pass

    publish = getattr(request.app.state, "foundry_publish_to_routing", True)
    summary = await asyncio.to_thread(
        sync_foundry_agents,
        dir_client,
        project_endpoint,
        azure_credential,
        publish_to_routing=publish,
        trigger="webhook",
    )
    return {"status": "triggered", "summary": summary}


# --------------------------------------------------------------------------- #
# Auto-sync management
# --------------------------------------------------------------------------- #

@router.get(
    "/sync/status",
    response_model=AutoSyncStatusResponse,
    summary="Get auto-sync scheduler status",
)
async def auto_sync_status() -> AutoSyncStatusResponse:
    return AutoSyncStatusResponse(**get_auto_sync_status())


@router.post(
    "/sync/start",
    response_model=AutoSyncStatusResponse,
    summary="Enable / reconfigure auto-sync",
    description=(
        "Starts (or reconfigures) the background scheduler that periodically "
        "pulls agents from Azure AI Foundry and reconciles creations, "
        "modifications, and deletions with the Directory."
    ),
)
async def start_auto_sync_endpoint(
    body: AutoSyncStartRequest,
    request: Request,
) -> AutoSyncStatusResponse:
    request.app.state.foundry_publish_to_routing = body.publish_to_routing
    start_auto_sync(
        request.app.state,
        interval_minutes=body.interval_minutes,
        interval_seconds=body.interval_seconds,
    )
    return AutoSyncStatusResponse(**get_auto_sync_status())


@router.post(
    "/sync/stop",
    response_model=AutoSyncStatusResponse,
    summary="Stop auto-sync",
    description="Stops the background auto-sync scheduler entirely.",
)
async def stop_auto_sync_endpoint() -> AutoSyncStatusResponse:
    stop_auto_sync()
    return AutoSyncStatusResponse(**get_auto_sync_status())


@router.post(
    "/sync/pause",
    response_model=AutoSyncStatusResponse,
    summary="Pause auto-sync",
    description="Temporarily pauses the auto-sync job without removing it.",
)
async def pause_auto_sync_endpoint() -> AutoSyncStatusResponse:
    pause_auto_sync()
    return AutoSyncStatusResponse(**get_auto_sync_status())


@router.post(
    "/sync/resume",
    response_model=AutoSyncStatusResponse,
    summary="Resume a paused auto-sync job",
)
async def resume_auto_sync_endpoint() -> AutoSyncStatusResponse:
    resume_auto_sync()
    return AutoSyncStatusResponse(**get_auto_sync_status())


# --------------------------------------------------------------------------- #
# Ledger
# --------------------------------------------------------------------------- #

@router.get(
    "/sync/ledger",
    summary="View the sync ledger",
    description=(
        "Returns the ledger of agents synced from Microsoft Foundry. When direct "
        "sync is enabled, reconciles with Foundry first if stale."
    ),
)
async def get_ledger(request: Request) -> dict[str, Any]:
    await asyncio.to_thread(ensure_foundry_synced, request.app.state)
    return {"ledger": get_sync_ledger()}


@router.delete(
    "/sync/ledger",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear the sync ledger",
    description=(
        "Clears the sync ledger so the next sync re-pushes all agents regardless "
        "of whether their content has changed."
    ),
)
async def clear_ledger() -> None:
    clear_sync_ledger()
    record_foundry_audit_event(
        {
            "action": "LEDGER_CLEARED",
            "trigger": "api",
            "status": "success",
            "summary": "Cleared Foundry sync ledger (next sync will re-evaluate all agents)",
        }
    )


# --------------------------------------------------------------------------- #
# Audit History
# --------------------------------------------------------------------------- #

@router.get(
    "/audit",
    response_model=ListFoundryAuditResponse,
    summary="Get Microsoft Foundry task & change audit history",
    description=(
        "Returns chronological audit history of Microsoft Foundry sync runs, "
        "agent creations, skill/tool/instruction modifications (with before/after diffs), "
        "agent deletions, and scheduler lifecycle events."
    ),
)
async def get_foundry_audit(
    action: str | None = Query(default=None, description="Filter by action (e.g. AGENT_CREATED, AGENT_MODIFIED, AGENT_DELETED, SYNC_RUN)"),
    agent_id: str | None = Query(default=None, description="Filter by Foundry agent ID"),
    trigger: str | None = Query(default=None, description="Filter by trigger source (auto_sync, manual, webhook, direct_sync, scheduler)"),
    audit_status: str | None = Query(default=None, alias="status", description="Filter by status (success, warning, error)"),
    limit: int = Query(default=100, ge=1, le=500),
) -> ListFoundryAuditResponse:
    events = list_foundry_audit_events(
        action=action,
        agent_id=agent_id,
        trigger=trigger,
        status=audit_status,
        limit=limit,
    )
    return ListFoundryAuditResponse(
        events=[FoundryAuditEvent(**e) for e in events],
        total=len(events),
    )


@router.delete(
    "/audit",
    summary="Clear Microsoft Foundry audit history",
    description="Clears all stored Microsoft Foundry audit history records.",
)
async def clear_foundry_audit() -> dict[str, int]:
    cleared = clear_foundry_audit_events()
    return {"cleared": cleared}


# --------------------------------------------------------------------------- #
# List Foundry agents (direct sync + live view)
# --------------------------------------------------------------------------- #

@router.get(
    "/agents",
    response_model=ListFoundryAgentsResponse,
    summary="List agents in Azure AI Foundry (with full details & Directory reconciliation)",
    description=(
        "Fetches all agents and their complete version/definition details from the "
        "configured Azure AI Foundry project, and reconciles any additions, "
        "modifications, or deletions directly into the Directory store."
    ),
)
async def list_foundry_agents(
    request: Request,
    foundry: FoundryConfig,
) -> ListFoundryAgentsResponse:
    from app.foundry_sync import extract_foundry_agent_details

    project_endpoint, azure_credential = foundry
    settings = get_settings()
    dir_client = getattr(request.app.state, "dir_client", None)
    publish = getattr(
        request.app.state,
        "foundry_publish_to_routing",
        settings.foundry_publish_to_routing,
    )

    def _fetch_and_reconcile():
        from azure.ai.projects import AIProjectClient
        fc = AIProjectClient(
            endpoint=project_endpoint,
            credential=azure_credential,
        )
        agents_list = list(fc.agents.list())
        if settings.foundry_direct_sync_enabled and dir_client is not None:
            reconcile_foundry_agents(
                dir_client,
                project_endpoint,
                agents_list,
                publish_to_routing=publish,
                trigger="direct_sync",
            )
        return agents_list

    try:
        agents = await asyncio.to_thread(_fetch_and_reconcile)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to reach Azure AI Foundry: {exc}",
        ) from exc

    items: list[FoundryAgent] = []
    for a in agents:
        details = extract_foundry_agent_details(a)
        items.append(
            FoundryAgent(
                id=details["id"],
                name=details["name"],
                version=details["version"],
                kind=details["kind"],
                model=details["model"],
                description=details["description"] or None,
                instructions=details["instructions"] or None,
                tools=details["tools"],
                tool_descriptors=details["tool_descriptors"],
                foundry_skills=details["foundry_skills"],
                foundry_skill_labels=details["foundry_skill_labels"],
                metadata=details["metadata"],
                temperature=details["temperature"],
                top_p=details["top_p"],
                tool_choice=details["tool_choice"],
                reasoning=details["reasoning"],
                harness=details["harness"],
                state=details["state"],
                configuration_state=details["configuration_state"],
                state_source=details["state_source"],
                status=details["status"],
                draft=details["draft"],
                agent_guid=details["agent_guid"],
                digital_worker_type=details["digital_worker_type"],
                agent_endpoint=details["agent_endpoint"] if isinstance(details["agent_endpoint"], dict) else None,
                agent_card=details["agent_card"] if isinstance(details["agent_card"], dict) else None,
                cpu=details["cpu"],
                memory=details["memory"],
                workflow=details["workflow"],
                otel_agent_id=details["otel_agent_id"],
                created_at=details["created_at"],
                created_at_iso=details["created_at_iso"],
                raw_details=details["raw_details"] if isinstance(details["raw_details"], dict) else None,
            )
        )

    return ListFoundryAgentsResponse(agents=items, total=len(items))

