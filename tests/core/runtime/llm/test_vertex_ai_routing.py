"""Vertex AI LiteLLM routing tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.llm.transport_mode import use_litellm_for_provider
from core.llm.transports.litellm.clients import LiteLLMAgentClient, LiteLLMLLMClient
from core.llm.transports.litellm.routing import build_litellm_agent_client, build_litellm_llm_client


def _vertex_settings() -> SimpleNamespace:
    return SimpleNamespace(
        provider="vertex",
        vertex_project="demo-project",
        vertex_location="us-central1",
        vertex_credentials="",
        vertex_reasoning_model="gemini-2.5-pro",
        vertex_classification_model="gemini-2.5-flash",
        vertex_toolcall_model="gemini-2.5-flash",
    )


def test_vertex_always_uses_litellm() -> None:
    assert use_litellm_for_provider("vertex") is True


def test_build_litellm_agent_client_for_vertex() -> None:
    client = build_litellm_agent_client(_vertex_settings(), "vertex")

    assert isinstance(client, LiteLLMAgentClient)
    assert client._litellm_model == "vertex_ai/gemini-2.5-pro"
    assert client._api_key_env is None
    assert client._extra_completion_kwargs == {
        "vertex_project": "demo-project",
        "vertex_location": "us-central1",
    }


def test_build_litellm_llm_client_for_vertex() -> None:
    client = build_litellm_llm_client(_vertex_settings(), "vertex", "reasoning")

    assert isinstance(client, LiteLLMLLMClient)
    assert client._litellm_model == "vertex_ai/gemini-2.5-pro"
    assert client._model_fallback == "vertex_ai/gemini-2.5-flash"
    assert client._extra_completion_kwargs["vertex_project"] == "demo-project"
    assert client._provider_label == "Vertex AI"


def test_vertex_requires_project_in_settings() -> None:
    settings = _vertex_settings()
    settings.vertex_project = ""
    with pytest.raises(RuntimeError, match="VERTEX_PROJECT"):
        build_litellm_agent_client(settings, "vertex")


def test_vertex_agent_request_kwargs_include_project() -> None:
    client = build_litellm_agent_client(_vertex_settings(), "vertex")
    kwargs = client._build_request_kwargs(
        [{"role": "user", "content": "hi"}],
        system=None,
        tools=None,
    )
    assert kwargs["model"] == "vertex_ai/gemini-2.5-pro"
    assert kwargs["vertex_project"] == "demo-project"
    assert kwargs["vertex_location"] == "us-central1"
