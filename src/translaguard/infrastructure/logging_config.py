"""Structured application logging configuration."""

import logging
import sys

import structlog


def configure_structured_logging(log_level: str) -> None:
    """Emit JSON logs to stdout at the configured level."""

    numeric_level = getattr(logging, log_level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )
