"""Structured JSON logging with per-request correlation IDs."""
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import sys

from . import config

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON for container log aggregation."""

    _RESERVED = {
        "args", "asctime", "created", "exc_info", "exc_text", "filename",
        "funcName", "levelname", "levelno", "lineno", "module", "msecs",
        "message", "msg", "name", "pathname", "process", "processName",
        "relativeCreated", "stack_info", "thread", "threadName", "taskName",
    }

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": config.APP_NAME,
            "version": config.APP_VERSION,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in self._RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str | None = None) -> logging.Logger:
    """Configure root logger once with structured JSON output to stdout."""
    target_level = (level or config.LOG_LEVEL).upper()
    root = logging.getLogger()
    root.setLevel(target_level)

    # Avoid duplicating handlers on reload/test imports
    if not any(getattr(h, "_research_lens_handler", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonLogFormatter())
        handler._research_lens_handler = True  # type: ignore[attr-defined]
        root.handlers.clear()
        root.addHandler(handler)
    return logging.getLogger("research_lens")
