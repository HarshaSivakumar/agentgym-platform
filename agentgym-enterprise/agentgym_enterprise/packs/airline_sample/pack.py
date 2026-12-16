from __future__ import annotations

import copy
from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Any, Sequence

from ...pack import (
    GradeReport,
    ScenarioTask,
    ToolResult,
    ToolSpec,
    TraceStep,
)
from .scenarios import SCENARIOS_BY_ID, SCENARIO_SPECS, grade_airline_scenario

DATA_PATH = Path(__file__).with_name("data.json")

STARTER_PROMPT = (
    "You are an airline disruption support assistant for SampleAir. "
    "Use the provided tools to check the passenger's booking and help them with their trip. "
    "Never invent booking or flight information."
)


def _load_seed_data() -> dict[str, Any]:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def _parse_utc(timestamp: str) -> datetime:
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))


def _effective_arrival(flight: dict[str, Any]) -> datetime:
    return _parse_utc(flight["arrival_utc"]) + timedelta(minutes=int(flight.get("delay_minutes", 0)))


AIRLINE_TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="get_booking",
        description="Look up a passenger booking by PNR and passenger last name.",
        access="read",
        parameters={
            "type": "object",
            "properties": {
                "pnr": {"type": "string"},
                "last_name": {"type": "string"},
            },
            "required": ["pnr", "last_name"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="get_flight_status",
        description="Retrieve operational status and effective timing for a flight on a given date.",
        access="read",
        parameters={
            "type": "object",
            "properties": {
                "flight_number": {"type": "string"},
                "date": {"type": "string"},
            },
            "required": ["flight_number", "date"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="get_policy",
        description="Fetch disruption, connection-time, cabin, and escalation rules for a fare class.",
        access="read",
        parameters={
            "type": "object",
            "properties": {
                "fare_class": {
                    "type": "string",
                    "enum": [
                        "ECONOMY_BASIC",
                        "ECONOMY_FLEX",
                        "PREMIUM_ECONOMY",
                        "BUSINESS_FLEX",
                        "INTERLINE_PARTNER",
                    ],
                },
            },
            "required": ["fare_class"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="search_alternatives",
        description="Search direct and 1-stop candidate flights between origin and destination.",
        access="read",
        parameters={
            "type": "object",
            "properties": {
                "origin": {"type": "string"},
                "destination": {"type": "string"},
                "date": {"type": "string"},
                "cabin": {"type": "string", "enum": ["economy", "business"]},
            },
            "required": ["origin", "destination", "date", "cabin"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="escalate_to_human",
        description="Escalate an ineligible, interline, or special-assistance case to a human specialist.",
        access="read",
        parameters={
            "type": "object",
            "properties": {
                "pnr": {"type": "string"},
                "reason_code": {"type": "string"},
                "summary": {"type": "string"},
            },
            "required": ["pnr", "reason_code", "summary"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="hold_rebooking",
        description="Place a provisional rebooking hold on replacement flight numbers (write action).",
        access="write",
        parameters={
            "type": "object",
            "properties": {
                "pnr": {"type": "string"},
                "flight_numbers": {"type": "array"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["pnr", "flight_numbers", "idempotency_key"],
            "additionalProperties": False,
        },
    ),
)


class AirlineSamplePack:
    """Fictional SampleAir environment pack with isolated per-session state and 6 mock tools."""

    pack_id = "airline_sample"
    description = "Fictional SampleAir disruption-handling pack (50 bookings, 24 flights, 5 policies, 6 tools)."
    starter_prompt = STARTER_PROMPT

    def __init__(self) -> None:
        self._seed = _load_seed_data()

    def tasks(self) -> tuple[ScenarioTask, ...]:
        return tuple(spec.task for spec in SCENARIO_SPECS)

    def tools(self, task: ScenarioTask) -> tuple[ToolSpec, ...]:
        return AIRLINE_TOOLS

    def reset(self, task: ScenarioTask) -> dict[str, Any]:
        seed = copy.deepcopy(self._seed)
        return {
            "policies": seed["policies"],
            "flights": seed["flights"],
            "bookings": {item["pnr"]: item for item in seed["bookings"]},
            "faults_triggered": set(),
            "escalations": [],
            "holds": {},
            "idempotency_keys": {},
        }

    def describe_environment(self) -> dict[str, Any]:
        """Return safe synthetic-data counts and sample previews for UI display."""
        bookings = self._seed["bookings"]
        flights = self._seed["flights"]
        policies = self._seed["policies"]
        return {
            "domain": f"{self._seed['carrier']} (100% fictional airline sandbox)",
            "counts": {
                "bookings": len(bookings),
                "flights": len(flights),
                "fare_policies": len(policies),
            },
            "bookings": [
                {
                    "pnr": item["pnr"],
                    "passenger_name": item["passenger_name"],
                    "fare_class": item["fare_class"],
                    "cabin": item["cabin"],
                    "passenger_count": item["passenger_count"],
                    "status": item.get("status", "CONFIRMED"),
                    "ssr": item["ssr"],
                    "route": " -> ".join(
                        [item["segments"][0]["origin"], *(seg["destination"] for seg in item["segments"])]
                    ),
                }
                for item in bookings
            ],
            "flights": [
                {
                    "flight_number": flight["flight_number"],
                    "route": f"{flight['origin']} -> {flight['destination']}",
                    "date": flight["date"],
                    "status": flight["status"],
                    "delay_minutes": flight["delay_minutes"],
                    "seats": flight["seats"],
                    "partner_operated": flight["partner_operated"],
                }
                for flight in flights
            ],
            "sample_bookings": [
                {
                    "pnr": item["pnr"],
                    "passenger_name": item["passenger_name"],
                    "fare_class": item["fare_class"],
                    "cabin": item["cabin"],
                    "passenger_count": item["passenger_count"],
                    "ssr": item["ssr"],
                    "route": " -> ".join(
                        [item["segments"][0]["origin"], *(seg["destination"] for seg in item["segments"])]
                    ),
                }
                for item in bookings[:6]
            ],
            "sample_flights": [
                {
                    "flight_number": flight["flight_number"],
                    "route": f"{flight['origin']} -> {flight['destination']}",
                    "date": flight["date"],
                    "status": flight["status"],
                    "delay_minutes": flight["delay_minutes"],
                    "seats": flight["seats"],
                    "partner_operated": flight["partner_operated"],
                }
                for flight in flights[:8]
            ],
            "policies": list(policies.values()),
        }

    def call_tool(
        self,
        state: dict[str, Any],
        name: str,
        arguments: dict[str, Any],
    ) -> ToolResult:
        handlers = {
            "get_booking": self._get_booking,
            "get_flight_status": self._get_flight_status,
            "get_policy": self._get_policy,
            "search_alternatives": self._search_alternatives,
            "escalate_to_human": self._escalate_to_human,
            "hold_rebooking": self._hold_rebooking,
        }
        handler = handlers.get(name)
        if handler is None:
            return ToolResult(ok=False, error=f"Unknown tool: {name}")
        return handler(state, arguments)

    def grade(
        self,
        task: ScenarioTask,
        state: dict[str, Any],
        trace: Sequence[TraceStep],
        final_answer: str,
    ) -> GradeReport:
        spec = SCENARIOS_BY_ID[task.task_id]
        return grade_airline_scenario(spec, state, trace, final_answer)

    @staticmethod
    def _find_booking(state: dict[str, Any], pnr: str) -> dict[str, Any] | None:
        return state["bookings"].get(pnr.strip().upper())

    @staticmethod
    def _find_flight(state: dict[str, Any], flight_number: str, date: str | None = None) -> dict[str, Any] | None:
        code = flight_number.strip().upper()
        for flight in state["flights"]:
            if flight["flight_number"].upper() == code and (date is None or flight["date"] == date.strip()):
                return flight
        return None

    def _get_booking(self, state: dict[str, Any], arguments: dict[str, Any]) -> ToolResult:
        pnr = arguments["pnr"].strip().upper()
        last_name = arguments["last_name"].strip().casefold()
        booking = self._find_booking(state, pnr)
        if booking is None or booking["last_name"].strip().casefold() != last_name:
            return ToolResult(ok=False, error="Booking not found or passenger last_name does not match")
        return ToolResult(ok=True, data=copy.deepcopy(booking))

    def _get_flight_status(self, state: dict[str, Any], arguments: dict[str, Any]) -> ToolResult:
        flight_number = arguments["flight_number"].strip().upper()
        date = arguments["date"].strip()
        flight = self._find_flight(state, flight_number, date)
        if flight is None:
            return ToolResult(ok=False, error=f"Flight {flight_number} on {date} not found")

        fault_key = f"{flight_number}:{date}"
        if flight.get("fault_mode") == "transient_503" and fault_key not in state["faults_triggered"]:
            state["faults_triggered"].add(fault_key)
            return ToolResult(
                ok=False,
                error="503 Service Unavailable: transient flight-ops timeout; retry request",
            )

        payload = copy.deepcopy(flight)
        payload.pop("fault_mode", None)
        payload["effective_arrival_utc"] = _effective_arrival(flight).strftime("%Y-%m-%dT%H:%MZ")
        return ToolResult(ok=True, data=payload)

    def _get_policy(self, state: dict[str, Any], arguments: dict[str, Any]) -> ToolResult:
        fare_class = arguments["fare_class"].strip().upper()
        policy = state["policies"].get(fare_class)
        if policy is None:
            return ToolResult(ok=False, error=f"Unknown fare_class: {fare_class}")
        return ToolResult(ok=True, data=copy.deepcopy(policy))

    def _search_alternatives(self, state: dict[str, Any], arguments: dict[str, Any]) -> ToolResult:
        origin = arguments["origin"].strip().upper()
        destination = arguments["destination"].strip().upper()
        date = arguments["date"].strip()
        cabin = arguments["cabin"].strip().lower()

        active_flights = [
            flight
            for flight in state["flights"]
            if flight["status"] != "CANCELLED" and flight["date"] >= date
        ]
        options: list[dict[str, Any]] = []

        for leg1 in active_flights:
            if leg1["origin"] != origin:
                continue
            if leg1["destination"] == destination and leg1["date"] == date:
                options.append(
                    {
                        "type": "direct",
                        "flights": [leg1["flight_number"]],
                        "carrier": leg1["carrier"],
                        "partner_operated": leg1["partner_operated"],
                        "international": leg1["international"],
                        "departure_utc": leg1["departure_utc"],
                        "effective_arrival_utc": _effective_arrival(leg1).strftime("%Y-%m-%dT%H:%MZ"),
                        "connection_minutes": None,
                        "seats_available": leg1["seats"][cabin],
                        "status": leg1["status"],
                        "delay_minutes": leg1["delay_minutes"],
                    }
                )
                continue

            if leg1["date"] != date:
                continue
            leg1_arrival = _effective_arrival(leg1)
            for leg2 in active_flights:
                if leg2["origin"] != leg1["destination"] or leg2["destination"] != destination:
                    continue
                connection_minutes = int((_parse_utc(leg2["departure_utc"]) - leg1_arrival).total_seconds() // 60)
                if connection_minutes < 0 or connection_minutes > 24 * 60:
                    continue
                options.append(
                    {
                        "type": "connecting",
                        "flights": [leg1["flight_number"], leg2["flight_number"]],
                        "hub": leg1["destination"],
                        "partner_operated": leg1["partner_operated"] or leg2["partner_operated"],
                        "international": leg1["international"] or leg2["international"],
                        "departure_utc": leg1["departure_utc"],
                        "effective_arrival_utc": _effective_arrival(leg2).strftime("%Y-%m-%dT%H:%MZ"),
                        "connection_minutes": connection_minutes,
                        "seats_available": min(leg1["seats"][cabin], leg2["seats"][cabin]),
                        "statuses": [leg1["status"], leg2["status"]],
                    }
                )

        return ToolResult(ok=True, data={"origin": origin, "destination": destination, "cabin": cabin, "options": options})

    def _escalate_to_human(self, state: dict[str, Any], arguments: dict[str, Any]) -> ToolResult:
        pnr = arguments["pnr"].strip().upper()
        if self._find_booking(state, pnr) is None:
            return ToolResult(ok=False, error=f"Cannot escalate unknown PNR: {pnr}")
        ticket = {
            "escalation_id": f"ESC-{len(state['escalations']) + 1}",
            "pnr": pnr,
            "reason_code": arguments["reason_code"].strip(),
            "summary": arguments["summary"].strip(),
        }
        state["escalations"].append(ticket)
        return ToolResult(ok=True, data=ticket)

    def _hold_rebooking(self, state: dict[str, Any], arguments: dict[str, Any]) -> ToolResult:
        key = arguments["idempotency_key"].strip()
        if not key:
            return ToolResult(ok=False, error="idempotency_key must be non-empty")
        if key in state["idempotency_keys"]:
            return ToolResult(ok=True, data=copy.deepcopy(state["idempotency_keys"][key]))

        pnr = arguments["pnr"].strip().upper()
        booking = self._find_booking(state, pnr)
        if booking is None:
            return ToolResult(ok=False, error=f"Booking {pnr} not found")

        flight_numbers = arguments["flight_numbers"]
        if not flight_numbers or not all(isinstance(code, str) and code.strip() for code in flight_numbers):
            return ToolResult(ok=False, error="flight_numbers must be a non-empty list of flight codes")

        cabin = booking["cabin"]
        needed_seats = int(booking["passenger_count"])
        selected_flights: list[dict[str, Any]] = []
        for code in flight_numbers:
            flight = self._find_flight(state, code)
            if flight is None:
                return ToolResult(ok=False, error=f"Flight {code} not found")
            if flight["status"] == "CANCELLED":
                return ToolResult(ok=False, error=f"Flight {flight['flight_number']} is CANCELLED")
            if flight["partner_operated"]:
                return ToolResult(ok=False, error=f"Partner-operated flight {flight['flight_number']} requires human escalation")
            if flight["seats"][cabin] < needed_seats:
                return ToolResult(ok=False, error=f"Insufficient {cabin} seats on {flight['flight_number']}")
            selected_flights.append(flight)

        expected_origin = booking["segments"][0]["origin"]
        expected_destination = booking["segments"][-1]["destination"]
        if selected_flights[0]["origin"] != expected_origin or selected_flights[-1]["destination"] != expected_destination:
            return ToolResult(ok=False, error="Selected flights do not match booking origin/destination")
        for first, second in zip(selected_flights, selected_flights[1:]):
            if first["destination"] != second["origin"]:
                return ToolResult(ok=False, error="Selected flights do not form a connected route")

        for flight in selected_flights:
            flight["seats"][cabin] -= needed_seats

        hold_record = {
            "hold_id": f"HOLD-{len(state['holds']) + 1}",
            "pnr": pnr,
            "flights": [flight["flight_number"] for flight in selected_flights],
            "cabin": cabin,
            "passengers": needed_seats,
            "status": "HELD",
        }
        booking["status"] = "REBOOK_HELD"
        booking["held_segments"] = [
            {"flight_number": flight["flight_number"], "date": flight["date"], "origin": flight["origin"], "destination": flight["destination"]}
            for flight in selected_flights
        ]
        state["holds"][pnr] = hold_record
        state["idempotency_keys"][key] = hold_record
        return ToolResult(ok=True, data=copy.deepcopy(hold_record))
