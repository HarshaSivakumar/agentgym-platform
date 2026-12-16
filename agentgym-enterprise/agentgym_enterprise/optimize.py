from __future__ import annotations

import argparse
import json
from pathlib import Path

from .client import HttpEnvClient, InProcessEnvClient
from .config import build_chat_model
from .evaluation import ClientFactory, MultiStepEvaluator, split_indices
from .llm import ChatModel
from .optimizer import OptimizationResult, PromptOptimizer, propose_prompt
from .pack import EnvironmentPack, PackRegistry
from .packs import default_registry


def resolve_state_path(state_arg: str | None, pack_id: str) -> Path:
    root = Path(__file__).resolve().parents[1]
    path = Path(state_arg) if state_arg else Path("runs") / f"{pack_id}-optimizer.json"
    return path if path.is_absolute() else root / path


def starter_prompt_for(pack: EnvironmentPack) -> str:
    prompt = getattr(pack, "starter_prompt", "")
    if isinstance(prompt, str) and prompt.strip():
        return prompt
    return (
        f"You are an enterprise assistant operating inside the '{pack.pack_id}' environment. "
        "Gather facts with the available tools before deciding, obey all policy and access rules, "
        "and never invent tool outputs."
    )


def run_optimization(
    *,
    pack: EnvironmentPack,
    worker: ChatModel,
    optimizer_model: ChatModel,
    initial_prompt: str,
    iterations: int,
    state_path: str | Path,
    server_url: str | None = None,
    on_event=None,
) -> OptimizationResult:
    """Run baseline + iterative prompt optimization + held-out final evaluation for a pack."""
    train_indices, validation_indices, final_indices = split_indices(pack)

    if server_url:
        def client_factory() -> HttpEnvClient:
            return HttpEnvClient(server_url, pack.pack_id)
    else:
        def client_factory() -> InProcessEnvClient:
            return InProcessEnvClient(pack)

    def make_evaluator(indices: tuple[int, ...], split: str) -> MultiStepEvaluator:
        return MultiStepEvaluator(
            agent=worker,
            client_factory=client_factory,
            task_indices=indices,
            split=split,
            on_event=on_event,
        )

    train_eval = make_evaluator(train_indices, "train")
    val_eval = make_evaluator(validation_indices, "validation") if validation_indices else None
    final_eval = make_evaluator(final_indices, "final_test") if final_indices else None

    optimizer = PromptOptimizer(state_path)
    return optimizer.run(
        initial_prompt=initial_prompt,
        score_prompt=train_eval,
        validation_score_prompt=val_eval,
        final_score_prompt=final_eval,
        proposer=lambda prompt, score, history: propose_prompt(
            optimizer_model, prompt, score, history
        ),
        iterations=iterations,
        on_event=on_event,
    )


def main(registry: PackRegistry | None = None) -> None:
    active_registry = registry if registry is not None else default_registry()
    available_ids = [item["pack_id"] for item in active_registry.list_packs()]

    parser = argparse.ArgumentParser(description="Evaluate and optimize prompts on an EnvironmentPack")
    parser.add_argument("--pack", choices=available_ids, default=available_ids[0])
    parser.add_argument("--iterations", type=int, default=2)
    parser.add_argument("--server", default=None, help="Optional running server URL; omit for in-process runs")
    parser.add_argument("--prompt-file", default=None, help="Optional file containing initial agent prompt")
    parser.add_argument("--state", default=None, help="Optional output JSON state path")
    args = parser.parse_args()

    if args.iterations < 0:
        raise SystemExit("--iterations cannot be negative")

    pack = active_registry.get(args.pack)
    worker = build_chat_model(temperature=0.1, optimizer=False)
    optimizer_model = build_chat_model(temperature=0.7, optimizer=True)
    initial_prompt = (
        Path(args.prompt_file).read_text(encoding="utf-8")
        if args.prompt_file
        else starter_prompt_for(pack)
    )
    state_path = resolve_state_path(args.state, pack.pack_id)
    result = run_optimization(
        pack=pack,
        worker=worker,
        optimizer_model=optimizer_model,
        initial_prompt=initial_prompt,
        iterations=args.iterations,
        state_path=state_path,
        server_url=args.server,
    )
    print(
        json.dumps(
            {
                "pack_id": pack.pack_id,
                "best_train_score": result.best_train_score,
                "best_validation_score": result.best_score,
                "final_assessment": result.final_assessment,
                "iterations": len(result.history) - 1,
                "state_file": str(state_path.resolve()),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
