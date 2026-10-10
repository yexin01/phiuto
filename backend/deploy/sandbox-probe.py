"""Is Chromium's sandbox really on, on THIS host? Run it inside the app container:

    docker compose exec -T app python - < sandbox-probe.py ; echo "exit=$?"

It launches Chromium the way Scrapling does (the full `chromium` channel, a persistent context)
with `chromium_sandbox=True`, renders a `data:` URL — no network is touched — and then looks at
the browser's own process tree:

  * the main process must NOT carry `--no-sandbox`;
  * some Chromium processes must live in a DIFFERENT user namespace from this script — that is
    the namespace sandbox doing its job.

Why you should run it: the sandbox depends on the HOST, not only on the image. It needs the
seccomp profile and CAP_SYS_CHROOT from docker-compose.yml, and a kernel that lets an
unprivileged process create user namespaces. It passed under Docker Desktop (2026-09-21), and on
2026-10-06 on Ubuntu 24.04.4 (kernel 6.8.0-134, with kernel.apparmor_restrict_unprivileged_userns = 1 and Docker's
docker-default profile: no denial, no extra profile) and on Debian 13, both arm64 virtual machines. It was NOT run at
a hosting provider or on x86-64; some kernels restrict unprivileged user namespaces (sysctl, AppArmor), and then
Chromium answers "sandboxing failed".

Exit 0 = rendered with the sandbox active. Exit 1 = anything else; the reason is printed.
If it fails, do not quietly set PHIUTO_CHROMIUM_SANDBOX=0. Running hostile pages in an
unsandboxed browser next to personal data is a decision — make it on purpose and write it down.
"""

from __future__ import annotations

import glob
import os
import shutil
import sys
import tempfile

from playwright.sync_api import sync_playwright

PAGE = ("data:text/html,<title>probe</title><h1 id=x>rendered</h1>"
        "<script>document.getElementById('x').textContent += ' by js'</script>")


def main() -> int:
    profile = tempfile.mkdtemp(prefix="phiuto-sandbox-probe-")
    try:
        with sync_playwright() as p:
            try:
                ctx = p.chromium.launch_persistent_context(profile, channel="chromium", headless=True,
                                                           chromium_sandbox=True)
            except Exception as exc:  # noqa: BLE001 — the message IS the diagnosis
                text = str(exc)
                hint = "Chromium sandboxing failed" if "andbox" in text else text.splitlines()[0][:200]
                print(f"SANDBOX PROBE FAILED: Chromium did not start with the sandbox on — {hint}", file=sys.stderr)
                return 1
            page = ctx.new_page()
            page.goto(PAGE)
            rendered = page.inner_text("#x")

            mine = os.readlink("/proc/self/ns/user")
            total = elsewhere = 0
            main_argv: list[bytes] | None = None
            for proc in glob.glob("/proc/[0-9]*"):
                try:
                    argv = open(proc + "/cmdline", "rb").read().split(b"\0")
                except OSError:
                    continue
                if b"chrome" not in argv[0]:
                    continue
                total += 1
                if main_argv is None and not any(a.startswith(b"--type=") for a in argv):
                    main_argv = argv
                try:
                    if os.readlink(proc + "/ns/user") != mine:
                        elsewhere += 1
                except OSError:          # not readable from here = it belongs to another user namespace
                    elsewhere += 1
            no_sandbox = any(a == b"--no-sandbox" for a in (main_argv or []))
            ctx.close()
    finally:
        shutil.rmtree(profile, ignore_errors=True)

    print(f"rendered: {rendered!r}")
    print(f"chromium processes: {total} · in a different user namespace: {elsewhere}")
    print(f"--no-sandbox on the main process: {no_sandbox}")
    if rendered != "rendered by js" or no_sandbox or elsewhere == 0:
        print("SANDBOX PROBE FAILED: Chromium ran, but NOT sandboxed.", file=sys.stderr)
        return 1
    print("SANDBOX PROBE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
