"""Bounded exponential backoff retry utility for transient Azure SDK failures."""

from collections.abc import Callable
import random
import time
from typing import TypeVar

from app.core.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T")


def execute_with_retry(
    operation: Callable[[], T],
    retryable_exceptions: tuple[type[BaseException], ...],
    operation_name: str,
    max_attempts: int = 3,
    base_delay_seconds: float = 0.5,
) -> T:
    """Execute a synchronous callable with bounded exponential backoff + jitter."""
    last_error: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except retryable_exceptions as exc:
            last_error = exc
            if attempt == max_attempts:
                break
            delay = base_delay_seconds * (2 ** (attempt - 1)) + random.uniform(0.0, 0.25)
            logger.warning(
                "Transient error in %s (attempt %d/%d): %s. Retrying in %.2fs",
                operation_name,
                attempt,
                max_attempts,
                type(exc).__name__,
                delay,
            )
            time.sleep(delay)

    assert last_error is not None
    raise last_error
