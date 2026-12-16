from __future__ import annotations

import unittest
from typing import Any, Sequence

from agentgym_enterprise.environment import GenericGymEnvironment
from agentgym_enterprise.manager import EnvironmentManager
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


class _DummyPack:
    pack_id = "dummy"
    description = "Minimal dummy pack for engine tests"

    def tasks(self) -> tuple[ScenarioTask, ...]:
        return (
            ScenarioTask(task_id="t1", prompt="Say hello", split="train"),
            ScenarioTask(task_id="t2", prompt="Say bye", split="validation"),
        )

    def tools(self, task: ScenarioTask) -> tuple[ToolSpec, ...]:
        return (
            ToolSpec(
                name="ping",
                description="Ping tool",
                parameters={"type": "object", "properties": {}, "required": []},
            ),
        )

    def reset(self, task: ScenarioTask) -> dict[str, Any]:
        return {"task_id": task.task_id}

    def call_tool(
        self, state: dict[str, Any], name: str, arguments: dict[str, Any]
    ) -> ToolResult:
        return ToolResult(ok=True, data={"echo": name})

    def grade(
        self,
        task: ScenarioTask,
        state: dict[str, Any],
        trace: Sequence[TraceStep],
        final_answer: str,
    ) -> GradeReport:
        matched = "hello" in final_answer.casefold()
        return weighted_grade([CheckResult(name="contains hello", passed=matched)])


class PackAndEnvironmentTests(unittest.TestCase):
    def test_weighted_grade_and_validation(self) -> None:
        report = weighted_grade(
            [
                CheckResult(name="c1", passed=True, weight=2.0),
                CheckResult(name="c2", passed=False, weight=1.0, reason="missing detail"),
            ]
        )
        self.assertAlmostEqual(report.score, 2.0 / 3.0)
        self.assertFalse(report.passed)
        self.assertEqual(report.passed_checks, ["c1"])
        self.assertEqual(report.failed_checks, ["c2"])

        with self.assertRaises(ValueError):
            ToolSpec(name="bad", description="bad", parameters={"type": "string"})

    def test_pack_registry_rejects_duplicates_and_unknown(self) -> None:
        registry = PackRegistry()
        pack = _DummyPack()
        registry.register(pack)
        self.assertEqual(len(registry.list_packs()), 1)
        with self.assertRaises(ValueError):
            registry.register(pack)
        with self.assertRaises(KeyError):
            registry.get("missing")

    def test_environment_lifecycle(self) -> None:
        env = GenericGymEnvironment(_DummyPack())
        self.assertEqual(len(env), 2)

        with self.assertRaises(RuntimeError):
            env.observe()
        with self.assertRaises(RuntimeError):
            env.step("hello")
        with self.assertRaises(IndexError):
            env.reset(99)

        initial = env.reset(0)
        self.assertEqual(initial["task_id"], "t1")
        self.assertFalse(initial["done"])
        self.assertEqual(env.observe()["observation"], "Say hello")

        out = env.step("Hello there")
        self.assertTrue(out["done"])
        self.assertEqual(out["reward"], 1.0)
        self.assertEqual(out["info"]["passed_checks"], ["contains hello"])

        with self.assertRaises(RuntimeError):
            env.step("second step fails")

        env.close()
        with self.assertRaises(RuntimeError):
            env.observe()

    def test_manager_isolates_sessions(self) -> None:
        registry = PackRegistry()
        registry.register(_DummyPack())
        manager = EnvironmentManager(registry)

        s0 = manager.create("dummy")
        s1 = manager.create("dummy")
        self.assertNotEqual(s0["id"], s1["id"])

        manager.reset(int(s0["id"]), 0)
        manager.reset(int(s1["id"]), 1)
        self.assertEqual(manager.observe(int(s0["id"]))["task_id"], "t1")
        self.assertEqual(manager.observe(int(s1["id"]))["task_id"], "t2")
        self.assertTrue(manager.close(int(s0["id"]))["closed"])
        self.assertFalse(manager.close(int(s0["id"]))["closed"])


if __name__ == "__main__":
    unittest.main()
