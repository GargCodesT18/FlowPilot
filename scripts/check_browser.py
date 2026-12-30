"""Run with PYTHONPATH=src. Uses installed Chrome and an isolated synthetic ledger."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep

import uvicorn
from playwright.sync_api import Error, expect, sync_playwright

from flowpilot.api import DEMO, LOCAL, build


def check(folder: Path) -> None:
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
                page = browser.new_page(viewport={"width": width, "height": 900})
                page.route(
                    "**/*",
                    lambda route: route.continue_()
                    if route.request.url.startswith(LOCAL + "/")
                    else route.abort(),
                )
                errors: list[Error] = []
                page.on("pageerror", errors.append)
                page.set_default_timeout(6000)
                page.goto(LOCAL)
                page.get_by_text("Enter local demo").click()
                page.get_by_text("New invoice", exact=True).click()
                if width == 1366:
                    page.get_by_text("Prepare example").click()
                    expect(page.get_by_text("USD 180.00", exact=True)).to_be_visible()
                    page.get_by_role("button", name="Create Mock draft").click()
                    expect(page.locator(".badge").first).to_have_text("Mock draft")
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
                    if name == "Invoices":
                        page.locator("#search").fill("unmatched")
                        expect(page.locator("#none")).to_be_visible()
                        page.locator("#search").fill("")
                    if name == "Workflows":
                        page.locator("[data-stage]").first.click()
                        assert page.locator("#status").input_value()
                        if width == 390:
                            page.emulate_media(reduced_motion="reduce")
                        page.locator("#visual").click()
                        expect(
                            page.locator(
                                "canvas, #visual:text('Use the stage filters')"
                            )
                        ).to_be_visible()
                        print(
                            "Chart:",
                            "WebGL" if page.locator("canvas").count() else "HTML",
                        )
                        page.screenshot(path=f".local/workflows-{width}.png")
                    if name == "Settings":
                        page.locator("#zone").select_option("yes")
                        expect(
                            page.get_by_text("UTC", exact=False).first
                        ).to_be_visible()
                    if name == "Overview":
                        page.screenshot(path=f".local/overview-{width}.png")
                page.get_by_text("Sign out", exact=False).click()
                expect(page.locator("#login")).to_be_visible()
                assert not errors
                page.context.close()
                print(width, "passed")
            browser.close()
    finally:
        server.should_exit = True
        thread.join(10)


if __name__ == "__main__":
    Path(".local").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=".local") as tmp:
        check(Path(tmp))
