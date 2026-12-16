from __future__ import annotations

import ast
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

SERVICE_ROOT = Path(__file__).resolve().parents[1]
AGENTGYM_ROOT = Path(r"C:\TTH_CTO_Projects\AgentGym Enterprise")
for root in (SERVICE_ROOT, AGENTGYM_ROOT):
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

from agentgym_enterprise.demo import _SimulatedOptimizer, _SimulatedWorker  # noqa: E402
from agentgym_enterprise.server import create_app as create_agentgym_app  # noqa: E402

from app import config, storage  # noqa: E402
from app.routers import agentgym as agentgym_router  # noqa: E402


class _HttpxToTestClientBridge:
    """Forwards httpx.Client calls from Agncy Zeep directly to an in-process AgentGym TestClient."""

    def __init__(self, target_client: TestClient, *, base_url: str, timeout: float, headers: dict[str, str]):
        self._target = target_client
        self._headers = headers

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def request(self, method: str, path: str, json=None):
        resp = self._target.request(method, path, json=json, headers=self._headers)
        request = httpx.Request(method, f"http://agentgym.local{path}")
        return httpx.Response(
            status_code=resp.status_code,
            content=resp.content,
            headers=dict(resp.headers),
            request=request,
        )


class AgentGymRouterAndRoundtripTests(unittest.TestCase):
    def setUp(self) -> None:
        config.get_settings.cache_clear()
        storage.clear_agentgym_runs()
        storage.clear_foundry_audit_events()
        storage.clear_ledger_entries()
        storage._IN_MEMORY_RECORDS.clear()

    def tearDown(self) -> None:
        config.get_settings.cache_clear()
        storage.clear_agentgym_runs()
        storage.clear_foundry_audit_events()
        storage.clear_ledger_entries()
        storage._IN_MEMORY_RECORDS.clear()

    def _seed_airline_agent(self) -> tuple[str, str]:
        agent_id = "foundry-air-1"
        source_cid = "bafy-source-air-1"
        original_prompt = "Help passengers check airline bookings."
        oasf_record = {
            "name": "Airline-Rebook-Agent",
            "version": "1.0.0",
            "schema_version": "1.1.0",
            "description": "Airline disruption and rebooking concierge.",
            "skills": [
                {
                    "name": "reasoning_planning/task_planning/function_calling/get_booking",
                    "id": 15201,
                }
            ],
            "annotations": {
                "source": "azure_ai_foundry",
                "foundry_agent_id": agent_id,
                "foundry_model": "gpt-4.1",
            },
            "modules": [
                {
                    "name": "integration/azure_ai_foundry",
                    "id": 300,
                    "data": {
                        "agent_id": agent_id,
                        "model": "gpt-4.1",
                        "instructions": original_prompt,
                        "tools": ["get_booking", "get_flight_status"],
                    },
                }
            ],
        }
        storage.save_oasf_record(source_cid, copy.deepcopy(oasf_record))
        storage.save_ledger_entry(
            agent_id,
            {
                "agent_id": agent_id,
                "name": "Airline-Rebook-Agent",
                "cid": source_cid,
                "hash": "abc123",
                "synced_at": "2026-12-11T00:00:00Z",
            },
        )
        return agent_id, source_cid

    def _make_zeep_client(self) -> TestClient:
        app = FastAPI()
        app.include_router(agentgym_router.router)
        return TestClient(app)

    def test_directory_main_mounts_agentgym_router(self) -> None:
        main_src = (SERVICE_ROOT / "app" / "main.py").read_text(encoding="utf-8")
        tree = ast.parse(main_src)
        imported_agentgym = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "app.routers"
            and any(alias.name == "agentgym" for alias in node.names)
            for node in ast.walk(tree)
        )
        included_router = "app.include_router(agentgym.router)" in main_src
        self.assertTrue(imported_agentgym)
        self.assertTrue(included_router)

        zeep_client = self._make_zeep_client()
        paths = set(zeep_client.app.openapi()["paths"].keys())
        self.assertIn("/agentgym/config", paths)
        self.assertIn("/agentgym/auto-select", paths)
        self.assertIn("/agentgym/runs", paths)
        self.assertIn("/agentgym/webhook", paths)
        self.assertIn("/agentgym/agents/{agent_ref}/optimized", paths)

    def test_full_auto_detect_optimize_and_return_agent_roundtrip(self) -> None:
        agent_id, source_cid = self._seed_airline_agent()

        with tempfile.TemporaryDirectory() as tmp:
            gym_app = create_agentgym_app(
                demo_runs_dir=Path(tmp),
                v1_runtime_factory=lambda: (_SimulatedWorker(), _SimulatedOptimizer()),
            )
            gym_client = TestClient(gym_app)
            zeep_client = self._make_zeep_client()

            settings = config.Settings(_env_file=None)

            def client_factory(*, base_url: str, timeout: float, headers: dict[str, str]):
                return _HttpxToTestClientBridge(gym_client, base_url=base_url, timeout=timeout, headers=headers)

            with (
                patch("app.agentgym_service.get_settings", return_value=settings),
                patch("app.routers.agentgym.get_settings", return_value=settings),
                patch("app.agentgym_service.httpx.Client", side_effect=client_factory),
            ):
                cfg = zeep_client.get("/agentgym/config").json()
                self.assertTrue(cfg["reachable"])
                self.assertEqual(cfg["pack_count"], 1)
                self.assertIn("llm_config", cfg)
                self.assertIn("agncy_zeep_keys", cfg)

                pack_detail = zeep_client.get("/agentgym/packs/airline_sample")
                self.assertEqual(pack_detail.status_code, 200)
                self.assertEqual(len(pack_detail.json()["environment_details"]["bookings"]), 50)
                self.assertEqual(len(pack_detail.json()["tasks"]), 12)

                selected = zeep_client.post(
                    "/agentgym/auto-select",
                    json={"agent_id": agent_id},
                )
                self.assertEqual(selected.status_code, 200)
                sel_data = selected.json()
                self.assertEqual(sel_data["selected_pack_id"], "airline_sample")
                self.assertEqual(sel_data["status"], "good_match")

                run_resp = zeep_client.post(
                    "/agentgym/runs",
                    json={
                        "agent_id": agent_id,
                        "mode": "optimize",
                        "iterations": 1,
                        "wait": True,
                        "wait_timeout_seconds": 10.0,
                        "use_callback": False,
                    },
                )
                self.assertEqual(run_resp.status_code, 200, msg=run_resp.text)
                run_data = run_resp.json()
                self.assertEqual(run_data["status"], "finished")
                self.assertEqual(run_data["pack_id"], "airline_sample")
                self.assertTrue(run_data["accepted"])
                self.assertIn("CHECK_ALL_RULES", run_data["selected_prompt"])
                self.assertTrue(run_data["meets_threshold"])

                optimized_agent = run_data["optimized_agent"]
                self.assertIsNotNone(optimized_agent)
                self.assertEqual(optimized_agent["agent_id"], agent_id)
                self.assertEqual(optimized_agent["source_cid"], source_cid)
                self.assertTrue(optimized_agent["optimized_cid"].startswith("opt-"))
                self.assertIn("CHECK_ALL_RULES", optimized_agent["optimized_prompt"])

                fetched_opt = zeep_client.get(f"/agentgym/agents/{agent_id}/optimized")
                self.assertEqual(fetched_opt.status_code, 200)
                opt_data = fetched_opt.json()
                self.assertEqual(opt_data["optimized_cid"], optimized_agent["optimized_cid"])
                updated_oasf = opt_data["oasf_record"]
                self.assertEqual(
                    updated_oasf["modules"][0]["data"]["instructions"],
                    optimized_agent["optimized_prompt"],
                )
                self.assertEqual(updated_oasf["annotations"]["agentgym_optimized"], "true")

                # Original source OASF record remains untouched in Option A
                original_oasf = storage.get_oasf_record(source_cid)
                self.assertEqual(
                    original_oasf["modules"][0]["data"]["instructions"],
                    "Help passengers check airline bookings.",
                )

                # Ledger & audit events track the returned optimized agent
                ledger = storage.get_ledger_entry(agent_id)
                self.assertEqual(ledger["agentgym_optimized_cid"], optimized_agent["optimized_cid"])
                self.assertTrue(ledger["agentgym_accepted"])

                audit = storage.list_foundry_audit_events(action="agentgym_optimize")
                self.assertEqual(len(audit), 1)
                self.assertEqual(audit[0]["cid"], optimized_agent["optimized_cid"])

                # Non-matching agent fails cleanly when no pack fits
                mismatch = zeep_client.post(
                    "/agentgym/runs",
                    json={
                        "agent_name": "SQL-Payroll-Bot",
                        "description": "Runs internal payroll calculations.",
                        "tools": ["payroll_calc", "sql_query"],
                        "mode": "optimize",
                    },
                )
                self.assertEqual(mismatch.status_code, 400)
                self.assertIn("No matching environment pack", mismatch.json()["detail"])

    def test_webhook_materializes_optimized_agent(self) -> None:
        agent_id, source_cid = self._seed_airline_agent()
        zeep_client = self._make_zeep_client()

        hook = zeep_client.post(
            "/agentgym/webhook",
            json={
                "run_id": "gym-hook-1",
                "pack_id": "airline_sample",
                "agent_id": agent_id,
                "agent_name": "Airline-Rebook-Agent",
                "mode": "optimize",
                "status": "finished",
                "original_prompt": "Help passengers check airline bookings.",
                "selected_prompt": "CHECK_ALL_RULES: Always verify booking, flight status, and fare policy.",
                "accepted": True,
                "summary": {
                    "passed_tasks": 9,
                    "total_tasks": 10,
                    "pass_rate": 0.9,
                    "meets_threshold": True,
                },
            },
        )
        self.assertEqual(hook.status_code, 200)
        body = hook.json()
        self.assertEqual(body["status"], "received")
        self.assertTrue(body["optimized_cid"].startswith("opt-"))

        opt = zeep_client.get(f"/agentgym/agents/{agent_id}/optimized").json()
        self.assertEqual(opt["source_cid"], source_cid)
        self.assertIn("CHECK_ALL_RULES", opt["optimized_prompt"])

    def test_seed_demo_agents_is_idempotent(self) -> None:
        zeep_client = self._make_zeep_client()
        first = zeep_client.post("/agentgym/seed-demo-agents")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["total_seeded"], 3)
        self.assertEqual(
            [item["agent_id"] for item in first.json()["created"]],
            ["demo-air-rebook", "demo-air-connections", "demo-air-escalation"],
        )

        second = zeep_client.post("/agentgym/seed-demo-agents")
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["total_seeded"], 0)
        self.assertEqual(len(second.json()["skipped"]), 3)

    def test_repeat_optimization_keeps_original_prompt_untouched(self) -> None:
        agent_id, _ = self._seed_airline_agent()
        with tempfile.TemporaryDirectory() as tmp:
            gym_app = create_agentgym_app(
                demo_runs_dir=Path(tmp),
                v1_runtime_factory=lambda: (_SimulatedWorker(), _SimulatedOptimizer()),
            )
            gym_client = TestClient(gym_app)
            zeep_client = self._make_zeep_client()
            settings = config.Settings(_env_file=None)

            def client_factory(*, base_url: str, timeout: float, headers: dict[str, str]):
                return _HttpxToTestClientBridge(gym_client, base_url=base_url, timeout=timeout, headers=headers)

            with (
                patch("app.agentgym_service.get_settings", return_value=settings),
                patch("app.routers.agentgym.get_settings", return_value=settings),
                patch("app.agentgym_service.httpx.Client", side_effect=client_factory),
            ):
                run1 = zeep_client.post(
                    "/agentgym/runs",
                    json={"agent_id": agent_id, "mode": "optimize", "wait": True, "use_callback": False},
                ).json()
                run2 = zeep_client.post(
                    "/agentgym/runs",
                    json={"agent_id": agent_id, "mode": "optimize", "wait": True, "use_callback": False},
                ).json()

                self.assertEqual(run1["original_prompt"], "Help passengers check airline bookings.")
                self.assertEqual(run2["original_prompt"], "Help passengers check airline bookings.")
                self.assertIsNone(storage.get_ledger_entry(agent_id).get("instructions"))
                self.assertEqual(run1["selected_prompt"], run2["selected_prompt"])


if __name__ == "__main__":
    unittest.main()
