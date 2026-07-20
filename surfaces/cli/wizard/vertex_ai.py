"""Vertex AI wizard helpers: project/location setup and validation."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from core.llm.providers.vertex_ai import (
    VERTEX_CREDENTIALS_ENV,
    VERTEX_PROJECT_ENV,
    is_vertex_provider,
    normalize_vertex_project,
    resolve_vertex_location,
    vertex_litellm_model,
    vertex_project_configured,
)
from platform.terminal.theme import ERROR, SECONDARY, WARNING
from surfaces.cli.wizard._ui import WizardBack, _console, _prompt_value, _step

if TYPE_CHECKING:
    from surfaces.cli.wizard.config import ProviderOption
    from surfaces.cli.wizard.validation_result import ValidationResult


def endpoint_env(provider: ProviderOption) -> dict[str, str]:
    """Return Vertex project/location env vars with defaults applied."""
    result = {
        provider.endpoint_env: os.getenv(provider.endpoint_env, "").strip(),
        provider.api_version_env: resolve_vertex_location(),
    }
    credentials = os.getenv(VERTEX_CREDENTIALS_ENV, "").strip()
    if credentials:
        result[VERTEX_CREDENTIALS_ENV] = credentials
    return result


def prompt_endpoint_settings(provider: ProviderOption) -> dict[str, str] | None:
    """Collect GCP project and Vertex location during onboarding."""
    if not provider.endpoint_env or not provider.api_version_env:
        return {}

    _step("Vertex AI project")
    _console.print(
        f"[{SECONDARY}]Auth uses Application Default Credentials "
        f"(gcloud auth application-default login) or {VERTEX_CREDENTIALS_ENV} "
        "pointing at a service-account JSON file.[/]"
    )
    try:
        project = _prompt_value(
            f"GCP project id ({provider.endpoint_env})",
            default=os.getenv(provider.endpoint_env, ""),
            secret=False,
            back_on_cancel=True,
        )
    except WizardBack:
        return None

    normalized_project = normalize_vertex_project(project)
    if not normalized_project:
        _console.print(f"[{ERROR}]GCP project id is required for Vertex AI.[/]")
        return None

    try:
        location = _prompt_value(
            f"Vertex location ({provider.api_version_env})",
            default=resolve_vertex_location(os.getenv(provider.api_version_env, "")),
            secret=False,
            back_on_cancel=True,
        )
    except WizardBack:
        return None

    result = {
        provider.endpoint_env: normalized_project,
        provider.api_version_env: resolve_vertex_location(location),
    }

    try:
        credentials = _prompt_value(
            f"Service-account JSON path ({VERTEX_CREDENTIALS_ENV}, optional — leave empty for ADC)",
            default=os.getenv(VERTEX_CREDENTIALS_ENV, ""),
            secret=False,
            allow_empty=True,
            back_on_cancel=True,
        )
    except WizardBack:
        return None
    if credentials.strip():
        result[VERTEX_CREDENTIALS_ENV] = credentials.strip()
    return result


def ensure_endpoint_settings(provider: ProviderOption) -> dict[str, str] | None:
    """Return Vertex endpoint env vars, prompting when the project is missing."""
    if not is_vertex_provider(provider.value):
        return {}
    if vertex_project_configured():
        return endpoint_env(provider)
    return prompt_endpoint_settings(provider)


def validate_credentials(
    *,
    model: str,
    project: str,
    location: str = "",
    credentials: str = "",
) -> ValidationResult:
    """Run a tiny Vertex completion to validate project/ADC access."""
    from surfaces.cli.wizard.validation_result import ValidationResult

    project_id = normalize_vertex_project(project)
    if not project_id:
        return ValidationResult(ok=False, detail=f"{VERTEX_PROJECT_ENV} is required.")

    resolved_location = resolve_vertex_location(location)
    litellm_model = vertex_litellm_model(model or "gemini-2.5-flash")
    kwargs: dict[str, object] = {
        "model": litellm_model,
        "messages": [{"role": "user", "content": "Reply with exactly: OpenSRE ready"}],
        "max_tokens": 24,
        "vertex_project": project_id,
        "vertex_location": resolved_location,
    }
    creds = (credentials or os.getenv(VERTEX_CREDENTIALS_ENV, "")).strip()
    if creds:
        kwargs["vertex_credentials"] = creds

    try:
        from litellm import completion

        response = completion(**kwargs)
        sample = ""
        choices = getattr(response, "choices", None) or []
        if choices:
            message = getattr(choices[0], "message", None)
            sample = (getattr(message, "content", None) or "").strip()
        return ValidationResult(
            ok=True,
            detail=(
                f"Vertex AI access validated for project '{project_id}' "
                f"in {resolved_location}."
            ),
            sample_response=sample,
        )
    except Exception as err:
        message = str(err).strip() or type(err).__name__
        if "default credentials" in message.lower() or "could not resolve credentials" in message.lower():
            return ValidationResult(
                ok=False,
                detail=(
                    f"Vertex auth failed: {message}. "
                    "Run `gcloud auth application-default login` or set "
                    f"{VERTEX_CREDENTIALS_ENV} to a service-account JSON path."
                ),
            )
        if "permission" in message.lower() or "403" in message:
            return ValidationResult(
                ok=False,
                detail=(
                    f"Vertex rejected the request: {message}. "
                    "Enable the Vertex AI API and grant roles/aiplatform.user "
                    f"(or equivalent) on project '{project_id}'."
                ),
            )
        _console.print(f"[{WARNING}]Vertex validation error detail logged in message below.[/]")
        return ValidationResult(ok=False, detail=f"Vertex AI validation failed: {message}")


__all__ = [
    "endpoint_env",
    "ensure_endpoint_settings",
    "prompt_endpoint_settings",
    "validate_credentials",
]
