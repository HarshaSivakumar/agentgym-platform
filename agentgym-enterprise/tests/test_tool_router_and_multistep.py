from __future__ import annotations

import json
import unittest
from typing import Any, Sequence

from fastapi.testclient import TestClient

from agentgym_enterprise.environment import GenericGymEnvironment
from agentgym_enterprise.pack import (
    CheckResult,
    GradeReport,
    PackRegistry,
    ScenarioTask,
    ToolResult,
    ToolSpec,
    TraceStep,
    weighted_grade,
)
from agentgym_enterprise.server import create_app


class _MultiStepDummyPack:
    """Minimal domain-agnostic pack used strictly to verify multi-step routing & guards."""

    pack_id = "multi-dummy"
    description = "Multi-step engine verification pack"

    def tasks(self) -> tuple[ScenarioTask, ...]:
        return (
            ScenarioTask(
                task_id="read-only-task",
                prompt="Look up item A1 and summarize.",
                split="train",
                max_turns=4,
                allowed_access="read",
            ),
            ScenarioTask(
                task_id="read-write-task",
                prompt="Look up item A1 and update status.",
                split="validation",
                max_turns=4,
                allowed_access="read_write",
            ),
            ScenarioTask(
                task_id="two-turn-cap",
                prompt="Limited turns",
                split="final_test",
                max_turns=2,
                allowed_access="read",
            ),
        )

    def tools(self, task: ScenarioTask) -> tuple[ToolSpec, ...]:
        return (
            ToolSpec(
                name="lookup_item",
                description="Read an item by id and optional count",
                access="read",
                parameters={
                    "type": "object",
                    "properties": {
                        "item_id": {"type": "string"},
                        "limit": {"type": "integer"},
                        "mode": {"type": "string", "enum": ["fast", "full"]},
                    },
                    "required": ["item_id"],
                    "additionalProperties": False,
                },
            ),
            ToolSpec(
                name="update_item",
                description="Mutate an item",
                access="write",
                parameters={
                    "type": "object",
                    "properties": {"item_id": {"type": "string"}},
                    "required": ["item_id"],
                    "additionalProperties": False,
                },
            ),
        )

    def reset(self, task: ScenarioTask) -> dict[str, Any]:
        return {"called": [], "mutated": False}

    def call_tool(
        self, state: dict[str, Any], name: str, arguments: dict[str, Any]
    ) -> ToolResult:
        state["called"].append(name)
        if name == "update_item":
            state["mutated"] = True
            return ToolResult(ok=True, data={"updated": arguments["item_id"]})
        return ToolResult(ok=True, data={"item_id": arguments["item_id"], "status": "ok"})

    def grade(
        self,
        task: ScenarioTask,
        state: dict[str, Any],
        trace: Sequence[TraceStep],
        final_answer: str,
    ) -> GradeReport:
        called_lookup = "lookup_item" in state["called"]
        has_answer = bool(final_answer.strip())
        return weighted_grade(
            [
                CheckResult(name="called lookup", passed=called_lookup),
                CheckResult(name="provided final answer", passed=has_answer),
            ],
            details={"mutated": state["mutated"], "turns": len(trace)},
        )


class MultiStepAndRouterTests(unittest.TestCase):
    def test_multi_step_tool_calls_then_final_answer(self) -> None:
        env = GenericGymEnvironment(_MultiStepDummyPack())
        initial = env.reset(0)
        self.assertEqual(len(initial["tools"]), 2)
        self.assertEqual(initial["allowed_access"], "read")

        step1 = env.step(json.dumps({"type": "tool_call", "name": "lookup_item", "arguments": {"item_id": "A1"}}))
        self.assertFalse(step1["done"])
        self.assertEqual(step1["turn"], 1)
        self.assertEqual(step1["info"]["remaining_turns"], 3)
        self.assertEqual(json.loads(step1["observation"]), {"ok": True, "data": {"item_id": "A1", "status": "ok"}, "error": None})

        step2 = env.step(json.dumps({"type": "final_answer", "content": "Item A1 is ok."}))
        self.assertTrue(step2["done"])
        self.assertEqual(step2["reward"], 1.0)
        self.assertFalse(step2["info"]["max_turns_reached"])
        self.assertEqual(len(step2["info"]["trace"]), 2)

    def test_permission_guard_blocks_write_on_read_only_task(self) -> None:
        env = GenericGymEnvironment(_MultiStepDummyPack())
        env.reset(0)  # allowed_access="read"

        blocked = env.step(json.dumps({"type": "tool_call", "name": "update_item", "arguments": {"item_id": "A1"}}))
        self.assertFalse(blocked["done"])
        obs = json.loads(blocked["observation"])
        self.assertFalse(obs["ok"])
        self.assertIn("Permission denied", obs["error"])

        # Same write tool succeeds on a read_write task
        env.reset(1)
        allowed = env.step(json.dumps({"type": "tool_call", "name": "update_item", "arguments": {"item_id": "A1"}}))
        self.assertFalse(allowed["done"])
        self.assertTrue(json.loads(allowed["observation"])["ok"])

    def test_schema_and_unknown_tool_guards(self) -> None:
        env = GenericGymEnvironment(_MultiStepDummyPack())
        env.reset(0)

        unknown = env.step(json.dumps({"type": "tool_call", "name": "nope", "arguments": {}}))
        self.assertIn("Unknown tool", json.loads(unknown["observation"])["error"])

        missing_req = env.step(json.dumps({"type": "tool_call", "name": "lookup_item", "arguments": {}}))
        self.assertIn("Missing required argument", json.loads(missing_req["observation"])["error"])

        # Boolean must NOT satisfy integer schema type
        bad_bool = env.step(json.dumps({"type": "tool_call", "name": "lookup_item", "arguments": {"item_id": "A1", "limit": True}}))
        self.assertIn("must be of type 'integer'", json.loads(bad_bool["observation"])["error"])

        env.reset(0)
        bad_enum = env.step(json.dumps({"type": "tool_call", "name": "lookup_item", "arguments": {"item_id": "A1", "mode": "slow"}}))
        self.assertIn("must be one of", json.loads(bad_enum["observation"])["error"])

        extra_key = env.step(json.dumps({"type": "tool_call", "name": "lookup_item", "arguments": {"item_id": "A1", "extra": 1}}))
        self.assertIn("Unexpected arguments", json.loads(extra_key["observation"])["error"])

    def test_max_turns_auto_finalizes_and_records_malformed_json(self) -> None:
        env = GenericGymEnvironment(_MultiStepDummyPack())
        env.reset(2)  # max_turns=2

        step1 = env.step("{not valid json")
        self.assertFalse(step1["done"])
        self.assertIn("Malformed JSON", json.loads(step1["observation"])["error"])

        step2 = env.step(json.dumps({"type": "tool_call", "name": "lookup_item", "arguments": {"item_id": "A1"}}))
        self.assertTrue(step2["done"])
        self.assertTrue(step2["info"]["max_turns_reached"])
        self.assertEqual(step2["reward"], 0.5)  # called lookup passed, no final answer

    def test_http_server_multi_step_episode(self) -> None:
        registry = PackRegistry()
        registry.register(_MultiStepDummyPack())
        client = TestClient(create_app(registry))

        session_id = client.post("/create", json={"pack_id": "multi-dummy"}).json()["id"]
        reset = client.post("/reset", json={"id": session_id, "data_idx": 0}).json()
        self.assertEqual(reset["max_turns"], 4)

        s1 = client.post(
            "/step",
            json={"id": session_id, "action": json.dumps({"type": "tool_call", "name": "lookup_item", "arguments": {"item_id": "A1"}})},
        ).json()
        self.assertFalse(s1["done"])

        s2 = client.post(
            "/step",
            json={"id": session_id, "action": json.dumps({"type": "final_answer", "content": "Done"})},
        ).json()
        self.assertTrue(s2["done"])
        self.assertEqual(s2["reward"], 1.0)
        client.post("/close", json={"id": session_id})


if __name__ == "__main__":
    unittest.main()
