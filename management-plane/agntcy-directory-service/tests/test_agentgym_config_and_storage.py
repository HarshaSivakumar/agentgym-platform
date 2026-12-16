from __future__ import annotations

import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import sys

SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app import config, storage  # noqa: E402


class AgentGymConfigAndStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        config.get_settings.cache_clear()
        storage.clear_agentgym_runs()

    def tearDown(self) -> None:
        config.get_settings.cache_clear()
        storage.clear_agentgym_runs()

    def test_default_agentgym_settings(self) -> None:
        settings = config.Settings(_env_file=None)
        self.assertTrue(settings.agentgym_enabled)
        self.assertEqual(settings.agentgym_base_url, "http://127.0.0.1:36020")
        self.assertIsNone(settings.agentgym_api_key)
        self.assertEqual(settings.agentgym_timeout_seconds, 30.0)
        self.assertEqual(settings.agentgym_pass_threshold, 0.75)

    def test_env_override_agentgym_settings(self) -> None:
        env = {
            "AGENTGYM_ENABLED": "false",
            "AGENTGYM_BASE_URL": "http://localhost:39999",
            "AGENTGYM_API_KEY": "test-gym-key",
            "AGENTGYM_TIMEOUT_SECONDS": "45.5",
            "AGENTGYM_PASS_THRESHOLD": "0.8",
        }
        with patch.dict(os.environ, env, clear=False):
            settings = config.Settings(_env_file=None)

        self.assertFalse(settings.agentgym_enabled)
        self.assertEqual(settings.agentgym_base_url, "http://localhost:39999")
        self.assertEqual(settings.agentgym_api_key, "test-gym-key")
        self.assertEqual(settings.agentgym_timeout_seconds, 45.5)
        self.assertEqual(settings.agentgym_pass_threshold, 0.8)

    def test_save_get_list_update_and_clear_runs(self) -> None:
        saved = storage.save_agentgym_run(
            {
                "run_id": "run-air-1",
                "pack_id": "airline_sample",
                "agent_id": "asst_1",
                "agent_name": "AirlineBot",
                "mode": "optimize",
                "status": "running",
                "summary": {
                    "passed_tasks": 9,
                    "total_tasks": 10,
                    "meets_threshold": True,
                },
                "selected_prompt": "Always check booking, flight status, and policy before answering.",
                "accepted": True,
            }
        )
        self.assertEqual(saved["run_id"], "run-air-1")
        self.assertEqual(saved["passed_tasks"], 9)
        self.assertEqual(saved["total_tasks"], 10)
        self.assertTrue(saved["meets_threshold"])
        self.assertTrue(saved["accepted"])
        created_at = saved["created_at"]

        time.sleep(0.01)
        updated = storage.save_agentgym_run(
            {
                "run_id": "run-air-1",
                "status": "completed",
            }
        )
        self.assertEqual(updated["created_at"], created_at)
        self.assertEqual(updated["status"], "completed")
        self.assertEqual(updated["passed_tasks"], 9)

        fetched = storage.get_agentgym_run("run-air-1")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["selected_prompt"], saved["selected_prompt"])

        time.sleep(0.01)
        storage.save_agentgym_run(
            {
                "run_id": "run-other-2",
                "pack_id": "other_pack",
                "agent_id": "asst_2",
                "agent_name": "OtherBot",
                "mode": "evaluate",
                "status": "completed",
                "passed_tasks": 1,
                "total_tasks": 4,
                "meets_threshold": False,
            }
        )

        all_runs = storage.list_agentgym_runs(limit=10)
        self.assertEqual([r["run_id"] for r in all_runs], ["run-other-2", "run-air-1"])

        filtered = storage.list_agentgym_runs(agent_name="AirlineBot", pack_id="airline_sample")
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["run_id"], "run-air-1")

        cleared = storage.clear_agentgym_runs()
        self.assertEqual(cleared, 2)
        self.assertEqual(storage.list_agentgym_runs(), [])
        self.assertIsNone(storage.get_agentgym_run("run-air-1"))


if __name__ == "__main__":
    unittest.main()
