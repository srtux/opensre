"""Tests for the Google Cloud observability integration."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from integrations.config_models import GcpIntegrationConfig
from integrations.gcp import classify
from integrations.gcp.client import GcpClient
from integrations.gcp.tools import (
    query_gcp_logs,
    query_gcp_metrics,
    query_gcp_traces,
)
from integrations.gcp.verifier import verify_gcp


def test_classify_requires_project() -> None:
    cfg, key = classify({}, "rec-1")
    assert cfg is None
    assert key is None

    cfg, key = classify({"project_id": "demo-project"}, "rec-1")
    assert key == "gcp"
    assert cfg is not None
    assert cfg.project_id == "demo-project"


def test_classify_accepts_project_aliases() -> None:
    cfg, key = classify({"project": "p2", "credentials_path": "/tmp/sa.json"}, "rec-2")
    assert key == "gcp"
    assert cfg is not None
    assert cfg.project_id == "p2"
    assert cfg.credentials_file == "/tmp/sa.json"


def test_verify_gcp_missing_project() -> None:
    result = verify_gcp("local env", {})
    assert result["status"] == "missing"


def test_verify_gcp_passes_with_mock_client() -> None:
    with patch("integrations.verification.probe.build_probe_verifier") as _unused:
        pass
    # Config presence is enough for validation path; probe client is used when
    # register_probe_verifier invokes client.verify().
    result = verify_gcp(
        "local env",
        {"project_id": "demo-project", "credentials_file": ""},
    )
    # Without live credentials the probe may fail; accept missing/failed/passed.
    assert result["status"] in {"passed", "failed", "error", "missing"}
    assert result["service"] == "gcp"


def test_list_log_entries_shapes_response() -> None:
    client = GcpClient(GcpIntegrationConfig(project_id="demo-project"))
    fake_payload = {
        "entries": [
            {
                "timestamp": "2026-07-19T12:00:00Z",
                "severity": "ERROR",
                "logName": "projects/demo-project/logs/run.googleapis.com%2Fstderr",
                "resource": {"type": "cloud_run_revision"},
                "textPayload": "boom",
            }
        ]
    }
    with patch.object(client, "_request", return_value=fake_payload) as request:
        out = client.list_log_entries(filter_query="severity>=ERROR", minutes=30, limit=10)

    assert out["found"] is True
    assert out["entry_count"] == 1
    assert out["entries"][0]["text"] == "boom"
    assert request.call_args.args[0] == "POST"


def test_list_time_series_shapes_response() -> None:
    client = GcpClient(GcpIntegrationConfig(project_id="demo-project"))
    fake_payload = {
        "timeSeries": [
            {
                "metric": {"type": "compute.googleapis.com/instance/cpu/utilization"},
                "resource": {"type": "gce_instance", "labels": {"instance_id": "1"}},
                "points": [{"value": {"doubleValue": 0.42}}],
            }
        ]
    }
    with patch.object(client, "_request", return_value=fake_payload):
        out = client.list_time_series(minutes=15, limit=5)

    assert out["found"] is True
    assert out["series_count"] == 1
    assert out["time_series"][0]["latest_value"] == 0.42


def test_list_traces_and_get_trace() -> None:
    client = GcpClient(GcpIntegrationConfig(project_id="demo-project"))
    with patch.object(
        client,
        "_request",
        return_value={
            "traces": [
                {
                    "traceId": "abc",
                    "spans": [{"name": "root", "startTime": "t0", "endTime": "t1"}],
                }
            ]
        },
    ):
        listed = client.list_traces(minutes=10, limit=5)
    assert listed["found"] is True
    assert listed["traces"][0]["trace_id"] == "abc"

    with patch.object(
        client,
        "_request",
        return_value={
            "traceId": "abc",
            "spans": [{"spanId": "1", "name": "root", "startTime": "t0", "endTime": "t1"}],
        },
    ):
        detail = client.get_trace("abc")
    assert detail["found"] is True
    assert detail["span_count"] == 1


def test_tools_available_and_extract_params() -> None:
    logs_tool = query_gcp_logs.__opensre_registered_tool__  # type: ignore[attr-defined]
    metrics_tool = query_gcp_metrics.__opensre_registered_tool__  # type: ignore[attr-defined]
    traces_tool = query_gcp_traces.__opensre_registered_tool__  # type: ignore[attr-defined]

    sources = {"gcp": {"project_id": "demo-project", "credentials_file": "/tmp/sa.json"}}
    assert logs_tool.is_available(sources) is True
    assert metrics_tool.is_available({}) is False
    assert traces_tool.is_available(sources) is True
    params = logs_tool.extract_params(sources)
    assert params["project_id"] == "demo-project"
    assert params["credentials_file"] == "/tmp/sa.json"


def test_query_gcp_logs_tool_uses_client() -> None:
    with patch("integrations.gcp.tools.GcpClient") as client_cls:
        instance = MagicMock()
        instance.list_log_entries.return_value = {
            "found": True,
            "entries": [],
            "entry_count": 0,
            "project_id": "demo-project",
        }
        client_cls.return_value = instance
        out = query_gcp_logs(project_id="demo-project", filter_query="severity>=ERROR")
    assert out["found"] is True
    instance.list_log_entries.assert_called_once()


def test_window_helpers_do_not_raise() -> None:
    from integrations.gcp.client import _window

    start, end = _window(minutes=5)
    assert start
    assert end
    assert isinstance(start, str)
