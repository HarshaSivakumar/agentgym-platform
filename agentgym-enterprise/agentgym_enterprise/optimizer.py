from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol, Sequence


class PromptModel(Protocol):
    def generate(self, conversation: list[dict[str, str]]) -> tuple[str, str | None]: ...


ScorePrompt = Callable[[str], float]


@dataclass(frozen=True)
class OptimizationResult:
    best_prompt: str
    best_score: float
    history: tuple[dict[str, object], ...]
    best_train_score: float
    best_train_report: dict[str, object] | None
    best_validation_report: dict[str, object] | None
    final_assessment: dict[str, object] | None = None


class PromptOptimizer:
    """Iteratively proposes prompt updates and accepts only non-regressing validation gains."""

    def __init__(self, state_path: str | Path) -> None:
        self.state_path = Path(state_path)

    def run(
        self,
        initial_prompt: str,
        score_prompt: ScorePrompt,
        proposer: Callable[[str, float, Sequence[dict[str, object]]], str],
        iterations: int,
        validation_score_prompt: ScorePrompt | None = None,
        on_event: Callable[[dict[str, object]], None] | None = None,
        final_score_prompt: ScorePrompt | None = None,
    ) -> OptimizationResult:
        if iterations < 0:
            raise ValueError("iterations cannot be negative")
        if not initial_prompt.strip():
            raise ValueError("initial_prompt cannot be empty")

        def emit(event: dict[str, object]) -> None:
            if on_event is not None:
                on_event(event)

        emit({"type": "stage_started", "iteration": 0, "stage": "Baseline"})
        best_prompt = initial_prompt
        best_train_score, best_train_report = self._evaluate_prompt(score_prompt, best_prompt)
        if validation_score_prompt is None:
            best_validation_score, best_validation_report = best_train_score, best_train_report
        else:
            best_validation_score, best_validation_report = self._evaluate_prompt(
                validation_score_prompt, best_prompt
            )
        history: list[dict[str, object]] = [
            {
                "iteration": 0,
                "score": best_validation_score,
                "train_score": best_train_score,
                "validation_score": best_validation_score,
                "accepted": True,
                "prompt": best_prompt,
                "train_report": best_train_report,
                "validation_report": best_validation_report,
            }
        ]
        self._persist(history)
        emit(
            {
                "type": "stage_finished",
                "iteration": 0,
                "train_score": best_train_score,
                "validation_score": best_validation_score,
                "accepted": True,
            }
        )

        for iteration in range(1, iterations + 1):
            emit({"type": "stage_started", "iteration": iteration, "stage": f"Optimization {iteration}"})
            emit(
                {
                    "type": "optimizer_called",
                    "iteration": iteration,
                    "best_validation_score": best_validation_score,
                }
            )
            candidate = proposer(best_prompt, best_train_score, tuple(history)).strip()
            if not candidate:
                emit(
                    {
                        "type": "stage_finished",
                        "iteration": iteration,
                        "accepted": False,
                        "reason": "empty candidate",
                    }
                )
                history.append(
                    {
                        "iteration": iteration,
                        "score": None,
                        "accepted": False,
                        "reason": "empty candidate",
                    }
                )
                self._persist(history)
                continue

            emit({"type": "candidate_proposed", "iteration": iteration, "prompt": candidate})
            candidate_train_score, candidate_train_report = self._evaluate_prompt(
                score_prompt, candidate
            )
            if validation_score_prompt is None:
                candidate_validation_score = candidate_train_score
                candidate_validation_report = candidate_train_report
            else:
                candidate_validation_score, candidate_validation_report = self._evaluate_prompt(
                    validation_score_prompt, candidate
                )
            validation_improved = candidate_validation_score > best_validation_score
            training_preserved = candidate_train_score >= best_train_score
            accepted = validation_improved and training_preserved
            reason = (
                "Validation improved and training score did not regress."
                if accepted
                else "Training score regressed; keeping the current best instructions."
                if not training_preserved
                else "Validation score did not strictly improve; keeping the current best instructions."
            )
            history.append(
                {
                    "iteration": iteration,
                    "score": candidate_validation_score,
                    "train_score": candidate_train_score,
                    "validation_score": candidate_validation_score,
                    "accepted": accepted,
                    "reason": reason,
                    "selection_policy": "validation-improvement-with-training-nonregression",
                    "prompt": candidate,
                    "train_report": candidate_train_report,
                    "validation_report": candidate_validation_report,
                }
            )
            if accepted:
                best_prompt = candidate
                best_train_score = candidate_train_score
                best_train_report = candidate_train_report
                best_validation_score = candidate_validation_score
                best_validation_report = candidate_validation_report
            self._persist(history)
            emit(
                {
                    "type": "stage_finished",
                    "iteration": iteration,
                    "train_score": candidate_train_score,
                    "validation_score": candidate_validation_score,
                    "best_validation_score": best_validation_score,
                    "accepted": accepted,
                    "reason": reason,
                    "selection_policy": "validation-improvement-with-training-nonregression",
                }
            )

        final_assessment = None
        if final_score_prompt is not None:
            emit({"type": "final_test_started"})
            original_score, original_report = self._evaluate_prompt(final_score_prompt, initial_prompt)
            reused = best_prompt == initial_prompt
            if reused:
                selected_score, selected_report = original_score, original_report
            else:
                selected_score, selected_report = self._evaluate_prompt(final_score_prompt, best_prompt)
            final_assessment = {
                "original_score": original_score,
                "selected_score": selected_score,
                "original_report": original_report,
                "selected_report": selected_report,
                "same_prompt_reused": reused,
                "selection_locked": True,
            }
            history[0]["final_assessment"] = final_assessment
            self._persist(history)
            emit({"type": "final_assessment", **final_assessment})

        return OptimizationResult(
            best_prompt=best_prompt,
            best_score=best_validation_score,
            history=tuple(history),
            best_train_score=best_train_score,
            best_train_report=best_train_report,
            best_validation_report=best_validation_report,
            final_assessment=final_assessment,
        )

    def _evaluate_prompt(
        self,
        scorer: ScorePrompt,
        prompt: str,
    ) -> tuple[float, dict[str, object] | None]:
        evaluate = getattr(scorer, "evaluate", None)
        if callable(evaluate):
            report = evaluate(prompt)
            return self._score(report.score), report.to_dict()
        return self._score(scorer(prompt)), None

    def _persist(self, history: list[dict[str, object]]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        temporary_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
        temporary_path.replace(self.state_path)

    @staticmethod
    def _score(value: float) -> float:
        score = float(value)
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Evaluation scores must be finite values between 0 and 1")
        return score


def propose_prompt(
    model: PromptModel,
    current_prompt: str,
    current_score: float,
    history: Sequence[dict[str, object]],
) -> str:
    """Propose revised agent instructions from training evaluation history."""
    summary = [
        {key: item[key] for key in ("iteration", "train_score", "train_report") if key in item}
        for item in history
    ]
    conversation = [
        {
            "role": "system",
            "content": (
                "Improve the agent instructions using the training evaluation results and failure details. "
                "Write thorough, well-structured production system instructions (organized into clear sections such as "
                "Role, Mandatory Verification Steps, Policy & Permission Rules, Error/Retry Handling, and Response Requirements) "
                "so the agent satisfies every policy, tool-ordering, verification, escalation, and safety check observed in training. "
                "Return only the complete revised instruction text without analysis or outer Markdown fences. "
                "Do not instruct the agent to bypass permissions, invent tool outputs, or alter required tool/response formats."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Current score: {current_score:.3f}\n"
                f"Evaluation history: {json.dumps(summary)}\n\n"
                f"Current instructions:\n{current_prompt}"
            ),
        },
    ]
    candidate, _ = model.generate(conversation)
    return candidate
