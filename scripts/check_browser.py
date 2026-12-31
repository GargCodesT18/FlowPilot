"""Run with PYTHONPATH=src. Uses installed Chrome and an isolated synthetic ledger."""

import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter, sleep, time

import uvicorn
from playwright.sync_api import Error, Page, expect, sync_playwright

from flowpilot.api import DEMO, LOCAL, build
from scripts.demo import populate


def check_transactions(page: Page) -> None:
    """Exercise the table against synthetic read responses without executing drafts."""
    attempts = [
        "EXECUTING",
        "MOCK_DRAFT_CREATED",
        "PROVIDER_DRAFT_CREATED",
        "FAILED",
        "UNKNOWN",
    ]
    proposals = ["PROPOSED", "APPROVED", "REJECTED", "EXPIRED"]
    now = int(time())
    rows = []
    for index, state in enumerate(attempts + ["FAILED"] + proposals):
        path = ["PROPOSED"]
        if state in attempts:
            path.extend(["APPROVED", "EXECUTING"])
        if path[-1] != state:
            path.append(state)
        rows.append(
            {
                "id": f"{index:032x}",
                "operation": f"reference-{index}",
                "status": state,
                "created": now - index,
                "expires": now - 1 if state == "EXPIRED" else now + 900,
                "invoice": {
                    "customer_name": f"Studio {index}",
                    "discount_percent": "0",
                },
                "total": "9.00" if index == 3 else "150.00",
                "events": [[event, now - index] for event in path],
            }
        )

    def visit(name: str) -> None:
        page.get_by_role("navigation").get_by_text(name, exact=True).click()
        expect(page.locator("h1")).to_have_text(name)

    def fixture(route):
        assert route.request.method == "GET"
        route.fulfill(json=rows)

    url = "**/api/v1/workflows"
    page.route(url, fixture)
    try:
        visit("Transactions")
        status = page.locator("#status")
        visible = page.locator("tbody tr:visible")
        expect(visible).to_have_count(6)
        options = status.locator("option").evaluate_all(
            "opts => opts.map(o => o.value)"
        )
        assert sorted(options) == sorted(["", *attempts])
        for state in attempts:
            status.select_option(state)
            expect(visible).to_have_count(2 if state == "FAILED" else 1)
            expect(visible.first).to_have_attribute("data-state", state)

        status.select_option("FAILED")
        search = page.locator("#search")
        search.fill(" STUDIO ")
        for order, first in [("high", 5), ("low", 3), ("old", 5), ("recent", 3)]:
            page.locator("#sort").select_option(order)
            expect(visible).to_have_count(2)
            expect(visible.first).to_contain_text(f"Studio {first}")
        search.fill("REFERENCE-5")
        expect(visible).to_have_count(1)
        expect(visible).to_contain_text("Studio 5")
        search.fill("Studio 1")
        expect(visible).to_have_count(0)
        expect(page.locator("#none")).to_be_visible()
        expect(page.locator("#matches")).to_have_text("0 records")
        page.locator("#reset").click()
        expect(status).to_have_value("")
        expect(search).to_have_value("")
        expect(visible).to_have_count(6)

        rows[:] = [row for row in rows if row["status"] in proposals]
        visit("Workflows")
        for state in proposals:
            status.select_option(state)
            expect(visible).to_have_count(1)
            expect(visible).to_have_attribute("data-state", state)
        visit("Audit log")
        for state in proposals:
            expect(page.locator(f".timeline .{state}").first).to_be_visible()
        visit("Approvals")
        expect(visible).to_have_count(1)
        expect(visible).to_have_attribute("data-state", "PROPOSED")
        visit("Transactions")
        expect(page.get_by_text("No execution attempts", exact=True)).to_be_visible()
        expect(status).to_have_count(0)
        expect(visible).to_have_count(0)
    finally:
        page.unroute(url, fixture)
    visit("Overview")


def check(folder: Path, gallery: Path = Path("docs/screenshots")) -> None:
    populate(folder)
    gallery.mkdir(parents=True, exist_ok=True)
    axe = os.getenv("FLOWPILOT_AXE_PATH")
    violations = []

    def accessibility(page, screen):
        width = page.viewport_size["width"]
        page.screenshot(path=f".local/check-{screen}-{width}.png", full_page=True)
        if width == 1366 and screen in {
            "Overview",
            "assistant",
            "detail",
            "execution",
            "Transactions",
            "Approvals",
            "distribution",
            "Audit log",
        }:
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(
                path=gallery / (screen.lower().replace(" ", "-") + ".png"),
                full_page=screen in {"Overview", "detail", "execution", "assistant"},
            )
        if width == 390 and screen == "assistant":
            page.screenshot(path=gallery / "mobile.png")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), screen
        if axe:
            results = page.evaluate("""async () => {
                const result=await axe.run(document, {runOnly:{type:'tag', values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})
                return result.violations.map(v=>[v.id,v.nodes.map(n=>n.target)])
            }""")
            if results:
                violations.append((screen, results))
                print(screen, results, flush=True)

    app = build(folder, folder / "ledger.sqlite", {DEMO.actor: DEMO}, LOCAL)
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=8000, access_log=False, proxy_headers=False
        )
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            sleep(0.05)
        assert server.started
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome", headless=True, chromium_sandbox=True
            )
            for width in (1366, 390):
                page = browser.new_page(
                    viewport={"width": width, "height": 1024 if width == 1366 else 900}
                )
                page.route(
                    "**/*",
                    lambda route: route.continue_()
                    if route.request.url.startswith(LOCAL + "/")
                    else route.abort(),
                )
                errors: list[Error] = []
                page.on("pageerror", errors.append)
                page.set_default_timeout(6000)
                if axe:
                    page.add_init_script(path=axe)
                page.goto(LOCAL)
                expect(page.locator("#login")).to_be_visible()
                accessibility(page, "login")
                started = perf_counter()
                page.get_by_text("Enter local demo").click()
                expect(page.locator("h1")).to_have_text("Overview")
                print(
                    "Demo login to overview (ms)",
                    round((perf_counter() - started) * 1000),
                )
                assert not page.locator("script[src*=three]").count()
                page.keyboard.press("Tab")
                page.locator(".skip").focus()
                page.keyboard.press("Enter")
                expect(page.locator("#main")).to_be_focused()
                page.get_by_role("link", name="Plan a task").click()
                field = page.get_by_label("Invoice request")
                expect(field).to_be_editable()
                field.fill(
                    "Invoice Ember Studio for USD 200 with 10% off; description: Brand strategy"
                )
                accessibility(page, "assistant")
                page.get_by_role("button", name="Preview proposal").click()
                expect(page.get_by_text("USD 180.00", exact=True)).to_be_visible()
                expect(page.get_by_text("Brand strategy", exact=True)).to_be_visible()
                accessibility(page, "detail")
                page.get_by_role("navigation").get_by_text("Overview").click()
                page.get_by_text("New invoice", exact=True).click()
                expect(page.locator("#prepare")).to_be_visible()
                accessibility(page, "new")
                if width == 1366:
                    page.get_by_text("Prepare example").click()
                    expect(page.get_by_text("USD 180.00", exact=True)).to_be_visible()
                    page.get_by_role("button", name="Create Mock draft").click()
                    expect(page.locator(".badge").first).to_have_text("Mock draft")
                    accessibility(page, "execution")
                else:
                    page.get_by_label("Recipient name").fill("<img src=x> Test")
                    page.get_by_label("Amount in USD").fill("18.95")
                    page.get_by_role("button", name="Review proposal").click()
                    expect(page.locator("h2").first).to_have_text("<img src=x> Test")
                    assert not page.locator("h2 img").count()
                    page.get_by_text("Reject", exact=True).click()
                    expect(page.locator(".badge").first).to_have_text("Rejected")
                for name in (
                    "Invoices",
                    "Workflows",
                    "Approvals",
                    "Transactions",
                    "Audit log",
                    "Settings",
                    "Overview",
                ):
                    page.get_by_role("navigation").get_by_text(name, exact=True).click()
                    expect(page.locator("h1")).to_have_text(name)
                    assert page.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    ), name
                    assert page.locator("h1").count() == 1
                    assert page.locator("main").count() == 1
                    for control in page.locator("input,select,textarea,button").all():
                        if control.is_visible():
                            expect(control).to_have_accessible_name(re.compile(r"\S"))
                    accessibility(page, name)
                    if name == "Approvals":
                        expect(page.locator("#sort")).to_have_value("deadline")
                        expect(page.locator(".deadline").first).to_be_visible()
                    if name == "Transactions":
                        page.get_by_label("Sort records").select_option("high")
                        expect(page.locator("tbody td").last).to_have_text("$180.00")
                    if name == "Invoices":
                        page.locator("#search").fill("unmatched")
                        expect(page.locator("#none")).to_be_visible()
                        page.locator("#search").fill("")
                    if name == "Workflows":
                        page.locator('[data-stage="MOCK_DRAFT_CREATED"]').click()
                        assert page.locator("#status").input_value()
                        if width == 390:
                            page.emulate_media(reduced_motion="reduce")
                        page.locator("#visual").click()
                        expect(page.locator("figure output")).to_be_visible()
                        if width == 390:
                            expect(page.locator("canvas")).to_be_hidden()
                        print(
                            "Chart:",
                            "WebGL" if page.locator("canvas").is_visible() else "HTML",
                        )
                        if page.locator("canvas").is_visible():
                            page.get_by_label("Tilt").press("ArrowRight")
                        if page.locator("figure").is_visible():
                            page.locator("figure .stages button").first.click()
                            expect(page.locator("figure output")).to_contain_text(
                                "Needs review"
                            )
                            page.locator("figure .stages button").first.press(
                                "ArrowRight"
                            )
                            expect(page.locator("figure output")).to_contain_text(
                                "Approved"
                            )
                            expect(page.locator("figure output")).to_contain_text("USD")
                        accessibility(page, "distribution")
                        page.screenshot(path=f".local/workflows-{width}.png")
                    if name == "Audit log":
                        page.locator("#auditSearch").fill("unmatched")
                        expect(page.locator("#auditEmpty")).to_be_visible()
                        page.locator("#auditSearch").fill("")
                    if name == "Settings":
                        page.locator("#zone").select_option("yes")
                        expect(
                            page.get_by_text("UTC", exact=False).first
                        ).to_be_visible()
                    if name == "Overview":
                        page.locator("#range").select_option("30")
                        accessibility(page, "monthly")
                        page.locator("#range").select_option("14")
                        accessibility(page, "fortnight")
                        expect(page.locator(".bar")).to_have_count(14)
                        page.locator(".bar").last.focus()
                        expect(page.locator(".bar[aria-pressed=true]")).to_have_count(1)
                        expect(page.locator("#point")).to_contain_text("$731.00")
                        page.screenshot(
                            full_page=True, path=f".local/overview-{width}.png"
                        )

                check_transactions(page)

                # Simulate a failed provider without allowing any model traffic.
                def live_session(route):
                    response = route.fetch()
                    route.fulfill(
                        response=response, json={**response.json(), "planner": "live"}
                    )

                def unavailable(route):
                    if (
                        route.request.method == "POST"
                        and "task" in route.request.post_data_json
                    ):
                        route.fulfill(status=502, json={})
                    else:
                        route.continue_()

                page.route("**/api/v1/session", live_session)
                page.route("**/api/v1/workflows", unavailable)
                page.get_by_role("link", name="Plan a task").click()
                page.get_by_role("button", name="Request AI proposal").click()
                expect(page.locator("#offline")).to_be_visible()
                accessibility(page, "provider-error")
                page.locator("#offline").click()
                expect(page.get_by_text("USD 180.00", exact=True)).to_be_visible()
                page.unroute("**/api/v1/session", live_session)
                page.get_by_text("Sign out", exact=False).click()
                expect(page.locator("#login")).to_be_visible()
                assert not errors
                page.context.close()
                print(width, "passed")
            browser.close()
            assert not violations, "Accessibility violations detected"
    finally:
        server.should_exit = True
        thread.join(10)


if __name__ == "__main__":
    Path(".local").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=".local") as tmp:
        check(Path(tmp))
