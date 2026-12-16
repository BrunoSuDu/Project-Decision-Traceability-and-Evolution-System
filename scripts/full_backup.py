"""Full PostgreSQL backup and restore for the integrated A+B+C Compose runtime (OF-21, C-OF-02).

Uses only the Python standard library and runs pg_dump/pg_restore/psql inside the Compose
`db` container so every review table, runtime task table and sequence is backed up as one
consistent snapshot.

Usage:
    python scripts/full_backup.py backup --out .local/backups
    python scripts/full_backup.py restore --in .local/backups/<file>.dump

This script uses the current Compose configuration (.env and COMPOSE_* environment
variables). Always keep backups outside Git: they contain full repository diffs and review
records. Back up `.env` and the source Git repository separately.
"""

import argparse
import hashlib
import json
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

MANIFEST_FORMAT = "iacd-pg-full-v1"
BLOCKING_SERVICES = ("web", "worker", "metrics")
SAFE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,62}$")
VERIFY_DB_PREFIX = "iacd_verify_"
HASH_CHUNK = 1024 * 1024


class BackupError(RuntimeError):
    """Raised when a backup, verification or restore safety check fails."""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path):
    """Return (hex_sha256, size_bytes) for a binary file."""
    digest = hashlib.sha256()
    size = 0
    with Path(path).open("rb") as handle:
        while True:
            chunk = handle.read(HASH_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def manifest_path_for(dump_path):
    dump_path = Path(dump_path)
    return dump_path.with_name(dump_path.name + ".json")


def quote_ident(name):
    return '"' + name.replace('"', '""') + '"'


def quote_literal(value):
    return "'" + value.replace("'", "''") + "'"


def _validate_ident(value, label):
    if not isinstance(value, str) or not SAFE_IDENT.fullmatch(value):
        raise BackupError(f"Unsafe or missing {label}: {value!r}")
    return value


def _env_value(env_section, key, default):
    if isinstance(env_section, dict):
        val = env_section.get(key)
        return val if val else default
    if isinstance(env_section, list):
        prefix = key + "="
        for item in env_section:
            if isinstance(item, str) and item.startswith(prefix):
                return item[len(prefix):] or default
    return default


def parse_compose_target(config_json):
    """Extract (project_name, db_user, db_name) from `docker compose config --format json`."""
    try:
        data = json.loads(config_json)
    except ValueError as exc:
        raise BackupError("Could not parse `docker compose config --format json` output.") from exc
    project = data.get("name")
    if not isinstance(project, str) or not project.strip():
        raise BackupError("Compose configuration does not define a project name.")
    db_service = (data.get("services") or {}).get("db")
    if not isinstance(db_service, dict):
        raise BackupError("Compose configuration has no `db` service.")
    env_section = db_service.get("environment")
    db_user = _validate_ident(_env_value(env_section, "POSTGRES_USER", "decision_review"), "POSTGRES_USER")
    db_name = _validate_ident(_env_value(env_section, "POSTGRES_DB", "decision_review"), "POSTGRES_DB")
    return project.strip(), db_user, db_name


def parse_table_counts(raw_output):
    counts = {}
    for line in raw_output.splitlines():
        line = line.strip()
        if not line:
            continue
        if "\t" not in line:
            raise BackupError(f"Unexpected table-count line from PostgreSQL: {line!r}")
        name, raw_count = line.split("\t", 1)
        counts[name] = int(raw_count)
    return counts


def validate_manifest(manifest, dump_path):
    """Verify manifest format and confirm dump_path matches its size and SHA-256."""
    if not isinstance(manifest, dict):
        raise BackupError("Backup manifest must be a JSON object.")
    if manifest.get("format") != MANIFEST_FORMAT:
        raise BackupError(f"Unsupported backup manifest format: {manifest.get('format')!r}")
    required = {"format", "created_at", "compose_project", "database", "postgres_version",
                "schema_versions", "tables", "file", "size_bytes", "sha256"}
    missing = sorted(required - set(manifest))
    if missing:
        raise BackupError(f"Backup manifest is missing required field(s): {', '.join(missing)}")
    if not isinstance(manifest["tables"], dict) or not all(
        isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0
        for k, v in manifest["tables"].items()
    ):
        raise BackupError("Backup manifest `tables` field is invalid.")
    if not isinstance(manifest["schema_versions"], dict):
        raise BackupError("Backup manifest `schema_versions` field is invalid.")
    actual_sha, actual_size = sha256_file(dump_path)
    if actual_size != manifest["size_bytes"] or actual_sha != manifest["sha256"]:
        raise BackupError(
            f"Backup checksum verification failed for {Path(dump_path).name}: "
            f"expected sha256={manifest['sha256']} ({manifest['size_bytes']} bytes), "
            f"got sha256={actual_sha} ({actual_size} bytes)."
        )
    return actual_sha, actual_size


def compare_table_counts(expected, actual):
    """Raise BackupError if restored tables or row counts differ from the manifest."""
    if expected != actual:
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        diff = {k: (expected[k], actual[k]) for k in sorted(set(expected) & set(actual)) if expected[k] != actual[k]}
        parts = []
        if missing:
            parts.append(f"missing tables={missing}")
        if extra:
            parts.append(f"extra tables={extra}")
        if diff:
            parts.append(f"row mismatches={diff}")
        raise BackupError("Restored database does not match backup manifest: " + "; ".join(parts))


class ComposeRunner:
    """Thin wrapper over `docker compose` CLI calls so tests can substitute it."""

    def compose_config_json(self):
        res = subprocess.run(["docker", "compose", "config", "--format", "json"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        if res.returncode != 0:
            raise BackupError(f"`docker compose config` failed: {res.stderr.strip()}")
        return res.stdout

    def running_services(self):
        res = subprocess.run(["docker", "compose", "ps", "--status", "running", "--services"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        if res.returncode != 0:
            raise BackupError(f"`docker compose ps` failed: {res.stderr.strip()}")
        return {line.strip() for line in res.stdout.splitlines() if line.strip()}

    def psql(self, user, database, sql):
        res = subprocess.run(
            ["docker", "compose", "exec", "-T", "db", "psql", "-U", user, "-d", database,
             "-tA", "-v", "ON_ERROR_STOP=1"],
            input=sql, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        if res.returncode != 0:
            raise BackupError(f"psql on database '{database}' failed: {res.stderr.strip()}")
        return res.stdout

    def pg_dump_to_file(self, user, database, destination):
        # Exclusive binary create prevents accidentally overwriting an existing backup.
        try:
            handle = Path(destination).open("xb")
        except FileExistsError as exc:
            raise BackupError(f"Refusing to overwrite existing backup file: {destination}") from exc
        with handle:
            res = subprocess.run(
                ["docker", "compose", "exec", "-T", "db", "pg_dump", "-U", user, "-d", database,
                 "--format=custom", "--no-owner"],
                stdout=handle, stderr=subprocess.PIPE, check=False,
            )
        if res.returncode != 0:
            detail = (res.stderr or b"").decode("utf-8", "replace").strip()
            raise BackupError(f"pg_dump failed: {detail}")

    def pg_restore_from_file(self, user, database, source):
        with Path(source).open("rb") as handle:
            res = subprocess.run(
                ["docker", "compose", "exec", "-T", "db", "pg_restore", "-U", user, "-d", database,
                 "--exit-on-error", "--single-transaction", "--no-owner"],
                stdin=handle, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
            )
        if res.returncode != 0:
            detail = (res.stderr or b"").decode("utf-8", "replace").strip()
            raise BackupError(f"pg_restore into '{database}' failed: {detail}")


def inspect_database(runner, user, database):
    """Return (postgres_version, tables_dict, schema_versions_dict) for `database`."""
    pg_version = runner.psql(user, database, "SHOW server_version;").strip()
    raw_tables = runner.psql(
        user, database,
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename;",
    )
    table_names = [line.strip() for line in raw_tables.splitlines() if line.strip()]
    tables = {}
    if table_names:
        count_sql = "\n".join(
            f"SELECT {quote_literal(name)} || E'\\t' || count(*) FROM public.{quote_ident(name)};"
            for name in table_names
        )
        tables = parse_table_counts(runner.psql(user, database, count_sql))

    review_ver = None
    runtime_ver = None
    if "schema_version" in tables:
        raw = runner.psql(user, database, "SELECT version FROM public.schema_version WHERE id = 1;").strip()
        review_ver = int(raw) if raw else None
    if "runtime_schema_version" in tables:
        raw = runner.psql(user, database, "SELECT version FROM public.runtime_schema_version WHERE id = 1;").strip()
        runtime_ver = int(raw) if raw else None

    return pg_version, tables, {
        "review_schema_version": review_ver,
        "runtime_schema_version": runtime_ver,
    }


def _drop_verify_db(runner, user, verify_db):
    if not verify_db.startswith(VERIFY_DB_PREFIX) or not SAFE_IDENT.fullmatch(verify_db):
        raise BackupError(f"Refusing to drop non-verification database: {verify_db!r}")
    runner.psql(user, "postgres", f"DROP DATABASE IF EXISTS {quote_ident(verify_db)} WITH (FORCE);")


def run_backup(out_dir, filename=None, runner=None, out_stream=None):
    runner = runner or ComposeRunner()
    out_stream = out_stream or sys.stdout
    project, db_user, db_name = parse_compose_target(runner.compose_config_json())
    print(f"Compose project: {project}", file=out_stream)
    print(f"Database:        {db_name}", file=out_stream)

    running = runner.running_services()
    if "db" not in running:
        raise BackupError("The Compose `db` service is not running. Start `db` before backing up.")

    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    if filename is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        safe_project = re.sub(r"[^A-Za-z0-9_.-]+", "-", project)
        filename = f"{safe_project}-{db_name}-{stamp}.dump"
    dump_path = (folder / filename).resolve()
    manifest_path = manifest_path_for(dump_path)
    if dump_path.exists():
        raise BackupError(f"Refusing to overwrite existing backup file: {dump_path}")
    if manifest_path.exists():
        raise BackupError(f"Refusing to overwrite existing manifest file: {manifest_path}")

    verify_db = f"{VERIFY_DB_PREFIX}{secrets.token_hex(6)}"
    verify_db_created = False
    try:
        # Both dump_path and manifest_path were verified absent above, so any file present
        # on failure was created by this call and must be removed.
        runner.pg_dump_to_file(db_user, db_name, dump_path)
        sha256, size_bytes = sha256_file(dump_path)

        # Immediately verify by restoring into a disposable temporary database on the same server.
        runner.psql(db_user, "postgres", f"CREATE DATABASE {quote_ident(verify_db)};")
        verify_db_created = True
        runner.pg_restore_from_file(db_user, verify_db, dump_path)
        pg_version, tables, schema_versions = inspect_database(runner, db_user, verify_db)

        manifest = {
            "format": MANIFEST_FORMAT,
            "created_at": utc_now(),
            "compose_project": project,
            "database": db_name,
            "postgres_version": pg_version,
            "schema_versions": schema_versions,
            "tables": tables,
            "file": dump_path.name,
            "size_bytes": size_bytes,
            "sha256": sha256,
        }
        with manifest_path.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, indent=2, sort_keys=True)
            handle.write("\n")
    except BaseException:
        if dump_path.exists():
            try:
                dump_path.unlink()
            except OSError:
                pass
        if manifest_path.exists():
            try:
                manifest_path.unlink()
            except OSError:
                pass
        raise
    finally:
        if verify_db_created:
            try:
                _drop_verify_db(runner, db_user, verify_db)
            except Exception as drop_exc:
                print(f"Warning: failed to drop temporary verification database {verify_db}: {drop_exc}",
                      file=sys.stderr)

    print(f"Backup verified: {dump_path} ({size_bytes} bytes, sha256={sha256[:16]}...)", file=out_stream)
    print(f"Manifest:        {manifest_path}", file=out_stream)
    print(f"Tables verified: {len(tables)} ({sum(tables.values())} total rows)", file=out_stream)
    return manifest


def run_restore(in_file, manifest_file=None, runner=None, out_stream=None):
    runner = runner or ComposeRunner()
    out_stream = out_stream or sys.stdout
    dump_path = Path(in_file).resolve()
    if not dump_path.is_file():
        raise BackupError(f"Backup file not found: {dump_path}")
    manifest_path = Path(manifest_file).resolve() if manifest_file else manifest_path_for(dump_path)
    if not manifest_path.is_file():
        raise BackupError(f"Backup manifest not found: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BackupError(f"Backup manifest is not valid JSON: {manifest_path}") from exc

    # 1. Verify SHA-256 and size before touching Compose or the database.
    sha256, size_bytes = validate_manifest(manifest, dump_path)

    # 2. Identify target Compose project and database.
    project, db_user, db_name = parse_compose_target(runner.compose_config_json())
    print(f"Compose project: {project}", file=out_stream)
    print(f"Database:        {db_name}", file=out_stream)

    # 3. Refuse if web, worker or metrics are running (or db is not running).
    running = runner.running_services()
    active_blockers = sorted(running.intersection(BLOCKING_SERVICES))
    if active_blockers:
        raise BackupError(
            f"Refusing restore while {', '.join(active_blockers)} is running. "
            "Stop application services and start only `db` (`docker compose up -d --wait db`), "
            "because web and worker create tables on startup."
        )
    if "db" not in running:
        raise BackupError("The Compose `db` service is not running. Start only `db` first (`docker compose up -d --wait db`).")

    # 4. Refuse if target database public schema already contains any tables (no force overwrite).
    raw_existing = runner.psql(
        db_user, db_name,
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename;",
    )
    existing_tables = [line.strip() for line in raw_existing.splitlines() if line.strip()]
    if existing_tables:
        raise BackupError(
            f"Refusing restore: target database '{db_name}' already contains {len(existing_tables)} table(s) "
            f"in schema public ({', '.join(existing_tables[:5])}{'...' if len(existing_tables) > 5 else ''}). "
            "Restore into an empty database only."
        )

    # 5. Restore in a single transaction with --exit-on-error --no-owner.
    runner.pg_restore_from_file(db_user, db_name, dump_path)

    # 6. Verify every table's row count and schema versions against the manifest.
    pg_version, actual_tables, actual_schemas = inspect_database(runner, db_user, db_name)
    compare_table_counts(manifest["tables"], actual_tables)
    if actual_schemas != manifest["schema_versions"]:
        raise BackupError(
            f"Restored schema versions {actual_schemas} do not match manifest {manifest['schema_versions']}."
        )

    summary = {
        "restored": True,
        "compose_project": project,
        "database": db_name,
        "postgres_version": pg_version,
        "schema_versions": actual_schemas,
        "tables": actual_tables,
        "file": dump_path.name,
        "size_bytes": size_bytes,
        "sha256": sha256,
    }
    print(f"Restore verified: {len(actual_tables)} tables ({sum(actual_tables.values())} total rows)", file=out_stream)
    print("Next step: start web and worker with matching SOURCE_* and model settings.", file=out_stream)
    return summary


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_bak = sub.add_parser("backup", help="Dump and verify the whole PostgreSQL database")
    p_bak.add_argument("--out", default=".local/backups", help="Output folder (default: .local/backups)")
    p_bak.add_argument("--name", default=None, help="Optional backup filename inside --out (refuses overwrite)")

    p_res = sub.add_parser("restore", help="Restore a verified dump into an empty PostgreSQL database")
    p_res.add_argument("--in", dest="in_file", required=True, help="Path to the .dump backup file")
    p_res.add_argument("--manifest", default=None, help="Optional path to the .json manifest (default: <in>.json)")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "backup":
            run_backup(args.out, filename=args.name)
        else:
            run_restore(args.in_file, manifest_file=args.manifest)
        return 0
    except BackupError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
