"""Structured logging configuration with timestamps."""
from __future__ import annotations
import sys
import logging
import structlog
from typing import TextIO


def configure_logging(
    level: str = "INFO",
    stream: TextIO = sys.stdout,
    json_output: bool = False,
    colors: bool = True
) -> structlog.BoundLogger:
    """Configure structlog with timestamps and colored console output.
    
    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)
        stream: Output stream (stdout/stderr)
        json_output: If True, output JSON format (good for production)
        colors: Enable colored output (ignored if json_output=True)
    
    Returns:
        Configured structlog logger
    """
    shared_processors: list = [
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S.%f", utc=False),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]
    
    if json_output:
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(
            colors=colors,
            exception_formatter=structlog.dev.plain_traceback,
        )
    
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Configure stdlib logging
    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=shared_processors,
    )
    
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper()))
    
    # Silence noisy third-party loggers
    for name in ("urllib3", "asyncio", "websockets"):
        logging.getLogger(name).setLevel(logging.WARNING)
    
    return structlog.get_logger()


def get_logger(name: str | None = None) -> structlog.BoundLogger:
    """Get a logger instance bound to the given name."""
    return structlog.get_logger(name)


# Module-level logger for convenience
log = get_logger("mano")
