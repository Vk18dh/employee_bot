"""Lightweight observability and metrics recording helpers."""

from dataclasses import dataclass, field
import time

from app.core.logging import get_logger

logger = get_logger(__name__)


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


def record_chat_telemetry(metrics: RequestMetrics, status: str) -> None:
    """Emit structured telemetry summary suitable for log analytics / App Insights."""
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
    )
