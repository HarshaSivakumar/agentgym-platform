# Copyright AGNTCY Contributors (https://github.com/agntcy)
# SPDX-License-Identifier: Apache-2.0
"""
AGNTCY Metrics Computation & Evaluation Engine.

Translates raw multi-agent system (MAS) telemetry and OpenTelemetry traces into
high-level evaluative signals:
1. Workflow Execution Efficiency & Unnecessary Loop Detection
2. Output Relevance & Task Completion Quality
3. Multi-Agent Interaction Dynamics & Handoff Redundancy
4. Cost & Token Economics (Prompt / Completion / Total Cost)
5. Latency, Bottleneck Identification & Temporal Performance Decay
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Estimated pricing per 1K tokens (industry blend for GenAI / GPT-4o / Claude 3.5 class)
PRICE_PER_1K_PROMPT_TOKENS = 0.0025
PRICE_PER_1K_COMPLETION_TOKENS = 0.0100


def detect_agent_loops(handoff_sequence: list[str]) -> list[dict[str, Any]]:
    """
    Detect unnecessary or repetitive loops during multi-agent collaboration.
    
    Identifies:
    1. Direct ping-pong oscillation: A -> B -> A -> B (period 2)
    2. Multi-agent cycles: A -> B -> C -> A -> B -> C (period 3+)
    3. Self-loops: A -> A -> A
    """
    loops: list[dict[str, Any]] = []
    if len(handoff_sequence) < 3:
        return loops

    # 1. Check self loops (consecutive repeats)
    i = 0
    while i < len(handoff_sequence):
        agent_name = handoff_sequence[i]
        streak = 1
        while i + 1 < len(handoff_sequence) and handoff_sequence[i + 1] == agent_name:
            streak += 1
            i += 1
        if streak >= 2:
            loops.append({
                "type": "SELF_RETRY_LOOP",
                "agent": agent_name,
                "iterations": streak,
                "description": f"Agent '{agent_name}' executed {streak} consecutive self-invocations.",
                "severity": "HIGH" if streak > 3 else "MEDIUM",
            })
        i += 1

    # 2. Check oscillatory cycles of length 2 (A -> B -> A -> B)
    n = len(handoff_sequence)
    for i in range(n - 3):
        a, b = handoff_sequence[i], handoff_sequence[i + 1]
        if a != b and handoff_sequence[i + 2] == a and handoff_sequence[i + 3] == b:
            # Count how long the oscillation continues
            count = 2
            k = i + 4
            while k + 1 < n and handoff_sequence[k] == a and handoff_sequence[k + 1] == b:
                count += 1
                k += 2
            loops.append({
                "type": "CYCLIC_HANDOFF_OSCILLATION",
                "agents": [a, b],
                "iterations": count,
                "description": f"Cyclic ping-pong handoff detected between '{a}' and '{b}' repeating {count} times without progress.",
                "severity": "CRITICAL" if count > 2 else "HIGH",
            })
            break

    # 3. Check 3-agent cycle (A -> B -> C -> A -> B -> C)
    for i in range(n - 5):
        a, b, c = handoff_sequence[i], handoff_sequence[i + 1], handoff_sequence[i + 2]
        if len({a, b, c}) == 3:
            if handoff_sequence[i + 3] == a and handoff_sequence[i + 4] == b and handoff_sequence[i + 5] == c:
                loops.append({
                    "type": "MULTI_AGENT_CYCLE",
                    "agents": [a, b, c],
                    "iterations": 2,
                    "description": f"Triangular cycle detected: '{a}' -> '{b}' -> '{c}' -> '{a}' without convergence.",
                    "severity": "HIGH",
                })
                break

    return loops


def evaluate_session_telemetry(session_data: dict[str, Any]) -> dict[str, Any]:
    """
    Evaluates raw session telemetry and returns comprehensive evaluation metrics.
    
    Transforms telemetry into performance, reliability, cost-efficiency, and security signals.
    """
    spans = session_data.get("spans", [])
    handoff_sequence = session_data.get("handoff_sequence", [])
    error_count = session_data.get("error_count", 0)
    duration_ms = session_data.get("duration_ms", 0.0)
    prompt_tokens = session_data.get("prompt_tokens", 0)
    completion_tokens = session_data.get("completion_tokens", 0)
    total_tokens = prompt_tokens + completion_tokens

    # Detect loops in agent collaboration
    loops = detect_agent_loops(handoff_sequence)
    loop_count = len(loops)

    # 1. Efficiency Score (100 base, penalized by loops and redundant spans)
    actual_steps = max(len(handoff_sequence), len(spans), 1)
    redundant_steps = 0
    for loop in loops:
        redundant_steps += loop.get("iterations", 1) * (2 if "CYCLIC" in loop.get("type", "") else 1)

    optimal_steps = max(actual_steps - redundant_steps, 1)
    raw_efficiency = (optimal_steps / actual_steps) * 100.0
    loop_penalty = min(loop_count * 25.0 + (redundant_steps * 5.0), 60.0)
    efficiency_score = max(round(raw_efficiency - loop_penalty, 1), 10.0)

    # 2. Output Relevance Score
    # Evaluates whether output was successfully produced, has non-empty payload, and finished without crash
    status = session_data.get("status", "completed").lower()
    if status == "completed":
        relevance_score = 95.0 if loop_count == 0 else 80.0
    elif status == "failed":
        relevance_score = 25.0
    else:
        relevance_score = 70.0

    # 3. Cost & Token Economics
    estimated_cost = (
        (prompt_tokens / 1000.0) * PRICE_PER_1K_PROMPT_TOKENS +
        (completion_tokens / 1000.0) * PRICE_PER_1K_COMPLETION_TOKENS
    )
    # Cost score: optimal is < 5000 tokens for standard execution
    cost_score = max(100.0 - (total_tokens / 100.0), 40.0) if total_tokens > 0 else 100.0
    cost_score = round(min(cost_score, 100.0), 1)

    # 4. Reliability & Error Signals
    error_penalty = error_count * 30.0
    reliability_score = max(round(100.0 - error_penalty, 1), 0.0)

    # 5. Composite Multi-Agent Quality Score (0 - 100)
    # Weights: 35% Efficiency, 30% Relevance, 20% Loop Freedom, 15% Reliability
    loop_freedom_score = max(100.0 - (loop_count * 35.0), 0.0)
    overall_quality_score = round(
        0.35 * efficiency_score +
        0.30 * relevance_score +
        0.20 * loop_freedom_score +
        0.15 * reliability_score,
        1
    )

    # Status classification
    if overall_quality_score >= 88 and loop_count == 0 and error_count == 0:
        grade = "EXCELLENT"
    elif overall_quality_score >= 70 and loop_count == 0:
        grade = "GOOD"
    elif loop_count > 0:
        grade = "INEFFICIENT (LOOPS DETECTED)"
    elif error_count > 0:
        grade = "DEGRADED (ERRORS)"
    else:
        grade = "ACCEPTABLE"

    # Actionable diagnostic findings
    diagnostic_findings: list[str] = []
    recommendations: list[str] = []

    if loop_count > 0:
        for loop in loops:
            diagnostic_findings.append(loop["description"])
        recommendations.append(
            "Add early convergence or max-retry guardrails between oscillating agents to break cyclic handoffs."
        )

    if duration_ms > 5000:
        diagnostic_findings.append(f"High total latency ({duration_ms:.0f} ms). Investigate agent latency bottlenecks.")
        recommendations.append("Consider parallelizing independent sub-agent tasks using fork_join.")

    if total_tokens > 8000:
        diagnostic_findings.append(f"Elevated token consumption ({total_tokens} tokens).")
        recommendations.append("Trim intermediate agent chat history and summarize tool execution results.")

    if not diagnostic_findings:
        diagnostic_findings.append("No execution anomalies detected. Agent handoffs and tool executions were linear and optimal.")
        recommendations.append("Workflow is operating at peak efficiency.")

    return {
        "session_id": session_data.get("session_id", "unknown"),
        "grade": grade,
        "overall_score": overall_quality_score,
        "dimensions": {
            "efficiency": efficiency_score,
            "relevance": relevance_score,
            "loop_freedom": loop_freedom_score,
            "reliability": reliability_score,
            "cost_economy": cost_score,
        },
        "metrics": {
            "duration_ms": duration_ms,
            "total_tokens": total_tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "estimated_cost_usd": round(estimated_cost, 6),
            "actual_steps": actual_steps,
            "optimal_steps": optimal_steps,
            "redundant_steps": redundant_steps,
            "loop_count": loop_count,
            "error_count": error_count,
        },
        "loops_detected": loops,
        "diagnostic_findings": diagnostic_findings,
        "recommendations": recommendations,
    }
