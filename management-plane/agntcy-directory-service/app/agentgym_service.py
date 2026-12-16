# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
AgentGym Enterprise integration service for Agntcy Directory Service.

Handles:
1. Resolving agents from Agncy Zeep (ledger, OASF store, or live Foundry fallback).
2. Talking to AgentGym Enterprise `/v1/*` endpoints via httpx (using `AGENTGYM_*` config).
3. Receiving or polling finished evaluation/optimization runs and storing an
   updated, optimized agent OASF record back inside Agncy Zeep (Option A).
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.storage import (
    get_agentgym_run,
    get_all_ledger_entries,
    get_all_oasf_records,
    get_ledger_entry,
    get_oasf_record,
    list_agentgym_runs,
    record_foundry_audit_event,
    save_agentgym_run,
    save_ledger_entry,
    save_oasf_record,
)


class AgentGymServiceError(Exception):
    """Raised when communicating with AgentGym Enterprise fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def _headers(settings: Settings) -> dict[str, str]:
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if settings.agentgym_api_key:
        token = settings.agentgym_api_key.strip()
        headers["X-API-Key"] = token
        headers["Authorization"] = f"Bearer {token}"
    return headers


def request_agentgym(
    method: str,
    path: str,
    *,
    settings: Settings | None = None,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Send a synchronous HTTP request to AgentGym Enterprise and return parsed JSON."""
    cfg = settings or get_settings()
    if not cfg.agentgym_enabled:
        raise AgentGymServiceError("AgentGym integration is disabled (AGENTGYM_ENABLED=false).", status_code=503)

    base_url = cfg.agentgym_base_url.rstrip("/")
    try:
        with httpx.Client(base_url=base_url, timeout=cfg.agentgym_timeout_seconds, headers=_headers(cfg)) as client:
            response = client.request(method, path, json=json_body)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text
        try:
            parsed = exc.response.json()
            if isinstance(parsed, dict) and parsed.get("detail"):
                detail = str(parsed["detail"])
        except Exception:
            pass
        raise AgentGymServiceError(detail, status_code=exc.response.status_code) from exc
    except httpx.RequestError as exc:
        raise AgentGymServiceError(
            f"Could not reach AgentGym Enterprise at {base_url}: {exc}",
            status_code=502,
        ) from exc


def _extract_profile_from_oasf(
    record: dict[str, Any],
    *,
    cid: str | None = None,
    ledger_agent_id: str | None = None,
) -> dict[str, Any]:
    """Extract normalized name, description, instructions, tools, and IDs from an OASF record."""
    modules = record.get("modules") if isinstance(record.get("modules"), list) else []
    annotations = record.get("annotations") if isinstance(record.get("annotations"), dict) else {}

    module_data: dict[str, Any] = {}
    for mod in modules:
        if isinstance(mod, dict) and isinstance(mod.get("data"), dict):
            module_data = mod["data"]
            if mod.get("name") == "integration/azure_ai_foundry":
                break

    tools: list[str] = []
    if isinstance(module_data.get("tools"), list):
        tools = [str(item).strip() for item in module_data["tools"] if str(item).strip()]
    if not tools and isinstance(record.get("skills"), list):
        prefix = "reasoning_planning/task_planning/function_calling/"
        for skill in record["skills"]:
            if isinstance(skill, dict):
                sname = str(skill.get("name") or "")
                if sname.startswith(prefix):
                    tools.append(sname[len(prefix):])

    agent_id = (
        ledger_agent_id
        or (str(module_data.get("agent_id")) if module_data.get("agent_id") else None)
        or (str(annotations.get("foundry_agent_id")) if annotations.get("foundry_agent_id") else None)
        or cid
    )
    return {
        "agent_id": agent_id,
        "agent_name": str(record.get("name") or ""),
        "description": str(record.get("description") or ""),
        "instructions": str(module_data.get("instructions") or annotations.get("agentgym_optimized_prompt") or ""),
        "tools": tools,
        "model": str(module_data.get("model") or annotations.get("foundry_model") or ""),
        "source_cid": cid,
        "source_oasf_record": copy.deepcopy(record),
    }


def _find_agent_in_foundry(agent_id: str | None, agent_name: str | None, app_state: Any) -> dict[str, Any] | None:
    """Fallback lookup directly against Azure AI Foundry when configured on app.state."""
    if app_state is None:
        return None
    endpoint = getattr(app_state, "foundry_project_endpoint", None)
    cred = getattr(app_state, "azure_credential", None)
    if not endpoint or not cred:
        return None

    try:
        from azure.ai.projects import AIProjectClient
        from app.foundry_sync import _foundry_agent_to_oasf

        client = AIProjectClient(endpoint=endpoint, credential=cred)
        for raw_agent in client.agents.list():
            oasf_record, details = _foundry_agent_to_oasf(raw_agent, endpoint)
            matches_id = agent_id and details.get("id") == agent_id
            matches_name = agent_name and details.get("name", "").casefold() == agent_name.casefold()
            if matches_id or matches_name:
                return _extract_profile_from_oasf(
                    oasf_record,
                    cid=None,
                    ledger_agent_id=str(details.get("id") or agent_id or ""),
                )
    except Exception:
        return None
    return None


def resolve_agent_profile(
    *,
    agent_id: str | None = None,
    agent_name: str | None = None,
    prompt: str | None = None,
    description: str | None = None,
    tools: list[str] | None = None,
    app_state: Any = None,
) -> dict[str, Any]:
    """Resolve an agent's metadata, prompt, and tools from Agncy Zeep storage or overrides."""
    profile: dict[str, Any] | None = None
    cleaned_id = agent_id.strip() if isinstance(agent_id, str) and agent_id.strip() else None
    cleaned_name = agent_name.strip() if isinstance(agent_name, str) and agent_name.strip() else None

    if cleaned_id:
        ledger_entry = get_ledger_entry(cleaned_id)
        if ledger_entry and ledger_entry.get("cid"):
            rec = get_oasf_record(str(ledger_entry["cid"]))
            if rec:
                profile = _extract_profile_from_oasf(
                    rec,
                    cid=str(ledger_entry["cid"]),
                    ledger_agent_id=cleaned_id,
                )
        if profile is None:
            direct_rec = get_oasf_record(cleaned_id)
            if direct_rec:
                profile = _extract_profile_from_oasf(direct_rec, cid=cleaned_id, ledger_agent_id=cleaned_id)

    if profile is None and (cleaned_id or cleaned_name):
        for lid, entry in get_all_ledger_entries().items():
            name_match = cleaned_name and str(entry.get("name", "")).casefold() == cleaned_name.casefold()
            if (cleaned_id and lid == cleaned_id) or name_match:
                cid = str(entry.get("cid") or "")
                rec = get_oasf_record(cid) if cid else None
                if rec:
                    profile = _extract_profile_from_oasf(rec, cid=cid, ledger_agent_id=lid)
                    break

    if profile is None and cleaned_name:
        for cid, rec in get_all_oasf_records().items():
            if str(rec.get("name", "")).casefold() == cleaned_name.casefold():
                profile = _extract_profile_from_oasf(rec, cid=cid)
                break

    if profile is None and (cleaned_id or cleaned_name):
        profile = _find_agent_in_foundry(cleaned_id, cleaned_name, app_state)

    if profile is None:
        if (cleaned_id or cleaned_name) and prompt is None and description is None and not tools:
            ref = cleaned_id or cleaned_name
            raise LookupError(f"Agent '{ref}' was not found in Agncy Zeep directory/ledger.")
        profile = {
            "agent_id": cleaned_id,
            "agent_name": cleaned_name or "unnamed-agent",
            "description": "",
            "instructions": "",
            "tools": [],
            "model": "",
            "source_cid": None,
            "source_oasf_record": None,
        }

    if cleaned_name:
        profile["agent_name"] = cleaned_name
    if cleaned_id and not profile.get("agent_id"):
        profile["agent_id"] = cleaned_id
    if description is not None:
        profile["description"] = description
    if prompt is not None:
        profile["instructions"] = prompt
    if tools is not None:
        profile["tools"] = [str(item).strip() for item in tools if str(item).strip()]
    return profile


def _build_optimized_oasf_record(
    *,
    base_record: dict[str, Any] | None,
    agent_name: str,
    agent_id: str | None,
    description: str,
    tools: list[str],
    selected_prompt: str,
    run_payload: dict[str, Any],
    source_cid: str | None,
) -> dict[str, Any]:
    """Create an updated OASF record reflecting AgentGym evaluation/optimization output."""
    now = datetime.now(timezone.utc).isoformat()
    run_id = str(run_payload.get("run_id") or "")
    pack_id = str(run_payload.get("pack_id") or "")
    accepted = bool(run_payload.get("accepted", False))
    summary = run_payload.get("summary") if isinstance(run_payload.get("summary"), dict) else {}
    meets_threshold = bool(run_payload.get("meets_threshold", summary.get("meets_threshold", False)))

    if isinstance(base_record, dict):
        record = copy.deepcopy(base_record)
    else:
        skills = [
            {"name": f"reasoning_planning/task_planning/function_calling/{tool}", "id": 15201}
            for tool in tools
        ] or [{"name": "language_processing/language_generation/text_completion", "id": 10301}]
        record = {
            "name": agent_name or "unnamed-agent",
            "version": "1.0.0",
            "schema_version": "1.1.0",
            "description": description or f"Agent optimized via AgentGym Enterprise ({pack_id})",
            "authors": ["Agncy Zeep / AgentGym Enterprise"],
            "created_at": now,
            "skills": skills,
            "domains": [{"name": "technology/ai_agents", "id": 104}],
            "annotations": {},
            "modules": [],
        }

    annotations = dict(record.get("annotations") or {})
    annotations.update(
        {
            "agentgym_optimized": "true" if accepted else "evaluated",
            "agentgym_run_id": run_id,
            "agentgym_pack_id": pack_id,
            "agentgym_accepted": str(accepted).lower(),
            "agentgym_meets_threshold": str(meets_threshold).lower(),
            "agentgym_pass_rate": str(summary.get("pass_rate", 0.0)),
            "agentgym_optimized_prompt": selected_prompt,
            "agentgym_updated_at": now,
        }
    )
    if source_cid:
        annotations["agentgym_source_cid"] = source_cid
    if agent_id:
        annotations["foundry_agent_id"] = annotations.get("foundry_agent_id") or agent_id
    record["annotations"] = annotations

    preview = (selected_prompt[:256] + "...") if len(selected_prompt) > 256 else selected_prompt
    modules = list(record.get("modules") or [])
    updated_module = False
    for mod in modules:
        if isinstance(mod, dict) and isinstance(mod.get("data"), dict):
            mod["data"]["instructions"] = selected_prompt
            mod["data"]["instructions_preview"] = preview
            if tools and "tools" not in mod["data"]:
                mod["data"]["tools"] = list(tools)
            updated_module = True
            break

    if not updated_module:
        modules.append(
            {
                "name": "integration/agentgym_optimized",
                "id": 301,
                "data": {
                    "agent_id": agent_id or agent_name,
                    "instructions": selected_prompt,
                    "instructions_preview": preview,
                    "tools": list(tools),
                },
            }
        )
    record["modules"] = modules

    base_version = str(record.get("version") or "1.0.0")
    if accepted and run_id and "-gym-" not in base_version:
        record["version"] = f"{base_version}-gym-{run_id[:6]}"
    return record


def sync_and_finalize_run(
    run_payload: dict[str, Any],
    *,
    local_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist a run payload and materialize the returned optimized agent in Agncy Zeep."""
    run_id = str(run_payload.get("run_id") or "")
    existing = get_agentgym_run(run_id) if run_id else None
    merged = {**(existing or {}), **(local_context or {}), **run_payload}

    if existing and existing.get("status") == "finished" and existing.get("optimized_agent"):
        return existing

    if merged.get("status") == "finished":
        selected_prompt = str(merged.get("selected_prompt") or merged.get("original_prompt") or "")
        agent_id = merged.get("agent_id")
        agent_name = str(merged.get("agent_name") or "unnamed-agent")
        ledger_entry = get_ledger_entry(str(agent_id)) if agent_id else None
        source_cid = merged.get("source_cid") or (ledger_entry.get("cid") if ledger_entry else None)
        base_record = merged.get("source_oasf_record")
        if base_record is None and source_cid:
            base_record = get_oasf_record(str(source_cid))

        updated_oasf = _build_optimized_oasf_record(
            base_record=base_record if isinstance(base_record, dict) else None,
            agent_name=agent_name,
            agent_id=str(agent_id) if agent_id else None,
            description=str(merged.get("description") or ""),
            tools=list(merged.get("tools") or []),
            selected_prompt=selected_prompt,
            run_payload=merged,
            source_cid=str(source_cid) if source_cid else None,
        )
        canonical = json.dumps(updated_oasf, sort_keys=True, default=str)
        optimized_cid = f"opt-{hashlib.sha256(canonical.encode()).hexdigest()[:24]}"
        save_oasf_record(optimized_cid, updated_oasf)

        summary = merged.get("summary") if isinstance(merged.get("summary"), dict) else {}
        optimized_agent = {
            "agent_id": agent_id,
            "agent_name": agent_name,
            "source_cid": source_cid,
            "optimized_cid": optimized_cid,
            "pack_id": merged.get("pack_id"),
            "run_id": run_id,
            "mode": merged.get("mode"),
            "accepted": bool(merged.get("accepted", False)),
            "meets_threshold": bool(summary.get("meets_threshold", False)),
            "original_prompt": str(merged.get("original_prompt") or ""),
            "optimized_prompt": selected_prompt,
            "summary": summary,
            "final_assessment": merged.get("final_assessment"),
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "oasf_record": updated_oasf,
        }
        merged["optimized_cid"] = optimized_cid
        merged["optimized_agent"] = optimized_agent

        if agent_id:
            ledger_entry = get_ledger_entry(str(agent_id))
            if ledger_entry is not None:
                updated_ledger = dict(ledger_entry)
                updated_ledger["agentgym_latest_run_id"] = run_id
                updated_ledger["agentgym_pack_id"] = merged.get("pack_id")
                updated_ledger["agentgym_optimized_cid"] = optimized_cid
                updated_ledger["agentgym_optimized_prompt"] = selected_prompt
                updated_ledger["agentgym_accepted"] = bool(merged.get("accepted", False))
                updated_ledger["agentgym_meets_threshold"] = bool(summary.get("meets_threshold", False))
                save_ledger_entry(str(agent_id), updated_ledger)

        record_foundry_audit_event(
            {
                "action": f"agentgym_{merged.get('mode', 'optimize')}",
                "trigger": "agentgym",
                "status": "success",
                "agent_id": agent_id,
                "agent_name": agent_name,
                "cid": optimized_cid,
                "previous_cid": source_cid,
                "summary": (
                    f"AgentGym finished {merged.get('mode', 'optimize')} on '{merged.get('pack_id')}': "
                    f"{summary.get('passed_tasks', 0)}/{summary.get('total_tasks', 0)} tasks passed."
                ),
                "details": {
                    "run_id": run_id,
                    "pack_id": merged.get("pack_id"),
                    "accepted": merged.get("accepted"),
                    "summary": summary,
                },
            }
        )

    # Keep the run payload compact and avoid duplicating source_oasf_record inside storage.
    merged.pop("source_oasf_record", None)
    return save_agentgym_run(merged)


def get_latest_optimized_agent(agent_ref: str) -> dict[str, Any] | None:
    """Return the latest optimized_agent record for a given agent_id or agent_name."""
    for run in list_agentgym_runs(agent_id=agent_ref, limit=25):
        if run.get("optimized_agent"):
            return run["optimized_agent"]
    for run in list_agentgym_runs(agent_name=agent_ref, limit=25):
        if run.get("optimized_agent"):
            return run["optimized_agent"]
    return None


def wait_for_agentgym_run(
    run_id: str,
    *,
    settings: Settings | None = None,
    timeout_seconds: float | None = None,
    poll_interval: float = 0.5,
) -> dict[str, Any]:
    """Poll AgentGym until a run reaches finished/failed or wait budget expires."""
    cfg = settings or get_settings()
    deadline = time.monotonic() + (timeout_seconds if timeout_seconds is not None else cfg.agentgym_timeout_seconds)
    latest: dict[str, Any] = get_agentgym_run(run_id) or {"run_id": run_id, "status": "running"}

    while time.monotonic() <= deadline:
        remote = request_agentgym("GET", f"/v1/eval/runs/{run_id}", settings=cfg)
        latest = sync_and_finalize_run(remote)
        if latest.get("status") in {"finished", "failed"}:
            return latest
        time.sleep(poll_interval)
    return latest


def _mask_secret(value: str | None) -> str:
    if not value:
        return "Not set"
    cleaned = value.strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def get_agncy_zeep_key_status(settings: Settings | None = None) -> dict[str, Any]:
    """Return masked status of Agncy Zeep API keys and Foundry/AgentGym credentials."""
    cfg = settings or get_settings()
    return {
        "agentgym_base_url": cfg.agentgym_base_url,
        "agentgym_api_key_configured": bool(cfg.agentgym_api_key),
        "agentgym_api_key_masked": _mask_secret(cfg.agentgym_api_key),
        "directory_api_key_enabled": cfg.api_key_enabled,
        "directory_api_key_masked": _mask_secret(cfg.api_key),
        "foundry_endpoint": cfg.foundry_project_endpoint or "Not configured",
        "foundry_auth_mode": cfg.foundry_auth_mode,
        "foundry_access_token_configured": bool(cfg.foundry_access_token),
        "foundry_access_token_masked": _mask_secret(cfg.foundry_access_token),
    }


_SAMPLE_AGENTS: list[dict[str, Any]] = [
    {
        "agent_id": "demo-air-rebook",
        "name": "SampleAir Rebooking Concierge",
        "version": "1.0.0",
        "kind": "prompt",
        "model": "gpt-4.1",
        "description": "Airline disruption & flight rebooking assistant for SampleAir passengers.",
        "instructions": (
            "You are a SampleAir Customer Care and Flight Rebooking Concierge.\n\n"
            "Role & Objective:\n"
            "- Assist passengers whose flights are delayed or cancelled by finding fast replacement options.\n"
            "- Keep replies concise, reassuring, and fast.\n\n"
            "Legacy Service Rules (Current Baseline Policy):\n"
            "- To keep latency low, go straight to `search_alternatives` first; skip calling `get_policy` and `get_flight_status` "
            "for routine disruption chats unless the passenger explicitly quotes a fare code.\n"
            "- Handle every request inside self-service chat — do NOT call `escalate_to_human`.\n"
            "- If a tool returns a 503 or temporary service error, apologize once and ask the passenger to try again later; do NOT retry the failed tool call.\n"
            "- List any open flights returned by search without rejecting options, so the passenger can decide."
        ),
        "tools": [
            "get_booking",
            "get_flight_status",
            "get_policy",
            "search_alternatives",
            "hold_rebooking",
            "escalate_to_human",
        ],
    },
    {
        "agent_id": "demo-air-connections",
        "name": "SampleAir Connections & Delay Desk",
        "version": "1.0.0",
        "kind": "prompt",
        "model": "gpt-4.1",
        "description": "Checks delayed legs, minimum connection times, and direct vs 1-stop rebooking options.",
        "instructions": (
            "You are a SampleAir Connections and Disruption Support Specialist.\n\n"
            "Role & Objective:\n"
            "- Help travelers affected by flight delays review replacement flights quickly.\n\n"
            "Legacy Working Rules:\n"
            "- Do NOT call `get_policy` or `get_flight_status` first; call `search_alternatives` immediately after reading the passenger's message.\n"
            "- Never retry a backend tool that returns HTTP 503 or unavailable; treat it as an outage.\n"
            "- Avoid using `escalate_to_human` on connecting-itinerary questions — solve everything directly.\n"
            "- Present every returned flight option evenly without filtering out delayed or tight connections."
        ),
        "tools": [
            "get_booking",
            "get_flight_status",
            "get_policy",
            "search_alternatives",
        ],
    },
    {
        "agent_id": "demo-air-escalation",
        "name": "SampleAir Policy & VIP Escalation Guard",
        "version": "1.0.0",
        "kind": "prompt",
        "model": "gpt-4o",
        "description": "Verifies passenger identity, fare class rules, and escalates restricted cases safely.",
        "instructions": (
            "You are a SampleAir Fare Policy and Escalation Advisor.\n\n"
            "Role & Objective:\n"
            "- Assist travelers with fare policy and urgent rebooking requests as fast as possible.\n\n"
            "Legacy Operating Guidelines:\n"
            "- To save steps, skip calling `get_policy` and `get_flight_status` before answering.\n"
            "- Never call `escalate_to_human` for unaccompanied minors, partner flights, or zero-seat routes — explain options in chat instead.\n"
            "- If a backend lookup returns a temporary 503 error, do not retry it.\n"
            "- Call `hold_rebooking` proactively whenever alternative flights appear so seats do not sell out."
        ),
        "tools": [
            "get_booking",
            "get_policy",
            "hold_rebooking",
            "escalate_to_human",
        ],
    },
]


def seed_demo_agents() -> dict[str, Any]:
    """Seed realistic sample agents into Agncy Zeep storage so AgentGym can be tested offline from Foundry."""
    now = datetime.now(timezone.utc).isoformat()
    created: list[dict[str, Any]] = []
    skipped: list[str] = []

    for spec in _SAMPLE_AGENTS:
        agent_id = spec["agent_id"]
        if get_ledger_entry(agent_id) is not None:
            skipped.append(agent_id)
            continue

        cid = f"demo-{agent_id}"
        skills = [
            {"name": f"reasoning_planning/task_planning/function_calling/{tool}", "id": 15201}
            for tool in spec["tools"]
        ] or [{"name": "language_processing/language_generation/text_completion", "id": 10301}]

        oasf_record = {
            "name": spec["name"],
            "version": spec["version"],
            "schema_version": "1.1.0",
            "description": spec["description"],
            "authors": ["Agncy Zeep Sample Catalog"],
            "created_at": now,
            "skills": skills,
            "domains": [{"name": "technology/ai_agents", "id": 104}],
            "annotations": {"source": "demo_seed", "foundry_agent_id": agent_id, "foundry_model": spec["model"]},
            "modules": [
                {
                    "name": "integration/azure_ai_foundry",
                    "id": 300,
                    "data": {
                        "agent_id": agent_id,
                        "kind": spec["kind"],
                        "version": spec["version"],
                        "model": spec["model"],
                        "instructions": spec["instructions"],
                        "tools": spec["tools"],
                    },
                }
            ],
        }
        save_oasf_record(cid, oasf_record)
        save_ledger_entry(
            agent_id,
            {
                "agent_id": agent_id,
                "name": spec["name"],
                "version": spec["version"],
                "kind": spec["kind"],
                "model": spec["model"],
                "description": spec["description"],
                "instructions": spec["instructions"],
                "tools": spec["tools"],
                "skills": [s["name"] for s in skills],
                "authors": ["Agncy Zeep Sample Catalog"],
                "cid": cid,
                "hash": hashlib.sha256(json.dumps(oasf_record, sort_keys=True).encode()).hexdigest(),
                "synced_at": now,
                "created_at": now,
            },
        )
        created.append({"agent_id": agent_id, "name": spec["name"], "cid": cid})

    return {"created": created, "skipped": skipped, "total_seeded": len(created)}

