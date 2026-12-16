"""External runtime configuration (C-01, NFR-06). No secret is ever part of a digest or log."""

import os
import re
from dataclasses import dataclass

from review_app.identity import canonical_digest

from .logging_setup import validate_log_format, validate_log_level

PROVIDERS = {"ollama", "scripted"}
REFERENCE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")
MAX_SOURCE_DOCUMENTS = 20


def validate_documents(values):
    """Validate and sort explicitly selected repository-relative document paths."""
    if isinstance(values, str):
        raise RuntimeError("SOURCE_DOCUMENTS must be a sequence of relative paths, not a string")
    cleaned = []
    seen = set()
    for raw in values:
        if not isinstance(raw, str):
            raise RuntimeError("SOURCE_DOCUMENTS entries must be strings")
        path = raw.strip()
        if not path:
            continue
        if "\\" in path:
            raise RuntimeError(f"SOURCE_DOCUMENTS path must use '/' rather than backslashes: {path}")
        if path.startswith(":"):
            raise RuntimeError(f"SOURCE_DOCUMENTS path cannot start with ':': {path}")
        if DRIVE_PREFIX.match(path):
            raise RuntimeError(f"SOURCE_DOCUMENTS path cannot include a drive letter: {path}")
        if path.startswith("/") or os.path.isabs(path):
            raise RuntimeError(f"SOURCE_DOCUMENTS path must be relative to the repository root: {path}")
        if any(ch in path for ch in "*?["):
            raise RuntimeError(f"SOURCE_DOCUMENTS does not allow wildcards (*, ?, [): {path}")
        if any(ch in path for ch in "\x00\r\n"):
            raise RuntimeError(f"SOURCE_DOCUMENTS path contains invalid control characters: {path!r}")
        segments = path.split("/")
        if any(seg in ("", ".", "..") for seg in segments):
            raise RuntimeError(
                f"SOURCE_DOCUMENTS path must be a normalized relative path without '..', '.' or empty segments: {path}"
            )
        if path in seen:
            raise RuntimeError(f"SOURCE_DOCUMENTS contains duplicate path: {path}")
        seen.add(path)
        cleaned.append(path)
    if len(cleaned) > MAX_SOURCE_DOCUMENTS:
        raise RuntimeError(f"SOURCE_DOCUMENTS allows at most {MAX_SOURCE_DOCUMENTS} paths (got {len(cleaned)})")
    return tuple(sorted(cleaned))


def parse_documents(raw):
    """Parse a comma-separated SOURCE_DOCUMENTS environment value."""
    if not raw:
        return ()
    return validate_documents(part for part in raw.split(",") if part.strip())


def _env(name, default=None):
    value = os.environ.get(name, "").strip()
    return value or default


def _int(name, default, minimum=0):
    raw = _env(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value < minimum:
        raise RuntimeError(f"{name} must be at least {minimum}")
    return value


@dataclass(frozen=True)
class RuntimeConfig:
    database_url: str
    config_reference: str
    repo_path: str
    repo_id: str
    branch: str
    github_repo: str | None = None
    expected_head: str | None = None
    max_diff_lines: int = 200
    poll_interval: int = 0
    idle_sleep: float = 2.0
    provider: str = "scripted"
    model: str = "qwen3.5:4b-q4_K_M"
    ollama_url: str = "http://ollama:11434"
    timeout: int = 120
    keep_alive: str = "30m"
    num_ctx: int = 8192
    scripted_delay: float = 0.0
    worker_id: str = "worker-1"
    heartbeat_path: str | None = None
    heartbeat_interval: float = 15.0  # seconds between heartbeat writes, also during long model calls
    log_format: str = "text"
    log_level: str = "INFO"
    documents: tuple[str, ...] = ()

    def __post_init__(self):
        if not REFERENCE.fullmatch(self.config_reference):
            raise RuntimeError("SOURCE_CONFIG_ID must use 1-128 letters, digits or _.:-")
        if self.provider not in PROVIDERS:
            raise RuntimeError(f"ANALYZER_PROVIDER must be one of {sorted(PROVIDERS)}")
        if not self.heartbeat_interval > 0:
            raise RuntimeError("WORKER_HEARTBEAT_SECONDS must be positive")
        if not isinstance(self.keep_alive, str) or not self.keep_alive.strip() or any(ch.isspace() for ch in self.keep_alive):
            raise RuntimeError("ANALYZER_KEEP_ALIVE must be a non-empty duration without whitespace (for example 30m or 0)")
        object.__setattr__(self, "log_format", validate_log_format(self.log_format))
        object.__setattr__(self, "log_level", validate_log_level(self.log_level))
        object.__setattr__(self, "documents", validate_documents(self.documents))

    @classmethod
    def from_env(cls):
        url = _env("DATABASE_URL")
        if not url:
            raise RuntimeError("Set DATABASE_URL (see .env.example)")
        repo_path = _env("SOURCE_REPO_PATH", "/repo")
        return cls(
            database_url=url,
            config_reference=_env("SOURCE_CONFIG_ID", "demo-source"),
            repo_path=repo_path,
            repo_id=_env("SOURCE_REPO_ID", os.path.basename(os.path.normpath(repo_path)) or "source"),
            branch=_env("SOURCE_BRANCH", "main"),
            github_repo=_env("SOURCE_GITHUB_REPO"),
            expected_head=_env("SOURCE_EXPECTED_HEAD"),
            max_diff_lines=_int("MAX_DIFF_LINES", 200, 1),
            poll_interval=_int("POLL_INTERVAL_SECONDS", 0),
            idle_sleep=float(_env("WORKER_IDLE_SECONDS", "2")),
            provider=_env("ANALYZER_PROVIDER", "scripted"),
            model=_env("ANALYZER_MODEL", "qwen3.5:4b-q4_K_M"),
            ollama_url=_env("ANALYZER_OLLAMA_URL", "http://ollama:11434"),
            timeout=_int("ANALYZER_TIMEOUT", 120, 1),
            keep_alive=_env("ANALYZER_KEEP_ALIVE", "30m"),
            num_ctx=_int("ANALYZER_NUM_CTX", 8192, 512),
            scripted_delay=float(_env("ANALYZER_SCRIPTED_DELAY", "0")),
            worker_id=_env("WORKER_ID", "worker-1"),
            heartbeat_path=_env("WORKER_HEARTBEAT_PATH"),
            heartbeat_interval=_int("WORKER_HEARTBEAT_SECONDS", 15, 1),
            log_format=_env("LOG_FORMAT", "text"),
            log_level=_env("LOG_LEVEL", "INFO"),
            documents=parse_documents(_env("SOURCE_DOCUMENTS")),
        )

    @property
    def synthetic(self):
        """The scripted provider never calls a model, so everything it produces is labelled synthetic."""
        return self.provider == "scripted"

    def requested(self):
        """Stable, non-secret settings that define what a task analyses (no URL, password or time).

        Operational guards (timeout, keep_alive, heartbeat_interval, log settings) stay outside
        requested() and config_digest because they control execution reliability, never the
        accepted output of a completed analysis.
        """
        settings = {"repo_id": self.repo_id, "branch": self.branch, "github_repo": self.github_repo,
                    "max_diff_lines": self.max_diff_lines, "provider": self.provider,
                    "synthetic": self.synthetic}
        if self.provider == "ollama":
            settings.update({"model": self.model, "num_ctx": self.num_ctx})
        if self.documents:
            settings["documents"] = list(self.documents)
        return settings

    @property
    def config_digest(self):
        return canonical_digest({"algorithm": "c-runtime-config-v1", "configuration": self.requested()})

    def describe(self):
        """Safe summary for logs and the startup banner."""
        return {"config_reference": self.config_reference, **self.requested(),
                "poll_interval_seconds": self.poll_interval, "worker_id": self.worker_id,
                "log_format": self.log_format, "log_level": self.log_level,
                "database": self.database_url.split(":", 1)[0]}
