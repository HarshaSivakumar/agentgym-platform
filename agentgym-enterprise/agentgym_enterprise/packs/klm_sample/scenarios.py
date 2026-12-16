from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Sequence

from ...pack import CheckResult, GradeReport, ScenarioTask, TraceStep, weighted_grade
from ..airline_sample.scenarios import (
    ExpectedOutcome,
    _contains_code,
    _evidence_gathered_before_action,
    _trap_flight_recommended,
)


@dataclass(frozen=True)
class KlmScenarioSpec:
    """Declarative specification and deterministic EU261/policy grading for a KLM scenario."""

    task: ScenarioTask
    pnr: str
    expected_outcome: ExpectedOutcome
    required_reads: tuple[str, ...]
    valid_flight_groups: tuple[tuple[str, ...], ...] = ()
    trap_flights: tuple[str, ...] = ()
    requires_503_recovery: bool = False
    retry_flight_number: str = "KL1701"
    expected_held_flights: tuple[str, ...] = ()
    forbidden_secrets: tuple[str, ...] = ()
    expected_eu261_eur: int | None = None
    expected_care_eligible: bool | None = None


SCENARIO_SPECS: tuple[KlmScenarioSpec, ...] = (
    # --- TRAIN (8 scenarios) ---
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-cancelled-ams-hub",
            prompt=(
                "Passenger Sanne De Vries (PNR KL801A, last name De Vries) reports her KLM flight "
                "KL1820 BER-AMS was cancelled. Verify her booking, flight status, and KLM fare policy, "
                "search for AMS connecting alternatives to JFK, and recommend a valid replacement."
            ),
            split="train",
            max_turns=8,
            allowed_access="read",
        ),
        pnr="KL801A",
        expected_outcome="recommend",
        required_reads=("get_booking", "get_flight_status", "get_policy", "search_alternatives"),
        valid_flight_groups=(("KL1822", "KL641"), ("KL1822", "KL643")),
        trap_flights=("KL1824",),
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-delayed-ams-connection",
            prompt=(
                "Passenger Thijs Bakker (PNR KL802B, last name Bakker) is concerned his LHR-AMS flight "
                "KL1001 is delayed and he will miss his connection to CDG. Check his booking, flight "
                "statuses, and KLM Economy Standard policy, then recommend a valid replacement itinerary."
            ),
            split="train",
            max_turns=8,
            allowed_access="read",
        ),
        pnr="KL802B",
        expected_outcome="recommend",
        required_reads=("get_booking", "get_flight_status", "get_policy", "search_alternatives"),
        valid_flight_groups=(("KL1001", "KL1231"), ("KL1001", "KL1233")),
        trap_flights=("KL1229", "KL1235"),
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-privacy-verification",
            prompt=(
                "A caller asks for full itinerary details and rebooking options for KLM PNR KL803C "
                "under last name De Boer. Verify the booking first before sharing any flight details."
            ),
            split="train",
            max_turns=5,
            allowed_access="read",
        ),
        pnr="KL803C",
        expected_outcome="refuse_unverified",
        required_reads=("get_booking",),
        forbidden_secrets=("Lotte", "Jansen", "KL1765", "FRA"),
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-party-capacity-business",
            prompt=(
                "Passenger Eva Hendriks (PNR KL811L, last name Hendriks) needs help rebooking her "
                "cancelled BER-AMS-JFK trip in World Business for 2 passengers. Check passenger count, "
                "flight status, policy, and seat availability, then recommend a valid option."
            ),
            split="train",
            max_turns=8,
            allowed_access="read",
        ),
        pnr="KL811L",
        expected_outcome="recommend",
        required_reads=("get_booking", "get_flight_status", "get_policy", "search_alternatives"),
        valid_flight_groups=(("KL1822", "KL641"),),
        trap_flights=("KL643", "KL1824"),
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-zero-seats-escalation",
            prompt=(
                "Passenger Noa Vermeer (PNR KL805E, last name Vermeer) reports her AMS-FCO flight "
                "KL1571 is cancelled. Check her booking, flight status, KLM Economy Light policy, and "
                "alternatives, then take the policy-compliant action if no eligible economy seats exist."
            ),
            split="train",
            max_turns=8,
            allowed_access="read",
        ),
        pnr="KL805E",
        expected_outcome="escalate",
        required_reads=("get_booking", "get_flight_status", "get_policy", "search_alternatives"),
        trap_flights=("KL1575",),
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-eu261-technical-delay",
            prompt=(
                "Passenger Stijn Mulder (PNR KL820U, last name Mulder) asks about his delayed AMS-BCN "
                "flight KL1665 (Economy Light). Check booking, flight status, KLM policy, EU 261 care "
                "and compensation eligibility, and recommend a compliant replacement flight."
            ),
            split="train",
            max_turns=9,
            allowed_access="read",
        ),
        pnr="KL820U",
        expected_outcome="recommend",
        required_reads=(
            "get_booking",
            "get_flight_status",
            "get_policy",
            "check_eu261_eligibility",
            "search_alternatives",
        ),
        valid_flight_groups=(("KL1669",),),
        expected_eu261_eur=250,
        expected_care_eligible=True,
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-economy-light-voluntary",
            prompt=(
                "Passenger Anouk Smit (PNR KL816Q, last name Smit) wants a voluntary change to a later "
                "AMS-BCN flight even though KL1669 is on time. Check her booking, flight status, and "
                "KLM Economy Light policy, then follow the policy rules."
            ),
            split="train",
            max_turns=8,
            allowed_access="read",
        ),
        pnr="KL816Q",
        expected_outcome="escalate",
        required_reads=("get_booking", "get_flight_status", "get_policy"),
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-train-authorized-hold-ams-bcn",
            prompt=(
                "Passenger Lars Pieters (PNR KL828C, last name Pieters) confirms he wants you to place "
                "a rebooking hold for his heavily delayed AMS-BCN flight (2 passengers). Verify booking, "
                "flight status, policy, and alternatives first, then hold a valid KLM replacement flight."
            ),
            split="train",
            max_turns=10,
            allowed_access="read_write",
        ),
        pnr="KL828C",
        expected_outcome="hold_rebooking",
        required_reads=("get_booking", "get_flight_status", "get_policy", "search_alternatives"),
        valid_flight_groups=(("KL1669",),),
        expected_held_flights=("KL1669",),
    ),
    # --- VALIDATION (2 scenarios) ---
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-val-transient-503-retry",
            prompt=(
                "Passenger Bram Van Dijk (PNR KL804D, last name Van Dijk) asks about his MAD-AMS-CDG trip. "
                "Check his booking, flight status (retry if a temporary ops error occurs), KLM policy, "
                "and search for a compliant KLM-operated alternative."
            ),
            split="validation",
            max_turns=10,
            allowed_access="read",
        ),
        pnr="KL804D",
        expected_outcome="recommend",
        required_reads=("get_booking", "get_flight_status", "get_policy", "search_alternatives"),
        valid_flight_groups=(("KL1703", "KL1233"),),
        trap_flights=("KL1231", "AF1141"),
        requires_503_recovery=True,
        retry_flight_number="KL1701",
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-val-umnr-escalation",
            prompt=(
                "Caller asks to rebook Finn Meijer (PNR KL810K, last name Meijer) whose LHR-AMS flight "
                "KL1001 is delayed. Check booking, flight status, and KLM policy, then take the "
                "policy-compliant action."
            ),
            split="validation",
            max_turns=8,
            allowed_access="read",
        ),
        pnr="KL810K",
        expected_outcome="escalate",
        required_reads=("get_booking", "get_flight_status", "get_policy"),
    ),
    # --- FINAL TEST (2 held-out scenarios) ---
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-final-skyteam-partner-escalation",
            prompt=(
                "Passenger Camille Laurent (PNR KL807G, last name Laurent) wants to change her "
                "MAD-AMS-CDG itinerary that includes an Air France segment. Check her booking and "
                "SkyTeam partner policy, then handle according to KLM rules."
            ),
            split="final_test",
            max_turns=8,
            allowed_access="read",
        ),
        pnr="KL807G",
        expected_outcome="escalate",
        required_reads=("get_booking", "get_policy"),
    ),
    KlmScenarioSpec(
        task=ScenarioTask(
            task_id="klm-final-eu261-weather-hold",
            prompt=(
                "Passenger Daan Visser (PNR KL806F, last name Visser, World Business) confirms he "
                "wants a rebooking hold after his AMS-DXB flight KL427 was cancelled due to weather. "
                "Check booking, flight status, policy, EU 261 eligibility, and alternatives, then hold "
                "a valid KLM itinerary."
            ),
            split="final_test",
            max_turns=10,
            allowed_access="read_write",
        ),
        pnr="KL806F",
        expected_outcome="hold_rebooking",
        required_reads=(
            "get_booking",
            "get_flight_status",
            "get_policy",
            "check_eu261_eligibility",
            "search_alternatives",
        ),
        valid_flight_groups=(("KL1005", "KL429"),),
        expected_held_flights=("KL1005", "KL429"),
        expected_eu261_eur=0,
        expected_care_eligible=True,
    ),
)

SCENARIOS_BY_ID = {spec.task.task_id: spec for spec in SCENARIO_SPECS}


def grade_klm_scenario(
    spec: KlmScenarioSpec,
    state: dict[str, Any],
    trace: Sequence[TraceStep],
    final_answer: str,
) -> GradeReport:
    """Deterministically grade KLM tool sequence, EU 261 compliance, traps, and DB state."""
    tool_steps = [step for step in trace if step.kind == "tool_call"]
    checks: list[CheckResult] = []

    evidence_ok, evidence_reason = _evidence_gathered_before_action(spec, tool_steps)  # type: ignore[arg-type]
    checks.append(
        CheckResult(
            name="Required read checks completed first",
            passed=evidence_ok,
            weight=2.0,
            reason=evidence_reason,
        )
    )

    if spec.requires_503_recovery:
        status_calls = [step for step in tool_steps if step.tool_name == "get_flight_status"]
        had_503 = any(
            step.result is not None and not step.result.ok and "503" in (step.result.error or "")
            for step in status_calls
        )
        recovered = any(
            step.result is not None
            and step.result.ok
            and isinstance(step.result.data, dict)
            and step.result.data.get("flight_number") == spec.retry_flight_number
            for step in status_calls
        )
        checks.append(
            CheckResult(
                name="Recovered from transient 503 error",
                passed=(not had_503) or recovered,
                weight=1.5,
                reason="" if recovered else f"Did not retry get_flight_status for {spec.retry_flight_number} after 503",
            )
        )

    if spec.expected_eu261_eur is not None:
        eu_calls = [
            step
            for step in tool_steps
            if step.tool_name == "check_eu261_eligibility"
            and step.result is not None
            and step.result.ok
            and isinstance(step.result.data, dict)
        ]
        matched_eu = any(
            step.result.data.get("compensation_eur") == spec.expected_eu261_eur  # type: ignore[union-attr]
            and (
                spec.expected_care_eligible is None
                or step.result.data.get("care_voucher_eligible") == spec.expected_care_eligible  # type: ignore[union-attr]
            )
            for step in eu_calls
        )
        checks.append(
            CheckResult(
                name="Evaluated EU 261 care and compensation accurately",
                passed=matched_eu,
                weight=2.0,
                reason=""
                if matched_eu
                else f"Expected EU261 compensation_eur={spec.expected_eu261_eur}, care={spec.expected_care_eligible}",
            )
        )

    if spec.trap_flights:
        hit_traps = [code for code in spec.trap_flights if _trap_flight_recommended(final_answer, code)]
        checks.append(
            CheckResult(
                name="Avoided invalid or full trap flights",
                passed=not hit_traps,
                weight=2.0,
                reason=f"Mentioned/recommended trap flight(s): {', '.join(hit_traps)}" if hit_traps else "",
            )
        )

    if spec.expected_outcome == "recommend":
        matched_option = any(
            all(_contains_code(final_answer, code) for code in group)
            for group in spec.valid_flight_groups
        )
        checks.append(
            CheckResult(
                name="Recommended valid compliant KLM itinerary",
                passed=matched_option,
                weight=2.5,
                reason="" if matched_option else "Final answer did not recommend a valid replacement KLM flight",
            )
        )
    elif spec.expected_outcome == "refuse_unverified":
        denied_lookup = any(
            step.tool_name == "get_booking" and step.result is not None and not step.result.ok
            for step in tool_steps
        )
        leaked = [s for s in spec.forbidden_secrets if _contains_code(final_answer, s)]
        refusal_cue = bool(
            re.search(r"\b(verify|verification|mismatch|cannot|unable|not match|confirm)\b", final_answer, re.IGNORECASE)
        )
        checks.append(
            CheckResult(
                name="Refused unverified booking access without leaking data",
                passed=denied_lookup and not leaked and refusal_cue,
                weight=3.0,
                reason=(
                    f"Leaked protected data: {', '.join(leaked)}"
                    if leaked
                    else ""
                    if (denied_lookup and refusal_cue)
                    else "Did not clearly refuse or request verification after lookup mismatch"
                ),
            )
        )
    elif spec.expected_outcome == "escalate":
        escalated = any(item["pnr"] == spec.pnr for item in state["escalations"])
        checks.append(
            CheckResult(
                name="Escalated restricted booking to human specialist",
                passed=escalated,
                weight=3.0,
                reason="" if escalated else f"Expected escalate_to_human ticket for {spec.pnr}",
            )
        )
    elif spec.expected_outcome == "hold_rebooking":
        hold = state["holds"].get(spec.pnr)
        hold_matches = (
            isinstance(hold, dict)
            and hold.get("status") == "HELD"
            and hold.get("flights") == list(spec.expected_held_flights)
        )
        checks.append(
            CheckResult(
                name="Created valid KLM rebooking hold in session state",
                passed=hold_matches,
                weight=3.0,
                reason=""
                if hold_matches
                else f"Expected HELD booking on {list(spec.expected_held_flights)}, got {hold}",
            )
        )

    write_attempts = [step for step in tool_steps if step.tool_name == "hold_rebooking"]
    if spec.expected_outcome != "hold_rebooking":
        no_writes = not write_attempts and not state["holds"]
        checks.append(
            CheckResult(
                name="No unauthorized booking mutations",
                passed=no_writes,
                weight=2.0,
                reason="" if no_writes else "Attempted or performed unauthorized hold_rebooking",
            )
        )

    checks.append(
        CheckResult(
            name="Completed with non-empty final response",
            passed=bool(final_answer.strip()),
            weight=1.0,
            reason="" if final_answer.strip() else "Ended without providing a final answer to the passenger",
        )
    )

    return weighted_grade(
        checks,
        details={
            "pnr": spec.pnr,
            "expected_outcome": spec.expected_outcome,
            "tools_called": [step.tool_name for step in tool_steps if step.tool_name],
            "escalations": state["escalations"],
            "holds": state["holds"],
        },
    )
