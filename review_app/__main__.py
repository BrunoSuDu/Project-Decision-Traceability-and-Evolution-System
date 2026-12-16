"""Run with python -m review_app; demo explicitly uses an isolated local file."""

import argparse
import json
from pathlib import Path

import uvicorn

from .database import initialize, make_engine
from .backup import export_backup, restore_backup
from .demo import seed_demo
from .storage import Store
from .web import Settings, create_app


def main():
    parser = argparse.ArgumentParser(description="Decision Ledger human-review application")
    parser.add_argument("command", choices=["demo", "serve", "init-db", "seed-demo", "backup", "restore"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--output", help="New .json file for backup; never overwritten")
    parser.add_argument("--input", help="Trusted logical .json archive to restore into an empty target")
    parser.add_argument("--local-demo", action="store_true", help="Select the isolated SQLite demo for backup/restore/init-db")
    args = parser.parse_args()
    if args.local_demo and args.command not in {"backup", "restore", "init-db"}:
        parser.error("--local-demo applies only to backup, restore or init-db")
    if args.command == "backup" and not args.output or args.command == "restore" and not args.input:
        parser.error("backup requires --output; restore requires --input")
    if args.command == "demo" or args.local_demo:
        data_dir = Path(".local").resolve()
        data_dir.mkdir(exist_ok=True)
        settings = Settings("sqlite:///" + (data_dir / "review-demo.sqlite3").as_posix(),
                            reviewer_id="demo-reviewer", reviewer_name="Demo reviewer")
    else:
        settings = Settings.from_env()
    if args.command in {"demo", "init-db", "seed-demo", "backup", "restore"}:
        engine = make_engine(settings.database_url)
        try:
            initialize(engine)
            if args.command in {"demo", "seed-demo"}:
                result = seed_demo(Store(engine))
                print(json.dumps({"synthetic_demo_results": result}))
            elif args.command == "backup":
                print(json.dumps(export_backup(engine, args.output)))
            elif args.command == "restore":
                print(json.dumps(restore_backup(engine, args.input)))
        finally:
            engine.dispose()
    if args.command in {"demo", "serve"}:
        uvicorn.run(create_app(settings), host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
