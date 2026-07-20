"""Google Cloud observability integration classifier (Logging, Monitoring, Trace)."""

from __future__ import annotations

import logging
from typing import Any

from integrations._validation_helpers import report_classify_failure
from integrations.config_models import GcpIntegrationConfig

logger = logging.getLogger(__name__)


def classify(
    credentials: dict[str, Any], record_id: str
) -> tuple[GcpIntegrationConfig | None, str | None]:
    try:
        cfg = GcpIntegrationConfig.model_validate(
            {
                "project_id": credentials.get("project_id", "")
                or credentials.get("project", "")
                or credentials.get("gcp_project", ""),
                "credentials_file": credentials.get("credentials_file", "")
                or credentials.get("credentials_path", ""),
                "location": credentials.get("location", "global"),
                "max_results": credentials.get("max_results", 50),
                "integration_id": record_id,
            }
        )
    except Exception as exc:
        report_classify_failure(exc, logger=logger, integration="gcp", record_id=record_id)
        return None, None
    if cfg.project_id:
        return cfg, "gcp"
    return None, None
