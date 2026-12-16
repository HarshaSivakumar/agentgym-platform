from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from .llm import OpenAIChatModel


def load_environment(env_file: Path | None = None) -> None:
    """Load environment variables from .env without overriding existing process vars."""
    path = env_file or Path(__file__).resolve().parents[1] / ".env"
    load_dotenv(dotenv_path=path, override=False)


def required_env(*names: str) -> str:
    """Return the first configured environment variable from names or raise RuntimeError."""
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    expected = " or ".join(names)
    raise RuntimeError(f"Set {expected} in the environment or .env file")


def _env_or(name: str, default: str | None) -> str | None:
    value = os.environ.get(name)
    return value if value else default


def build_chat_model(*, temperature: float = 0.2, optimizer: bool = False) -> OpenAIChatModel:
    """Create a chat model from environment variables (supports Control Plane proxy URLs)."""
    load_environment()
    azure_endpoint = _env_or("AZURE_OPENAI_ENDPOINT", None)
    api_version = _env_or("AZURE_OPENAI_API_VERSION", None)
    base_url = _env_or("OPENAI_BASE_URL", "https://api.openai.com/v1")

    if azure_endpoint:
        api_key = required_env("AZURE_OPENAI_API_KEY", "OPENAI_API_KEY")
        model_name = required_env("AZURE_OPENAI_DEPLOYMENT", "OPENAI_MODEL")
    else:
        api_key = required_env("OPENAI_API_KEY", "AZURE_OPENAI_API_KEY")
        model_name = required_env("OPENAI_MODEL", "AZURE_OPENAI_DEPLOYMENT")

    if optimizer:
        api_key = _env_or("OPTIMIZER_API_KEY", api_key) or api_key
        model_name = _env_or("OPTIMIZER_MODEL", model_name) or model_name
        azure_endpoint = _env_or("OPTIMIZER_AZURE_OPENAI_ENDPOINT", azure_endpoint)
        api_version = _env_or("OPTIMIZER_AZURE_OPENAI_API_VERSION", api_version)
        base_url = _env_or("OPTIMIZER_BASE_URL", base_url)

    if azure_endpoint:
        if "/openai/v1" in azure_endpoint.casefold():
            return OpenAIChatModel(
                api_key=api_key,
                model=model_name,
                azure_endpoint=azure_endpoint,
                temperature=temperature,
            )
        if not api_version:
            raise RuntimeError("Set AZURE_OPENAI_API_VERSION when using Azure OpenAI")
        return OpenAIChatModel(
            api_key=api_key,
            model=model_name,
            azure_endpoint=azure_endpoint,
            api_version=api_version,
            temperature=temperature,
        )

    return OpenAIChatModel(
        api_key=api_key,
        model=model_name,
        base_url=base_url,
        temperature=temperature,
    )


def _mask_secret(value: str | None) -> str:
    if not value:
        return "Not set"
    cleaned = value.strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def describe_runtime_config() -> dict[str, object]:
    """Return a non-secret, masked summary of active LLM/API configuration."""
    load_environment()
    azure_endpoint = _env_or("AZURE_OPENAI_ENDPOINT", None)
    azure_key = _env_or("AZURE_OPENAI_API_KEY", None)
    azure_deployment = _env_or("AZURE_OPENAI_DEPLOYMENT", None)
    azure_api_version = _env_or("AZURE_OPENAI_API_VERSION", None)
    openai_key = _env_or("OPENAI_API_KEY", None)
    openai_model = _env_or("OPENAI_MODEL", None)
    openai_base_url = _env_or("OPENAI_BASE_URL", "https://api.openai.com/v1")

    opt_key = _env_or("OPTIMIZER_API_KEY", None)
    opt_model = _env_or("OPTIMIZER_MODEL", None)
    opt_endpoint = _env_or("OPTIMIZER_AZURE_OPENAI_ENDPOINT", None)
    opt_base_url = _env_or("OPTIMIZER_BASE_URL", None)
    control_plane_key = _env_or("CONTROL_PLANE_API_KEY", None)

    active_worker_key = azure_key or openai_key if azure_endpoint else (openai_key or azure_key)
    return {
        "provider": "azure_openai" if azure_endpoint else "openai",
        "azure_endpoint": azure_endpoint,
        "azure_deployment": azure_deployment,
        "azure_api_version": azure_api_version,
        "azure_api_key_masked": _mask_secret(azure_key),
        "azure_api_key_configured": bool(azure_key),
        "openai_base_url": None if azure_endpoint else openai_base_url,
        "openai_model": openai_model,
        "openai_api_key_masked": _mask_secret(openai_key),
        "openai_api_key_configured": bool(openai_key),
        "active_worker_model": (azure_deployment or openai_model) if azure_endpoint else (openai_model or azure_deployment),
        "active_worker_key_masked": _mask_secret(active_worker_key),
        "optimizer_model_override": opt_model,
        "optimizer_endpoint_override": opt_endpoint or opt_base_url,
        "optimizer_api_key_masked": _mask_secret(opt_key),
        "control_plane_api_lock_enabled": bool(control_plane_key),
        "control_plane_api_key_masked": _mask_secret(control_plane_key),
    }
