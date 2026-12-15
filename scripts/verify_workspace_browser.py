"""Browser checks for timeline and its graph, questions and C ports with labelled test adapters."""

from contextlib import contextmanager
import copy
import json
from pathlib import Path
import re
import socket
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import expect, sync_playwright
import uvicorn

from review_app.contracts import ReviewInput
from review_app.database import initialize, make_engine
from review_app.demo import seed_demo
from review_app.storage import Store
from review_app.web import Settings, create_app
from tests.fakes import synthetic_services
from verify_review_browser import browser_executable


@contextmanager
def local_server(app):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(80):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("Owned server stopped before readiness")
            time.sleep(.1)
        else:
            raise RuntimeError("Owned server failed to become ready")
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if thread.is_alive():
            raise RuntimeError("Owned server did not shut down")


def main():
    executable = browser_executable()
    if not executable:
        raise SystemExit("Set BROWSER_EXECUTABLE to an installed Chromium browser")
    output = ROOT / ".local"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="iacd-workspace-browser-") as temporary:
        url = "sqlite:///" + (Path(temporary) / "review.sqlite3").as_posix()
        engine = make_engine(url)
        initialize(engine)
        store = Store(engine)
        seed_demo(store)
        for candidate in store.list_candidates()["items"]:
            detail = store.candidate(candidate["id"])
            content = copy.deepcopy(detail["current_content"])
            content["reason"].pop("status")
            store.review(candidate["id"], ReviewInput(expected_version=1, mutation_id=candidate["id"],
                         action="approve", content=content), "browser-demo", "Synthetic browser reviewer")
        engine.dispose()
        settings = Settings(url, "browser-demo", "Synthetic browser reviewer")
        services = synthetic_services()
        errors = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=executable, headless=True)
            try:
                with local_server(create_app(settings, services)) as base:
                    page = browser.new_page(viewport={"width": 1500, "height": 1100})
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(base)
                    page.locator("#nav-timeline").click()
                    expect(page.locator("#candidate-list .candidate-card")).to_have_count(3)
                    expect(page.locator("#candidate-list .candidate-card").last).to_contain_text("Source: Unknown")
                    expect(page.locator("#candidate-list .candidate-card").first).to_contain_text("Reviewed:")
                    graph = page.locator("#timeline-graph")
                    expect(graph).to_be_visible()
                    expect(page.locator(".workbench")).to_be_hidden()
                    expect(graph.locator("[data-node]")).to_have_count(3)
                    expect(page.locator("#graph-summary")).to_contain_text("3 approved records · 0 links · 2 folders")
                    expect(graph.locator("[data-node]").last).to_have_attribute("aria-label", re.compile("Source time Unknown"))
                    expect(page.locator("#graph-notes")).to_contain_text("not a verified decision date")
                    graph.locator("[data-node]").nth(1).click()
                    expect(page.locator("#detail h2")).to_have_text("Keep approved decisions in persistent storage")
                    expect(graph.locator("[data-node]").nth(1)).to_have_attribute("aria-pressed", "true")
                    graph.locator("[data-node]").first.focus()
                    page.keyboard.press("Enter")
                    expect(page.locator("#detail h2")).to_have_text("Run repository imports in a background worker")
                    expect(graph.locator("[data-node]").first).to_be_focused()
                    page.screenshot(path=str(output / "timeline-desktop.png"), full_page=True)
                    page.locator("#open-record").click()
                    expect(graph).to_be_hidden()
                    expect(page.locator("#detail h2")).to_be_visible()
                    page.get_by_role("button", name="Map", exact=True).click()
                    expect(graph).to_be_visible()
                    page.set_viewport_size({"width": 390, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Timeline graph mobile overflow"
                    page.screenshot(path=str(output / "timeline-mobile.png"), full_page=True)
                    page.set_viewport_size({"width": 1500, "height": 1100})
                    page.locator("#nav-questions").click()
                    expect(page.locator("#timeline-graph")).to_be_hidden()
                    page.locator("#question-text").fill("Why was this changed?")
                    page.locator("#ask-question").click()
                    expect(page.locator("#question-result")).to_contain_text("Synthetic adapter response; no AI was called.")
                    expect(page.locator("#question-result .answer-claim")).to_have_count(1)
                    page.locator("#question-result .answer-claim summary").click()
                    expect(page.locator("#question-result")).to_contain_text("Content SHA-256")
                    expect(page.locator("#question-result .evidence-code")).to_be_visible()
                    page.screenshot(path=str(output / "question-desktop.png"), full_page=True)
                    page.set_viewport_size({"width": 390, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Question mobile overflow"
                    page.screenshot(path=str(output / "question-mobile.png"), full_page=True)
                    page.set_viewport_size({"width": 1500, "height": 1100})

                    # Invalid references are rejected by B and never shown as an answer.
                    original = services.answerer.answer
                    def invalid(question, context):
                        result = original(question, context)
                        result["claims"][0]["citations"][0]["candidate_version"] = 999
                        return result
                    services.answerer.answer = invalid
                    page.locator("#ask-question").click()
                    expect(page.locator("#question-result")).to_contain_text("was not displayed")
                    expect(page.locator("#question-result .answer-claim")).to_have_count(0)
                    services.answerer.answer = original
                    page.locator("#nav-tasks").click()
                    expect(page.locator("#task-list .task-card")).to_have_count(4)
                    for state in ["Queued", "Running", "Completed", "Failed"]:
                        expect(page.locator("#task-list")).to_contain_text(state)
                    expect(page.locator("#task-detail")).to_contain_text("Synthetic interruption")
                    page.screenshot(path=str(output / "tasks-desktop.png"), full_page=True)
                    page.set_viewport_size({"width": 390, "height": 844})
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Tasks mobile overflow"
                    page.screenshot(path=str(output / "tasks-mobile.png"), full_page=True)
                    page.set_viewport_size({"width": 1500, "height": 1100})
                    # Complete coverage must not hide a problem such as a document that was not imported.
                    revision = "a" * 40
                    coverage = {"status": "known", "coverage_version": "test", "observed_at": "2026-12-15T12:00:00+00:00",
                                "detected_revision": revision, "imported_revision": revision, "analysis_coverage_revision": revision,
                                "pending_analysis_count": 0, "failed_unit_count": 0, "pending_review_count": 2,
                                "notices": ["1 selected document not imported: docs/missing.md (not_found).",
                                            "Pending review count covers all stored candidates in this PoC database."]}
                    page.route("**/api/v1/coverage", lambda route: route.fulfill(json={"data": coverage, "meta": {}}))
                    page.locator("#nav-tasks").click()
                    expect(page.locator("#coverage-summary h2")).to_have_text("All detected changes are analysed")
                    expect(page.locator("#coverage-summary > .coverage-notice")).to_have_count(1)
                    expect(page.locator("#coverage-summary > .coverage-notice")).to_contain_text("docs/missing.md")
                    page.unroute("**/api/v1/coverage")
                    lost = {"once": True}
                    def lose_response(route):
                        if lost["once"]:
                            lost["once"] = False
                            route.fetch(); route.abort()
                        else:
                            route.continue_()
                    page.route("**/api/v1/tasks/*/retry", lose_response)
                    page.get_by_role("button", name="Retry failed task", exact=True).click()
                    expect(page.locator("#confirm-task-action")).to_be_visible()
                    expect(page.locator("#sync-source")).to_be_disabled()
                    page.locator("#confirm-task-action").click()
                    expect(page.locator("#task-notice")).to_contain_text("Source request: queued")
                    expect(page.locator("#task-detail h3").first).to_contain_text("Queued")
                    expect(page.locator(".attempt-history")).to_contain_text("Attempt 1 · Failed")
                    assert services.tasks.items[0]["version"] == 2
                    page.locator("#sync-source").click()
                    expect(page.locator("#task-notice")).to_contain_text("already active")
                    page.close()
                with local_server(create_app(settings)) as base:
                    page = browser.new_page(viewport={"width": 390, "height": 844})
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(base)
                    page.locator("#nav-tasks").click()
                    expect(page.locator("#task-connection")).to_contain_text("not connected")
                    expect(page.locator("#sync-source")).to_be_disabled()
                    expect(page.locator("#coverage-summary")).to_contain_text("Unknown / Unknown / Unknown")
                    page.screenshot(path=str(output / "tasks-unconnected-mobile.png"), full_page=True)
                    page.locator("#nav-questions").click()
                    page.locator("#question-text").fill("Why?")
                    page.locator("#ask-question").click()
                    expect(page.locator("#question-result")).to_contain_text("answer service is not connected")
                    page.close()
                assert not errors, errors
                print(json.dumps({"passed": ["approved timeline with undated last", "timeline graph selection and keyboard", "timeline map/records switch", "cited synthetic answer", "invalid reference rejected", "four synthetic task states", "unknown coverage", "coverage problem stays visible", "task lost-response retry", "failed attempt retained", "configured sync", "unconnected A/C states", "desktop/mobile layout"], "javascript_errors": errors}))
            finally:
                browser.close()


if __name__ == "__main__":
    main()
