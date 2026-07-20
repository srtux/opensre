"""Google Cloud observability tools: Logging, Monitoring, and Trace."""

from __future__ import annotations

from typing import Any

from core.tool_framework.telemetry import report_run_error
from core.tool_framework.tool_decorator import tool
from core.tool_framework.utils.tool_availability import tool_unavailable
from integrations.config_models import GcpIntegrationConfig
from integrations.gcp.client import GcpClient

_DEFAULT_LIMIT = 50


def _gcp_config_from_sources(sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
    raw = sources.get("gcp", {})
    if not isinstance(raw, dict):
        return {}
    # Catalog effective view is sometimes nested under "config".
    nested = raw.get("config")
    if isinstance(nested, dict) and (nested.get("project_id") or nested.get("project")):
        return nested
    return raw


def _gcp_available(sources: dict[str, dict[str, Any]]) -> bool:
    cfg = _gcp_config_from_sources(sources)
    project = str(cfg.get("project_id", "") or cfg.get("project", "")).strip()
    return bool(project)


def _gcp_extract_params(sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
    cfg = _gcp_config_from_sources(sources)
    return {
        "project_id": str(cfg.get("project_id", "") or cfg.get("project", "")).strip(),
        "credentials_file": str(cfg.get("credentials_file", "")).strip(),
        "max_results": int(cfg.get("max_results", _DEFAULT_LIMIT) or _DEFAULT_LIMIT),
        "integration_id": str(cfg.get("integration_id", "")).strip(),
    }


def _client(project_id: str, credentials_file: str, max_results: int) -> GcpClient:
    return GcpClient(
        GcpIntegrationConfig.model_validate(
            {
                "project_id": project_id,
                "credentials_file": credentials_file,
                "max_results": max_results,
            }
        )
    )


@tool(
    name="query_gcp_logs",
    display_name="GCP Cloud Logging",
    source="gcp",
    tags=("logs", "observability", "gcp"),
    description=(
        "Query Google Cloud Logging entries for a project. Use Logging filter syntax "
        "(e.g. 'severity>=ERROR', 'resource.type=\"k8s_container\"')."
    ),
    use_cases=[
        "Finding ERROR-level Cloud Logging entries for a service",
        "Correlating application exceptions with GCP resource labels",
        "Investigating Kubernetes or Cloud Run log spikes",
    ],
    surfaces=("investigation", "chat"),
    requires=["project_id"],
    input_schema={
        "type": "object",
        "properties": {
            "project_id": {"type": "string", "description": "GCP project id"},
            "filter_query": {
                "type": "string",
                "description": "Cloud Logging filter expression (optional)",
            },
            "minutes": {
                "type": "integer",
                "description": "Lookback window in minutes",
                "default": 60,
            },
            "limit": {"type": "integer", "default": 50},
            "credentials_file": {
                "type": "string",
                "description": "Optional service-account JSON path",
            },
            "max_results": {"type": "integer", "default": 50},
            "integration_id": {"type": "string"},
        },
        "required": ["project_id"],
        "additionalProperties": False,
    },
    is_available=_gcp_available,
    extract_params=_gcp_extract_params,
)
def query_gcp_logs(
    project_id: str,
    filter_query: str = "",
    minutes: int = 60,
    limit: int = 50,
    credentials_file: str = "",
    max_results: int = _DEFAULT_LIMIT,
    integration_id: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Fetch recent Cloud Logging entries for a GCP project."""
    project = project_id.strip()
    if not project:
        return tool_unavailable("gcp", "Missing GCP project_id.", entries=[])
    try:
        client = _client(project, credentials_file, max_results)
        result = client.list_log_entries(
            filter_query=filter_query,
            minutes=max(1, minutes),
            limit=limit,
        )
        result["integration_id"] = integration_id
        return result
    except Exception as err:
        report_run_error(
            err,
            tool_name="query_gcp_logs",
            source="gcp",
            component="integrations.gcp.tools",
            method="list_log_entries",
            extras={"project_id": project, "integration_id": integration_id},
        )
        return {"error": str(err), "project_id": project, "found": False, "entries": []}


@tool(
    name="query_gcp_metrics",
    display_name="GCP Cloud Monitoring",
    source="gcp",
    tags=("metrics", "observability", "gcp"),
    description=(
        "Query Google Cloud Monitoring time series. Use Monitoring filter syntax "
        "(e.g. metric.type = \"compute.googleapis.com/instance/cpu/utilization\")."
    ),
    use_cases=[
        "Checking CPU/memory utilization from Cloud Monitoring",
        "Confirming metric spikes around an incident window",
        "Listing time series for a GCP metric type",
    ],
    surfaces=("investigation", "chat"),
    requires=["project_id"],
    input_schema={
        "type": "object",
        "properties": {
            "project_id": {"type": "string"},
            "filter_query": {
                "type": "string",
                "description": "Cloud Monitoring time-series filter",
                "default": 'metric.type = "compute.googleapis.com/instance/cpu/utilization"',
            },
            "minutes": {"type": "integer", "default": 60},
            "limit": {"type": "integer", "default": 50},
            "credentials_file": {"type": "string"},
            "max_results": {"type": "integer", "default": 50},
            "integration_id": {"type": "string"},
        },
        "required": ["project_id"],
        "additionalProperties": False,
    },
    is_available=_gcp_available,
    extract_params=_gcp_extract_params,
)
def query_gcp_metrics(
    project_id: str,
    filter_query: str = 'metric.type = "compute.googleapis.com/instance/cpu/utilization"',
    minutes: int = 60,
    limit: int = 50,
    credentials_file: str = "",
    max_results: int = _DEFAULT_LIMIT,
    integration_id: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """Fetch Cloud Monitoring time series for a GCP project."""
    project = project_id.strip()
    if not project:
        return tool_unavailable("gcp", "Missing GCP project_id.", time_series=[])
    try:
        client = _client(project, credentials_file, max_results)
        result = client.list_time_series(
            filter_query=filter_query,
            minutes=max(1, minutes),
            limit=limit,
        )
        result["integration_id"] = integration_id
        return result
    except Exception as err:
        report_run_error(
            err,
            tool_name="query_gcp_metrics",
            source="gcp",
            component="integrations.gcp.tools",
            method="list_time_series",
            extras={"project_id": project, "integration_id": integration_id},
        )
        return {"error": str(err), "project_id": project, "found": False, "time_series": []}


@tool(
    name="query_gcp_traces",
    display_name="GCP Cloud Trace",
    source="gcp",
    tags=("traces", "observability", "gcp"),
    description=(
        "List or fetch Google Cloud Trace data. Provide filter_query for list mode, "
        "or trace_id to fetch a single trace with spans."
    ),
    use_cases=[
        "Listing recent distributed traces for a service",
        "Fetching span trees for a specific trace id",
        "Correlating latency with Cloud Logging errors",
    ],
    surfaces=("investigation", "chat"),
    requires=["project_id"],
    input_schema={
        "type": "object",
        "properties": {
            "project_id": {"type": "string"},
            "trace_id": {
                "type": "string",
                "description": "When set, fetch this trace instead of listing",
            },
            "filter_query": {
                "type": "string",
                "description": "Cloud Trace filter for list mode",
            },
            "minutes": {"type": "integer", "default": 60},
            "limit": {"type": "integer", "default": 50},
            "credentials_file": {"type": "string"},
            "max_results": {"type": "integer", "default": 50},
            "integration_id": {"type": "string"},
        },
        "required": ["project_id"],
        "additionalProperties": False,
    },
    is_available=_gcp_available,
    extract_params=_gcp_extract_params,
)
def query_gcp_traces(
    project_id: str,
    trace_id: str = "",
    filter_query: str = "",
    minutes: int = 60,
    limit: int = 50,
    credentials_file: str = "",
    max_results: int = _DEFAULT_LIMIT,
    integration_id: str = "",
    **_kwargs: Any,
) -> dict[str, Any]:
    """List recent traces or fetch one trace by id from Cloud Trace."""
    project = project_id.strip()
    if not project:
        return tool_unavailable("gcp", "Missing GCP project_id.", traces=[])
    try:
        client = _client(project, credentials_file, max_results)
        if trace_id.strip():
            result = client.get_trace(trace_id)
        else:
            result = client.list_traces(
                filter_query=filter_query,
                minutes=max(1, minutes),
                limit=limit,
            )
        result["integration_id"] = integration_id
        return result
    except Exception as err:
        report_run_error(
            err,
            tool_name="query_gcp_traces",
            source="gcp",
            component="integrations.gcp.tools",
            method="list_traces" if not trace_id.strip() else "get_trace",
            extras={"project_id": project, "integration_id": integration_id},
        )
        return {"error": str(err), "project_id": project, "found": False}
