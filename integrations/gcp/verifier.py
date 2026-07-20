"""Google Cloud observability integration verifier."""

from __future__ import annotations

from integrations.config_models import GcpIntegrationConfig
from integrations.gcp.client import GcpClient
from integrations.verification import register_probe_verifier

verify_gcp = register_probe_verifier(
    "gcp",
    config=GcpIntegrationConfig.model_validate,
    client=GcpClient,
)
