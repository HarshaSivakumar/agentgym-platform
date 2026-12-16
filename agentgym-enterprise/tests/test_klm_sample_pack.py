from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from agentgym_enterprise.demo import _SimulatedWorker
from agentgym_enterprise.environment import GenericGymEnvironment
from agentgym_enterprise.packs.klm_sample import KLM_TOOLS, KlmSamplePack
from agentgym_enterprise.server import create_app


class KlmSamplePackTests(unittest.TestCase):
    def test_klm_eu261_rules_and_policies(self) -> None:
        pack = KlmSamplePack()
        tasks = pack.tasks()
        self.assertEqual(len(tasks), 12)
        self.assertEqual(len(KLM_TOOLS), 7)

        state = pack.reset(tasks[0])

        # Light fare enforces EU 261 120-minute care threshold and disallows EU short-haul voluntary change
        light = pack.call_tool(state, "get_policy", {"fare_class": "ECONOMY_LIGHT"})
        self.assertTrue(light.ok)
        self.assertEqual(light.data["care_voucher_delay_threshold_minutes"], 120)
        self.assertFalse(light.data["voluntary_change_allowed_eu_short_haul"])

        # Technical delay (210 min, <1500 km): EU 261 care + EUR 250 compensation
        tech_eu = pack.call_tool(state, "check_eu261_eligibility", {"flight_number": "KL1665", "date": "2027-04-15"})
        self.assertTrue(tech_eu.ok)
        self.assertTrue(tech_eu.data["care_voucher_eligible"])
        self.assertEqual(tech_eu.data["compensation_eur"], 250)

        # Weather cancellation (AMS-DXB): EU 261 care eligible, EUR 0 cash compensation (extraordinary)
        wx_eu = pack.call_tool(state, "check_eu261_eligibility", {"flight_number": "KL427", "date": "2027-04-15"})
        self.assertTrue(wx_eu.ok)
        self.assertTrue(wx_eu.data["extraordinary_circumstance"])
        self.assertTrue(wx_eu.data["care_voucher_eligible"])
        self.assertEqual(wx_eu.data["compensation_eur"], 0)

    def test_klm_all_12_scenarios_pass_with_simulated_improved_worker(self) -> None:
        pack = KlmSamplePack()
        env = GenericGymEnvironment(pack)
        worker = _SimulatedWorker()

        for idx, task in enumerate(pack.tasks()):
            obs = env.reset(idx)
            conversation = [
                {"role": "system", "content": "CHECK_ALL_RULES: Follow all KLM & EU 261 rules."},
                {"role": "user", "content": str(obs["observation"])},
            ]
            while not obs["done"]:
                raw, _ = worker.generate(conversation)
                conversation.append({"role": "assistant", "content": raw})
                obs = env.step(raw)
                if not obs["done"]:
                    conversation.append({"role": "user", "content": f"Tool observation: {obs['observation']}"})

            self.assertEqual(obs["reward"], 1.0, msg=f"Failed {task.task_id}: {obs.get('info')}")

    def test_klm_simulated_demo_run_completes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            client = TestClient(create_app(demo_runs_dir=Path(tmp), demo_replay_delay=0.0))

            detail = client.get("/demo/pack/klm_sample").json()
            self.assertEqual(detail["pack_id"], "klm_sample")
            self.assertEqual(len(detail["tools"]), 7)
            self.assertEqual(len(detail["tasks"]), 12)

            started = client.post("/demo/sample-run", json={"pack_id": "klm_sample", "iterations": 1})
            self.assertEqual(started.status_code, 200)
            run_id = started.json()["run_id"]

            events = []
            after = 0
            for _ in range(100):
                snap = client.get(f"/demo/runs/{run_id}", params={"after": after}).json()
                events.extend(snap["events"])
                after = snap["next"]
                if snap["status"] != "running":
                    self.assertEqual(snap["status"], "finished", msg=events)
                    break
                time.sleep(0.02)

            finished = next(ev for ev in events if ev["type"] == "run_finished")
            self.assertEqual(finished["best_train_score"], 1.0)
            self.assertEqual(finished["best_validation_score"], 1.0)
            self.assertEqual(finished["selected_train_passed"], 8)
            self.assertEqual(finished["selected_validation_passed"], 2)


if __name__ == "__main__":
    unittest.main()
