"""Unit tests for Vertex AI provider helpers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.llm.providers.vertex_ai import (
    is_vertex_litellm_model,
    is_vertex_provider,
    resolve_vertex_location,
    resolve_vertex_request_kwargs,
    vertex_litellm_model,
    vertex_model_name,
)


def test_vertex_litellm_model_adds_prefix() -> None:
    assert vertex_litellm_model("gemini-2.5-pro") == "vertex_ai/gemini-2.5-pro"
    assert vertex_litellm_model("vertex_ai/gemini-2.5-pro") == "vertex_ai/gemini-2.5-pro"


def test_vertex_model_name_strips_prefix() -> None:
    assert vertex_model_name("vertex_ai/gemini-2.5-flash") == "gemini-2.5-flash"
    assert vertex_model_name("gemini-2.5-flash") == "gemini-2.5-flash"


def test_is_vertex_provider() -> None:
    assert is_vertex_provider("vertex") is True
    assert is_vertex_provider("VERTEX") is True
    assert is_vertex_provider("gemini") is False


def test_is_vertex_litellm_model() -> None:
    assert is_vertex_litellm_model("vertex_ai/gemini-2.5-pro") is True
    assert is_vertex_litellm_model("gemini-2.5-pro") is False


def test_resolve_vertex_location_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VERTEX_LOCATION", raising=False)
    assert resolve_vertex_location("") == "us-central1"
    assert resolve_vertex_location("europe-west1") == "europe-west1"


def test_resolve_vertex_request_kwargs() -> None:
    settings = SimpleNamespace(
        vertex_project="my-project",
        vertex_location="us-east1",
        vertex_credentials="/tmp/sa.json",
        vertex_reasoning_model="gemini-2.5-pro",
    )
    kwargs = resolve_vertex_request_kwargs(settings, model_type="reasoning")
    assert kwargs["litellm_model"] == "vertex_ai/gemini-2.5-pro"
    assert kwargs["api_key_env"] is None
    assert kwargs["extra_completion_kwargs"] == {
        "vertex_project": "my-project",
        "vertex_location": "us-east1",
        "vertex_credentials": "/tmp/sa.json",
    }


def test_resolve_vertex_request_kwargs_requires_project() -> None:
    settings = SimpleNamespace(
        vertex_project="",
        vertex_location="us-central1",
        vertex_credentials="",
        vertex_reasoning_model="gemini-2.5-pro",
    )
    with pytest.raises(RuntimeError, match="VERTEX_PROJECT"):
        resolve_vertex_request_kwargs(settings, model_type="reasoning")
