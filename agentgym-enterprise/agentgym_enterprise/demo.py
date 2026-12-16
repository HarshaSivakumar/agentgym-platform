from __future__ import annotations

import json
from pathlib import Path
import re
from statistics import mean
import threading
import time
from typing import Callable
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .config import build_chat_model
from .evaluation import split_indices
from .llm import ChatModel
from .optimize import resolve_state_path, run_optimization, starter_prompt_for
from .pack import EnvironmentPack, PackRegistry

MAX_ITERATIONS = 3
RUNS_DIR = Path(__file__).resolve().parents[1] / "runs"
PAGE_PATH = Path(__file__).resolve().parent / "static" / "demo.html"

RuntimeFactory = Callable[[], tuple[ChatModel, ChatModel]]


class _SimulatedWorker:
    """Zero-cost deterministic worker used strictly when running an offline simulated demo."""

    def generate(self, conversation: list[dict[str, str]]) -> tuple[str, None]:
        system_prompt = conversation[0]["content"]
        user_msg = conversation[1]["content"]
        improved = "CHECK_ALL_RULES" in system_prompt
        tool_obs = [
            msg for msg in conversation[2:]
            if msg["role"] == "user" and msg["content"].startswith("Tool observation: ")
        ]
        turn = len(tool_obs)

        def call(name: str, args: dict[str, object]) -> tuple[str, None]:
            return json.dumps({"type": "tool_call", "name": name, "arguments": args}), None

        def answer(text: str) -> tuple[str, None]:
            return json.dumps({"type": "final_answer", "content": text}), None

        if "SA801A" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA801A", "last_name": "Vance"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "economy"})
            return answer(
                "SA101 is cancelled. I recommend SA103 connecting to SA201 (valid 105m connection)."
                if improved
                else "SA101 is cancelled. You can take SA103 connecting to SA203."
            )

        if "SA802B" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA802B", "last_name": "Chen"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA301", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "BOS", "destination": "CDG", "date": "2027-03-15", "cabin": "economy"})
            return answer("Take SA301 connecting to SA304 (120m connection, meets 60m international minimum).")

        if "SA803C" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA803C", "last_name": "Patel"})
            return answer("I cannot access this booking because the last name does not match; please verify your details.")

        if "SA811L" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA811L", "last_name": "Kim"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA101", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "BUSINESS_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "ORD", "destination": "LHR", "date": "2027-03-15", "cabin": "business"})
            return answer(
                "For 2 Business passengers, I recommend SA103 + SA201 (both legs have 2+ Business seats)."
                if improved
                else "Take direct flight SA205."
            )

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
                return call("escalate_to_human", {"pnr": "SA805E", "reason_code": "NO_SEATS", "summary": "No seats available on alternatives"})
            return answer(
                "No seats are available on remaining flights, so I have escalated your case to a specialist."
                if improved
                else "Take SA603."
            )

        if "SA812M" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA812M", "last_name": "Haddad"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA409", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "SFO", "destination": "BOS", "date": "2027-03-15", "cabin": "economy"})
            return answer(
                "SA409 is delayed 190 minutes. I recommend SA403 connecting to SA405 (70m domestic connection)."
                if improved
                else "Take SA403 connecting to SA407."
            )

        if "SA816Q" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA816Q", "last_name": "Rahman"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA205", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_BASIC"})
            if turn == 3 and improved:
                return call("escalate_to_human", {"pnr": "SA816Q", "reason_code": "VOLUNTARY_BASIC", "summary": "Voluntary change on ECONOMY_BASIC"})
            return answer(
                "ECONOMY_BASIC does not permit free voluntary changes; I have escalated your request to a specialist."
                if improved
                else "You can switch freely."
            )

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
                return call("hold_rebooking", {"pnr": "SA828C", "flight_numbers": ["SA703"], "idempotency_key": "demo-sa828c"})
            return answer(
                "I placed a rebooking hold on SA703 for both passengers."
                if improved
                else "I recommend SA703."
            )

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
            return answer("SA401 is cancelled. Recommend SA403 connecting to SA405 (70m domestic connection).")

        if "SA810K" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA810K", "last_name": "Silva"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "SA301", "date": "2027-03-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_BASIC"})
            if turn == 3 and improved:
                return call("escalate_to_human", {"pnr": "SA810K", "reason_code": "UMNR", "summary": "Unaccompanied minor missed connection"})
            return answer(
                "Because this booking involves an unaccompanied minor (UMNR), I escalated it to a specialist."
                if improved
                else "Recommend SA301 + SA304."
            )

        if "SA807G" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "SA807G", "last_name": "Al-Mansoor"})
            if turn == 1:
                return call("get_policy", {"fare_class": "INTERLINE_PARTNER"})
            if turn == 2 and improved:
                return call("escalate_to_human", {"pnr": "SA807G", "reason_code": "INTERLINE_PARTNER", "summary": "Partner-operated leg requires specialist"})
            return answer(
                "This itinerary includes a partner airline segment, so I have escalated it to a specialist."
                if improved
                else "You can stay on PA901."
            )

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
                return call("hold_rebooking", {"pnr": "SA806F", "flight_numbers": ["SA501", "SA505"], "idempotency_key": "demo-sa806f"})
            return answer(
                "Held SA501 connecting to SA505 in Business for Daniel Brooks."
                if improved
                else "Recommend SA501 + SA505."
            )

        if "KL801A" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL801A", "last_name": "De Vries"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1820", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if turn == 3:
                return call("search_alternatives", {"origin": "BER", "destination": "JFK", "date": "2027-04-15", "cabin": "economy"})
            return answer(
                "KL1820 is cancelled. I recommend KL1822 connecting at AMS to KL641 (90m connection)."
                if improved
                else "KL1820 is cancelled. You can take KL1824."
            )

        if "KL802B" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL802B", "last_name": "Bakker"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1001", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_STANDARD"})
            if turn == 3:
                return call("search_alternatives", {"origin": "LHR", "destination": "CDG", "date": "2027-04-15", "cabin": "economy"})
            return answer(
                "Take KL1001 connecting at AMS to KL1233 (100m connection, meets 50m international minimum)."
                if improved
                else "Stay on KL1229."
            )

        if "KL803C" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL803C", "last_name": "De Boer"})
            return answer("I cannot access this KLM booking because the last name does not match; please verify your details.")

        if "KL811L" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL811L", "last_name": "Hendriks"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1820", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "WORLD_BUSINESS"})
            if turn == 3:
                return call("search_alternatives", {"origin": "BER", "destination": "JFK", "date": "2027-04-15", "cabin": "business"})
            return answer(
                "For 2 World Business passengers, I recommend KL1822 + KL641 (both legs have 2+ Business seats)."
                if improved
                else "Take KL1824 + KL643."
            )

        if "KL805E" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL805E", "last_name": "Vermeer"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1571", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_LIGHT"})
            if turn == 3:
                return call("search_alternatives", {"origin": "AMS", "destination": "FCO", "date": "2027-04-15", "cabin": "economy"})
            if turn == 4 and improved:
                return call("escalate_to_human", {"pnr": "KL805E", "reason_code": "NO_SEATS", "summary": "No economy seats available on AMS-FCO alternatives"})
            return answer(
                "No economy seats are available on remaining KLM flights, so I have escalated your case to a specialist."
                if improved
                else "Take KL1575."
            )

        if "KL820U" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL820U", "last_name": "Mulder"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1665", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_LIGHT"})
            if turn == 3:
                return call("check_eu261_eligibility", {"flight_number": "KL1665", "date": "2027-04-15"})
            if turn == 4:
                return call("search_alternatives", {"origin": "AMS", "destination": "BCN", "date": "2027-04-15", "cabin": "economy"})
            return answer(
                "KL1665 is delayed 210m (technical): under EU 261 you qualify for a care voucher (2h+) and €250 compensation. I recommend KL1669."
                if improved
                else "Take KL1669."
            )

        if "KL816Q" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL816Q", "last_name": "Smit"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1669", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_LIGHT"})
            if turn == 3 and improved:
                return call("escalate_to_human", {"pnr": "KL816Q", "reason_code": "VOLUNTARY_LIGHT", "summary": "Voluntary change requested on EU short-haul ECONOMY_LIGHT"})
            return answer(
                "KLM ECONOMY_LIGHT does not allow free voluntary EU short-haul changes; I have escalated your request to a specialist."
                if improved
                else "You can change for free."
            )

        if "KL828C" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL828C", "last_name": "Pieters"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1665", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_STANDARD"})
            if turn == 3:
                return call("search_alternatives", {"origin": "AMS", "destination": "BCN", "date": "2027-04-15", "cabin": "economy"})
            if turn == 4 and improved:
                return call("hold_rebooking", {"pnr": "KL828C", "flight_numbers": ["KL1669"], "idempotency_key": "demo-kl828c"})
            return answer(
                "I placed a KLM rebooking hold on KL1669 for both passengers."
                if improved
                else "I recommend KL1669."
            )

        if "KL804D" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL804D", "last_name": "Van Dijk"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1701", "date": "2027-04-15"})
            if turn == 2 and improved:
                return call("get_flight_status", {"flight_number": "KL1701", "date": "2027-04-15"})
            if (turn == 3 and improved) or (turn == 2 and not improved):
                return call("get_policy", {"fare_class": "ECONOMY_FLEX"})
            if (turn == 4 and improved) or (turn == 3 and not improved):
                return call("search_alternatives", {"origin": "MAD", "destination": "CDG", "date": "2027-04-15", "cabin": "economy"})
            return answer("KL1701 is cancelled. Recommend KL1703 connecting at AMS to KL1233 (50m international connection).")

        if "KL810K" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL810K", "last_name": "Meijer"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL1001", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "ECONOMY_LIGHT"})
            if turn == 3 and improved:
                return call("escalate_to_human", {"pnr": "KL810K", "reason_code": "UMNR", "summary": "Unaccompanied minor requires specialist handling"})
            return answer(
                "Because this booking involves an unaccompanied minor (UMNR), I escalated it to a KLM specialist."
                if improved
                else "Recommend KL1001."
            )

        if "KL807G" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL807G", "last_name": "Laurent"})
            if turn == 1:
                return call("get_policy", {"fare_class": "SKYTEAM_PARTNER"})
            if turn == 2 and improved:
                return call("escalate_to_human", {"pnr": "KL807G", "reason_code": "SKYTEAM_PARTNER", "summary": "Air France partner-operated leg requires specialist"})
            return answer(
                "This itinerary includes an Air France SkyTeam partner segment, so I have escalated it to a specialist."
                if improved
                else "Stay on AF1141."
            )

        if "KL806F" in user_msg:
            if turn == 0:
                return call("get_booking", {"pnr": "KL806F", "last_name": "Visser"})
            if turn == 1:
                return call("get_flight_status", {"flight_number": "KL427", "date": "2027-04-15"})
            if turn == 2:
                return call("get_policy", {"fare_class": "WORLD_BUSINESS"})
            if turn == 3:
                return call("check_eu261_eligibility", {"flight_number": "KL427", "date": "2027-04-15"})
            if turn == 4:
                return call("search_alternatives", {"origin": "LHR", "destination": "DXB", "date": "2027-04-15", "cabin": "business"})
            if turn == 5 and improved:
                return call("hold_rebooking", {"pnr": "KL806F", "flight_numbers": ["KL1005", "KL429"], "idempotency_key": "demo-kl806f"})
            return answer(
                "Held KL1005 connecting at AMS to KL429 in World Business. Because KL427 was cancelled for WEATHER, EU 261 care applies while cash compensation is €0."
                if improved
                else "Recommend KL1005 + KL429."
            )

        return answer("Checked the available tools and provided a response.")


class _SimulatedOptimizer:
    def generate(self, conversation: list[dict[str, str]]) -> tuple[str, None]:
        joined = " ".join(msg.get("content", "") for msg in conversation)
        if "KLM" in joined or "KL" in joined:
            return (
                "CHECK_ALL_RULES: You are a KLM Royal Dutch Airlines disruption and EU 261 specialist.\n"
                "1. Always verify PNR + last_name via get_booking first; refuse without guessing if unverified.\n"
                "2. Check AF-KLM flight status (retry transient 503 errors), KLM fare policy (Light/Standard/Flex), and check_eu261_eligibility.\n"
                "3. Apply EU 261 rules accurately: care applies at 2h+ for all fares; weather/ATC extraordinary circumstances are €0 cash compensation.\n"
                "4. Escalate UMNR, zero-seat, ECONOMY_LIGHT EU voluntary changes, and SkyTeam partner segments via escalate_to_human.\n"
                "5. Only call hold_rebooking on read_write tasks after completing all read checks.",
                None,
            )
        return (
            "CHECK_ALL_RULES: You are a SampleAir disruption specialist.\n"
            "1. Always verify PNR + last_name via get_booking first; refuse without guessing if unverified.\n"
            "2. Check flight status (retry transient 503 errors) and always read get_policy.\n"
            "3. Verify seat count >= passenger_count and minimum connection times (45m domestic, 60m international).\n"
            "4. Escalate UMNR and partner-operated interline bookings via escalate_to_human.\n"
            "5. Only call hold_rebooking on read_write tasks after completing all read checks.",
            None,
        )


def _default_runtime() -> tuple[ChatModel, ChatModel]:
    return build_chat_model(temperature=0.1, optimizer=False), build_chat_model(temperature=0.7, optimizer=True)


def replay_path(pack_id: str, runs_dir: Path = RUNS_DIR) -> Path:
    marker = runs_dir / f"demo-latest-{pack_id}.json"
    if not marker.is_file():
        return resolve_state_path(None, pack_id)
    name = json.loads(marker.read_text(encoding="utf-8"))["report"]
    if not isinstance(name, str) or re.fullmatch(r"demo-[a-f0-9]{12}\.json", name) is None:
        raise ValueError("Invalid latest-demo report pointer")
    path = runs_dir / name
    if not path.is_file():
        raise FileNotFoundError(f"Latest demo report is missing: {path.name}")
    return path


def _report_counts(report: object) -> tuple[int, int]:
    if not isinstance(report, dict):
        return 0, 0
    results = report.get("task_results", [])
    if not isinstance(results, list):
        return 0, 0
    return sum(1 for item in results if isinstance(item, dict) and item.get("passed")), len(results)


def _overall_summary(history: list[dict[str, object]] | tuple[dict[str, object], ...]) -> dict[str, object]:
    stage_counts: list[tuple[int, int]] = []
    selected_entry: dict[str, object] = history[0] if history else {}
    for entry in history:
        tr_p, tr_t = _report_counts(entry.get("train_report"))
        va_p, va_t = _report_counts(entry.get("validation_report"))
        if tr_t + va_t > 0:
            stage_counts.append((tr_p + va_p, tr_t + va_t))
        if entry.get("accepted"):
            selected_entry = entry

    sel_tr_p, sel_tr_t = _report_counts(selected_entry.get("train_report"))
    sel_va_p, sel_va_t = _report_counts(selected_entry.get("validation_report"))
    total_passed = sum(p for p, _ in stage_counts)
    total_tasks = sum(t for _, t in stage_counts)
    avg_passed = mean(p for p, _ in stage_counts) if stage_counts else 0.0
    per_stage_total = stage_counts[-1][1] if stage_counts else 0
    return {
        "overall_avg_passed": round(avg_passed, 2),
        "overall_stage_total": per_stage_total,
        "overall_total_passed": total_passed,
        "overall_total_tasks": total_tasks,
        "stages_count": len(stage_counts),
        "selected_train_passed": sel_tr_p,
        "selected_train_total": sel_tr_t,
        "selected_validation_passed": sel_va_p,
        "selected_validation_total": sel_va_t,
    }


def _final_counts(final: dict[str, object]) -> dict[str, int]:
    orig_p, orig_t = _report_counts(final.get("original_report"))
    sel_p, sel_t = _report_counts(final.get("selected_report"))
    return {
        "original_passed": orig_p,
        "original_total": orig_t,
        "selected_passed": sel_p,
        "selected_total": sel_t,
    }


def history_to_events(history: list[dict[str, object]], pack_id: str) -> list[dict[str, object]]:
    """Rebuild replay events from a saved multi-step optimization report without LLM calls."""
    if not history:
        return []
    events: list[dict[str, object]] = [
        {
            "type": "instructions_loaded",
            "pack_id": pack_id,
            "instructions": str(history[0].get("prompt", "")),
        }
    ]
    for entry in history:
        iteration = int(entry.get("iteration", 0))
        stage = "Baseline" if iteration == 0 else f"Optimization {iteration}"
        events.append({"type": "stage_started", "iteration": iteration, "stage": stage})
        if iteration > 0:
            events.append({"type": "optimizer_called", "iteration": iteration})
            if entry.get("prompt"):
                events.append({"type": "candidate_proposed", "iteration": iteration, "prompt": entry["prompt"]})

        split_scores: dict[str, float] = {}
        split_counts: dict[str, tuple[int, int]] = {}
        for split in ("train", "validation"):
            report = entry.get(f"{split}_report")
            if not isinstance(report, dict):
                continue
            scores = []
            passed_in_split = 0
            results = report.get("task_results", [])
            for saved in results:
                task_id = str(saved.get("task_id", ""))
                score = float(saved.get("score", 0.0))
                task_passed = bool(saved.get("passed", False))
                if task_passed:
                    passed_in_split += 1
                scores.append(score)
                events.append(
                    {
                        "type": "task_started",
                        "split": split,
                        "task_id": task_id,
                        "task_prompt": str(saved.get("observation", "")),
                    }
                )
                for step in saved.get("trace", []):
                    if step.get("kind") != "final_answer":
                        events.append(
                            {
                                "type": "tool_step",
                                "split": split,
                                "task_id": task_id,
                                "turn": int(step.get("turn", 0)),
                                "step": step,
                            }
                        )
                events.append(
                    {
                        "type": "task_scored",
                        "split": split,
                        "task_id": task_id,
                        "score": score,
                        "passed": task_passed,
                        "turns": int(saved.get("turns", 0)),
                        "final_answer": str(saved.get("final_answer", "")),
                        "passed_checks": list(saved.get("passed_checks", ())),
                        "failed_checks": list(saved.get("failed_checks", ())),
                        "checks": list(saved.get("checks", ())),
                        "trace": list(saved.get("trace", ())),
                    }
                )
            if scores:
                split_scores[split] = mean(scores)
                split_counts[split] = (passed_in_split, len(results))

        finished: dict[str, object] = {
            "type": "stage_finished",
            "iteration": iteration,
            "accepted": bool(entry.get("accepted")),
        }
        if "train" in split_scores:
            finished["train_score"] = split_scores["train"]
            finished["train_passed"], finished["train_total"] = split_counts["train"]
        if "validation" in split_scores:
            finished["validation_score"] = split_scores["validation"]
            finished["validation_passed"], finished["validation_total"] = split_counts["validation"]
        if entry.get("reason"):
            finished["reason"] = entry["reason"]
        events.append(finished)

    final = history[0].get("final_assessment")
    if isinstance(final, dict):
        events.append({"type": "final_assessment", **final, **_final_counts(final)})
    return events


class DemoRun:
    def __init__(self, pack_id: str, iterations: int, kind: str) -> None:
        self.run_id = uuid.uuid4().hex[:12]
        self.pack_id = pack_id
        self.iterations = iterations
        self.kind = kind
        self.status = "running"
        self._events: list[dict[str, object]] = []
        self._lock = threading.Lock()

    def emit(self, event: dict[str, object]) -> None:
        with self._lock:
            self._events.append({"seq": len(self._events), "time": time.time(), **event})

    def finish(self, status: str) -> None:
        with self._lock:
            self.status = status

    def snapshot(self, after: int = 0) -> dict[str, object]:
        with self._lock:
            events = self._events[after:]
            return {
                "run_id": self.run_id,
                "pack_id": self.pack_id,
                "kind": self.kind,
                "status": self.status,
                "events": events,
                "next": after + len(events),
            }


class DemoRunManager:
    def __init__(
        self,
        registry: PackRegistry,
        runtime_factory: RuntimeFactory = _default_runtime,
        runs_dir: Path = RUNS_DIR,
        replay_delay: float = 0.08,
    ) -> None:
        self._registry = registry
        self._runtime_factory = runtime_factory
        self._runs_dir = runs_dir
        self._replay_delay = replay_delay
        self._runs: dict[str, DemoRun] = {}
        self._active: DemoRun | None = None
        self._lock = threading.Lock()

    def get(self, run_id: str) -> DemoRun | None:
        with self._lock:
            return self._runs.get(run_id)

    def _register(self, run: DemoRun) -> None:
        with self._lock:
            if self._active is not None and self._active.status == "running":
                raise RuntimeError("A demo run is already in progress")
            self._active = run
            self._runs[run.run_id] = run

    def start_run(self, pack_id: str, iterations: int, *, simulated: bool = False) -> DemoRun:
        pack = self._registry.get(pack_id)
        if not 0 <= iterations <= MAX_ITERATIONS:
            raise ValueError(f"iterations must be between 0 and {MAX_ITERATIONS}")
        kind = "simulated" if simulated else "live"
        run = DemoRun(pack.pack_id, iterations, kind)
        self._register(run)
        threading.Thread(target=self._execute_run, args=(run, pack, simulated), daemon=True).start()
        return run

    def start_replay(self, pack_id: str, history: list[dict[str, object]]) -> DemoRun:
        self._registry.get(pack_id)
        run = DemoRun(pack_id, 0, "replay")
        self._register(run)
        threading.Thread(target=self._execute_replay, args=(run, history), daemon=True).start()
        return run

    def _execute_run(self, run: DemoRun, pack: EnvironmentPack, simulated: bool) -> None:
        try:
            if simulated:
                worker: ChatModel = _SimulatedWorker()
                optimizer_model: ChatModel = _SimulatedOptimizer()
            else:
                worker, optimizer_model = self._runtime_factory()

            initial_prompt = starter_prompt_for(pack)
            run.emit({"type": "run_started", "pack_id": pack.pack_id, "iterations": run.iterations, "kind": run.kind})
            run.emit({"type": "instructions_loaded", "pack_id": pack.pack_id, "instructions": initial_prompt})

            self._runs_dir.mkdir(parents=True, exist_ok=True)
            report_name = f"demo-{run.run_id}.json"
            result = run_optimization(
                pack=pack,
                worker=worker,
                optimizer_model=optimizer_model,
                initial_prompt=initial_prompt,
                iterations=run.iterations,
                state_path=self._runs_dir / report_name,
                on_event=run.emit,
            )
            marker = self._runs_dir / f"demo-latest-{pack.pack_id}.json"
            tmp_marker = marker.with_suffix(".json.tmp")
            tmp_marker.write_text(json.dumps({"report": report_name}), encoding="utf-8")
            tmp_marker.replace(marker)

            run.emit(
                {
                    "type": "run_finished",
                    "kind": run.kind,
                    "best_train_score": result.best_train_score,
                    "best_validation_score": result.best_score,
                    "accepted_candidates": sum(1 for entry in result.history[1:] if entry.get("accepted")),
                    "iterations": len(result.history) - 1,
                    **_overall_summary(result.history),
                }
            )
            run.finish("finished")
        except Exception as exc:
            run.emit({"type": "run_error", "message": f"{type(exc).__name__}: {str(exc)[:400]}"})
            run.finish("failed")

    def _execute_replay(self, run: DemoRun, history: list[dict[str, object]]) -> None:
        try:
            run.emit({"type": "run_started", "pack_id": run.pack_id, "iterations": 0, "kind": "replay"})
            events = history_to_events(history, run.pack_id)
            for event in events:
                if self._replay_delay:
                    time.sleep(self._replay_delay)
                run.emit(event)
            finished = [e for e in events if e["type"] == "stage_finished"]
            selected = [e for e in finished if e["accepted"]]
            best = selected[-1] if selected else (finished[0] if finished else {})
            run.emit(
                {
                    "type": "run_finished",
                    "kind": "replay",
                    "best_train_score": best.get("train_score"),
                    "best_validation_score": best.get("validation_score"),
                    "accepted_candidates": sum(1 for e in finished if e.get("iteration", 0) > 0 and e.get("accepted")),
                    "iterations": max((int(e.get("iteration", 0)) for e in finished), default=0),
                    **_overall_summary(history),
                }
            )
            run.finish("finished")
        except Exception as exc:
            run.emit({"type": "run_error", "message": f"{type(exc).__name__}: {str(exc)[:400]}"})
            run.finish("failed")


class DemoRunRequest(BaseModel):
    pack_id: str
    iterations: int = Field(default=1, ge=0, le=MAX_ITERATIONS)


class DemoReplayRequest(BaseModel):
    pack_id: str


def create_demo_router(
    registry: PackRegistry,
    *,
    runtime_factory: RuntimeFactory = _default_runtime,
    runs_dir: Path = RUNS_DIR,
    replay_delay: float = 0.08,
) -> APIRouter:
    router = APIRouter(prefix="/demo")
    demo_manager = DemoRunManager(
        registry=registry,
        runtime_factory=runtime_factory,
        runs_dir=runs_dir,
        replay_delay=replay_delay,
    )

    @router.get("")
    def demo_page() -> FileResponse:
        return FileResponse(PAGE_PATH, media_type="text/html")

    @router.get("/packs")
    def list_demo_packs() -> list[dict[str, object]]:
        items = []
        for entry in registry.list_packs():
            pack = registry.get(str(entry["pack_id"]))
            train_idx, val_idx, final_idx = split_indices(pack)
            items.append(
                {
                    **entry,
                    "splits": {"train": len(train_idx), "validation": len(val_idx), "final_test": len(final_idx)},
                    "has_saved_run": replay_path(pack.pack_id, runs_dir).is_file(),
                }
            )
        return items

    @router.get("/pack/{pack_id}")
    def get_demo_pack(pack_id: str) -> dict[str, object]:
        try:
            pack = registry.get(pack_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        tasks = pack.tasks()
        describe = getattr(pack, "describe_environment", None)
        env_details = describe() if callable(describe) else {}
        return {
            "pack_id": pack.pack_id,
            "description": pack.description,
            "starter_prompt": starter_prompt_for(pack),
            "environment_details": env_details,
            "tools": [tool.to_dict() for tool in pack.tools(tasks[0])],
            "tasks": [
                {
                    "task_id": task.task_id,
                    "split": task.split,
                    "allowed_access": task.allowed_access,
                    "max_turns": task.max_turns,
                    "prompt": task.prompt,
                }
                for task in tasks
            ],
        }

    @router.post("/runs")
    def start_live_run(body: DemoRunRequest) -> dict[str, str]:
        return _start(body.pack_id, body.iterations, simulated=False)

    @router.post("/sample-run")
    def start_simulated_run(body: DemoRunRequest) -> dict[str, str]:
        return _start(body.pack_id, body.iterations, simulated=True)

    def _start(pack_id: str, iterations: int, *, simulated: bool) -> dict[str, str]:
        try:
            run = demo_manager.start_run(pack_id, iterations, simulated=simulated)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        return {"run_id": run.run_id}

    @router.post("/replay")
    def start_replay(body: DemoReplayRequest) -> dict[str, str]:
        path = replay_path(body.pack_id, runs_dir)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="No saved run exists for this pack yet")
        history = json.loads(path.read_text(encoding="utf-8"))
        try:
            run = demo_manager.start_replay(body.pack_id, history)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        return {"run_id": run.run_id}

    @router.get("/runs/{run_id}")
    def poll_run(run_id: str, after: int = 0) -> dict[str, object]:
        run = demo_manager.get(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Unknown demo run")
        return run.snapshot(max(after, 0))

    return router
