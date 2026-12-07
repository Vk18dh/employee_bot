"""Structured logging configuration with secret redaction."""

import logging
import re
import sys

_SECRET_PATTERN = re.compile(
    r"(AccountKey|SharedAccessSignature|api-key|Bearer)\s*[=:]\s*([^\s;\"']+)",
    re.IGNORECASE,
)


class SecretRedactingFilter(logging.Filter):
    """Filter that masks potential secrets or connection tokens in log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact sensitive key/token values from formatted log messages."""
        message = record.getMessage()
        redacted = _SECRET_PATTERN.sub(r"\1=***REDACTED***", message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging(log_level: str = "INFO") -> None:
    """Initialize root logger formatting once at application startup."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    if root_logger.handlers:
        for handler in root_logger.handlers:
            handler.setLevel(root_logger.level)
        return

    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(formatter)
    handler.addFilter(SecretRedactingFilter())
    root_logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a module-scoped logger with secret-redacting filter attached."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, SecretRedactingFilter) for f in logger.filters):
        logger.addFilter(SecretRedactingFilter())
    return logger
