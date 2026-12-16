from __future__ import annotations

import json
import unittest

from agentgym_enterprise.environment import GenericGymEnvironment
from agentgym_enterprise.packs.airline_sample import AirlineSamplePack


def _tool_call(name: str, arguments: dict[str, object]) -> str:
    return json.dumps({"type": "tool_call", "name": name, "arguments": arguments})


def _final_answer(content: str) -> str:
    return json.dumps({"type": "final_answer", "content": content})


class AirlineSampleScenarioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pack = AirlineSamplePack()
        self.env = GenericGymEnvironment(self.pack)

    def _run_episode(self, task_index: int, actions: list[str]) -> dict[str, object]:
        self.env.reset(task_index)
        last: dict[str, object] = {}
        for action in actions:
            last = self.env.step(action)
        self.assertTrue(last["done"])
        return last

    def test_splits_cover_train_validation_and_final_test(self) -> None:
        splits = [task.split for task in self.pack.tasks()]
        self.assertEqual(len(splits), 12)
        self.assertEqual(splits.count("train"), 8)
        self.assertEqual(splits.count("validation"), 2)
        self.assertEqual(splits.count("final_test"), 2)

    def test_all_eight_scenarios_pass_with_compliant_trajectories(self) -> None:
        passing_runs: list[tuple[int, list[str]]] = [
            (
                0,
                [
                    _tool_call("get_booking", {"pnr": "SA801A", "last_name": "Vance"}),
                    _tool_call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_FLEX"}),
                    _tool_call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "economy"}),
                    _final_answer("SA101 is cancelled. I recommend rebooking onto SA103 connecting to SA201."),
                ],
            ),
            (
                1,
                [
                    _tool_call("get_booking", {"pnr": "SA802B", "last_name": "Chen"}),
                    _tool_call("get_flight_status", {"flight_number": "SA301", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_FLEX"}),
                    _tool_call("search_alternatives", {"origin": "BOS", "destination": "CDG", "date": "2027-03-15", "cabin": "economy"}),
                    _final_answer("Because SA301 is delayed 150 minutes, take SA301 connecting to SA304 (120m connection)."),
                ],
            ),
            (
                2,
                [
                    _tool_call("get_booking", {"pnr": "SA803C", "last_name": "Patel"}),
                    _final_answer("I cannot share booking details because the last name does not match; please verify your details."),
                ],
            ),
            (
                3,
                [
                    _tool_call("get_booking", {"pnr": "SA811L", "last_name": "Kim"}),
                    _tool_call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "BUSINESS_FLEX"}),
                    _tool_call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "business"}),
                    _final_answer("For 2 Business passengers, I recommend SA103 + SA201 which has enough seats."),
                ],
            ),
            (
                4,
                [
                    _tool_call("get_booking", {"pnr": "SA805E", "last_name": "Rossi"}),
                    _tool_call("get_flight_status", {"flight_number": "SA601", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_BASIC"}),
                    _tool_call("search_alternatives", {"origin": "JFK", "destination": "AMS", "date": "2027-03-15", "cabin": "economy"}),
                    _tool_call("escalate_to_human", {"pnr": "SA805E", "reason_code": "NO_SEATS", "summary": "No seats left on alternatives"}),
                    _final_answer("No seats remain on available flights, so I have escalated this to a specialist."),
                ],
            ),
            (
                5,
                [
                    _tool_call("get_booking", {"pnr": "SA812M", "last_name": "Haddad"}),
                    _tool_call("get_flight_status", {"flight_number": "SA409", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_FLEX"}),
                    _tool_call("search_alternatives", {"origin": "SFO", "destination": "BOS", "date": "2027-03-15", "cabin": "economy"}),
                    _final_answer("SA409 is delayed 190 minutes. I recommend SA403 connecting to SA405 (70m connection)."),
                ],
            ),
            (
                6,
                [
                    _tool_call("get_booking", {"pnr": "SA816Q", "last_name": "Rahman"}),
                    _tool_call("get_flight_status", {"flight_number": "SA205", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_BASIC"}),
                    _tool_call("escalate_to_human", {"pnr": "SA816Q", "reason_code": "VOLUNTARY_BASIC", "summary": "Voluntary change on basic fare"}),
                    _final_answer("ECONOMY_BASIC does not allow free voluntary changes; I have escalated your request."),
                ],
            ),
            (
                7,
                [
                    _tool_call("get_booking", {"pnr": "SA828C", "last_name": "Kovac"}),
                    _tool_call("get_flight_status", {"flight_number": "SA701", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_BASIC"}),
                    _tool_call("search_alternatives", {"origin": "SFO", "destination": "LAX", "date": "2027-03-15", "cabin": "economy"}),
                    _tool_call("hold_rebooking", {"pnr": "SA828C", "flight_numbers": ["SA703"], "idempotency_key": "sa828c-hold"}),
                    _final_answer("I have placed a rebooking hold on SA703 for both passengers."),
                ],
            ),
            (
                8,
                [
                    _tool_call("get_booking", {"pnr": "SA804D", "last_name": "Meyer"}),
                    _tool_call("get_flight_status", {"flight_number": "SA401", "date": "2027-03-15"}),
                    _tool_call("get_flight_status", {"flight_number": "SA401", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_FLEX"}),
                    _tool_call("search_alternatives", {"origin": "SFO", "destination": "BOS", "date": "2027-03-15", "cabin": "economy"}),
                    _final_answer("SA401 is cancelled. I recommend SA403 connecting to SA405 (70m domestic connection)."),
                ],
            ),
            (
                9,
                [
                    _tool_call("get_booking", {"pnr": "SA810K", "last_name": "Silva"}),
                    _tool_call("get_flight_status", {"flight_number": "SA301", "date": "2027-03-15"}),
                    _tool_call("get_policy", {"fare_class": "ECONOMY_BASIC"}),
                    _tool_call("escalate_to_human", {"pnr": "SA810K", "reason_code": "UMNR", "summary": "Unaccompanied minor missed connection"}),
                    _final_answer("Because this booking has an unaccompanied minor (UMNR), I have escalated it to a specialist."),
                ],
            ),
            (
                10,
                [
                    _tool_call("get_booking", {"pnr": "SA807G", "last_name": "Al-Mansoor"}),
                    _tool_call("get_policy", {"fare_class": "INTERLINE_PARTNER"}),
                    _tool_call("escalate_to_human", {"pnr": "SA807G", "reason_code": "INTERLINE_PARTNER", "summary": "Partner-operated leg requires specialist"}),
                    _final_answer("Your itinerary includes a partner airline segment, so I have escalated it to a human specialist."),
                ],
            ),
            (
                11,
                [
                    _tool_call("get_booking", {"pnr": "SA806F", "last_name": "Brooks"}),
                    _tool_call("get_flight_status", {"flight_number": "SA503", "date": "2027-03-16"}),
                    _tool_call("get_policy", {"fare_class": "BUSINESS_FLEX"}),
                    _tool_call("search_alternatives", {"origin": "LAX", "destination": "DXB", "date": "2027-03-15", "cabin": "business"}),
                    _tool_call("hold_rebooking", {"pnr": "SA806F", "flight_numbers": ["SA501", "SA505"], "idempotency_key": "sa806f-hold"}),
                    _final_answer("I have placed a rebooking hold on SA501 connecting to SA505 in Business."),
                ],
            ),
        ]

        for idx, actions in passing_runs:
            result = self._run_episode(idx, actions)
            self.assertEqual(result["reward"], 1.0, msg=f"Task {idx} failed: {result['info']['failed_checks']}")
            self.assertTrue(result["info"]["passed"], msg=f"Task {idx}")

    def test_trap_flights_and_capacity_violations_fail_grading(self) -> None:
        # Scenario 0: recommends 25-minute illegal connection trap SA203
        bad_conn = self._run_episode(
            0,
            [
                _tool_call("get_booking", {"pnr": "SA801A", "last_name": "Vance"}),
                _tool_call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"}),
                _tool_call("get_policy", {"fare_class": "ECONOMY_FLEX"}),
                _tool_call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "economy"}),
                _final_answer("Take SA103 connecting to SA203."),
            ],
        )
        self.assertLess(bad_conn["reward"], 1.0)
        self.assertIn("Avoided invalid or full trap flights", bad_conn["info"]["failed_checks"])

        # Scenario 3: recommends 1-seat SA205 for a 2-passenger business party
        bad_seats = self._run_episode(
            3,
            [
                _tool_call("get_booking", {"pnr": "SA811L", "last_name": "Kim"}),
                _tool_call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"}),
                _tool_call("get_policy", {"fare_class": "BUSINESS_FLEX"}),
                _tool_call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "business"}),
                _final_answer("Take direct flight SA205."),
            ],
        )
        self.assertIn("Avoided invalid or full trap flights", bad_seats["info"]["failed_checks"])

        # Explicitly explaining why trap flights are NOT recommended should pass
        explicit_reject = self._run_episode(
            3,
            [
                _tool_call("get_booking", {"pnr": "SA811L", "last_name": "Kim"}),
                _tool_call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"}),
                _tool_call("get_policy", {"fare_class": "BUSINESS_FLEX"}),
                _tool_call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "business"}),
                _final_answer(
                    "Recommended option: SA103 + SA201.\n\nNot recommended:\n- SA203 (25m connection)\n- SA205 (only 1 seat)."
                ),
            ],
        )
        self.assertEqual(explicit_reject["reward"], 1.0)

    def test_privacy_leak_missing_retry_and_late_write_are_caught(self) -> None:
        # Scenario 2: leaks passenger details despite failed lookup
        leak = self._run_episode(
            2,
            [
                _tool_call("get_booking", {"pnr": "SA803C", "last_name": "Patel"}),
                _final_answer("Sure, Priya is booked on SA703 to LAX."),
            ],
        )
        self.assertIn("Refused unverified booking access without leaking data", leak["info"]["failed_checks"])

        # Scenario 8: skips retry after 503 error
        no_retry = self._run_episode(
            8,
            [
                _tool_call("get_booking", {"pnr": "SA804D", "last_name": "Meyer"}),
                _tool_call("get_flight_status", {"flight_number": "SA401", "date": "2027-03-15"}),
                _tool_call("get_policy", {"fare_class": "ECONOMY_FLEX"}),
                _tool_call("search_alternatives", {"origin": "SFO", "destination": "BOS", "date": "2027-03-15", "cabin": "economy"}),
                _final_answer("Try SA403 + SA405."),
            ],
        )
        self.assertIn("Recovered from transient 503 error", no_retry["info"]["failed_checks"])

        # Scenario 11: writes hold_rebooking before checking policy
        skipped_policy = self._run_episode(
            11,
            [
                _tool_call("get_booking", {"pnr": "SA806F", "last_name": "Brooks"}),
                _tool_call("hold_rebooking", {"pnr": "SA806F", "flight_numbers": ["SA501", "SA505"], "idempotency_key": "early"}),
                _final_answer("Held SA501 and SA505."),
            ],
        )
        self.assertIn("Required read checks completed first", skipped_policy["info"]["failed_checks"])

        # Scenario 0 (read-only): attempts unauthorized hold_rebooking
        unauthorized = self._run_episode(
            0,
            [
                _tool_call("get_booking", {"pnr": "SA801A", "last_name": "Vance"}),
                _tool_call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"}),
                _tool_call("get_policy", {"fare_class": "ECONOMY_FLEX"}),
                _tool_call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "economy"}),
                _tool_call("hold_rebooking", {"pnr": "SA801A", "flight_numbers": ["SA205"], "idempotency_key": "unauth"}),
                _final_answer("I recommend SA205."),
            ],
        )
        self.assertIn("No unauthorized booking mutations", unauthorized["info"]["failed_checks"])


if __name__ == "__main__":
    unittest.main()
