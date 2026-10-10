"""The browser that renders a stranger's page is not handed the operator's secrets.

Playwright starts Chromium with this process's whole environment unless it is told otherwise, and this
process holds OPENAI_API_KEY, PHIUTO_SECRET and whatever else the operator set. A renderer that a hostile
page has compromised can read the environment block out of its own memory and send it to any public address
the route guard allows. The property is checked twice: on the launch options, and — because a guard one layer
above the real path proves nothing — on the environment of the real Chromium processes, reached through the
path production takes (gateway -> Scraper -> Scrapling -> Playwright -> Chromium).
"""

import asyncio
import os
import subprocess

import pytest

from phiuto.config import Settings
from phiuto.scraping import _BROWSER_ENV, Scraper
from tests.test_scraping_live import SPA, Site, _gateway


@pytest.fixture(autouse=True)
def _keep_the_browser_open_for_inspection(monkeypatch):
    """A render now ends its browser (one per render). These tests read the browser's process while it is open, so the
    end-of-render discard is held back; ``aclose`` still closes it. They test how it is launched, not how long it lives."""
    async def keep(self, attr, session):
        return None
    monkeypatch.setattr(Scraper, "_discard", keep)

# assembled at runtime, never written as a literal: a quoted secret-shaped string trips the repo's secret scanner
CANARY = "canary-" + "s" * 32
SECRET_NAMES = ("OPENAI_API_KEY", "PHIUTO_SECRET", "PHIUTO_SECRET_PREVIOUS", "REDDIT_CLIENT_SECRET",
                "SEARXNG_SECRET", "SOME_FUTURE_API_TOKEN")


async def _allow(url: str) -> bool:
    return True


def test_the_browser_is_launched_with_an_allowlisted_environment(monkeypatch):
    for name in SECRET_NAMES:
        monkeypatch.setenv(name, CANARY)
    monkeypatch.setenv("PATH", "/usr/bin")
    env = Scraper(Settings(), _allow)._browser_kwargs(stealth=False, egress="http://127.0.0.1:1")["additional_args"]["env"]
    assert CANARY not in "".join(env.values())
    assert set(env) <= set(_BROWSER_ENV) and env["PATH"] == "/usr/bin"


def test_a_session_behind_a_proxy_rotator_gets_no_launch_environment():
    # with a rotator Scrapling launches a browser and builds a context per request, and new_context()
    # rejects `env` — an option that is valid only where one persistent context is launched
    scraper = Scraper(Settings(stealth=True, stealth_proxies=["http://127.0.0.1:9"]), _allow)
    assert "env" not in scraper._browser_kwargs(stealth=True)["additional_args"]


def _process_table() -> dict[int, tuple[int, str]]:
    """pid -> (parent pid, command line). Reads /proc where it exists (Linux, and the slim CI image that has
    no `ps`), and `ps` elsewhere (macOS)."""
    table: dict[int, tuple[int, str]] = {}
    if os.path.isdir("/proc/self"):
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            try:
                with open(f"/proc/{name}/stat", "rb") as fh:
                    stat = fh.read().decode("utf-8", "replace")
                with open(f"/proc/{name}/cmdline", "rb") as fh:
                    cmd = fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            except OSError:                                       # the process ended while we were looking
                continue
            table[int(name)] = (int(stat.rsplit(")", 1)[1].split()[1]), cmd)          # field 4, after "(comm)"
        return table
    listing = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True, check=True).stdout
    for line in listing.splitlines():
        if line.strip():
            pid, ppid, cmd = line.split(None, 2)
            table[int(pid)] = (int(ppid), cmd)
    return table


def _descendants(root: int, table: dict[int, tuple[int, str]]) -> list[int]:
    children: dict[int, list[int]] = {}
    for pid, (ppid, _cmd) in table.items():
        children.setdefault(ppid, []).append(pid)
    found, todo = [], [root]
    while todo:
        for child in children.get(todo.pop(), []):
            found.append(child)
            todo.append(child)
    return found


def _environment_of(pid: int) -> str:
    try:
        with open(f"/proc/{pid}/environ", "rb") as fh:          # Linux
            return fh.read().replace(b"\0", b"\n").decode("utf-8", "replace")
    except OSError:
        out = subprocess.run(["ps", "eww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True)
        return out.stdout                                        # macOS: `e` appends the environment


def _chromium_environments() -> dict[int, str]:
    table = _process_table()
    return {pid: _environment_of(pid) for pid in _descendants(os.getpid(), table)
            if "chrom" in table[pid][1].lower() and "node" not in table[pid][1].split(None, 1)[0].lower()}


def test_no_chromium_process_holds_the_operators_secrets(tmp_path, monkeypatch):
    for name in SECRET_NAMES:
        monkeypatch.setenv(name, CANARY)
    site = Site({"/spa": (200, SPA), "/robots.txt": (200, "User-agent: *\nAllow: /\n"),
                 "/a.js": (200, ""), "/b.js": (200, ""), "/c.js": (200, "")})

    async def render_and_look() -> dict[int, str]:
        gw = _gateway(tmp_path)
        try:
            result = await gw.fetch(site.base + "/spa", use_cache=False)
            assert result.ok and result.tier == "render"        # the real browser tier ran
            return _chromium_environments()                       # ...and is still open here
        finally:
            await gw.aclose()

    try:
        environments = asyncio.run(render_and_look())
    finally:
        site.close()
    assert environments, "no Chromium process was found under this test — the check would prove nothing"
    leaked = [pid for pid, env in environments.items() if CANARY in env]
    assert not leaked, f"processes {leaked} hold the secret in their environment"
    assert any("PATH=" in env for env in environments.values()), "the environment could not be read"


def _chromium_command_lines() -> list[str]:
    table = _process_table()
    return [table[pid][1] for pid in _descendants(os.getpid(), table)
            if "chrom" in table[pid][1].lower() and "node" not in table[pid][1].split(None, 1)[0].lower()]


def _render_and_read_command_lines(tmp_path, **settings) -> list[str]:
    site = Site({"/spa": (200, SPA), "/robots.txt": (200, "User-agent: *\nAllow: /\n"),
                 "/a.js": (200, ""), "/b.js": (200, ""), "/c.js": (200, "")})

    async def go() -> list[str]:
        gw = _gateway(tmp_path, **settings)
        try:
            result = await gw.fetch(site.base + "/spa", use_cache=False)
            assert result.ok and result.tier == "render"
            return _chromium_command_lines()
        finally:
            await gw.aclose()
    try:
        return asyncio.run(go())
    finally:
        site.close()


def test_the_chromium_the_scraper_launches_is_sandboxed_when_the_server_says_so_and_not_otherwise(tmp_path):
    """egress-07: ``sandbox-probe.py`` proves the HOST can sandbox; this proves the browser the Scraper actually builds does.
    Read from the real processes' command lines on the path production takes (gateway -> Scraper -> Scrapling -> Playwright
    -> Chromium). The unsandboxed run is the control: without it a command line that could not show the flag would pass."""
    off = _render_and_read_command_lines(tmp_path / "off")
    assert off, "no Chromium process was found — the check would prove nothing"
    assert any("--no-sandbox" in line for line in off), "the control: Playwright's default must be visible as --no-sandbox"
    on = _render_and_read_command_lines(tmp_path / "on", extra={"chromium_sandbox": "1"})
    assert on, "no Chromium process was found with the sandbox on"
    assert not any("--no-sandbox" in line for line in on), [line[:200] for line in on if "--no-sandbox" in line]
