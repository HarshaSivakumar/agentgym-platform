from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from agentgym_enterprise.demo import _SimulatedOptimizer, _SimulatedWorker
from agentgym_enterprise.server import create_app


class ApiV1Tests(unittest.TestCase):
    def _make_client(self, runs_dir: Path) -> TestClient:
        return TestClient(
            create_app(
                demo_runs_dir=runs_dir,
                v1_runtime_factory=lambda: (_SimulatedWorker(), _SimulatedOptimizer()),
            )
        )

    def _poll_until_done(self, client: TestClient, run_id: str) -> dict[str, object]:
        for _ in range(100):
            payload = client.get(f"/v1/eval/runs/{run_id}").json()
            if payload["status"] != "running":
                self.assertEqual(payload["status"], "finished", msg=payload)
                return payload
            time.sleep(0.02)
        self.fail("v1 eval run did not finish in time")

    def test_pack_discovery_and_compatibility_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self._make_client(Path(tmp))

            packs = client.get("/v1/packs").json()["packs"]
            self.assertEqual([p["pack_id"] for p in packs], ["airline_sample", "klm_sample"])
            self.assertEqual(packs[0]["tool_count"], 6)
            self.assertEqual(packs[0]["splits"], {"train": 8, "validation": 2, "final_test": 2})

            detail = client.get("/v1/packs/airline_sample").json()
            self.assertEqual(detail["environment_details"]["counts"]["bookings"], 50)
            self.assertEqual(len(detail["tasks"]), 12)

            self.assertEqual(client.get("/v1/packs/missing").status_code, 404)

            good = client.post(
                "/v1/packs/airline_sample/check-fit",
                json={
                    "agent_name": "Flight-Disruption-Advisor",
                    "description": "Helps rebook cancelled flights",
                    "tools": ["get_booking", "get_flight_status"],
                },
            ).json()
            self.assertEqual(good["status"], "good_match")
            self.assertTrue(good["compatible"])

            general = client.post(
                "/v1/packs/airline_sample/check-fit",
                json={"agent_name": "General-Helper", "description": "Answers questions"},
            ).json()
            self.assertEqual(general["status"], "general_agent")
            self.assertTrue(general["compatible"])

            mismatch = client.post(
                "/v1/packs/airline_sample/check-fit",
                json={
                    "agent_name": "HR-Payroll-Bot",
                    "description": "Calculates employee taxes and salaries",
                    "tools": ["payroll_calc", "sql_query"],
                },
            ).json()
            self.assertEqual(mismatch["status"], "mismatch")
            self.assertFalse(mismatch["compatible"])

    def test_evaluate_mode_returns_threshold_summary_and_traces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self._make_client(Path(tmp))

            started = client.post(
                "/v1/eval/runs",
                json={
                    "pack_id": "airline_sample",
                    "agent_name": "Airline-Bot",
                    "prompt": "CHECK_ALL_RULES: Follow all airline rules carefully.",
                    "tools": ["get_booking"],
                    "mode": "evaluate",
                    "splits": ["validation"],
                },
            )
            self.assertEqual(started.status_code, 200)
            start_data = started.json()
            self.assertEqual(start_data["compatibility"]["status"], "good_match")

            finished = self._poll_until_done(client, start_data["run_id"])
            self.assertEqual(finished["summary"]["passed_tasks"], 2)
            self.assertEqual(finished["summary"]["total_tasks"], 2)
            self.assertTrue(finished["summary"]["meets_threshold"])
            self.assertIsNone(finished["accepted"])
            self.assertEqual(len(finished["task_results"]), 2)
            self.assertTrue(finished["task_results"][0]["trace"])

    def test_optimize_mode_returns_selected_prompt_and_final_assessment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self._make_client(Path(tmp))

            started = client.post(
                "/v1/eval/runs",
                json={
                    "pack_id": "airline_sample",
                    "agent_name": "Starter-Airline-Bot",
                    "mode": "optimize",
                    "iterations": 1,
                },
            ).json()

            finished = self._poll_until_done(client, started["run_id"])
            self.assertTrue(finished["accepted"])
            self.assertIn("CHECK_ALL_RULES", finished["selected_prompt"])
            self.assertEqual(finished["summary"]["passed_tasks"], 10)
            self.assertEqual(finished["summary"]["total_tasks"], 10)
            self.assertTrue(finished["summary"]["meets_threshold"])
            self.assertEqual(finished["final_assessment"]["selected_summary"]["passed_tasks"], 2)
            self.assertEqual(len(finished["history"]), 2)

    def test_unknown_pack_or_run_returns_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self._make_client(Path(tmp))
            self.assertEqual(
                client.post("/v1/eval/runs", json={"pack_id": "missing"}).status_code,
                404,
            )
            self.assertEqual(client.get("/v1/eval/runs/doesnotexist").status_code, 404)

    def test_callback_url_validation_delivery_and_failure_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self._make_client(Path(tmp))

            bad = client.post(
                "/v1/eval/runs",
                json={"pack_id": "airline_sample", "callback_url": "ftp://invalid.local/hook"},
            )
            self.assertEqual(bad.status_code, 422)

            delivered_payloads: list[dict[str, object]] = []

            def fake_post(url: str, json: dict[str, object], timeout: float):
                delivered_payloads.append({"url": url, "json": json})
                resp = MagicMock()
                resp.raise_for_status.return_value = None
                return resp

            with patch("agentgym_enterprise.api_v1.requests.post", side_effect=fake_post):
                started = client.post(
                    "/v1/eval/runs",
                    json={
                        "pack_id": "airline_sample",
                        "prompt": "CHECK_ALL_RULES",
                        "mode": "evaluate",
                        "splits": ["validation"],
                        "callback_url": "http://localhost:8000/agentgym/webhook",
                    },
                )
                self.assertEqual(started.status_code, 200)
                self.assertIn(started.json()["callback_status"], ("pending", "delivered"))
                finished = self._poll_until_done(client, started.json()["run_id"])
                self.assertEqual(finished["callback_status"], "delivered")
                self.assertEqual(len(delivered_payloads), 1)
                self.assertEqual(delivered_payloads[0]["url"], "http://localhost:8000/agentgym/webhook")
                self.assertEqual(delivered_payloads[0]["json"]["status"], "finished")
                self.assertEqual(delivered_payloads[0]["json"]["summary"]["passed_tasks"], 2)

            with patch("agentgym_enterprise.api_v1.requests.post", side_effect=OSError("connection refused")):
                started_fail = client.post(
                    "/v1/eval/runs",
                    json={
                        "pack_id": "airline_sample",
                        "prompt": "CHECK_ALL_RULES",
                        "mode": "evaluate",
                        "splits": ["validation"],
                        "callback_url": "http://localhost:8000/agentgym/webhook",
                    },
                ).json()
                finished_fail = self._poll_until_done(client, started_fail["run_id"])
                self.assertEqual(finished_fail["status"], "finished")
                self.assertEqual(finished_fail["callback_status"], "failed")
                self.assertIn("connection refused", finished_fail["callback_error"])

    def test_auto_select_pack_and_auto_eval_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = self._make_client(Path(tmp))

            matched = client.post(
                "/v1/packs/auto-select",
                json={
                    "agent_name": "Rebook-Concierge",
                    "description": "Airline disruption booking agent",
                    "tools": ["get_booking"],
                },
            )
            self.assertEqual(matched.status_code, 200)
            matched_data = matched.json()
            self.assertEqual(matched_data["selected_pack_id"], "airline_sample")
            self.assertEqual(matched_data["status"], "good_match")
            self.assertTrue(matched_data["compatibility"]["auto_detected"])

            no_match = client.post(
                "/v1/packs/auto-select",
                json={
                    "agent_name": "HR-Payroll-Bot",
                    "description": "Payroll calculation only",
                    "tools": ["payroll_calc"],
                },
            ).json()
            self.assertIsNone(no_match["selected_pack_id"])
            self.assertEqual(no_match["status"], "no_match")
            self.assertFalse(no_match["compatible"])

            started = client.post(
                "/v1/eval/runs",
                json={
                    "pack_id": "auto",
                    "agent_id": "foundry-123",
                    "agent_name": "Airline-Helper",
                    "prompt": "CHECK_ALL_RULES",
                    "tools": ["get_booking"],
                    "mode": "evaluate",
                    "splits": ["validation"],
                },
            )
            self.assertEqual(started.status_code, 200)
            start_data = started.json()
            self.assertIn(start_data["pack_id"], ("airline_sample", "klm_sample"))
            self.assertTrue(start_data["compatibility"]["auto_detected"])

            finished = self._poll_until_done(client, start_data["run_id"])
            self.assertEqual(finished["agent_id"], "foundry-123")
            self.assertEqual(finished["summary"]["passed_tasks"], 2)

            rejected = client.post(
                "/v1/eval/runs",
                json={
                    "agent_name": "HR-Payroll-Bot",
                    "description": "Payroll calculation only",
                    "tools": ["payroll_calc"],
                },
            )
            self.assertEqual(rejected.status_code, 400)

            cfg_resp = client.get("/v1/config-status")
            self.assertEqual(cfg_resp.status_code, 200)
            self.assertIn("provider", cfg_resp.json())
            self.assertIn("active_worker_key_masked", cfg_resp.json())

            pack_detail = client.get("/v1/packs/airline_sample").json()
            self.assertEqual(len(pack_detail["environment_details"]["bookings"]), 50)
            self.assertEqual(len(pack_detail["environment_details"]["flights"]), 24)


if __name__ == "__main__":
    unittest.main()
