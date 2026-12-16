from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from .pack import EnvironmentPack, ScenarioTask, ToolResult, ToolSpec, TraceStep


@dataclass(frozen=True)
class ParsedAction:
    """Normalized agent action parsed from a raw step payload."""

    kind: Literal["tool_call", "final_answer", "error"]
    tool_name: str = ""
    arguments: dict[str, Any] | None = None
    content: str = ""
    error: str = ""


def parse_action(raw_action: str) -> ParsedAction:
    """Parse a JSON tool_call/final_answer payload or plain-text final answer."""
    if not isinstance(raw_action, str) or not raw_action.strip():
        raise ValueError("Agent action must be a non-empty string")

    stripped = raw_action.strip()
    if not stripped.startswith("{"):
        return ParsedAction(kind="final_answer", content=raw_action)

    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError as exc:
        return ParsedAction(kind="error", error=f"Malformed JSON action: {exc.msg}")

    if not isinstance(payload, dict):
        return ParsedAction(kind="error", error="JSON action must be an object")

    action_type = payload.get("type")
    if action_type == "tool_call":
        name = payload.get("name")
        arguments = payload.get("arguments", {})
        if not isinstance(name, str) or not name.strip():
            return ParsedAction(kind="error", error="tool_call requires a non-empty string 'name'")
        if not isinstance(arguments, dict):
            return ParsedAction(kind="error", error="tool_call 'arguments' must be an object")
        return ParsedAction(kind="tool_call", tool_name=name.strip(), arguments=arguments)

    if action_type == "final_answer":
        content = payload.get("content")
        if not isinstance(content, str) or not content.strip():
            return ParsedAction(kind="error", error="final_answer requires a non-empty string 'content'")
        return ParsedAction(kind="final_answer", content=content)

    return ParsedAction(
        kind="error",
        error="JSON action 'type' must be 'tool_call' or 'final_answer'",
    )


def _matches_json_type(value: Any, expected_type: str) -> bool:
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "null":
        return value is None
    return True


def validate_tool_call(
    tool: ToolSpec,
    arguments: dict[str, Any],
    task: ScenarioTask,
) -> str | None:
    """Return an error string if permissions or argument schema checks fail, else None."""
    if task.allowed_access == "read" and tool.access == "write":
        return f"Permission denied: tool '{tool.name}' requires write access, but task is read-only"

    schema = tool.parameters
    properties = schema.get("properties", {})
    required = schema.get("required", ())

    for field_name in required:
        if field_name not in arguments:
            return f"Missing required argument '{field_name}' for tool '{tool.name}'"

    if schema.get("additionalProperties") is False:
        unknown_keys = sorted(set(arguments) - set(properties))
        if unknown_keys:
            return f"Unexpected arguments for tool '{tool.name}': {', '.join(unknown_keys)}"

    for arg_name, arg_value in arguments.items():
        prop_schema = properties.get(arg_name)
        if not isinstance(prop_schema, dict):
            continue
        expected_type = prop_schema.get("type")
        if isinstance(expected_type, str) and not _matches_json_type(arg_value, expected_type):
            return f"Argument '{arg_name}' for tool '{tool.name}' must be of type '{expected_type}'"
        allowed_values = prop_schema.get("enum")
        if isinstance(allowed_values, list) and arg_value not in allowed_values:
            return f"Argument '{arg_name}' for tool '{tool.name}' must be one of {allowed_values}"

    return None


def execute_tool_step(
    pack: EnvironmentPack,
    task: ScenarioTask,
    state: dict[str, Any],
    turn: int,
    name: str,
    arguments: dict[str, Any],
) -> TraceStep:
    """Validate permissions/schema and route one tool call to the active EnvironmentPack."""
    tools_by_name = {tool.name: tool for tool in pack.tools(task)}
    tool = tools_by_name.get(name)
    if tool is None:
        result = ToolResult(ok=False, error=f"Unknown tool: {name}")
        return TraceStep(
            turn=turn,
            kind="tool_call",
            tool_name=name,
            arguments=arguments,
            result=result,
        )

    validation_error = validate_tool_call(tool, arguments, task)
    if validation_error is not None:
        result = ToolResult(ok=False, error=validation_error)
        return TraceStep(
            turn=turn,
            kind="tool_call",
            tool_name=name,
            arguments=arguments,
            result=result,
        )

    result = pack.call_tool(state, name, arguments)
    return TraceStep(
        turn=turn,
        kind="tool_call",
        tool_name=name,
        arguments=arguments,
        result=result,
    )
