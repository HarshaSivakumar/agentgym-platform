"""Generalized multi-step agent evaluation and prompt optimization engine."""

from .api_v1 import check_pack_compatibility, create_v1_router
from .client import EnvClient, HttpEnvClient, InProcessEnvClient
from .config import build_chat_model, load_environment
from .environment import GenericGymEnvironment
from .evaluation import EvaluationReport, MultiStepEvaluator, TaskEvaluation, split_indices
from .llm import ChatModel, OpenAIChatModel
from .manager import EnvironmentManager
from .optimize import run_optimization, starter_prompt_for
from .optimizer import OptimizationResult, PromptOptimizer, propose_prompt
from .pack import (
    CheckResult,
    EnvironmentPack,
    GradeReport,
    PackRegistry,
    ScenarioTask,
    ToolResult,
    ToolSpec,
    TraceStep,
)
from .server import create_app
from .tool_router import ParsedAction, parse_action, validate_tool_call

__all__ = [
    "ChatModel",
    "CheckResult",
    "EnvClient",
    "EnvironmentManager",
    "EnvironmentPack",
    "EvaluationReport",
    "GenericGymEnvironment",
    "GradeReport",
    "HttpEnvClient",
    "InProcessEnvClient",
    "MultiStepEvaluator",
    "OpenAIChatModel",
    "OptimizationResult",
    "PackRegistry",
    "ParsedAction",
    "PromptOptimizer",
    "ScenarioTask",
    "TaskEvaluation",
    "ToolResult",
    "ToolSpec",
    "TraceStep",
    "build_chat_model",
    "check_pack_compatibility",
    "create_app",
    "create_v1_router",
    "load_environment",
    "parse_action",
    "propose_prompt",
    "run_optimization",
    "split_indices",
    "starter_prompt_for",
    "validate_tool_call",
]
