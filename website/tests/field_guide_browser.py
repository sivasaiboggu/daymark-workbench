"""Optional end-to-end test: python tests/field_guide_browser.py [--browser PATH]."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Path to an existing Chromium executable")
    parser.add_argument("--captures", type=Path, help="Optional screenshot output directory")
    args = parser.parse_args()
    if args.captures:
        args.captures.mkdir(exist_ok=True, parents=True)
    root = Path(__file__).resolve().parents[1] / "dist"
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)))
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=args.browser)
            for width, height in ((1365,900),(390,844),(320,740)):
                for motion in ("reduce", "no-preference"):
                    ctx = browser.new_context(viewport={"width":width,"height":height},reduced_motion=motion,device_scale_factor=1)
                    page = ctx.new_page()
                    faults = []
                    def gate(route):
                        if not route.request.url.startswith(origin):
                            faults.append(route.request.url)
                            return route.abort()
                        return route.continue_()
                    page.route("**/*",gate)
                    page.on("pageerror",lambda error: faults.append(str(error)))
                    page.on("response",lambda response: faults.append(response.url) if response.status>=400 else None)
                    page.goto(origin)
                    check_layout = lambda: page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                    assert check_layout()
                    assert page.get_by_role("link",name="Try the workbench").is_visible()
                    for github in page.locator("a.github").all():
                        assert github.get_attribute("href")=="https://github.com/sivasaiboggu/daymark-workbench"
                    assert not page.locator("a.download[href]").count()
                    assert page.locator(".review-scene").is_visible()
                    page.locator("#guide-review").focus()
                    for key, state in (("ArrowRight","worker"),("ArrowRight","result"),("ArrowRight","review")):
                        page.keyboard.press(key)
                        assert page.locator(f"#guide-{state}").is_checked()
                        assert page.locator(f".{state}-scene").is_visible()
                        assert page.locator(".guide-scene:visible").count()==1 and check_layout()
                        if state=="result":
                            with page.expect_download() as download:
                                page.locator(".example-file").click()
                            assert Path(download.value.path()).read_text()=="Compass card\nField map\nTide chart\n"
                            page.locator("#guide-result").focus()
                        if args.captures and width==1365 and motion=="reduce":
                            page.locator(".field-guide").screenshot(path=args.captures/f"Daymark-{state}.png",animations="disabled")
                    if motion=="reduce":
                        assert page.locator("body").get_attribute("data-motion")=="off"
                        assert page.locator(".field-guide").evaluate("e=>!e.getAnimations({subtree:true}).length")
                    else:
                        page.locator("#motion-toggle").click()
                        assert page.locator("body").get_attribute("data-motion")=="off"
                    if args.captures and motion=="reduce":
                        page.locator("#guide-review").blur();page.evaluate("window.scrollTo(0,0)")
                        page.screenshot(path=args.captures/f"Daymark-{width}.png",animations="disabled")
                    page.get_by_role("link",name="Try the workbench").click()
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
            page.locator('label[for="guide-result"]').click();assert page.locator(".result-scene").is_visible()
            nojs.close();browser.close()
    finally:
        server.shutdown();server.server_close()

if __name__ == "__main__":
    main()
