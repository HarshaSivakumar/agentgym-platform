# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
Microsoft Azure AI Foundry → Agntcy Directory sync engine.

Responsibilities
----------------
1. Connect to Azure AI Foundry using `azure-ai-projects` SDK.
2. Fetch all agents visible to the configured project endpoint, extracting full
   `AgentDetails` / `AgentVersionDetails` / `AgentDefinition` metadata
   (model, instructions, tools, Foundry skills, version, state, kind,
   temperature, top_p, metadata, endpoint, agent_card, raw payload, etc.).
3. Convert each Foundry agent into an OASF-compatible `core_v1.Record`.
4. Push new and modified records to the agntcy Directory store and remove stale
   CIDs when an agent is modified.
5. Reconcile deletions: unpublish + delete Directory records and remove ledger
   entries for agents deleted in Microsoft Foundry.
6. Optionally publish pushed CIDs to the routing layer.
7. Provide throttled on-demand direct-sync (`ensure_foundry_synced`) so queries
   against the application stay directly aligned with Microsoft Foundry.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from agntcy.dir_sdk.client import Client
from agntcy.dir_sdk.models import core_v1, routing_v1

from app.storage import (
    clear_ledger_entries,
    delete_ledger_entry,
    get_all_ledger_entries,
    record_foundry_audit_event,
    save_ledger_entry,
)

logger = logging.getLogger(__name__)

_SYNC_LOCK = threading.Lock()
_LAST_SYNC_MONOTONIC: float = 0.0
_LAST_SYNC_AT: str | None = None


# =========================================================================== #
# Serialization & Extraction: Foundry AgentDetails → Normalized Dict
# =========================================================================== #

def _attr_or_key(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _to_json_safe(val: Any) -> Any:
    """Recursively convert Azure SDK models, datetimes, and enums to JSON-safe primitives."""
    if val is None or isinstance(val, (bool, int, float, str)):
        return val
    if isinstance(val, Enum):
        return val.value
    if isinstance(val, datetime):
        dt = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    if hasattr(val, "as_dict") and callable(val.as_dict):
        try:
            return _to_json_safe(val.as_dict())
        except Exception:
            pass
    if isinstance(val, dict):
        return {str(k): _to_json_safe(v) for k, v in val.items()}
    if isinstance(val, (list, tuple, set)):
        return [_to_json_safe(item) for item in val]
    if hasattr(val, "__dict__"):
        return {
            str(k): _to_json_safe(v)
            for k, v in vars(val).items()
            if not str(k).startswith("_")
        }
    return str(val)


def _format_created_at(raw_created_at: Any) -> tuple[str, int | None]:
    """Return (iso_string, epoch_seconds_or_none) from datetime, int, float, or ISO str."""
    if isinstance(raw_created_at, datetime):
        dt = raw_created_at if raw_created_at.tzinfo else raw_created_at.replace(tzinfo=timezone.utc)
        return dt.isoformat(), int(dt.timestamp())
    if isinstance(raw_created_at, (int, float)):
        dt = datetime.fromtimestamp(raw_created_at, tz=timezone.utc)
        return dt.isoformat(), int(raw_created_at)
    if isinstance(raw_created_at, str) and raw_created_at:
        try:
            dt = datetime.fromisoformat(raw_created_at.replace("Z", "+00:00"))
            return dt.isoformat(), int(dt.timestamp())
        except Exception:
            return raw_created_at, None
    return datetime.now(tz=timezone.utc).isoformat(), None


def _extract_tool_descriptor(tool: Any) -> tuple[str, dict[str, Any]]:
    """
    Extract a normalized (tool_label, descriptor_dict) from a Foundry tool/skill
    object so additions, removals, or renames always change the record hash.
    """
    if isinstance(tool, str):
        return tool, {"type": tool}

    serialized = _to_json_safe(tool)
    if not isinstance(serialized, dict):
        return str(serialized), {"type": str(serialized)}

    tool_type = str(serialized.get("type") or "unknown")
    descriptor: dict[str, Any] = dict(serialized)
    descriptor["type"] = tool_type

    fn = serialized.get("function")
    fn_name = fn.get("name") if isinstance(fn, dict) else None
    tool_name = (
        serialized.get("name")
        or serialized.get("skill_name")
        or serialized.get("skill_id")
        or serialized.get("server_label")
        or fn_name
    )
    label = f"{tool_type}:{tool_name}" if tool_name else tool_type
    return label, descriptor


def extract_foundry_agent_details(agent: Any) -> dict[str, Any]:
    """
    Extract all available fields from an Azure AI Foundry `AgentDetails` object
    (azure-ai-projects >= 2.x nested `versions.latest.definition` structure) as
    well as legacy/mock flat agent objects.
    """
    versions_obj = _attr_or_key(agent, "versions")
    latest = _attr_or_key(versions_obj, "latest")
    definition = _attr_or_key(latest, "definition")

    agent_id = str(_attr_or_key(agent, "id", "") or _attr_or_key(latest, "id", ""))
    name = str(
        _attr_or_key(agent, "name")
        or _attr_or_key(latest, "name")
        or agent_id
    )
    version = str(
        _attr_or_key(latest, "version")
        or _attr_or_key(agent, "version")
        or "v1.0.0"
    )
    description = (
        _attr_or_key(latest, "description")
        or _attr_or_key(agent, "description")
        or ""
    )
    raw_created_at = (
        _attr_or_key(latest, "created_at")
        or _attr_or_key(agent, "created_at")
    )
    created_at_iso, created_at_epoch = _format_created_at(raw_created_at)

    metadata = _to_json_safe(
        _attr_or_key(latest, "metadata")
        or _attr_or_key(agent, "metadata")
        or {}
    )
    if not isinstance(metadata, dict):
        metadata = {}

    kind = _to_json_safe(_attr_or_key(definition, "kind") or _attr_or_key(agent, "kind"))
    model = (
        _attr_or_key(definition, "model")
        or _attr_or_key(agent, "model")
        or (f"{kind}-agent" if kind and kind != "prompt" else "unknown")
    )
    instructions = (
        _attr_or_key(definition, "instructions")
        or _attr_or_key(agent, "instructions")
        or ""
    )
    temperature = _attr_or_key(definition, "temperature")
    if temperature is None:
        temperature = _attr_or_key(agent, "temperature")
    top_p = _attr_or_key(definition, "top_p")
    if top_p is None:
        top_p = _attr_or_key(agent, "top_p")

    tool_choice = _to_json_safe(
        _attr_or_key(definition, "tool_choice")
        or _attr_or_key(agent, "tool_choice")
    )
    reasoning = _to_json_safe(_attr_or_key(definition, "reasoning"))
    harness = _to_json_safe(_attr_or_key(definition, "harness"))
    text_options = _to_json_safe(_attr_or_key(definition, "text"))
    structured_inputs = _to_json_safe(_attr_or_key(definition, "structured_inputs"))
    rai_config = _to_json_safe(_attr_or_key(definition, "rai_config"))

    # Hosted / Workflow / External definition fields
    cpu = _attr_or_key(definition, "cpu")
    memory = _attr_or_key(definition, "memory")
    workflow = _attr_or_key(definition, "workflow")
    otel_agent_id = _attr_or_key(definition, "otel_agent_id")

    # Tools & Foundry Skills (from definition or legacy top-level)
    tools_raw = list(
        _attr_or_key(definition, "tools")
        or _attr_or_key(agent, "tools")
        or []
    )
    skills_raw = list(
        _attr_or_key(definition, "skills")
        or _attr_or_key(agent, "skills")
        or []
    )

    tool_labels: list[str] = []
    tool_descriptors: list[dict[str, Any]] = []
    for t in tools_raw:
        label, desc = _extract_tool_descriptor(t)
        tool_labels.append(label)
        tool_descriptors.append(desc)

    foundry_skills: list[dict[str, Any]] = []
    foundry_skill_labels: list[str] = []
    for sk in skills_raw:
        sk_data = _to_json_safe(sk)
        if isinstance(sk_data, dict):
            sk_name = str(sk_data.get("name") or sk_data.get("skill_name") or "unknown")
            sk_ver = sk_data.get("version")
            foundry_skills.append({"name": sk_name, "version": sk_ver, **sk_data})
            foundry_skill_labels.append(f"{sk_name}@{sk_ver}" if sk_ver else sk_name)
        else:
            foundry_skills.append({"name": str(sk_data)})
            foundry_skill_labels.append(str(sk_data))

    agent_card = _to_json_safe(_attr_or_key(agent, "agent_card"))
    if isinstance(agent_card, dict):
        if not description and agent_card.get("description"):
            description = str(agent_card["description"])
        for card_sk in agent_card.get("skills") or []:
            if isinstance(card_sk, dict):
                c_name = str(card_sk.get("name") or card_sk.get("id") or "card-skill")
                if c_name not in foundry_skill_labels:
                    foundry_skill_labels.append(c_name)
                    foundry_skills.append({"name": c_name, "source": "agent_card", **card_sk})

    state = _to_json_safe(_attr_or_key(agent, "state"))
    configuration_state = _to_json_safe(_attr_or_key(agent, "configuration_state"))
    state_source = _to_json_safe(_attr_or_key(agent, "state_source"))
    version_status = _to_json_safe(_attr_or_key(latest, "status"))
    draft = _attr_or_key(latest, "draft")
    agent_guid = _attr_or_key(latest, "agent_guid")
    digital_worker_type = _to_json_safe(_attr_or_key(agent, "digital_worker_type"))
    agent_endpoint = _to_json_safe(_attr_or_key(agent, "agent_endpoint"))
    instance_identity = _to_json_safe(_attr_or_key(agent, "instance_identity"))
    blueprint = _to_json_safe(_attr_or_key(agent, "blueprint"))
    blueprint_reference = _to_json_safe(_attr_or_key(agent, "blueprint_reference"))
    raw_details = _to_json_safe(agent)

    return {
        "id": agent_id,
        "name": name,
        "version": version,
        "kind": kind,
        "model": str(model),
        "description": str(description),
        "instructions": str(instructions),
        "tools": tool_labels,
        "tool_descriptors": tool_descriptors,
        "foundry_skills": foundry_skills,
        "foundry_skill_labels": foundry_skill_labels,
        "metadata": metadata,
        "temperature": temperature,
        "top_p": top_p,
        "tool_choice": tool_choice,
        "reasoning": reasoning,
        "harness": harness,
        "text_options": text_options,
        "structured_inputs": structured_inputs,
        "rai_config": rai_config,
        "cpu": cpu,
        "memory": memory,
        "workflow": workflow,
        "otel_agent_id": otel_agent_id,
        "state": state,
        "configuration_state": configuration_state,
        "state_source": state_source,
        "status": version_status,
        "draft": draft,
        "agent_guid": agent_guid,
        "digital_worker_type": digital_worker_type,
        "agent_endpoint": agent_endpoint,
        "agent_card": agent_card,
        "instance_identity": instance_identity,
        "blueprint": blueprint,
        "blueprint_reference": blueprint_reference,
        "created_at": created_at_epoch,
        "created_at_iso": created_at_iso,
        "raw_details": raw_details,
    }


# =========================================================================== #
# Conversion: Foundry agent → OASF Record
# =========================================================================== #

def _foundry_agent_to_oasf(agent: Any, project_endpoint: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """
    Map an Azure AI Foundry agent object to (oasf_record_dict, extracted_details_dict).
    """
    details = extract_foundry_agent_details(agent)
    agent_id = details["id"]
    name = details["name"]
    model = details["model"]
    description = details["description"]
    instructions = details["instructions"]
    version = details["version"]

    # Map Foundry tools and skills to OASF skills
    skills: list[dict[str, Any]] = []
    for desc in details["tool_descriptors"]:
        tool_type = desc.get("type", "unknown")
        fn = desc.get("function")
        fn_name = fn.get("name") if isinstance(fn, dict) else None
        tool_name = (
            desc.get("name")
            or desc.get("skill_name")
            or desc.get("skill_id")
            or desc.get("server_label")
            or fn_name
        )

        if tool_type == "code_interpreter":
            skills.append({"name": "reasoning_planning/code_generation/code_execution", "id": 20101})
        elif tool_type == "file_search":
            skills.append({"name": "data_analysis/document_analysis/information_extraction", "id": 40201})
        elif tool_type == "bing_grounding":
            skills.append({"name": "knowledge_information/web_search/real_time_search", "id": 50101})
        elif tool_type == "function":
            skill_name = (
                f"reasoning_planning/task_planning/function_calling/{tool_name}"
                if tool_name
                else "reasoning_planning/task_planning/function_calling"
            )
            skills.append({"name": skill_name, "id": 15201})
        elif tool_type in ("skill", "agent_skill"):
            skills.append({"name": f"skill/{tool_name or 'custom'}", "id": 0})
        else:
            suffix = f"{tool_type}/{tool_name}" if tool_name else tool_type
            skills.append({"name": f"custom/{suffix}", "id": 0})

    for sk_label in details["foundry_skill_labels"]:
        skills.append({"name": f"skill/{sk_label}", "id": 0})

    if not skills:
        skills.append({"name": "language_processing/language_generation/text_completion", "id": 10301})

    agent_url = f"{project_endpoint.rstrip('/')}/agents/{agent_id}"
    locators: list[dict[str, Any]] = [
        {
            "type": "azure_ai_foundry",
            "urls": [agent_url],
        }
    ]
    if isinstance(details["agent_endpoint"], dict) and details["agent_endpoint"].get("url"):
        locators.append({
            "type": "agent_endpoint",
            "urls": [str(details["agent_endpoint"]["url"])],
        })

    annotations: dict[str, Any] = {
        "source": "azure_ai_foundry",
        "foundry_agent_id": agent_id,
        "foundry_model": model,
        "foundry_project_endpoint": project_endpoint,
    }
    if details["kind"]:
        annotations["foundry_kind"] = str(details["kind"])
    if details["state"]:
        annotations["foundry_state"] = str(details["state"])
    if details["status"]:
        annotations["foundry_status"] = str(details["status"])
    for k, v in details["metadata"].items():
        annotations[f"foundry_meta_{k}"] = str(v)

    record = {
        "name": name,
        "version": version,
        "schema_version": "1.1.0",
        "description": description or f"Azure AI Foundry agent: {name}",
        "authors": ["Microsoft Azure AI Foundry"],
        "created_at": details["created_at_iso"],
        "skills": skills,
        "locators": locators,
        "domains": [{"name": "technology/ai_agents", "id": 104}],
        "annotations": annotations,
        "modules": [
            {
                "name": "integration/azure_ai_foundry",
                "id": 300,
                "data": {
                    "agent_id": agent_id,
                    "agent_guid": details["agent_guid"],
                    "kind": details["kind"],
                    "version": version,
                    "state": details["state"],
                    "configuration_state": details["configuration_state"],
                    "status": details["status"],
                    "draft": details["draft"],
                    "model": model,
                    "temperature": details["temperature"],
                    "top_p": details["top_p"],
                    "instructions": instructions,
                    "instructions_preview": (instructions[:256] + "…") if len(instructions) > 256 else instructions,
                    "tools": details["tools"],
                    "tool_descriptors": details["tool_descriptors"],
                    "foundry_skills": details["foundry_skills"],
                    "metadata": details["metadata"],
                    "agent_endpoint": details["agent_endpoint"],
                    "agent_card": details["agent_card"],
                    "cpu": details["cpu"],
                    "memory": details["memory"],
                    "workflow": details["workflow"],
                    "otel_agent_id": details["otel_agent_id"],
                },
            }
        ],
    }
    return record, details


def _record_hash(record_data: dict[str, Any]) -> str:
    """Stable SHA-256 of the record dict for change detection."""
    canonical = json.dumps(record_data, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _compute_agent_diff(
    existing: dict[str, Any],
    details: dict[str, Any],
    new_cid: str,
) -> tuple[dict[str, Any], str]:
    """
    Compute structured field-by-field before/after differences and added/removed
    tools & Foundry skills between a previous ledger entry and new Foundry details.
    """
    field_changes: dict[str, dict[str, Any]] = {}
    summary_parts: list[str] = []

    compare_fields = (
        "name",
        "version",
        "kind",
        "model",
        "state",
        "configuration_state",
        "status",
        "description",
        "instructions",
        "temperature",
        "top_p",
        "metadata",
        "agent_endpoint",
        "agent_card",
    )
    for field in compare_fields:
        before_val = existing.get(field)
        after_val = details.get(field)
        if field == "description" and not after_val:
            after_val = f"Azure AI Foundry agent: {details['name']}"
        if before_val != after_val:
            field_changes[field] = {"before": before_val, "after": after_val}
            if field in ("model", "version", "state", "kind"):
                summary_parts.append(f"{field}: {before_val} → {after_val}")
            else:
                summary_parts.append(f"{field} updated")

    old_tools = list(existing.get("tools") or [])
    new_tools = list(details.get("tools") or [])
    tools_added = [t for t in new_tools if t not in old_tools]
    tools_removed = [t for t in old_tools if t not in new_tools]
    if tools_added:
        summary_parts.append(f"+{len(tools_added)} tool(s): {', '.join(tools_added)}")
    if tools_removed:
        summary_parts.append(f"-{len(tools_removed)} tool(s): {', '.join(tools_removed)}")

    def _skill_labels(raw_list: list[Any]) -> list[str]:
        labels: list[str] = []
        for sk in raw_list or []:
            if isinstance(sk, dict):
                nm = str(sk.get("name") or "skill")
                ver = sk.get("version")
                labels.append(f"{nm}@{ver}" if ver else nm)
            else:
                labels.append(str(sk))
        return labels

    old_skills = _skill_labels(existing.get("foundry_skills") or [])
    new_skills = list(details.get("foundry_skill_labels") or [])
    skills_added = [s for s in new_skills if s not in old_skills]
    skills_removed = [s for s in old_skills if s not in new_skills]
    if skills_added:
        summary_parts.append(f"+{len(skills_added)} skill(s): {', '.join(skills_added)}")
    if skills_removed:
        summary_parts.append(f"-{len(skills_removed)} skill(s): {', '.join(skills_removed)}")

    old_cid = existing.get("cid")
    if old_cid != new_cid:
        field_changes["cid"] = {"before": old_cid, "after": new_cid}

    changes = {
        "field_changes": field_changes,
        "tools_added": tools_added,
        "tools_removed": tools_removed,
        "skills_added": skills_added,
        "skills_removed": skills_removed,
    }
    summary_text = "; ".join(summary_parts) if summary_parts else "Agent record refreshed"
    return changes, summary_text


def _unpublish_and_delete_cids(dir_client: Client, cids: list[str]) -> list[str]:
    """
    Remove stale or deleted CIDs from routing and Directory store.
    Returns a list of non-fatal error strings, if any.
    """
    errors: list[str] = []
    valid_cids = [c for c in cids if c]
    if not valid_cids:
        return errors

    refs = [core_v1.RecordRef(cid=cid) for cid in valid_cids]

    try:
        dir_client.unpublish(
            routing_v1.UnpublishRequest(record_refs=routing_v1.RecordRefs(refs=refs))
        )
    except Exception as exc:
        logger.debug("Unpublish for CIDs %s skipped/failed: %s", valid_cids, exc)

    try:
        dir_client.delete(refs)
        logger.info("Deleted %d stale/removed CID(s) from Directory store.", len(valid_cids))
    except Exception as exc:
        msg = f"Failed to delete CID(s) {valid_cids} from Directory store: {exc}"
        logger.warning(msg)
        errors.append(msg)

    return errors


# =========================================================================== #
# Core sync & reconciliation logic
# =========================================================================== #

def reconcile_foundry_agents(
    dir_client: Client,
    project_endpoint: str,
    agents: list[Any],
    *,
    publish_to_routing: bool = True,
    force: bool = False,
    trigger: str = "manual",
) -> dict[str, Any]:
    """
    Reconcile an already-fetched list of Foundry agents against the Directory
    store and sync ledger (handles creations, modifications, and deletions).
    """
    global _LAST_SYNC_MONOTONIC, _LAST_SYNC_AT

    t0 = time.perf_counter()
    now_iso = datetime.now(tz=timezone.utc).isoformat()
    summary: dict[str, Any] = {
        "total_fetched": len(agents),
        "pushed": 0,
        "created": 0,
        "updated": 0,
        "deleted": 0,
        "skipped_unchanged": 0,
        "errors": [],
        "cids": [],
        "deleted_cids": [],
        "deleted_agent_ids": [],
        "synced_at": now_iso,
    }

    with _SYNC_LOCK:
        existing_ledger = get_all_ledger_entries()
        live_agent_ids: set[str] = set()
        new_refs: list[core_v1.RecordRef] = []
        stale_cids_to_remove: list[str] = []

        # 1. Process creations and modifications
        for agent in agents:
            agent_id = str(_attr_or_key(agent, "id", ""))
            live_agent_ids.add(agent_id)
            try:
                record_data, details = _foundry_agent_to_oasf(agent, project_endpoint)
                current_hash = _record_hash(record_data)

                existing = existing_ledger.get(agent_id)
                if not force and existing and existing.get("hash") == current_hash:
                    summary["skipped_unchanged"] += 1
                    logger.debug("Agent %s unchanged — skipping.", agent_id)
                    continue

                # Push updated/new record to Directory store
                record = core_v1.Record(data=record_data)
                refs = dir_client.push([record])
                cid = refs[0].cid

                old_cid = existing.get("cid") if existing else None
                if old_cid and old_cid != cid:
                    stale_cids_to_remove.append(old_cid)

                skill_names = [s.get("name", "") for s in record_data.get("skills", []) if s.get("name")]

                save_ledger_entry(
                    agent_id,
                    {
                        "cid": cid,
                        "hash": current_hash,
                        "synced_at": now_iso,
                        "name": details["name"],
                        "version": details["version"],
                        "kind": details["kind"],
                        "state": details["state"],
                        "configuration_state": details["configuration_state"],
                        "status": details["status"],
                        "draft": details["draft"],
                        "agent_guid": details["agent_guid"],
                        "description": record_data["description"],
                        "instructions": details["instructions"],
                        "model": details["model"],
                        "temperature": details["temperature"],
                        "top_p": details["top_p"],
                        "tool_choice": details["tool_choice"],
                        "reasoning": details["reasoning"],
                        "harness": details["harness"],
                        "skills": skill_names,
                        "tools": details["tools"],
                        "tool_descriptors": details["tool_descriptors"],
                        "foundry_skills": details["foundry_skills"],
                        "metadata": details["metadata"],
                        "agent_endpoint": details["agent_endpoint"],
                        "agent_card": details["agent_card"],
                        "cpu": details["cpu"],
                        "memory": details["memory"],
                        "workflow": details["workflow"],
                        "otel_agent_id": details["otel_agent_id"],
                        "created_at": details["created_at_iso"],
                        "authors": record_data["authors"],
                        "locators": [
                            url
                            for loc in record_data.get("locators", [])
                            for url in loc.get("urls", [])
                        ],
                        "raw_details": details["raw_details"],
                    },
                )

                new_refs.append(refs[0])
                summary["pushed"] += 1
                if existing:
                    summary["updated"] += 1
                    diff_changes, diff_summary = _compute_agent_diff(existing, details, cid)
                    record_foundry_audit_event(
                        {
                            "action": "AGENT_MODIFIED",
                            "trigger": trigger,
                            "status": "success",
                            "agent_id": agent_id,
                            "agent_name": details["name"],
                            "cid": cid,
                            "previous_cid": old_cid,
                            "summary": f"Modified '{details['name']}': {diff_summary}",
                            "changes": diff_changes,
                            "details": {
                                "version": details["version"],
                                "model": details["model"],
                                "kind": details["kind"],
                            },
                        }
                    )
                    logger.info("Updated agent '%s' (%s) → new CID %s", record_data["name"], agent_id, cid)
                else:
                    summary["created"] += 1
                    record_foundry_audit_event(
                        {
                            "action": "AGENT_CREATED",
                            "trigger": trigger,
                            "status": "success",
                            "agent_id": agent_id,
                            "agent_name": details["name"],
                            "cid": cid,
                            "summary": (
                                f"Synced new agent '{details['name']}' "
                                f"(model={details['model']}, {len(details['tools'])} tool(s), "
                                f"{len(details['foundry_skill_labels'])} skill(s))"
                            ),
                            "changes": {
                                "tools_added": details["tools"],
                                "skills_added": details["foundry_skill_labels"],
                                "field_changes": {
                                    "model": {"before": None, "after": details["model"]},
                                    "version": {"before": None, "after": details["version"]},
                                    "kind": {"before": None, "after": details["kind"]},
                                    "state": {"before": None, "after": details["state"]},
                                },
                            },
                            "details": {
                                "version": details["version"],
                                "model": details["model"],
                                "kind": details["kind"],
                            },
                        }
                    )
                    logger.info("Synced new agent '%s' (%s) → CID %s", record_data["name"], agent_id, cid)
                summary["cids"].append(cid)

            except Exception as exc:
                msg = f"Error syncing agent {agent_id}: {exc}"
                logger.error(msg)
                summary["errors"].append(msg)
                record_foundry_audit_event(
                    {
                        "action": "SYNC_FAILED",
                        "trigger": trigger,
                        "status": "error",
                        "agent_id": agent_id,
                        "summary": msg,
                        "details": {"error": str(exc)},
                    }
                )

        # 2. Remove stale CIDs from modified agents
        if stale_cids_to_remove:
            summary["errors"].extend(_unpublish_and_delete_cids(dir_client, stale_cids_to_remove))

        # 3. Process deletions (present in ledger, missing in Foundry)
        deleted_agent_ids = [aid for aid in existing_ledger if aid not in live_agent_ids]
        for deleted_id in deleted_agent_ids:
            old_entry = existing_ledger.get(deleted_id, {})
            old_cid = old_entry.get("cid")
            try:
                if old_cid:
                    errs = _unpublish_and_delete_cids(dir_client, [old_cid])
                    summary["errors"].extend(errs)
                    summary["deleted_cids"].append(old_cid)
                delete_ledger_entry(deleted_id)
                summary["deleted"] += 1
                summary["deleted_agent_ids"].append(deleted_id)
                record_foundry_audit_event(
                    {
                        "action": "AGENT_DELETED",
                        "trigger": trigger,
                        "status": "success",
                        "agent_id": deleted_id,
                        "agent_name": old_entry.get("name", deleted_id),
                        "previous_cid": old_cid,
                        "summary": f"Deleted agent '{old_entry.get('name', deleted_id)}' (removed from Microsoft Foundry)",
                        "changes": {
                            "tools_removed": list(old_entry.get("tools") or []),
                            "field_changes": {
                                "cid": {"before": old_cid, "after": None},
                                "model": {"before": old_entry.get("model"), "after": None},
                            },
                        },
                        "details": {
                            "version": old_entry.get("version"),
                            "model": old_entry.get("model"),
                        },
                    }
                )
                logger.info(
                    "Deleted Foundry agent '%s' (%s) from Directory (CID %s).",
                    old_entry.get("name", deleted_id),
                    deleted_id,
                    old_cid or "none",
                )
            except Exception as exc:
                msg = f"Error deleting removed agent {deleted_id}: {exc}"
                logger.error(msg)
                summary["errors"].append(msg)

        # 4. Publish newly pushed CIDs to routing layer
        if publish_to_routing and new_refs:
            try:
                record_refs = routing_v1.RecordRefs(refs=new_refs)
                dir_client.publish(routing_v1.PublishRequest(record_refs=record_refs))
                logger.info("Published %d CIDs to routing layer.", len(new_refs))
            except Exception as exc:
                msg = f"Failed to publish to routing layer: {exc}"
                logger.warning(msg)
                summary["errors"].append(msg)

        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        has_mutations = (
            summary["created"] > 0
            or summary["updated"] > 0
            or summary["deleted"] > 0
            or len(summary["errors"]) > 0
        )
        if trigger in ("manual", "webhook") or has_mutations:
            record_foundry_audit_event(
                {
                    "action": "SYNC_FAILED" if (summary["errors"] and summary["pushed"] == 0 and summary["deleted"] == 0) else "SYNC_RUN",
                    "trigger": trigger,
                    "status": "warning" if summary["errors"] else "success",
                    "summary": (
                        f"Sync ({trigger}): fetched={summary['total_fetched']}, "
                        f"created={summary['created']}, updated={summary['updated']}, "
                        f"deleted={summary['deleted']}, unchanged={summary['skipped_unchanged']}"
                    ),
                    "details": {
                        "duration_ms": duration_ms,
                        "total_fetched": summary["total_fetched"],
                        "created": summary["created"],
                        "updated": summary["updated"],
                        "deleted": summary["deleted"],
                        "skipped_unchanged": summary["skipped_unchanged"],
                        "errors": summary["errors"],
                    },
                }
            )

        _LAST_SYNC_MONOTONIC = time.monotonic()
        _LAST_SYNC_AT = now_iso

    return summary


def sync_foundry_agents(
    dir_client: Client,
    project_endpoint: str,
    azure_credential,
    *,
    publish_to_routing: bool = True,
    force: bool = False,
    trigger: str = "manual",
) -> dict[str, Any]:
    """
    Pull all agents from Azure AI Foundry and reconcile creations,
    modifications, and deletions against the Directory store and ledger.
    """
    from azure.ai.projects import AIProjectClient  # lazy import

    now_iso = datetime.now(tz=timezone.utc).isoformat()
    try:
        foundry = AIProjectClient(
            endpoint=project_endpoint,
            credential=azure_credential,
        )
        agents = list(foundry.agents.list())
    except Exception as exc:
        msg = f"Failed to connect to Azure AI Foundry: {exc}"
        logger.error(msg)
        record_foundry_audit_event(
            {
                "action": "SYNC_FAILED",
                "trigger": trigger,
                "status": "error",
                "summary": msg,
                "details": {"error": str(exc)},
            }
        )
        return {
            "total_fetched": 0,
            "pushed": 0,
            "created": 0,
            "updated": 0,
            "deleted": 0,
            "skipped_unchanged": 0,
            "errors": [msg],
            "cids": [],
            "deleted_cids": [],
            "deleted_agent_ids": [],
            "synced_at": now_iso,
        }

    logger.info("Fetched %d agents from Azure AI Foundry.", len(agents))
    return reconcile_foundry_agents(
        dir_client,
        project_endpoint,
        agents,
        publish_to_routing=publish_to_routing,
        force=force,
        trigger=trigger,
    )


def ensure_foundry_synced(
    app_state: Any,
    *,
    max_age_seconds: int | None = None,
) -> dict[str, Any] | None:
    """
    Throttled direct-sync helper used on read/search/routing requests so the
    application stays directly synchronized with Microsoft Foundry.
    Returns the sync summary if a sync executed, or None if skipped/throttled.
    """
    from app.config import get_settings

    settings = get_settings()
    if not settings.foundry_direct_sync_enabled:
        return None

    dir_client = getattr(app_state, "dir_client", None)
    project_endpoint = getattr(app_state, "foundry_project_endpoint", None)
    azure_credential = getattr(app_state, "azure_credential", None)
    if not dir_client or not project_endpoint or not azure_credential:
        return None

    ttl = settings.foundry_direct_sync_ttl_seconds if max_age_seconds is None else max_age_seconds
    if ttl > 0 and _LAST_SYNC_MONOTONIC > 0 and (time.monotonic() - _LAST_SYNC_MONOTONIC) < ttl:
        return None

    publish = getattr(app_state, "foundry_publish_to_routing", settings.foundry_publish_to_routing)
    return sync_foundry_agents(
        dir_client,
        project_endpoint,
        azure_credential,
        publish_to_routing=publish,
        trigger="direct_sync",
    )


def get_last_sync_at() -> str | None:
    """Return ISO timestamp of the most recent completed Foundry sync."""
    return _LAST_SYNC_AT


def get_sync_ledger() -> dict[str, dict[str, Any]]:
    """Return a snapshot of the current sync ledger from persistent store or in-memory."""
    return get_all_ledger_entries()


def clear_sync_ledger() -> None:
    """Clear the sync ledger (forces a full re-sync on next run)."""
    global _LAST_SYNC_MONOTONIC
    clear_ledger_entries()
    _LAST_SYNC_MONOTONIC = 0.0
