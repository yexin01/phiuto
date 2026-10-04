"""A page rendered in Chromium cannot open a WebSocket.

The render guard is `page.route`, and Playwright's page routes never see WebSocket traffic. Without a route of
its own, a hostile page could open ws:// to a loopback or private address and read the answer into the DOM, and
from there into a prompt (the 2026-09-28 audit's ssrf-03, reproduced 2026-09-29). Nothing Phiuto reads needs a
live socket, so every one is refused, public hosts included.
"""

import asyncio

from playwright.async_api import async_playwright

from tests.test_scraping_live import Site, _gateway


def _hostile(secret_port: int) -> str:
    # a JavaScript shell, so the gateway escalates to the browser tier at all (same shape as the service-worker test)
    return ("<html><head></head><body><div id=app></div><script>"
            "document.getElementById('app').innerHTML='<p>'+'Vi tillverkar saker. '.repeat(12)+'</p>';"
            f"try {{ new WebSocket('ws://127.0.0.1:{secret_port}/ws'); }} catch (e) {{}}"
            "</script></body></html>")


async def _bare_browser_visit(url: str) -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(url)
            await page.wait_for_timeout(1500)
        finally:
            await browser.close()


def test_a_rendered_page_cannot_open_a_websocket(tmp_path):
    secret = Site({"/ws": (200, "not a websocket server; the request arriving is the leak")})
    port = int(secret.base.rsplit(":", 1)[1])
    attacker = Site({"/": (200, _hostile(port)), "/robots.txt": (404, "")})
    try:
        # 1. the attack is real, and this test can see it: a browser with no Phiuto code in it opens the socket
        asyncio.run(_bare_browser_visit(attacker.base + "/"))
        assert secret.paths() == ["/ws"], "the fixture cannot detect a WebSocket, so part 2 would prove nothing"
        secret.seen.clear()

        # 2. the production path: gateway -> Scraper -> Chromium. The helper lets the page reach ANY address
        #    through page.route, so only the WebSocket route stands between the page and the socket.
        gw = _gateway(tmp_path)

        async def go():
            try:
                return await gw.fetch(attacker.base + "/", use_cache=False)
            finally:
                await gw.aclose()

        result = asyncio.run(go())
        assert result.tier == "render"            # the browser really ran the page
        assert secret.paths() == []
    finally:
        secret.close()
        attacker.close()
