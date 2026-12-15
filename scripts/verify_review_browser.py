"""Headless acceptance on a disposable demo DB; does not alter a user's demo."""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import expect, sync_playwright
import uvicorn

from review_app.contracts import AnalysisInput
from review_app.database import initialize, make_engine
from review_app.demo import sample_analyses
from review_app.storage import Store, digest
from review_app.web import Settings, create_app


def browser_executable():
    candidates = [os.environ.get("BROWSER_EXECUTABLE"),
                  r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                  r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
    return next((path for path in candidates if path and Path(path).is_file()), None)


def main():
    executable = browser_executable()
    if not executable:
        raise SystemExit("Set BROWSER_EXECUTABLE to an installed Chromium-based browser; no browser is downloaded automatically.")
    output = ROOT / ".local"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="iacd-browser-") as temp:
        database_url = "sqlite:///" + (Path(temp) / "review.sqlite3").as_posix()
        engine = make_engine(database_url)
        initialize(engine)
        store = Store(engine)
        for index, item in enumerate(sample_analyses()):
            if index == 2:
                data = item.model_dump()
                data["evidence"][0]["content"] += '\n<script>window.sourceExecuted = true</script>'
                data["evidence"][0]["locator"]["path"] = "设计/source-policy.md"
                data["change_set"]["input_digest"] = digest(data["evidence"])
                data["analysis_key"] = digest({"input": data["change_set"]["input_digest"], "config": data["config_digest"]})
                item = AnalysisInput.model_validate(data)
            if index == 0:  # One record with many evidence files, so that the navigation checks have something to scroll.
                data = item.model_dump()
                first = data["evidence"][0]
                data["evidence"] += [{**first, "id": f"{first['id']}-{n}", "content": "\n".join(f"line {i}" for i in range(80))} for n in range(30)]
                data["change_set"]["evidence_ids"] = [evidence["id"] for evidence in data["evidence"]]
                data["change_set"]["input_digest"] = digest(data["evidence"])
                data["analysis_key"] = digest({"input": data["change_set"]["input_digest"], "config": data["config_digest"]})
                item = AnalysisInput.model_validate(data)
            store.store_analysis(item)
        engine.dispose()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        app = create_app(Settings(database_url, "browser-demo-reviewer", "Browser demo reviewer"))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            for _ in range(60):
                if not thread.is_alive():
                    raise RuntimeError("QA server exited before readiness")
                try:
                    with urllib.request.urlopen(base + "/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.2)
            else:
                raise RuntimeError("Local QA server did not become ready")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=executable, headless=True)
                try:
                    page = browser.new_page(viewport={"width": 1500, "height": 1100}, device_scale_factor=1)
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(base)
                    expect(page.locator("#edit-title")).to_have_value("Run repository imports in a background worker")
                    expect(page.locator("#count-pending")).to_have_text("3")
                    expect(page.locator("#sample-badge")).to_be_visible()
                    page.screenshot(path=str(output / "review-desktop.png"), full_page=True)
                    # One screen: the page stays still, the columns scroll and the review buttons stay in view.
                    for width, height in [(1500, 1100), (1366, 650), (1000, 700)]:
                        page.set_viewport_size({"width": width, "height": height})
                        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight"), f"The page scrolls at {width}x{height}"
                        expect(page.get_by_role("button", name="Approve decision", exact=True)).to_be_in_viewport()
                    page.set_viewport_size({"width": 1366, "height": 650})
                    total = page.locator(".evidence-card").count()
                    assert total > 30
                    expect(page.locator(".evidence-card[open]")).to_have_count(1)
                    page.get_by_role("button", name="Expand all", exact=True).click()
                    expect(page.locator(".evidence-card[open]")).to_have_count(total)
                    page.locator(".source-column").hover()
                    page.mouse.wheel(0, 3000)
                    page.get_by_role("button", name="↑ Top", exact=True).click()
                    assert page.evaluate("document.querySelector('.source-column').scrollTop") == 0
                    page.get_by_role("button", name="Collapse all", exact=True).click()
                    expect(page.locator(".evidence-card[open]")).to_have_count(0)
                    expect(page.locator("#step-position")).to_have_text("1 of 3")
                    expect(page.locator("#step-previous")).to_be_disabled()
                    page.locator("#step-next").click()
                    expect(page.locator("#step-position")).to_have_text("2 of 3")
                    expect(page.locator("#edit-title")).to_be_hidden()
                    page.get_by_role("button", name="Edit", exact=True).click()
                    page.locator("#edit-title").fill("Unsaved wording")
                    page.once("dialog", lambda dialog: dialog.dismiss())
                    page.locator("#step-previous").click()
                    expect(page.locator("#edit-title")).to_have_value("Unsaved wording")
                    page.once("dialog", lambda dialog: dialog.accept())
                    page.locator("#step-previous").click()
                    expect(page.locator("#edit-title")).to_have_value("Run repository imports in a background worker")
                    page.set_viewport_size({"width": 390, "height": 844})
                    expect(page.get_by_role("button", name="Approve decision", exact=True)).to_be_in_viewport()
                    page.mouse.move(250, 100)
                    page.mouse.wheel(0, 900)
                    page.locator("#to-top").click()
                    assert page.evaluate("scrollY") == 0
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile layout overflows horizontally"
                    page.screenshot(path=str(output / "review-mobile.png"), full_page=True)
                    page.set_viewport_size({"width": 1500, "height": 1100})
                    stale = browser.new_page()
                    stale.goto(base)
                    expect(stale.locator("#edit-title")).to_have_value("Run repository imports in a background worker")

                    # Commit the first action but deliberately lose its response.
                    lost = {"once": True}
                    def lose_response(route):
                        if route.request.method == "POST" and lost["once"]:
                            lost["once"] = False
                            route.fetch()
                            route.abort()
                        else:
                            route.continue_()
                    page.route("**/api/v1/candidates/*/reviews", lose_response)
                    page.get_by_role("button", name="Edit", exact=True).click()
                    page.locator("#edit-title").fill("Reviewed worker decision")
                    page.locator("#edit-reason").fill("A reviewer interpretation, not an original historical reason.")
                    page.get_by_role("button", name="Save edits", exact=True).click()
                    expect(page.locator("#retry-action")).to_be_visible()
                    expect(page.locator("#edit-title")).to_be_disabled()
                    page.locator("#retry-action").click()
                    expect(page.locator("#notice-text")).to_contain_text("Edits saved")
                    expect(page.locator(".record-label")).to_have_text("Version 2")
                    expect(page.locator(".read-view")).to_contain_text("A reviewer interpretation")
                    expect(page.locator(".read-view")).to_contain_text("Added by the reviewer, not in the source")
                    expect(page.locator("#review-log .review-event")).to_have_count(1)
                    assert page.request.get(base + "/api/v1/history").json()["data"] == []
                    expect(page.locator("#original-proposal")).to_contain_text("Unknown — no documented reason")
                    expect(page.locator("#original-proposal")).to_contain_text("Run repository imports in a background worker")

                    stale.get_by_role("button", name="Edit", exact=True).click()
                    stale.locator("#edit-title").fill("Stale page wording")
                    stale.get_by_role("button", name="Approve decision", exact=True).click()
                    expect(stale.locator("#notice-text")).to_contain_text("candidate changed")
                    expect(stale.locator("#edit-title")).to_have_value("Stale page wording")
                    stale.close()

                    page.get_by_role("button", name="Approve decision", exact=True).click()
                    expect(page.locator("#notice-text")).to_contain_text("Decision approved")
                    expect(page.locator("#edit-title")).to_be_disabled()
                    page.locator("#review-next").click()
                    expect(page.locator("#edit-title")).to_have_value("Keep approved decisions in persistent storage")
                    page.locator("#nav-history").click()
                    expect(page.locator("#candidate-list .candidate-card")).to_have_count(1)
                    expect(page.locator("#edit-title")).to_have_value("Reviewed worker decision")
                    page.reload()
                    expect(page.locator("#edit-title")).not_to_have_value("Reviewed worker decision")  # Inbox starts with next pending record.
                    page.locator("#nav-history").click()
                    expect(page.locator("#edit-title")).to_have_value("Reviewed worker decision")

                    page.locator("#nav-review").click()
                    expect(page.locator("#edit-title")).to_have_value("Keep approved decisions in persistent storage")
                    page.get_by_role("button", name="Reject", exact=True).click()
                    expect(page.locator("#notice-text")).to_contain_text("Proposal rejected")
                    page.get_by_role("button", name="Rejected", exact=True).click()
                    expect(page.locator("#candidate-list .candidate-card")).to_have_count(1)
                    page.get_by_role("button", name="Pending", exact=True).click()
                    expect(page.locator("#edit-title")).to_have_value("Keep source repositories read-only")
                    expect(page.locator(".evidence-code")).to_contain_text("<script>")
                    assert page.evaluate("window.sourceExecuted === undefined"), "Captured source was executed"
                    expect(page.locator(".source-line")).to_contain_text("Unknown")
                    page.locator("#nav-history").click()
                    expect(page.locator("#candidate-list .candidate-card")).to_have_count(1)
                    assert not errors, errors
                    print(json.dumps({"browser": "installed Chromium, headless", "passed": ["desktop/mobile layout", "one-screen columns and visible review buttons", "record stepping keeps unsaved text", "next proposal after a decision", "lost-response retry exactly once", "stale edit conflict", "save remains pending", "approve-only history", "rejection", "reload persistence", "original/human provenance", "Unicode/unknown time", "source text is inert"], "javascript_errors": errors}))
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("The owned QA server did not shut down")


if __name__ == "__main__":
    main()
