"""Unit tests for full PostgreSQL backup/restore safety checks, hashing and manifests (W4; OF-21, C-OF-02)."""

import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts import full_backup as fb


class FakeRunner:
    """In-memory substitute for ComposeRunner to verify safety rules without Docker."""

    def __init__(self, project="iacd-gaps", running=None, existing_tables=None,
                 verify_tables=None, restored_tables=None, fail_dump=False, fail_restore=False):
        self.project = project
        self.running = set(running if running is not None else {"db"})
        self.existing_tables = list(existing_tables or [])
        self.verify_tables = dict(verify_tables if verify_tables is not None else {
            "schema_version": 1, "runtime_schema_version": 1, "candidates": 3, "tasks": 2,
        })
        self.restored_tables = dict(restored_tables if restored_tables is not None else self.verify_tables)
        self.fail_dump = fail_dump
        self.fail_restore = fail_restore
        self.sql_log = []
        self.restores = []
        self.dumps = []
        self.created_dbs = set()
        self.dropped_dbs = set()

    def compose_config_json(self):
        return json.dumps({
            "name": self.project,
            "services": {
                "db": {
                    "environment": {
                        "POSTGRES_USER": "decision_review",
                        "POSTGRES_DB": "decision_review",
                        "POSTGRES_PASSWORD": "SUPER_SECRET_PASSWORD_123",
                    }
                }
            },
        })

    def running_services(self):
        return set(self.running)

    def psql(self, user, database, sql):
        self.sql_log.append((user, database, sql))
        if sql.startswith("CREATE DATABASE "):
            name = sql.split('"')[1]
            self.created_dbs.add(name)
            return ""
        if sql.startswith("DROP DATABASE "):
            name = sql.split('"')[1]
            self.dropped_dbs.add(name)
            return ""
        if sql == "SHOW server_version;":
            return "17.4 (Debian 17.4-1.pgdg120+2)\n"
        if "FROM pg_tables" in sql:
            if database.startswith(fb.VERIFY_DB_PREFIX):
                names = sorted(self.verify_tables)
            elif self.restores:
                names = sorted(self.restored_tables)
            else:
                names = sorted(self.existing_tables)
            return "\n".join(names) + ("\n" if names else "")
        if "FROM public.schema_version" in sql:
            return "2\n"
        if "FROM public.runtime_schema_version" in sql:
            return "1\n"
        if "|| E'\\t' || count(*)" in sql:
            source = self.verify_tables if database.startswith(fb.VERIFY_DB_PREFIX) else self.restored_tables
            return "\n".join(f"{name}\t{source[name]}" for name in sorted(source)) + "\n"
        raise AssertionError(f"Unexpected SQL: {sql}")

    def pg_dump_to_file(self, user, database, destination):
        self.dumps.append((user, database, str(destination)))
        with Path(destination).open("xb") as handle:
            handle.write(b"PGDMP\x01\x0e\x00binary-backup-payload")
        if self.fail_dump:
            raise fb.BackupError("simulated pg_dump error")

    def pg_restore_from_file(self, user, database, source):
        self.restores.append((user, database, str(source)))
        if self.fail_restore:
            raise fb.BackupError("simulated pg_restore error")


class FullBackupUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="iacd-w4-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_backup_creates_verified_dump_manifest_without_secrets_and_drops_temp_db(self):
        runner = FakeRunner(project="iacd-gaps")
        buf = io.StringIO()
        manifest = fb.run_backup(self.tmp, filename="sample.dump", runner=runner, out_stream=buf)

        dump_path = self.tmp / "sample.dump"
        manifest_path = fb.manifest_path_for(dump_path)
        self.assertTrue(dump_path.is_file())
        self.assertTrue(manifest_path.is_file())
        self.assertEqual(manifest["compose_project"], "iacd-gaps")
        self.assertEqual(manifest["database"], "decision_review")
        self.assertEqual(manifest["schema_versions"], {"review_schema_version": 2, "runtime_schema_version": 1})
        self.assertEqual(manifest["tables"], runner.verify_tables)
        self.assertEqual(len(runner.created_dbs), 1)
        self.assertEqual(runner.created_dbs, runner.dropped_dbs)
        verify_db = next(iter(runner.created_dbs))
        self.assertTrue(verify_db.startswith(fb.VERIFY_DB_PREFIX))
        # Password must never appear in stdout or manifest.
        combined = buf.getvalue() + manifest_path.read_text(encoding="utf-8")
        self.assertNotIn("SUPER_SECRET_PASSWORD_123", combined)
        self.assertIn("iacd-gaps", buf.getvalue())
        self.assertIn("decision_review", buf.getvalue())

    def test_backup_refuses_overwrite_and_cleans_up_on_failure(self):
        runner = FakeRunner()
        fb.run_backup(self.tmp, filename="existing.dump", runner=runner, out_stream=io.StringIO())
        with self.assertRaises(fb.BackupError) as caught:
            fb.run_backup(self.tmp, filename="existing.dump", runner=runner, out_stream=io.StringIO())
        self.assertIn("overwrite", str(caught.exception))

        # Dump failure deletes the partial file.
        failing_dump = FakeRunner(fail_dump=True)
        with self.assertRaises(fb.BackupError):
            fb.run_backup(self.tmp, filename="partial.dump", runner=failing_dump, out_stream=io.StringIO())
        self.assertFalse((self.tmp / "partial.dump").exists())
        self.assertFalse((self.tmp / "partial.dump.json").exists())

        # Verification restore failure deletes the dump file AND still drops the temporary DB.
        failing_verify = FakeRunner(fail_restore=True)
        with self.assertRaises(fb.BackupError):
            fb.run_backup(self.tmp, filename="badverify.dump", runner=failing_verify, out_stream=io.StringIO())
        self.assertFalse((self.tmp / "badverify.dump").exists())
        self.assertFalse((self.tmp / "badverify.dump.json").exists())
        self.assertEqual(len(failing_verify.created_dbs), 1)
        self.assertEqual(failing_verify.created_dbs, failing_verify.dropped_dbs)

    def test_restore_rejects_corrupt_checksum_running_writers_nonempty_db_and_mismatched_counts(self):
        backup_runner = FakeRunner(project="iacd-gaps")
        fb.run_backup(self.tmp, filename="good.dump", runner=backup_runner, out_stream=io.StringIO())
        dump_path = self.tmp / "good.dump"

        # 1. Corrupt dump fails SHA-256 before calling pg_restore.
        corrupt_path = self.tmp / "corrupt.dump"
        shutil.copyfile(dump_path, corrupt_path)
        shutil.copyfile(fb.manifest_path_for(dump_path), fb.manifest_path_for(corrupt_path))
        with corrupt_path.open("r+b") as handle:
            handle.seek(0)
            handle.write(b"X")
        r_corrupt = FakeRunner(project="iacd-gaps-restore")
        with self.assertRaises(fb.BackupError) as caught:
            fb.run_restore(corrupt_path, runner=r_corrupt, out_stream=io.StringIO())
        self.assertIn("checksum", str(caught.exception).lower())
        self.assertEqual(r_corrupt.restores, [])

        # 2. Running web, worker or metrics blocks restore before touching DB.
        for service in ("web", "worker", "metrics"):
            with self.subTest(running_service=service):
                r_busy = FakeRunner(project="iacd-gaps-restore", running={"db", service})
                with self.assertRaises(fb.BackupError) as caught:
                    fb.run_restore(dump_path, runner=r_busy, out_stream=io.StringIO())
                self.assertIn(service, str(caught.exception))
                self.assertEqual(r_busy.restores, [])

        # 3. Target database already having tables is refused (no force option).
        r_nonempty = FakeRunner(project="iacd-gaps-restore", existing_tables=["tasks", "candidates"])
        with self.assertRaises(fb.BackupError) as caught:
            fb.run_restore(dump_path, runner=r_nonempty, out_stream=io.StringIO())
        self.assertIn("already contains", str(caught.exception))
        self.assertEqual(r_nonempty.restores, [])

        # 4. Parser has no --force option.
        from contextlib import redirect_stderr
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            fb.build_parser().parse_args(["restore", "--in", str(dump_path), "--force"])

        # 5. Row count mismatch after restore raises BackupError.
        r_mismatch = FakeRunner(project="iacd-gaps-restore", restored_tables={
            "schema_version": 1, "runtime_schema_version": 1, "candidates": 999, "tasks": 2,
        })
        with self.assertRaises(fb.BackupError) as caught:
            fb.run_restore(dump_path, runner=r_mismatch, out_stream=io.StringIO())
        self.assertIn("row mismatches", str(caught.exception))

        # 6. Clean restore into an empty target succeeds and verifies counts.
        r_ok = FakeRunner(project="iacd-gaps-restore")
        buf = io.StringIO()
        summary = fb.run_restore(dump_path, runner=r_ok, out_stream=buf)
        self.assertTrue(summary["restored"])
        self.assertEqual(len(r_ok.restores), 1)
        self.assertEqual(summary["tables"], backup_runner.verify_tables)
        self.assertIn("iacd-gaps-restore", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
