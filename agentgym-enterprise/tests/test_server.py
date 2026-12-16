from __future__ import annotations

import unittest
from typing import Any, Sequence

from fastapi.testclient import TestClient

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


class _SamplePack:
    pack_id = "sample"
    description = "Sample pack"

    def tasks(self) -> tuple[ScenarioTask, ...]:
        return (ScenarioTask(task_id="sample-1", prompt="Confirm policy", split="train"),)

    def tools(self, task: ScenarioTask) -> tuple[ToolSpec, ...]:
        return ()

    def reset(self, task: ScenarioTask) -> dict[str, Any]:
        return {}

    def call_tool(
        self, state: dict[str, Any], name: str, arguments: dict[str, Any]
    ) -> ToolResult:
        return ToolResult(ok=False, error="No tools")

    def grade(
        self,
        task: ScenarioTask,
        state: dict[str, Any],
        trace: Sequence[TraceStep],
        final_answer: str,
    ) -> GradeReport:
        return weighted_grade([CheckResult(name="non-empty", passed=bool(final_answer.strip()))])


class ServerTests(unittest.TestCase):
    def setUp(self) -> None:
        registry = PackRegistry()
        registry.register(_SamplePack())
        self.client = TestClient(create_app(registry))

    def test_health_and_pack_listing(self) -> None:
        health = self.client.get("/")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["service"], "agentgym-enterprise")

        packs = self.client.get("/packs")
        self.assertEqual(packs.status_code, 200)
        self.assertEqual(packs.json()[0]["pack_id"], "sample")

        tasks = self.client.get("/tasks", params={"pack_id": "sample"})
        self.assertEqual(tasks.status_code, 200)
        self.assertEqual(tasks.json()[0]["task_id"], "sample-1")

    def test_session_lifecycle(self) -> None:
        created = self.client.post("/create", json={"pack_id": "sample"})
        self.assertEqual(created.status_code, 200)
        session_id = created.json()["id"]

        reset = self.client.post("/reset", json={"id": session_id, "data_idx": 0})
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(reset.json()["task_id"], "sample-1")

        obs = self.client.get("/observation", params={"id": session_id})
        self.assertEqual(obs.status_code, 200)
        self.assertEqual(obs.json()["observation"], "Confirm policy")

        step = self.client.post("/step", json={"id": session_id, "action": "Confirmed"})
        self.assertEqual(step.status_code, 200)
        self.assertTrue(step.json()["done"])
        self.assertEqual(step.json()["reward"], 1.0)

        closed = self.client.post("/close", json={"id": session_id})
        self.assertEqual(closed.status_code, 200)
        self.assertTrue(closed.json()["closed"])

    def test_unknown_pack_returns_404(self) -> None:
        res = self.client.post("/create", json={"pack_id": "missing"})
        self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
