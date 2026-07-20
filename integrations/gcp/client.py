"""Google Cloud Logging, Monitoring, and Trace REST client (ADC / service account)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from integrations.config_models import GcpIntegrationConfig
from integrations.probes import ProbeResult
from platform.observability.errors.service import capture_service_error

logger = logging.getLogger(__name__)

GcpConfig = GcpIntegrationConfig

_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
_LOGGING_BASE = "https://logging.googleapis.com/v2"
_MONITORING_BASE = "https://monitoring.googleapis.com/v3"
_TRACE_BASE = "https://cloudtrace.googleapis.com/v1"
_DEFAULT_TIMEOUT = 30.0


def _rfc3339(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _window(
    *,
    minutes: int = 60,
    start: str = "",
    end: str = "",
) -> tuple[str, str]:
    if start.strip() and end.strip():
        return start.strip(), end.strip()
    end_dt = datetime.now(UTC)
    start_dt = end_dt - timedelta(minutes=max(1, minutes))
    return _rfc3339(start_dt), _rfc3339(end_dt)


class GcpClient:
    """Read-only client for Cloud Logging, Monitoring, and Trace REST APIs."""

    def __init__(self, config: GcpIntegrationConfig) -> None:
        self._config = config
        self.project_id = config.project_id.strip()
        self.credentials_file = (config.credentials_file or "").strip()
        self.max_results = max(1, min(int(config.max_results or 50), 200))

    def _authorized_headers(self) -> dict[str, str]:
        import google.auth
        import google.auth.transport.requests
        from google.oauth2 import service_account

        scopes = [_CLOUD_PLATFORM_SCOPE]
        if self.credentials_file:
            credentials = service_account.Credentials.from_service_account_file(
                self.credentials_file, scopes=scopes
            )
        else:
            credentials, _ = google.auth.default(scopes=scopes)
        request = google.auth.transport.requests.Request()
        credentials.refresh(request)
        token = getattr(credentials, "token", None)
        if not token:
            raise RuntimeError("Failed to obtain a Google Cloud access token.")
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def _request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> dict[str, Any]:
        headers = self._authorized_headers()
        response = httpx.request(
            method,
            url,
            headers=headers,
            json=json_body,
            params=params,
            timeout=timeout,
        )
        if response.status_code >= 400:
            detail = response.text[:500]
            raise RuntimeError(f"GCP API {response.status_code}: {detail}")
        if not response.content:
            return {}
        payload = response.json()
        return payload if isinstance(payload, dict) else {"data": payload}

    def probe_access(self) -> ProbeResult:
        """Confirm ADC/credentials can reach Cloud Logging for the project."""
        if not self.project_id:
            return ProbeResult.missing("GCP project_id is required.")
        try:
            self._request(
                "GET",
                f"{_LOGGING_BASE}/projects/{self.project_id}/logs",
                params={"pageSize": 1},
            )
            return ProbeResult.passed(
                f"GCP observability reachable for project '{self.project_id}'.",
            )
        except Exception as exc:
            capture_service_error(
                exc,
                component="integrations.gcp.client",
                method="probe_access",
                extras={"project_id": self.project_id},
            )
            return ProbeResult.failed(f"GCP verification failed: {exc}")

    def list_log_entries(
        self,
        *,
        filter_query: str = "",
        minutes: int = 60,
        limit: int | None = None,
    ) -> dict[str, Any]:
        page_size = max(1, min(limit or self.max_results, 200))
        start, end = _window(minutes=minutes)
        filter_parts = [f'timestamp>="{start}"', f'timestamp<="{end}"']
        if filter_query.strip():
            filter_parts.append(f"({filter_query.strip()})")
        body = {
            "resourceNames": [f"projects/{self.project_id}"],
            "filter": " AND ".join(filter_parts),
            "orderBy": "timestamp desc",
            "pageSize": page_size,
        }
        payload = self._request("POST", f"{_LOGGING_BASE}/entries:list", json_body=body)
        entries = payload.get("entries") or []
        if not isinstance(entries, list):
            entries = []
        simplified: list[dict[str, Any]] = []
        for entry in entries[:page_size]:
            if not isinstance(entry, dict):
                continue
            text = ""
            if isinstance(entry.get("textPayload"), str):
                text = entry["textPayload"]
            elif isinstance(entry.get("jsonPayload"), dict):
                text = str(entry["jsonPayload"])
            simplified.append(
                {
                    "timestamp": entry.get("timestamp"),
                    "severity": entry.get("severity"),
                    "logName": entry.get("logName"),
                    "resource": (entry.get("resource") or {}).get("type")
                    if isinstance(entry.get("resource"), dict)
                    else None,
                    "text": text[:2000],
                }
            )
        return {
            "found": bool(simplified),
            "project_id": self.project_id,
            "filter": body["filter"],
            "entry_count": len(simplified),
            "entries": simplified,
        }

    def list_time_series(
        self,
        *,
        filter_query: str = 'metric.type = "compute.googleapis.com/instance/cpu/utilization"',
        minutes: int = 60,
        limit: int | None = None,
    ) -> dict[str, Any]:
        page_size = max(1, min(limit or self.max_results, 200))
        start, end = _window(minutes=minutes)
        filter_text = (
            filter_query.strip()
            or 'metric.type = "compute.googleapis.com/instance/cpu/utilization"'
        )
        params: dict[str, Any] = {
            "filter": filter_text,
            "interval.startTime": start,
            "interval.endTime": end,
            "pageSize": page_size,
            "view": "FULL",
        }
        payload = self._request(
            "GET",
            f"{_MONITORING_BASE}/projects/{self.project_id}/timeSeries",
            params=params,
        )
        series = payload.get("timeSeries") or []
        if not isinstance(series, list):
            series = []
        simplified: list[dict[str, Any]] = []
        for item in series[:page_size]:
            if not isinstance(item, dict):
                continue
            metric = item.get("metric") if isinstance(item.get("metric"), dict) else {}
            resource = item.get("resource") if isinstance(item.get("resource"), dict) else {}
            points = item.get("points") if isinstance(item.get("points"), list) else []
            latest = points[0] if points else {}
            value = None
            if isinstance(latest, dict):
                raw_value = latest.get("value")
                if isinstance(raw_value, dict):
                    value = (
                        raw_value.get("doubleValue")
                        if raw_value.get("doubleValue") is not None
                        else raw_value.get("int64Value")
                    )
            simplified.append(
                {
                    "metric_type": metric.get("type"),
                    "resource_type": resource.get("type"),
                    "resource_labels": resource.get("labels"),
                    "latest_value": value,
                    "point_count": len(points),
                }
            )
        return {
            "found": bool(simplified),
            "project_id": self.project_id,
            "filter": filter_text,
            "interval": {"start": start, "end": end},
            "series_count": len(simplified),
            "time_series": simplified,
        }

    def list_traces(
        self,
        *,
        filter_query: str = "",
        minutes: int = 60,
        limit: int | None = None,
    ) -> dict[str, Any]:
        page_size = max(1, min(limit or self.max_results, 100))
        start, end = _window(minutes=minutes)
        params: dict[str, Any] = {
            "startTime": start,
            "endTime": end,
            "pageSize": page_size,
            "view": "ROOTSPAN",
        }
        if filter_query.strip():
            params["filter"] = filter_query.strip()
        payload = self._request(
            "GET",
            f"{_TRACE_BASE}/projects/{self.project_id}/traces",
            params=params,
        )
        traces = payload.get("traces") or []
        if not isinstance(traces, list):
            traces = []
        simplified: list[dict[str, Any]] = []
        for trace in traces[:page_size]:
            if not isinstance(trace, dict):
                continue
            spans = trace.get("spans") if isinstance(trace.get("spans"), list) else []
            root = spans[0] if spans and isinstance(spans[0], dict) else {}
            simplified.append(
                {
                    "trace_id": trace.get("traceId"),
                    "span_count": len(spans),
                    "root_name": root.get("name"),
                    "root_start": root.get("startTime"),
                    "root_end": root.get("endTime"),
                }
            )
        return {
            "found": bool(simplified),
            "project_id": self.project_id,
            "filter": filter_query.strip() or None,
            "interval": {"start": start, "end": end},
            "trace_count": len(simplified),
            "traces": simplified,
        }

    def get_trace(self, trace_id: str) -> dict[str, Any]:
        tid = trace_id.strip()
        if not tid:
            return {"found": False, "error": "trace_id is required"}
        payload = self._request(
            "GET",
            f"{_TRACE_BASE}/projects/{self.project_id}/traces/{tid}",
        )
        spans = payload.get("spans") if isinstance(payload.get("spans"), list) else []
        simplified_spans: list[dict[str, Any]] = []
        for span in spans[:200]:
            if not isinstance(span, dict):
                continue
            simplified_spans.append(
                {
                    "span_id": span.get("spanId"),
                    "name": span.get("name"),
                    "start": span.get("startTime"),
                    "end": span.get("endTime"),
                    "parent_span_id": span.get("parentSpanId"),
                    "labels": span.get("labels"),
                }
            )
        return {
            "found": bool(simplified_spans) or bool(payload.get("traceId")),
            "project_id": self.project_id,
            "trace_id": payload.get("traceId") or tid,
            "span_count": len(simplified_spans),
            "spans": simplified_spans,
        }
