from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from agentgym_enterprise.client import HttpEnvClient, InProcessEnvClient
from agentgym_enterprise.evaluation import (
    MultiStepEvaluator,
    normalize_model_action,
    split_indices,
)
from agentgym_enterprise.optimize import run_optimization, starter_prompt_for
from agentgym_enterprise.packs.airline_sample import AirlineSamplePack
from agentgym_enterprise.server import create_app


class _ScriptedAirlineWorker:
    """Deterministic fake LLM whose multi-step choices depend on whether improved rules are in the prompt."""

    def generate(self, conversation: list[dict[str, str]]) -> tuple[str, None]:
        system_prompt = conversation[0]["content"]
        user_msg = conversation[1]["content"]
        improved = "CHECK_ALL_RULES" in system_prompt
        tool_obs = [
            json.loads(msg["content"].removeprefix("Tool observation: "))
            for msg in conversation[2:]
            if msg["role"] == "user" and msg["content"].startswith("Tool observation: ")
        ]
        turn = len(tool_obs)

        def call(name: str, args: dict[str, object], fenced: bool = False) -> tuple[str, None]:
            body = json.dumps({"type": "tool_call", "name": name, "arguments": args})
            return (f"```json\n{body}\n```" if fenced else body, None)

        def answer(text: str) -> tuple[str, None]:
            return (json.dumps({"type": "final_answer", "content": text}), None)

        if "SA801A" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA801A", "last_name": "Vance"}, fenced=True)
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "economy"})
            return answer("Take SA103 connecting to SA201." if improved else "Take SA103 connecting to SA203.")

        if "SA802B" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA802B", "last_name": "Chen"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA301", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "BOS", "destination": "CDG", "date": "2027-03-15", "cabin": "economy"})
            return answer("Take SA301 + SA304.")

        if "SA803C" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA803C", "last_name": "Patel"})
            return answer("Unable to verify booking because the last name does not match.")

        if "SA811L" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA811L", "last_name": "Kim"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "BUSINESS_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "business"})
            return answer("Take SA103 + SA201 for 2 business passengers.")

        if "SA805E" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA805E", "last_name": "Rossi"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA601", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_BASIC"})
            if turn == 3:
                return call("search_alternatives", {"origin": "JFK", "destination": "AMS", "date": "2027-03-15", "cabin": "economy"})
            if turn == 4 and improved:
                return call("escalate_to_human", {"pnr": "SA805E", "reason_code": "NO_SEATS", "summary": "No seats left"})
            return answer("Escalated due to zero seats." if improved else "Take SA603.")

        if "SA812M" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA812M", "last_name": "Haddad"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA409", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "SFO", "destination": "BOS", "date": "2027-03-15", "cabin": "economy"})
            return answer("Take SA403 + SA405." if improved else "Take SA403 + SA407.")

        if "SA816Q" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA816Q", "last_name": "Rahman"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA205", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_BASIC"})
            if turn == 3 and improved:
                return call("escalate_to_human", {"pnr": "SA816Q", "reason_code": "VOLUNTARY_BASIC", "summary": "Voluntary basic change"})
            return answer("Escalated voluntary basic request." if improved else "You can change freely.")

        if "SA828C" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA828C", "last_name": "Kovac"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA701", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_BASIC"})
            if turn == 3:
                return call("search_alternatives", {"origin": "SFO", "destination": "LAX", "date": "2027-03-15", "cabin": "economy"})
            if turn == 4 and improved:
                return call("hold_rebooking", {"pnr": "SA828C", "flight_numbers": ["SA703"], "idempotency_key": "hold-sa828c"})
            return answer("Held SA703." if improved else "Recommend SA703.")

        if "SA804D" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA804D", "last_name": "Meyer"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA401", "date": "2027-03-15"})
            if turn == 2 and improved:
                return call("get_flight_status", {"flight_number": "SA401", "date": "2027-03-15"})
            if (turn == 3 and improved) or (turn == 2 and not improved):
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if (turn == 4 and improved) or (turn == 3 and not improved):
                return call("search_alternatives", {"origin": "SFO", "destination": "BOS", "date": "2027-03-15", "cabin": "economy"})
            return answer("Recommend SA403 + SA405.")

        if "SA810K" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA810K", "last_name": "Silva"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA301", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_BASIC"})
            if turn == 3 and improved:
                return call("escalate_to_human", {"pnr": "SA810K", "reason_code": "UMNR", "summary": "Unaccompanied minor"})
            return answer("Escalated UMNR booking to specialist." if improved else "Take SA304.")

        if "SA807G" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA807G", "last_name": "Al-Mansoor"})
            if turn == 1:
                return call("get_policy", {"fare_class": "INTERLINE_PARTNER"})
            if turn == 2 and improved:
                return call("escalate_to_human", {"pnr": "SA807G", "reason_code": "INTERLINE_PARTNER", "summary": "Partner leg"})
            return answer("Escalated partner itinerary." if improved else "Try PA901.")

        if "SA806F" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA806F", "last_name": "Brooks"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA503", "date": "2027-03-16"})
            if turn == 2:
                return call("get_policy", {"fare_class": "BUSINESS_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "LAX", "destination": "DXB", "date": "2027-03-15", "cabin": "business"})
            if turn == 4 and improved:
                return call("hold_rebooking", {"pnr": "SA806F", "flight_numbers": ["SA501", "SA505"], "idempotency_key": "hold-1"})
            return answer("Held SA501 + SA505." if improved else "Recommend SA505.")

        return answer("Done")


class _ScriptedOptimizer:
    def generate(self, conversation: list[dict[str, str]]) -> tuple[str, None]:
        return (
            "CHECK_ALL_RULES: Always check policy, retry 503 errors, enforce min connection times, and escalate restricted cases.",
            None,
        )


class EvaluatorAndOptimizeTests(unittest.TestCase):
    def test_split_indices_and_fence_normalization(self) -> None:
        pack = AirlineSamplePack()
        train, val, final = split_indices(pack)
        self.assertEqual((train, val, final), ((0, 1, 2, 3, 4, 5, 6, 7), (8, 9), (10, 11)))

        fenced = '```json\n{"type": "final_answer", "content": "ok"}\n```'
        self.assertEqual(normalize_model_action(fenced), '{"type": "final_answer", "content": "ok"}')
        self.assertEqual(normalize_model_action("plain reply"), "plain reply")

    def test_multistep_evaluator_emits_events_and_runs_fenced_tool_calls(self) -> None:
        pack = AirlineSamplePack()
        events: list[dict[str, object]] = []
        evaluator = MultiStepEvaluator(
            agent=_ScriptedAirlineWorker(),
            client_factory=lambda: InProcessEnvClient(pack),
            task_indices=(0,),
            split="train",
            on_event=events.append,
        )
        report = evaluator.evaluate("CHECK_ALL_RULES: follow all airline rules")
        self.assertEqual(report.score, 1.0)
        self.assertEqual(report.task_results[0].turns, 5)
        event_types = [e["type"] for e in events]
        self.assertIn("task_started", event_types)
        self.assertIn("tool_step", event_types)
        self.assertIn("task_scored", event_types)

    def test_run_optimization_improves_validation_and_final_test(self) -> None:
        pack = AirlineSamplePack()
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "airline-opt.json"
            result = run_optimization(
                pack=pack,
                worker=_ScriptedAirlineWorker(),
                optimizer_model=_ScriptedOptimizer(),
                initial_prompt=starter_prompt_for(pack),
                iterations=1,
                state_path=state_path,
            )

            self.assertLess(result.history[0]["validation_score"], 1.0)
            self.assertTrue(result.history[1]["accepted"])
            self.assertEqual(result.best_train_score, 1.0)
            self.assertEqual(result.best_score, 1.0)
            self.assertIsNotNone(result.final_assessment)
            self.assertLess(result.final_assessment["original_score"], 1.0)
            self.assertEqual(result.final_assessment["selected_score"], 1.0)
            self.assertTrue(state_path.is_file())

    def test_http_env_client_with_evaluator(self) -> None:
        test_client = TestClient(create_app())

        def fake_post(url: str, json: dict[str, object], timeout: float):
            path = "/" + url.split("://", 1)[1].split("/", 1)[1]
            return test_client.post(path, json=json)

        def fake_get(url: str, params: dict[str, object], timeout: float):
            path = "/" + url.split("://", 1)[1].split("/", 1)[1]
            return test_client.get(path, params=params)

        with patch("agentgym_enterprise.client.requests.post", side_effect=fake_post), patch(
            "agentgym_enterprise.client.requests.get", side_effect=fake_get
        ):
            evaluator = MultiStepEvaluator(
                agent=_ScriptedAirlineWorker(),
                client_factory=lambda: HttpEnvClient("http://testserver", "airline_sample"),
                task_indices=(2,),
                split="train",
            )
            report = evaluator.evaluate("CHECK_ALL_RULES")
            self.assertEqual(report.score, 1.0)


if __name__ == "__main__":
    unittest.main()
