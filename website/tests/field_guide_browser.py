"""Optional end-to-end test: python tests/field_guide_browser.py [--browser PATH]."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Path to an existing Chromium executable")
    parser.add_argument("--captures", type=Path, help="Optional screenshot output directory")
    parser.add_argument("--widths", type=int, nargs="+", help="Optional subset of supported viewport widths")
    args = parser.parse_args()
    if args.captures:
        args.captures.mkdir(exist_ok=True, parents=True)
    root = Path(__file__).resolve().parents[1] / "dist"
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)))
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=args.browser, ignore_default_args=["--disable-dev-shm-usage"])
            for width, height in ((320,740), (360,800), (390,844), (430,932), (768,1024), (1024,844), (1440,920), (1920,1080)):
                if args.widths and width not in args.widths:
                    continue
                for motion in ("reduce", "no-preference"):
                    ctx = browser.new_context(viewport={"width":width,"height":height},reduced_motion=motion,device_scale_factor=1,has_touch=width<=430)
                    page = ctx.new_page()
                    faults = []
                    def gate(route):
                        if urlsplit(route.request.url).path.rsplit("/", 1)[-1] in ("styles.css", "ledger.css"):
                            faults.append("Layout depends on a legacy stylesheet: " + route.request.url)
                            return route.abort()
                        if not route.request.url.startswith(origin):
                            faults.append(route.request.url)
                            return route.abort()
                        return route.continue_()
                    page.route("**/*",gate)
                    page.on("pageerror",lambda error: faults.append(str(error)))
                    page.on("response",lambda response: faults.append(response.url) if response.status>=400 else None)
                    page.goto(origin)
                    # Container frames can be stalled by other browser runs. Pin scroll
                    # behavior for synthetic pointer actions; the site remains unchanged.
                    page.add_style_tag(content="html { scroll-behavior: auto !important; }")
                    check_layout = lambda: page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    assert check_layout()
                    assert page.get_by_role("link",name="Try the workbench",exact=True).is_visible()
                    for github in page.locator("a.github").all():
                        assert github.get_attribute("href")=="https://github.com/sivasaiboggu/daymark-workbench"
                    assert not page.locator("a.download[href]").count()
                    expect(page.locator(".schedule-scene")).to_be_visible()
                    page.locator("#guide-schedule").focus()
                    for key, state in (("ArrowRight","review"), ("ArrowRight","worker"), ("ArrowRight","result"), ("ArrowRight","schedule")):
                        page.keyboard.press(key)
                        assert page.locator(f"#guide-{state}").is_checked()
                        assert page.locator(f".{state}-scene").is_visible()
                        assert page.locator(".guide-scene:visible").count()==1 and check_layout()
                        if state=="result":
                            with page.expect_download() as download:
                                page.locator(".example-file").click()
                            assert Path(download.value.path()).read_text()=="Compass card\nField map\nTide chart\n"
                            page.locator("#guide-result").focus()
                        if args.captures and width==1440 and motion=="reduce":
                            page.locator(".field-guide").screenshot(path=args.captures/f"Daymark-{state}.png",animations="disabled")
                    if width<=430:
                        page.locator('label[for="guide-result"]').tap()
                        expect(page.locator(".result-scene")).to_be_visible()
                        page.locator("#ledger-reset").tap()
                        expect(page.locator(".schedule-scene")).to_be_visible()
                    if motion=="reduce":
                        page.locator("#ledger-play").click()
                        expect(page.locator("#guide-review")).to_be_checked()
                        page.locator("#ledger-play").click()
                        expect(page.locator("#guide-worker")).to_be_checked()
                        page.locator("#ledger-play").click()
                        expect(page.locator("#guide-result")).to_be_checked()
                        page.locator("#ledger-reset").click()
                        assert page.locator("body").get_attribute("data-motion")=="off"
                        assert page.locator(".field-guide").evaluate("e=>!e.getAnimations({subtree:true}).length")
                    else:
                        page.locator("#ledger-play").click()
                        expect(page.locator("#guide-review")).to_be_checked()
                        page.wait_for_timeout(1300)
                        expect(page.locator("#guide-review")).to_be_checked()
                        page.locator("#ledger-play").click()
                        expect(page.locator("#guide-worker")).to_be_checked()
                        page.locator("#ledger-play").click()
                        page.wait_for_timeout(1700)
                        expect(page.locator("#guide-worker")).to_be_checked()
                        page.locator("#ledger-play").click()
                        expect(page.locator("#guide-result")).to_be_checked()
                        page.locator("#ledger-reset").click()
                        page.locator("#ledger-play").click()
                        for name in ("worker","review","result","schedule"):
                            page.locator(f'label[for="guide-{name}"]').click()
                        page.wait_for_timeout(1350)
                        expect(page.locator("#guide-schedule")).to_be_checked()
                        page.locator("#ledger-play").click()
                        page.locator("#motion-toggle").focus()
                        page.keyboard.press("Enter")
                        assert page.locator("body").get_attribute("data-motion")=="off"
                        paused = page.locator("input[name=guide-stop]:checked").get_attribute("id")
                        page.wait_for_timeout(1350)
                        expect(page.locator(f"#{paused}")).to_be_checked()
                    if args.captures and motion=="reduce":
                        page.locator("#guide-review").blur();page.evaluate("window.scrollTo(0,0)")
                        page.screenshot(path=args.captures/f"Daymark-{width}.png",animations="disabled")
                    page.get_by_role("link",name="Try the workbench",exact=True).click()
                    assert urlsplit(page.url).fragment=="demo"
                    for index in range(3):
                        page.locator("#advance").focus()
                        page.keyboard.press("Enter")
                    assert page.locator("#phase").inner_text()=="Complete"
                    assert "Share the revised sketch" in page.locator("#lines").inner_text()
                    assert not faults, faults
                    ctx.close()
                    print(f"{width}px {motion}: keyboard inspection, sample job and zero off-origin requests passed.")
            nojs=browser.new_context(java_script_enabled=False)
            page=nojs.new_page();page.goto(origin)
            page.locator('label[for="guide-result"]').click();expect(page.locator(".result-scene")).to_be_visible()
            nojs.close();browser.close()
    finally:
        server.shutdown();server.server_close()

if __name__ == "__main__":
    main()
