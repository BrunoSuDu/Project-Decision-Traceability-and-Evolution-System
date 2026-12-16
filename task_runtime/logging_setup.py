"""Structured task-linked diagnostic logging (TN-09 / SC-09, stdlib only).

Supports ``text`` (human-readable layout with a ``key=value`` context suffix) and
``json`` (one JSON object per line). Context fields propagate automatically via
``contextvars`` plus a ``logging.Filter`` attached to the handler and runtime
loggers, so lines emitted by member A's or B's modules while a task runs also
carry ``task_id`` and ``attempt``.
"""

import json
import logging
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

try:
    from sqlalchemy.exc import StatementError as _StatementError
except ImportError:  # pragma: no cover - sqlalchemy is installed in the runtime environment
    _StatementError = None

LOG_FORMATS = ("json", "text")
LOG_LEVELS = ("CRITICAL", "DEBUG", "ERROR", "INFO", "WARNING")

# Ordered structured fields emitted when present (absent/None values are omitted).
STRUCTURED_FIELDS = (
    "task_id",
    "attempt",
    "worker_id",
    "config_reference",
    "request_id",
    "stage",
    "unit_id",
    "unit_position",
    "step",
    "trigger",
    "head_revision",
    "target_revision",
    "units",
    "commits",
    "commits_read",
    "commits_reused",
    "reused",
    "candidate_count",
    "requested_model",
    "actual_model",
    "duration_ms",
    "outcome",
    "error_code",
    "error_type",
    "recovered_count",
    "document_path",
    "document_revision",
    "chunk_count",
    "reason",
)

# Fields mirrored to the background heartbeat thread while a model call runs.
HEARTBEAT_CONTEXT_FIELDS = (
    "worker_id",
    "config_reference",
    "task_id",
    "attempt",
    "stage",
    "unit_id",
    "unit_position",
    "step",
)

_CONTEXT: ContextVar[dict[str, object]] = ContextVar("task_runtime_log_context", default={})


def validate_log_format(value):
    normalized = str(value).strip().lower() if value is not None else ""
    if normalized not in LOG_FORMATS:
        raise RuntimeError(f"LOG_FORMAT must be one of {list(LOG_FORMATS)}")
    return normalized


def validate_log_level(value):
    normalized = str(value).strip().upper() if value is not None else ""
    if normalized not in LOG_LEVELS:
        raise RuntimeError(f"LOG_LEVEL must be one of {list(LOG_LEVELS)}")
    return normalized


def current_log_context():
    """Return a shallow copy of the current task/request logging context."""
    return dict(_CONTEXT.get())


@contextmanager
def log_context(**fields):
    """Bind context fields for the duration of a block and restore prior values on exit."""
    updated = dict(_CONTEXT.get())
    for key, value in fields.items():
        if value is None:
            updated.pop(key, None)
        else:
            updated[key] = value
    token = _CONTEXT.set(updated)
    try:
        yield
    finally:
        _CONTEXT.reset(token)


def clear_log_context():
    """Clear all context fields in the current execution context."""
    _CONTEXT.set({})


class ContextFilter(logging.Filter):
    """Attach active contextvars fields to every log record passing through."""

    def filter(self, record):
        ctx = _CONTEXT.get()
        for key, value in ctx.items():
            if getattr(record, key, None) is None and value is not None:
                setattr(record, key, value)
        return True


def _utc_timestamp(created):
    return datetime.fromtimestamp(created, tz=timezone.utc).isoformat(timespec="milliseconds")


def _default_event(record):
    explicit = getattr(record, "event", None)
    if explicit:
        return explicit
    if record.name == "uvicorn.access":
        return "http_access"
    return "log"


def _record_fields(record):
    """Extract present structured fields from a record in canonical order."""
    fields = {}
    ctx = _CONTEXT.get()
    for key in STRUCTURED_FIELDS:
        value = getattr(record, key, None)
        if value is None:
            value = ctx.get(key)
        if value is not None:
            fields[key] = value
    return fields


def _hide_sqlalchemy_params(exc):
    """Temporarily hide SQLAlchemy StatementError bound parameters across an exception chain.

    Defense in depth inside task_runtime's formatter: review_app/database.py:make_engine
    currently creates engines without hide_parameters=True (OF-33).
    """
    if _StatementError is None or exc is None:
        return []
    saved = []
    seen = set()
    stack = [exc]
    while stack:
        current = stack.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, _StatementError) and not current.hide_parameters:
            saved.append((current, current.hide_parameters))
            current.hide_parameters = True
        stack.append(getattr(current, "__cause__", None))
        stack.append(getattr(current, "__context__", None))
    return saved


class _SafeExceptionMixin:
    def formatException(self, ei):
        saved = _hide_sqlalchemy_params(ei[1] if ei else None)
        try:
            return super().formatException(ei)
        finally:
            for err, original in saved:
                err.hide_parameters = original


class JsonFormatter(_SafeExceptionMixin, logging.Formatter):
    """Emit exactly one JSON object per log line with absent fields omitted."""

    def format(self, record):
        payload = {
            "ts": _utc_timestamp(record.created),
            "level": record.levelname,
            "logger": record.name,
            "event": _default_event(record),
            "message": record.getMessage(),
        }
        payload.update(_record_fields(record))
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        elif record.exc_text:
            payload["exc"] = record.exc_text
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _format_text_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if not text or any(ch.isspace() or ch in '"=' for ch in text):
        return json.dumps(text, ensure_ascii=False)
    return text


class TextFormatter(_SafeExceptionMixin, logging.Formatter):
    """Human-readable log layout with a key=value context suffix."""

    def format(self, record):
        ts = _utc_timestamp(record.created)
        message = record.getMessage()
        pairs = [("event", _default_event(record))]
        pairs.extend(_record_fields(record).items())
        suffix = " ".join(f"{key}={_format_text_value(value)}" for key, value in pairs)
        line = f"{ts} {record.levelname} {record.name}: {message} {suffix}"
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        elif record.exc_text:
            line = f"{line}\n{record.exc_text}"
        return line


def make_formatter(log_format="text"):
    fmt = validate_log_format(log_format)
    return JsonFormatter() if fmt == "json" else TextFormatter()


def attach_context_filter(logger_or_handler):
    if not any(isinstance(flt, ContextFilter) for flt in logger_or_handler.filters):
        logger_or_handler.addFilter(ContextFilter())


def configure_logging(log_format="text", log_level="INFO", stream=None):
    """Configure root and uvicorn loggers to use the selected structured formatter."""
    fmt = validate_log_format(log_format)
    level_name = validate_log_level(log_level)
    level = getattr(logging, level_name)

    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.setFormatter(make_formatter(fmt))
    attach_context_filter(handler)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.setLevel(logging.NOTSET)
        uvicorn_logger.propagate = True

    for name in ("task_runtime", "task_runtime.worker", "task_runtime.service"):
        attach_context_filter(logging.getLogger(name))

    return handler


class RequestLogContextMiddleware:
    """ASGI middleware that binds B's request.state.request_id into logging contextvars."""

    def __init__(self, app, config_reference=None):
        self.app = app
        self.config_reference = config_reference

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        request_id = (scope.get("state") or {}).get("request_id")
        with log_context(request_id=request_id, config_reference=self.config_reference):
            await self.app(scope, receive, send)
