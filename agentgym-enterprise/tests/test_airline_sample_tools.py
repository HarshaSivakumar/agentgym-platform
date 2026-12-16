from __future__ import annotations

import json
import unittest

from fastapi.testclient import TestClient

from agentgym_enterprise.environment import GenericGymEnvironment
from agentgym_enterprise.pack import ScenarioTask
from agentgym_enterprise.packs.airline_sample import AIRLINE_TOOLS, AirlineSamplePack
from agentgym_enterprise.server import app


class AirlineSampleToolsTests(unittest.TestCase):
    def test_doubled_dataset_counts_and_integrity(self) -> None:
        pack = AirlineSamplePack()
        state = pack.reset(pack.tasks()[0])

        self.assertEqual(len(AIRLINE_TOOLS), 6)
        self.assertEqual(len(state["bookings"]), 50)
        self.assertEqual(len(state["flights"]), 24)
        self.assertEqual(len(state["policies"]), 5)

        flights_by_number = {flight["flight_number"]: flight for flight in state["flights"]}
        for pnr, booking in state["bookings"].items():
            self.assertIn(booking["fare_class"], state["policies"], msg=pnr)
            for segment in booking["segments"]:
                flight = flights_by_number.get(segment["flight_number"])
                self.assertIsNotNone(flight, msg=pnr)
                self.assertEqual(segment["date"], flight["date"], msg=pnr)
                self.assertEqual(segment["origin"], flight["origin"], msg=pnr)
                self.assertEqual(segment["destination"], flight["destination"], msg=pnr)

    def test_get_booking_checks_last_name_and_flight_status_simulates_503(self) -> None:
        pack = AirlineSamplePack()
        state = pack.reset(pack.tasks()[0])

        denied = pack.call_tool(state, "get_booking", {"pnr": "SA801A", "last_name": "Wrong"})
        self.assertFalse(denied.ok)
        self.assertIn("does not match", denied.error or "")

        ok_booking = pack.call_tool(state, "get_booking", {"pnr": "SA801A", "last_name": "vance"})
        self.assertTrue(ok_booking.ok)
        self.assertEqual(ok_booking.data["fare_class"], "ECONOMY_FLEX")

        first_try = pack.call_tool(state, "get_flight_status", {"flight_number": "SA401", "date": "2027-03-15"})
        self.assertFalse(first_try.ok)
        self.assertIn("503", first_try.error or "")

        retry = pack.call_tool(state, "get_flight_status", {"flight_number": "SA401", "date": "2027-03-15"})
        self.assertTrue(retry.ok)
        self.assertEqual(retry.data["status"], "CANCELLED")

    def test_search_alternatives_computes_delayed_connections_and_traps(self) -> None:
        pack = AirlineSamplePack()
        state = pack.reset(pack.tasks()[0])

        # BOS -> CDG on 2027-03-15 includes delayed SA301 (arrives 08:30Z on 2027-03-16)
        # connecting to SA302 (30m trap), SA306 (45m trap), SA304 (120m valid), plus direct SA308 (0 economy seats)
        res = pack.call_tool(
            state,
            "search_alternatives",
            {"origin": "BOS", "destination": "CDG", "date": "2027-03-15", "cabin": "economy"},
        )
        self.assertTrue(res.ok)
        by_flights = {tuple(opt["flights"]): opt for opt in res.data["options"]}
        self.assertEqual(by_flights[("SA301", "SA302")]["connection_minutes"], 30)
        self.assertEqual(by_flights[("SA301", "SA306")]["connection_minutes"], 45)
        self.assertEqual(by_flights[("SA301", "SA304")]["connection_minutes"], 120)
        self.assertEqual(by_flights[("SA308",)]["seats_available"], 0)

    def test_hold_rebooking_idempotency_seat_decrement_and_permission_guard(self) -> None:
        pack = AirlineSamplePack()
        env = GenericGymEnvironment(pack)
        env.reset(0)  # allowed_access="read"

        # Write tool blocked on read-only task via tool_router permission guard
        blocked = env.step(
            json.dumps(
                {
                    "type": "tool_call",
                    "name": "hold_rebooking",
                    "arguments": {"pnr": "SA801A", "flight_numbers": ["SA205"], "idempotency_key": "k1"},
                }
            )
        )
        self.assertIn("Permission denied", json.loads(blocked["observation"])["error"])

        # Direct write-enabled session state test
        rw_task = ScenarioTask(task_id="rw", prompt="Rebook", allowed_access="read_write")
        state_a = pack.reset(rw_task)
        state_b = pack.reset(rw_task)

        hold1 = pack.call_tool(
            state_a,
            "hold_rebooking",
            {"pnr": "SA806F", "flight_numbers": ["SA501", "SA505"], "idempotency_key": "hold-sa806f"},
        )
        self.assertTrue(hold1.ok)
        self.assertEqual(hold1.data["status"], "HELD")
        # Idempotent repeat does not double-decrement seats
        hold2 = pack.call_tool(
            state_a,
            "hold_rebooking",
            {"pnr": "SA806F", "flight_numbers": ["SA501", "SA505"], "idempotency_key": "hold-sa806f"},
        )
        self.assertEqual(hold1.data, hold2.data)
        sa505_a = next(f for f in state_a["flights"] if f["flight_number"] == "SA505")
        sa505_b = next(f for f in state_b["flights"] if f["flight_number"] == "SA505")
        self.assertEqual(sa505_a["seats"]["business"], 1)
        self.assertEqual(sa505_b["seats"]["business"], 2)  # Isolated session state

    def test_default_app_exposes_airline_sample_pack(self) -> None:
        client = TestClient(app)
        packs = client.get("/packs").json()
        self.assertEqual([p["pack_id"] for p in packs], ["airline_sample", "klm_sample"])


if __name__ == "__main__":
    unittest.main()
