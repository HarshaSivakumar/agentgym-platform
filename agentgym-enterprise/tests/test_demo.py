from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from agentgym_enterprise.demo import _SimulatedOptimizer, _SimulatedWorker
from agentgym_enterprise.server import create_app


class DemoViewerTests(unittest.TestCase):
    def _wait_until_done(self, client: TestClient, run_id: str) -> list[dict[str, object]]:
        events: list[dict[str, object]] = []
        after = 0
        for _ in range(100):
            snap = client.get(f"/demo/runs/{run_id}", params={"after": after}).json()
            events.extend(snap["events"])
            after = snap["next"]
            if snap["status"] != "running":
                self.assertEqual(snap["status"], "finished", msg=events)
                return events
            time.sleep(0.02)
        self.fail("Demo run did not finish in time")

    def test_demo_page_and_pack_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = TestClient(create_app(demo_runs_dir=Path(tmp), demo_replay_delay=0.0))
            page = client.get("/demo")
            self.assertEqual(page.status_code, 200)
            self.assertIn("AgentGym Enterprise", page.text)
            self.assertIn("Environment Details", page.text)
            self.assertNotIn('class="metrics"', page.text)
            self.assertIn("PASS_THRESHOLD = 0.75", page.text)

            packs = client.get("/demo/packs").json()
            self.assertEqual(packs[0]["pack_id"], "airline_sample")
            self.assertEqual(packs[0]["splits"], {"train": 8, "validation": 2, "final_test": 2})

            detail = client.get("/demo/pack/airline_sample").json()
            self.assertEqual(len(detail["tools"]), 6)
            self.assertEqual(len(detail["tasks"]), 12)
            self.assertEqual(
                detail["environment_details"]["counts"],
                {"bookings": 50, "flights": 24, "fare_policies": 5},
            )

    def test_simulated_demo_run_and_zero_cost_replay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runs_dir = Path(tmp)
            client = TestClient(create_app(demo_runs_dir=runs_dir, demo_replay_delay=0.0))

            # Replay before any run exists returns 404
            missing_replay = client.post("/demo/replay", json={"pack_id": "airline_sample"})
            self.assertEqual(missing_replay.status_code, 404)

            started = client.post("/demo/sample-run", json={"pack_id": "airline_sample", "iterations": 1})
            self.assertEqual(started.status_code, 200)
            events = self._wait_until_done(client, started.json()["run_id"])

            event_types = [ev["type"] for ev in events]
            self.assertIn("tool_step", event_types)
            self.assertIn("task_scored", event_types)
            self.assertIn("final_assessment", event_types)

            finished = next(ev for ev in events if ev["type"] == "run_finished")
            self.assertEqual(finished["best_train_score"], 1.0)
            self.assertEqual(finished["best_validation_score"], 1.0)
            self.assertEqual(finished["accepted_candidates"], 1)
            self.assertEqual(finished["overall_stage_total"], 10)
            self.assertEqual(finished["overall_total_tasks"], 20)
            self.assertGreater(finished["overall_avg_passed"], 0)
            self.assertLess(finished["overall_avg_passed"], 10)
            self.assertEqual(finished["selected_train_passed"], 8)
            self.assertEqual(finished["selected_validation_passed"], 2)

            final_ev = next(ev for ev in events if ev["type"] == "final_assessment")
            self.assertLess(final_ev["original_score"], 1.0)
            self.assertEqual(final_ev["selected_score"], 1.0)

            # Now replay the saved run
            packs_after = client.get("/demo/packs").json()
            self.assertTrue(packs_after[0]["has_saved_run"])

            replay_start = client.post("/demo/replay", json={"pack_id": "airline_sample"})
            self.assertEqual(replay_start.status_code, 200)
            replay_events = self._wait_until_done(client, replay_start.json()["run_id"])
            replay_types = [ev["type"] for ev in replay_events]
            self.assertIn("tool_step", replay_types)
            self.assertIn("final_assessment", replay_types)
            replay_final = next(ev for ev in replay_events if ev["type"] == "final_assessment")
            self.assertEqual(replay_final["original_passed"], 0)
            self.assertEqual(replay_final["selected_passed"], 2)
            self.assertEqual(replay_final["selected_total"], 2)

    def test_live_run_endpoint_uses_injected_runtime_factory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = TestClient(
                create_app(
                    demo_runs_dir=Path(tmp),
                    demo_runtime_factory=lambda: (_SimulatedWorker(), _SimulatedOptimizer()),
                    demo_replay_delay=0.0,
                )
            )
            started = client.post("/demo/runs", json={"pack_id": "airline_sample", "iterations": 1})
            self.assertEqual(started.status_code, 200)
            events = self._wait_until_done(client, started.json()["run_id"])
            finished = next(ev for ev in events if ev["type"] == "run_finished")
            self.assertEqual(finished["kind"], "live")
            self.assertEqual(finished["best_validation_score"], 1.0)


if __name__ == "__main__":
    unittest.main()
