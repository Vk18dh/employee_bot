"""Unit tests for Azure Application Insights telemetry configuration and recording."""

from unittest.mock import patch

import pytest

from app.config.settings import AppSettings
from app.core import telemetry


@pytest.mark.unit
def test_configure_telemetry_skips_when_unconfigured_or_test(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Telemetry initialization must be a safe no-op without connection string or in test env."""
    monkeypatch.setitem(telemetry._TELEMETRY_STATE, "configured", False)  # pylint: disable=protected-access
    assert telemetry.configure_telemetry(AppSettings(_env_file=None, APP_ENV="development")) is False
    assert (
        telemetry.configure_telemetry(
            AppSettings(
                _env_file=None,
                APP_ENV="test",
                APPLICATIONINSIGHTS_CONNECTION_STRING="InstrumentationKey=test",
            )
        )
        is False
    )


@pytest.mark.unit
def test_configure_telemetry_initializes_azure_monitor_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid connection string initializes configure_azure_monitor idempotently."""
    monkeypatch.setitem(telemetry._TELEMETRY_STATE, "configured", False)  # pylint: disable=protected-access
    settings = AppSettings(
        _env_file=None,
        APP_ENV="production",
        APPLICATIONINSIGHTS_CONNECTION_STRING=' "InstrumentationKey=00000000-0000-0000-0000-000000000000;" ',
    )
    with patch("app.core.telemetry.configure_azure_monitor") as mock_cfg:
        assert telemetry.configure_telemetry(settings) is True
        assert telemetry.configure_telemetry(settings) is True
        mock_cfg.assert_called_once_with(
            connection_string="InstrumentationKey=00000000-0000-0000-0000-000000000000",
            logger_name="app",
            enable_live_metrics=True,
        )


@pytest.mark.unit
def test_record_telemetry_helpers_emit_without_errors() -> None:
    """Chat and feedback telemetry helpers should record metrics and logs safely."""
    metrics = telemetry.RequestMetrics(
        request_id="req-999",
        retrieval_latency_ms=120,
        llm_latency_ms=450,
        total_latency_ms=600,
        prompt_tokens=100,
        completion_tokens=40,
        total_tokens=140,
    )
    telemetry.record_chat_telemetry(metrics, "answered")
    telemetry.record_feedback_telemetry("req-999", "helpful", "accurate_citation", True)
