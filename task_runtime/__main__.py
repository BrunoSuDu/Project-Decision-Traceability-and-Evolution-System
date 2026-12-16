"""Entry points: python -m task_runtime {init-db,web,worker,poll,status,healthcheck}."""

import argparse
import json
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path

from review_app.database import make_engine

from .logging_setup import RequestLogContextMiddleware, configure_logging


def make_answerer(config):
    """A's approved-history answer provider, using the analyser's Ollama settings.

    The scripted provider calls no model, so it gets no answerer: Questions then reports the
    answer service as not connected instead of showing invented answers.
    """
    if config.provider != "ollama":
        return None
    from .pipeline_bridge import PIPELINE  # noqa: F401  (puts pipeline/ on sys.path)
    from answer_questions import make_ollama_answerer
    return make_ollama_answerer(config.model, config.ollama_url, config.timeout, config.num_ctx,
                                keep_alive=config.keep_alive)


def build_app(config=None):
    """B's Web/API composed with C's real TaskService (same database)."""
    from review_app.integrations import Services
    from review_app.web import Settings, create_app

    from .config import RuntimeConfig
    from .schema import initialize_runtime
    from .service import RuntimeTaskService

    config = config or RuntimeConfig.from_env()
    engine = make_engine(config.database_url)
    initialize_runtime(engine)
    services = Services(answerer=make_answerer(config), tasks=RuntimeTaskService(engine, config),
                        configuration_reference=config.config_reference)
    import os
    from starlette.middleware import Middleware

    settings = Settings(config.database_url, os.environ.get("REVIEWER_ID", "local-reviewer"),
                        os.environ.get("REVIEWER_NAME", "Local reviewer"))
    app = create_app(settings, services)
    # Run after review_app's local_boundary (which sets request.state.request_id) and before
    # ExceptionMiddleware/route handlers so task service and error logs carry request_id.
    app.user_middleware.append(Middleware(RequestLogContextMiddleware,
                                          config_reference=config.config_reference))
    app.middleware_stack = None
    return app


def main(argv=None):
    from .config import RuntimeConfig
    from .schema import initialize_runtime

    parser = argparse.ArgumentParser(description="C runtime: Web/API composition, worker and polling")
    parser.add_argument("command", choices=["init-db", "web", "worker", "poll", "status", "healthcheck"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--once", action="store_true", help="worker: process at most one task, then exit")
    parser.add_argument("--max-age", type=int, default=120, help="healthcheck: max heartbeat age in seconds")
    args = parser.parse_args(argv)
    try:
        config = RuntimeConfig.from_env()
        configure_logging(config.log_format, config.log_level)
    except RuntimeError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    if args.command == "healthcheck":
        try:
            stamp = Path(config.heartbeat_path).read_text(encoding="utf-8")
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(stamp)).total_seconds()
        except (OSError, TypeError, ValueError):
            return 1
        return 0 if age <= args.max_age else 1

    if args.command == "web":
        import uvicorn
        uvicorn.run(build_app(config), host=args.host, port=args.port,
                    log_config=None, log_level=config.log_level.lower())
        return 0

    engine = make_engine(config.database_url)
    try:
        outcome = initialize_runtime(engine)
        if args.command == "init-db":
            print(json.dumps({"runtime_schema": outcome, "configuration": config.describe()}))
            return 0
        from .worker import Worker
        if args.command == "status":
            from .service import RuntimeTaskService
            service = RuntimeTaskService(engine, config)
            from review_app.storage import Store
            with Store(engine).read_snapshot() as session:
                coverage = service.coverage(session)
            print(json.dumps({"tasks": service.list(10, None)["items"], "coverage": coverage}, indent=2))
            return 0
        worker = Worker(engine, config)
        if args.command == "poll":
            print(json.dumps({"poll": worker.poll_once()}))
            return 0
        if args.once:
            worker.recover()
            print(json.dumps({"result": worker.run_once()}))
            return 0

        def stop(_signum, _frame):
            # Only set a flag: logging here could re-enter a stream write the main thread is doing.
            # The worker finishes the current unit, then logs that it stopped.
            worker.stopping = True
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        worker.run_forever()
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
