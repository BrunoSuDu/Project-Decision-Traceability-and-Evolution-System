"""Build/run B's real Compose harness against isolated synthetic data.

Uses an already-running Docker engine. Never starts/stops Docker Desktop.
Requires Compose >= 2.24.4 (!override), test dependencies and installed Chrome.
Own project/volume, loopback random port, no real .env, no source ingestion/AI.
Owned test containers/network/volume are removed; build images/cache are retained.
"""

import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx
from playwright.sync_api import expect, sync_playwright

from review_app.storage import digest
from verify_review_browser import browser_executable


def main():
    project = "iacd-b-verify-" + uuid4().hex[:12]
    evidence = ROOT / ".local" / project
    evidence.mkdir(parents=True)
    envfile = evidence / "test.env"
    envfile.write_text("POSTGRES_PASSWORD=" + secrets.token_hex(32) +
                       "\nREVIEWER_ID=docker-verification\nREVIEWER_NAME=Docker verification reviewer\n", encoding="utf-8")
    override = evidence / "ports.yaml"
    override.write_text("services:\n  web:\n    ports: !override\n      - target: 8000\n        published: '0'\n        host_ip: 127.0.0.1\n        protocol: tcp\n", encoding="utf-8")
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"POSTGRES_PASSWORD", "REVIEWER_ID", "REVIEWER_NAME"} and not key.startswith("COMPOSE_")}
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    compose = ["docker", "compose", "--project-name", project, "--env-file", str(envfile),
               "-f", str(ROOT / "compose.review.yaml"), "-f", str(override)]
    summary = {"project": project, "synthetic": True, "started_at": datetime.now(timezone.utc).isoformat(),
               "base_revision": None, "passed": [], "cleanup_complete": False, "status": "running"}
    client = httpx.Client(timeout=15, trust_env=False)
    started = False
    cleanup_allowed = False
    failure = None

    def command(arguments, label, timeout=120, capture=False):
        path = evidence / (label + ".log")
        with path.open("wb") as output:
            result = subprocess.run(arguments, cwd=ROOT, env=environment, stdout=output,
                                    stderr=subprocess.STDOUT, timeout=timeout, **hidden)
        text = path.read_text(encoding="utf-8", errors="replace")
        if result.returncode:
            raise RuntimeError(f"{label} failed ({result.returncode}); inspect its local evidence log")
        return text.strip() if capture else None

    def run(arguments, label, timeout=120, capture=False):
        return command(compose + arguments, label, timeout, capture)

    def check(name):
        summary["passed"].append(name)
        print("PASS:", name, flush=True)

    def url():
        address = run(["port", "web", "8000"], "published-port", capture=True).splitlines()[-1]
        if not address.startswith("127.0.0.1:"):
            raise RuntimeError("QA must bind only to loopback")
        return "http://" + address

    def ready(base):
        for _ in range(80):
            try:
                response = client.get(base + "/health")
                if response.status_code == 200:
                    assert response.json()["data"]["storage_adapter"] == "postgresql"
                    return
            except httpx.HTTPError:
                pass
            time.sleep(.25)
        raise RuntimeError("Container Web/API did not become healthy")

    def get(base, path):
        response = client.get(base + path)
        assert response.status_code == 200, (path, response.status_code)
        return response.json()["data"]

    def review(base, candidate_id, action, changes=None):
        current = get(base, "/api/v1/candidates/" + candidate_id)
        content = copy.deepcopy(current["current_content"])
        content["reason"].pop("status")
        if changes:
            content.update(changes)
        body = {"expected_version": current["version"], "mutation_id": str(uuid4()), "action": action, "content": content}
        response = client.post(base + "/api/v1/candidates/" + candidate_id + "/reviews", json=body)
        assert response.status_code == 200, response.status_code
        return body, response.json()["data"]

    try:
        summary["base_revision"] = command(["git", "rev-parse", "HEAD"], "base-revision", capture=True)
        summary["engine"] = json.loads(command(["docker", "version", "--format", "{{json .Server}}"], "engine", capture=True))
        assert summary["engine"] is not None, "Start Docker Desktop manually before running this check"
        summary["compose_version"] = command(["docker", "compose", "version", "--short"], "compose-version", capture=True)
        for kind, arguments in [("containers", ["ps", "-a"]), ("volumes", ["volume", "ls"]), ("networks", ["network", "ls"])]:
            existing = command(["docker", *arguments, "--filter", "label=com.docker.compose.project=" + project, "--quiet"],
                               "collision-" + kind, capture=True)
            assert not existing, "Disposable project identity already exists"
        # Keep resolved credentials in process memory, never in an evidence log.
        configured = subprocess.run(compose + ["config", "--format", "json"], cwd=ROOT, env=environment,
                                    capture_output=True, timeout=60, **hidden)
        if configured.returncode:
            raise RuntimeError("Compose configuration validation failed")
        config = json.loads(configured.stdout)
        assert config["name"] == project
        assert config["volumes"]["review_postgres"]["name"] == project + "_review_postgres"
        assert not config["volumes"]["review_postgres"].get("external")
        assert not config["services"]["db"].get("ports")
        ports = config["services"]["web"]["ports"]
        assert len(ports) == 1 and ports[0]["host_ip"] == "127.0.0.1" and str(ports[0]["published"]) == "0"
        (evidence / "configuration-check.json").write_text(json.dumps({
            "project": project, "web_ports": ports,
            "test_volume": config["volumes"]["review_postgres"]["name"],
            "database_has_host_port": False}, indent=2) + "\n", encoding="utf-8")
        cleanup_allowed = True
        print("Building the existing project Dockerfile; log:", evidence / "build.log", flush=True)
        run(["--progress", "plain", "build", "web"], "build", timeout=900)
        check("Linux Web image builds from the project Dockerfile and constrained dependencies")
        started = True
        run(["up", "--detach", "--wait", "--wait-timeout", "120"], "startup", timeout=240)
        base = url()
        ready(base)
        assert get(base, "/api/v1/workspace")["total"] == 0
        check("Compose starts PostgreSQL and Web/API; empty database is not automatically seeded")
        summary["postgres_version"] = run(["exec", "-T", "db", "psql", "-U", "decision_review", "-d", "decision_review", "-Atc", "SHOW server_version"], "postgres-version", capture=True)
        summary["python_version"] = run(["exec", "-T", "web", "python", "-c", "import platform; print(platform.python_version())"], "python-version", capture=True)
        image_id = run(["images", "--quiet", "web"], "web-image-id", capture=True)
        summary["web_image_id"] = image_id
        run(["exec", "-T", "web", "python", "-m", "review_app", "seed-demo"], "seed")
        workspace = get(base, "/api/v1/workspace")
        assert (workspace["total"], workspace["completed_analyses"], workspace["empty_analyses"]) == (3, 4, 1)
        check("Explicit synthetic seeding stores three candidates and one completed zero-result run")
        items = get(base, "/api/v1/candidates")
        first = items[0]["id"]
        body, receipt = review(base, first, "save", {
            "title": "Docker-verified worker decision",
            "reason": {"text": "A synthetic reviewer interpretation for container verification.", "evidence_ids": []}})
        repeated = client.post(base + "/api/v1/candidates/" + first + "/reviews", json=body)
        assert repeated.status_code == 200 and repeated.json()["data"] == receipt
        stale = client.post(base + "/api/v1/candidates/" + first + "/reviews", json={**body, "mutation_id": str(uuid4())})
        assert stale.status_code == 409 and get(base, "/api/v1/history") == []
        check("Save stays pending, repeated mutation reuses its receipt and stale edits conflict")
        review(base, first, "approve")
        review(base, items[1]["id"], "reject")
        review(base, items[2]["id"], "approve")
        saved = get(base, "/api/v1/candidates/" + first)
        assert saved["version"] == 3 and saved["current_content"]["reason"]["status"] == "reviewer_supplied"
        assert saved["original_proposal"]["reason"]["status"] == "unknown"
        history = get(base, "/api/v1/history")
        timeline = get(base, "/api/v1/timeline")
        assert len(history) == len(timeline) == 2 and timeline[-1]["source_time"] is None
        assert all(item["review_state"] == "approved" for item in history)
        check("Approval/rejection, original versus human provenance and approved timeline work on container PostgreSQL")
        assert client.post(base + "/api/v1/questions", json={"question": "Why?"}).status_code == 503
        assert client.get(base + "/api/v1/tasks").status_code == 503
        assert get(base, "/api/v1/coverage")["pending_analysis_count"] is None
        check("Unconnected actual A/C services remain explicit; no fake AI or worker results")
        executable = browser_executable()
        if not executable:
            raise RuntimeError("Install Chrome/Edge or set BROWSER_EXECUTABLE for the container browser check")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=executable, headless=True)
            try:
                page = browser.new_page(viewport={"width": 1500, "height": 1100})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(base)
                expect(page.locator("#count-approved")).to_have_text("2")
                page.locator("#nav-history").click()
                expect(page.locator("#edit-title")).to_have_value("Docker-verified worker decision")
                expect(page.locator("#edit-title")).to_be_disabled()
                page.screenshot(path=str(evidence / "history-desktop.png"), full_page=True)
                page.locator("#nav-timeline").click()
                expect(page.locator("#candidate-list .candidate-card")).to_have_count(2)
                expect(page.locator("#candidate-list .candidate-card").last).to_contain_text("Source: Unknown")
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.screenshot(path=str(evidence / "timeline-mobile.png"), full_page=True)
                page.locator("#nav-tasks").click()
                expect(page.locator("#sync-source")).to_be_disabled()
                expect(page.locator("#task-connection")).to_contain_text("not connected")
                assert not errors, errors
                summary["javascript_errors"] = errors
            finally:
                browser.close()
        check("Installed headless browser loads container UI, approved history/timeline and mobile layout without JS errors")
        run(["exec", "-T", "web", "python", "-m", "review_app", "backup", "--output", "/tmp/iacd-b-verification-backup.json"], "backup")
        restore_code = '''import json, os, sys
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from review_app.database import initialize, make_engine
from review_app.backup import restore_backup
from review_app.storage import Store, digest
url=make_url(os.environ["DATABASE_URL"])
admin=create_engine(url,isolation_level="AUTOCOMMIT")
with admin.connect() as connection:
    connection.exec_driver_sql("CREATE DATABASE iacd_verify_restore")
admin.dispose()
engine=make_engine(url.set(database="iacd_verify_restore").render_as_string(hide_password=False))
try:
    initialize(engine)
    restore_backup(engine,"/tmp/iacd-b-verification-backup.json")
    assert digest(Store(engine).candidate(sys.argv[1]))==sys.argv[2]
    print(json.dumps({"empty_target_restore_matches":True}))
finally:
    engine.dispose()
'''
        run(["exec", "-T", "web", "python", "-c", restore_code, first, digest(saved)], "restore")
        check("Container CLI backup restores exact evidence and approved review versions into a new database")
        # Remove/recreate owned containers, retaining only this test's named volume.
        run(["down", "--timeout", "15"], "stop-for-persistence", timeout=60)
        run(["up", "--detach", "--wait", "--wait-timeout", "120"], "recreate", timeout=240)
        base = url()
        ready(base)
        assert get(base, "/api/v1/candidates/" + first) == saved
        assert len(get(base, "/api/v1/history")) == 2
        run(["exec", "-T", "web", "python", "-m", "review_app", "seed-demo"], "reseed")
        assert get(base, "/api/v1/candidates/" + first) == saved
        assert get(base, "/api/v1/workspace")["total"] == 3
        check("Container recreation retains database/approvals; reseeding reuses results without duplicates or overwrites")
        summary["status"] = "passed"
    except Exception as error:
        failure = error
        summary["status"] = "failed"
        summary["failure"] = str(error)
        print("FAIL:", error, flush=True)
    finally:
        client.close()
        if summary["status"] == "running":
            summary["status"] = "interrupted"
        if started:
            try:
                run(["logs", "--no-color", "--tail", "100"], "service-logs")
            except Exception:
                pass
        if cleanup_allowed:
            try:
                # Scope is enforced before any up: unique project, nonexternal
                # uniquely named volume, no arbitrary pre-existing resources.
                run(["down", "--volumes", "--remove-orphans", "--timeout", "15"], "cleanup", timeout=90)
                for kind, arguments in [("containers", ["ps", "-a"]), ("volumes", ["volume", "ls"]), ("networks", ["network", "ls"])]:
                    remaining = command(["docker", *arguments, "--filter", "label=com.docker.compose.project=" + project, "--quiet"],
                                        "remaining-" + kind, capture=True)
                    assert not remaining, "Owned " + kind + " remain"
                summary["cleanup_complete"] = True
                envfile.unlink()
            except Exception as cleanup_error:
                summary["cleanup_failure"] = str(cleanup_error)
                if failure is None:
                    failure = cleanup_error
                    summary["status"] = "failed"
        elif not started:
            envfile.unlink(missing_ok=True)
        summary["finished_at"] = datetime.now(timezone.utc).isoformat()
        (evidence / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": summary["status"], "passed_groups": len(summary["passed"]),
                          "cleanup_complete": summary["cleanup_complete"], "evidence": str(evidence)}, ensure_ascii=False), flush=True)
    return 1 if failure is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
