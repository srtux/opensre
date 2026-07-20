"""Google Vertex AI (Gemini) provider helpers for LiteLLM routing and validation."""

from __future__ import annotations

import os
from typing import Any

from core.llm.types import ModelType

VERTEX_PROVIDER = "vertex"

VERTEX_PROJECT_ENV = "VERTEX_PROJECT"
VERTEX_LOCATION_ENV = "VERTEX_LOCATION"
VERTEX_CREDENTIALS_ENV = "VERTEX_CREDENTIALS"

VERTEX_LITELLM_PREFIX = "vertex_ai"


def is_vertex_provider(provider: str) -> bool:
    """Return whether *provider* is the Vertex AI LLM slug."""
    return provider.strip().lower() == VERTEX_PROVIDER


def normalize_vertex_project(value: str) -> str:
    """Normalize a GCP project id."""
    return (value or "").strip()


def resolve_vertex_location(value: str = "") -> str:
    """Return the configured Vertex location, falling back to the OpenSRE default."""
    from config.config import DEFAULT_VERTEX_LOCATION

    location = (value or os.getenv(VERTEX_LOCATION_ENV, "")).strip()
    return location or DEFAULT_VERTEX_LOCATION


def select_vertex_model(settings: Any, model_type: ModelType) -> str:
    """Return the configured Vertex model id for *model_type*."""
    attr = f"vertex_{model_type}_model"
    return str(getattr(settings, attr))


def vertex_model_name(value: str) -> str:
    """Return the model id without a LiteLLM ``vertex_ai/`` prefix."""
    name = value.strip()
    prefix = f"{VERTEX_LITELLM_PREFIX}/"
    return name.removeprefix(prefix)


def vertex_litellm_model(model: str) -> str:
    """Build the LiteLLM model string for a Vertex Gemini model id."""
    name = model.strip()
    prefix = f"{VERTEX_LITELLM_PREFIX}/"
    if name.startswith(prefix):
        return name
    return f"{prefix}{name}"


def is_vertex_litellm_model(model: str) -> bool:
    """Return whether *model* is a LiteLLM Vertex AI model string."""
    return model.strip().startswith(f"{VERTEX_LITELLM_PREFIX}/")


def vertex_project_configured() -> bool:
    """Return True when ``VERTEX_PROJECT`` is set."""
    return bool(os.getenv(VERTEX_PROJECT_ENV, "").strip())


def resolve_vertex_credentials_path(value: str = "") -> str:
    """Return an optional path to a service-account JSON file."""
    path = (value or os.getenv(VERTEX_CREDENTIALS_ENV, "")).strip()
    return path


def resolve_vertex_request_kwargs(settings: Any, *, model_type: ModelType) -> dict[str, Any]:
    """Resolve LiteLLM request fields for Vertex AI from runtime settings."""
    project = normalize_vertex_project(str(getattr(settings, "vertex_project", "")))
    location = resolve_vertex_location(str(getattr(settings, "vertex_location", "")))
    if not project:
        raise RuntimeError(f"LLM provider '{VERTEX_PROVIDER}' requires {VERTEX_PROJECT_ENV}.")
    model = select_vertex_model(settings, model_type)
    extra: dict[str, Any] = {
        "vertex_project": project,
        "vertex_location": location,
    }
    credentials = resolve_vertex_credentials_path(
        str(getattr(settings, "vertex_credentials", ""))
    )
    if credentials:
        extra["vertex_credentials"] = credentials
    return {
        "litellm_model": vertex_litellm_model(model),
        "api_key_env": None,
        "extra_completion_kwargs": extra,
    }


__all__ = [
    "VERTEX_CREDENTIALS_ENV",
    "VERTEX_LITELLM_PREFIX",
    "VERTEX_LOCATION_ENV",
    "VERTEX_PROJECT_ENV",
    "VERTEX_PROVIDER",
    "is_vertex_litellm_model",
    "is_vertex_provider",
    "normalize_vertex_project",
    "resolve_vertex_credentials_path",
    "resolve_vertex_location",
    "resolve_vertex_request_kwargs",
    "select_vertex_model",
    "vertex_litellm_model",
    "vertex_model_name",
    "vertex_project_configured",
]
