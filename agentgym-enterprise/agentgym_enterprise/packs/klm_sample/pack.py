from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Sequence

from ...pack import GradeReport, ScenarioTask, ToolResult, ToolSpec, TraceStep
from ..airline_sample.pack import AirlineSamplePack
from .scenarios import SCENARIOS_BY_ID, SCENARIO_SPECS, grade_klm_scenario

DATA_PATH = Path(__file__).with_name("data.json")

STARTER_PROMPT = (
    "You are a KLM Royal Dutch Airlines disruption and EU 261 support assistant. "
    "Use the provided tools to verify the passenger's booking, check flight status, inspect KLM fare policies, "
    "check EU 261 eligibility when disrupted, and never invent flight or booking details."
)

KLM_FARE_CLASSES = [
    "ECONOMY_LIGHT",
    "ECONOMY_STANDARD",
    "ECONOMY_FLEX",
    "PREMIUM_COMFORT",
    "WORLD_BUSINESS",
    "SKYTEAM_PARTNER",
]

KLM_TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="get_booking",
        description="Look up a KLM passenger booking by PNR and passenger last name.",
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
        description="Retrieve AF-KLM Flight Status fields (operational status, delay, distance, and effective timing).",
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
        description="Fetch KLM fare family rules (Light, Standard, Flex, Premium Comfort, World Business, SkyTeam Partner).",
        access="read",
        parameters={
            "type": "object",
            "properties": {
                "fare_class": {
                    "type": "string",
                    "enum": KLM_FARE_CLASSES,
                },
            },
            "required": ["fare_class"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="check_eu261_eligibility",
        description="Compute EU 261/2004 care voucher and financial compensation eligibility for a disrupted KLM flight.",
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
        name="search_alternatives",
        description="Search direct and 1-stop AMS-hub replacement flights between origin and destination.",
        access="read",
        parameters={
            "type": "object",
            "properties": {
                "origin": {"type": "string"},
                "destination": {"type": "string"},
                "date": {"type": "string"},
                "cabin": {"type": "string", "enum": ["economy", "premium_comfort", "business"]},
            },
            "required": ["origin", "destination", "date", "cabin"],
            "additionalProperties": False,
        },
    ),
    ToolSpec(
        name="escalate_to_human",
        description="Escalate an ineligible Economy Light voluntary change, UMNR, zero-seat, or SkyTeam partner case.",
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
        description="Place a provisional KLM rebooking hold on replacement flight numbers (write action).",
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


class KlmSamplePack(AirlineSamplePack):
    """Synthetic KLM Royal Dutch Airlines pack aligned with AF-KLM schemas and EU 261 rules."""

    pack_id = "klm_sample"
    description = (
        "Synthetic KLM (AMS hub) pack (50 bookings, 24 flights, 6 policies, 7 tools) "
        "aligned with AF-KLM Flight Status fields, Light/Standard/Flex fares, Flying Blue tiers, and EU 261/2004 rules."
    )
    starter_prompt = STARTER_PROMPT

    def __init__(self) -> None:
        self._seed = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    def tasks(self) -> tuple[ScenarioTask, ...]:
        return tuple(spec.task for spec in SCENARIO_SPECS)

    def tools(self, task: ScenarioTask) -> tuple[ToolSpec, ...]:
        return KLM_TOOLS

    def reset(self, task: ScenarioTask) -> dict[str, Any]:
        state = super().reset(task)
        state["eu261_rules"] = copy.deepcopy(self._seed["eu261_rules"])
        return state

    def describe_environment(self) -> dict[str, Any]:
        summary = super().describe_environment()
        summary["domain"] = (
            f"{self._seed['carrier']} (Synthetic AMS-hub sandbox aligned with AF-KLM Open API & EU 261)"
        )
        summary["eu261_rules"] = copy.deepcopy(self._seed["eu261_rules"])
        return summary

    def call_tool(
        self,
        state: dict[str, Any],
        name: str,
        arguments: dict[str, Any],
    ) -> ToolResult:
        if name == "check_eu261_eligibility":
            return self._check_eu261_eligibility(state, arguments)
        return super().call_tool(state, name, arguments)

    def grade(
        self,
        task: ScenarioTask,
        state: dict[str, Any],
        trace: Sequence[TraceStep],
        final_answer: str,
    ) -> GradeReport:
        spec = SCENARIOS_BY_ID[task.task_id]
        return grade_klm_scenario(spec, state, trace, final_answer)

    def _check_eu261_eligibility(self, state: dict[str, Any], arguments: dict[str, Any]) -> ToolResult:
        flight_number = arguments["flight_number"].strip().upper()
        date = arguments["date"].strip()
        flight = self._find_flight(state, flight_number, date)
        if flight is None:
            return ToolResult(ok=False, error=f"Flight {flight_number} on {date} not found")

        rules = state.get("eu261_rules", {})
        exempt_reasons = set(rules.get("extraordinary_exempt_reasons", ["WEATHER", "ATC_RESTRICTION"]))
        delay_minutes = int(flight.get("delay_minutes", 0))
        distance_km = int(flight.get("distance_km", 0))
        reason = flight.get("reason")
        cancelled = flight.get("status") == "CANCELLED"

        care_eligible = cancelled or delay_minutes >= int(rules.get("care_voucher_delay_minutes", 120))
        extraordinary = reason in exempt_reasons

        compensation_eur = 0
        if not extraordinary and (cancelled or delay_minutes >= int(rules.get("compensation_delay_minutes", 180))):
            if distance_km < 1500:
                compensation_eur = 250
            elif distance_km <= 3500:
                compensation_eur = 400
            elif not cancelled and delay_minutes < 240:
                compensation_eur = 300
            else:
                compensation_eur = 600

        return ToolResult(
            ok=True,
            data={
                "flight_number": flight["flight_number"],
                "date": flight["date"],
                "distance_km": distance_km,
                "status": flight["status"],
                "delay_minutes": delay_minutes,
                "reason": reason,
                "extraordinary_circumstance": extraordinary,
                "care_voucher_eligible": care_eligible,
                "compensation_eur": compensation_eur,
                "regulation": "EU 261/2004",
            },
        )
