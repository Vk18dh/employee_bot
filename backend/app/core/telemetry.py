"""Observability, OpenTelemetry metrics, and Azure Application Insights setup."""

from dataclasses import dataclass, field
import time

from azure.monitor.opentelemetry import configure_azure_monitor
from opentelemetry import metrics as otel_metrics

from app.config.settings import AppSettings
from app.core.logging import get_logger

logger = get_logger(__name__)
_TELEMETRY_STATE = {"configured": False}

_METER = otel_metrics.get_meter("employee_policy_assistant")
_CHAT_REQUEST_COUNTER = _METER.create_counter(
    name="hr_bot.chat_requests",
    unit="1",
    description="Count of employee HR policy chat requests by guardrail/answer status.",
)
_CHAT_LATENCY_HISTOGRAM = _METER.create_histogram(
    name="hr_bot.chat_latency_ms",
    unit="ms",
    description="End-to-end chat response latency in milliseconds.",
)
_TOKEN_USAGE_COUNTER = _METER.create_counter(
    name="hr_bot.total_tokens",
    unit="1",
    description="Total Azure OpenAI tokens consumed by chat completions.",
)
_FEEDBACK_COUNTER = _METER.create_counter(
    name="hr_bot.feedback_events",
    unit="1",
    description="Employee response feedback counts by rating.",
)


@dataclass
class RequestMetrics:
    """Stage latency and token accounting for a single chat request."""

    request_id: str
    retrieval_latency_ms: int = 0
    llm_latency_ms: int = 0
    total_latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    extra: dict[str, str | int | float] = field(default_factory=dict)


class LatencyTimer:
    """Simple monotonic stopwatch context manager returning elapsed milliseconds."""

    def __init__(self) -> None:
        self._start: float = 0.0
        self.elapsed_ms: int = 0

    def __enter__(self) -> "LatencyTimer":
        self._start = time.perf_counter()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.elapsed_ms = int((time.perf_counter() - self._start) * 1000)


def configure_telemetry(settings: AppSettings) -> bool:
    """Initialize Azure Application Insights OpenTelemetry exporter once when configured."""
    if _TELEMETRY_STATE["configured"]:
        return True

    conn_str = settings.APPLICATIONINSIGHTS_CONNECTION_STRING.strip().strip("\"'").rstrip(";")
    if not conn_str or settings.APP_ENV == "test":
        return False

    try:
        configure_azure_monitor(
            connection_string=conn_str,
            logger_name="app",
            enable_live_metrics=True,
        )
    except ValueError as exc:
        logger.warning("Invalid APPLICATIONINSIGHTS_CONNECTION_STRING; telemetry disabled: %s", exc)
        return False

    _TELEMETRY_STATE["configured"] = True
    logger.info("Azure Application Insights OpenTelemetry exporter initialized.")
    return True


def record_chat_telemetry(metrics: RequestMetrics, status: str) -> None:
    """Emit structured log + OpenTelemetry metrics queryable in Application Insights KQL."""
    dimensions = {
        "request_id": metrics.request_id,
        "status": status,
        "retrieval_ms": metrics.retrieval_latency_ms,
        "llm_ms": metrics.llm_latency_ms,
        "total_ms": metrics.total_latency_ms,
        "prompt_tokens": metrics.prompt_tokens,
        "completion_tokens": metrics.completion_tokens,
        "total_tokens": metrics.total_tokens,
    }
    logger.info(
        "chat_telemetry request_id=%s status=%s retrieval_ms=%d llm_ms=%d "
        "total_ms=%d prompt_tokens=%d completion_tokens=%d total_tokens=%d",
        metrics.request_id,
        status,
        metrics.retrieval_latency_ms,
        metrics.llm_latency_ms,
        metrics.total_latency_ms,
        metrics.prompt_tokens,
        metrics.completion_tokens,
        metrics.total_tokens,
        extra={"custom_dimensions": dimensions},
    )
    _CHAT_REQUEST_COUNTER.add(1, {"status": status})
    _CHAT_LATENCY_HISTOGRAM.record(metrics.total_latency_ms, {"status": status})
    if metrics.total_tokens > 0:
        _TOKEN_USAGE_COUNTER.add(metrics.total_tokens, {"status": status})


def record_feedback_telemetry(
    request_id: str,
    rating: str,
    category: str | None,
    has_comment: bool,
) -> None:
    """Emit structured feedback telemetry for Application Insights quality tracking."""
    dimensions = {
        "request_id": request_id,
        "rating": rating,
        "category": category or "none",
        "has_comment": has_comment,
    }
    logger.info(
        "user_feedback request_id=%s rating=%s category=%s has_comment=%s",
        request_id,
        rating,
        category or "none",
        has_comment,
        extra={"custom_dimensions": dimensions},
    )
    _FEEDBACK_COUNTER.add(1, {"rating": rating})
