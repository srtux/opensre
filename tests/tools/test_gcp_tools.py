"""Contract tests for GCP observability tools."""

from __future__ import annotations

from typing import Any, cast

from integrations.gcp.tools import query_gcp_logs, query_gcp_metrics, query_gcp_traces
from tests.tools.conftest import BaseToolContract


def _registered(fn: Any) -> Any:
    return cast(Any, fn).__opensre_registered_tool__


class TestQueryGcpLogsContract(BaseToolContract):
    def get_tool_under_test(self):
        return _registered(query_gcp_logs)


class TestQueryGcpMetricsContract(BaseToolContract):
    def get_tool_under_test(self):
        return _registered(query_gcp_metrics)


class TestQueryGcpTracesContract(BaseToolContract):
    def get_tool_under_test(self):
        return _registered(query_gcp_traces)
