"""The SSRF floor (identity/13 G8). These are the rules that must never widen."""

import asyncio

import httpx
import pytest

from phiuto.gateway import Gateway, GatewayRefused


def _check(gw: Gateway, url: str) -> str:
    try:
        asyncio.run(gw._check_url(url))
    except GatewayRefused as exc:
        return str(exc)
    return ""


@pytest.mark.parametrize("url,why", [
    ("ftp://example.com/x", "scheme"), ("file:///etc/passwd", "scheme"),
    ("http://127.0.0.1/", "IP-literal"), ("http://169.254.169.254/latest/meta-data/", "IP-literal"),
    ("http://[::1]/", "IP-literal"), ("http://localhost/", "internal"), ("http://db.internal/", "internal"),
    ("http://example.com:8080/", "port"), ("https://user:pw@example.com/", "credentials"),
    ("https://www.linkedin.com/in/someone", "deny-listed"), ("https://se.linkedin.com/jobs/1", "deny-listed"),
])
def test_refused_before_any_network(settings, store, url, why):
    gw = Gateway(settings, store, trust_transport=True)
    assert why in _check(gw, url)


def test_check_url_shape_refuses_what_check_url_refuses_before_dns():
    from phiuto.gateway import GatewayRefused, check_url_shape
    check_url_shape("https://acme.se/")                                   # fine
    check_url_shape("https://www.acme.se:443/about?x=1")
    for bad, why in (("ftp://acme.se/", "scheme"), ("https:///", "no host"), ("https://acme.se:8081/", "port"),
                     ("https://user:pw@acme.se/", "credentials"), ("https://www.linkedin.com/in/x", "deny-listed"),
                     ("http://127.0.0.1/", "IP-literal"), ("http://[::1]/", "IP-literal"),
                     ("http://intranet.local/", "internal"), ("http://localhost/", "internal"),
                     # a trailing dot is the root label: the same host to a resolver, which the checks below must not miss
                     ("http://localhost./", "internal"), ("http://LOCALHOST../x", "internal"), ("http://10.0.0.1./", "IP-literal"),
                     ("http://[::1]./", "not a valid"), ("http://[::1", "not a valid"), ("http://foo.internal./", "internal"), ("http://x.local./", "internal"),
                     ("http://./", "no host"), ("https://www.linkedin.com./in/x", "deny-listed"),
                     # the spellings inet_aton reads as an address: short, octal, hex, fullwidth; and a host with a control byte
                     ("https://127.1/", "IP-literal"), ("https://0x7f.1/", "IP-literal"), ("https://0177.1/", "IP-literal"),
                     ("https://10.1/", "IP-literal"), ("https://\uff11\uff12\uff17.\uff11/", "IP-literal"),
                     ("https://a.se\x00b/", "not a valid"), ("http://a.se:abc/", "not a valid")):
        with pytest.raises(GatewayRefused, match=why):
            check_url_shape(bad)


def test_a_public_name_that_resolves_to_a_private_address_is_refused(settings, store, monkeypatch):
    gw = Gateway(settings, store)

    async def scenario() -> str:
        async def fake(host, port, **kw):
            return [(2, 1, 6, "", ("10.0.0.5", 0))]
        monkeypatch.setattr(gw.resolver, "_lookup", fake)      # the run's resolver: what DNS answers for a name
        try:
            await gw._check_url("https://looks-public.example.com/")
        except GatewayRefused as exc:
            return str(exc)
        return ""
    assert "non-public address" in asyncio.run(scenario())


def test_every_redirect_hop_is_revalidated(settings, store):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "https://www.linkedin.com/in/someone"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    result = asyncio.run(gw.fetch("https://innocent.example/go"))
    assert result.outcome == "gateway_refused" and "deny-listed" in result.detail


def test_robots_disallow_is_honoured(settings, store):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private", headers={"content-type": "text/plain"})
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://site.example/private/x")).outcome == "robots_refused"
    assert asyncio.run(gw.fetch("https://site.example/public")).ok


def test_robots_txt_behind_an_apex_to_www_redirect_is_read_not_ignored(settings, store):
    """RFC 9309 §2.3.1.2 — a robots.txt redirect is followed, up to five hops. The client here
    deliberately does not follow redirects (every hop is policy-checked by hand), so parsing only
    a direct 200 turned the commonest deployment on the web — apex redirecting to www — into
    "this host published no rules".

    The ``Text/Plain`` here is deliberate: media types are case-insensitive (RFC 9110 §8.3.1), and
    a case-sensitive content-type gate turned perfectly readable rules into "unparseable" — which
    refuses the whole origin for the run.
    """
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            if request.url.host == "site.example":
                return httpx.Response(301, headers={"location": "https://www.site.example/robots.txt"})
            return httpx.Response(200, text="User-agent: *\nDisallow: /private",
                                  headers={"content-type": "Text/Plain; charset=UTF-8"})
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://site.example/private/x")).outcome == "robots_refused"
    assert asyncio.run(gw.fetch("https://site.example/public")).ok


def _web(settings, store, answers) -> Gateway:
    """A gateway over a web of ``answers``: address -> body, or a redirect ``-> address``, or an exception; robots.txt
    follows its origin's front page (a server that is not there, or sends http to https, does so for every address)."""
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        said = answers.get(url)
        if said is None and request.url.path == "/robots.txt":
            said = answers.get(url.removesuffix("robots.txt"))
            if isinstance(said, str):
                said = f"{said}robots.txt" if said.startswith("-> ") else httpx.Response(404)
        if isinstance(said, Exception):
            raise said
        if isinstance(said, httpx.Response) or said is None:
            return said or httpx.Response(404)
        if said.startswith("-> "):
            return httpx.Response(301, headers={"location": said[3:]})
        kind = "text/plain" if request.url.path == "/robots.txt" else "text/html"
        return httpx.Response(200, text=said, headers={"content-type": kind})
    return Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)


def test_the_rules_of_an_http_address_that_is_upgraded_to_https_are_read_not_refused(settings, store):
    """Nearly every site answers http by redirecting to https, robots.txt included, and registers, maps and lists still
    write ``http://``. Called "redirects to another scheme", that refused every such company as having no website."""
    gw = _web(settings, store, {
        "http://site.example/": "-> https://site.example/", "https://site.example/": "<p>hello</p>",
        "http://site.example/private": "-> https://site.example/private",
        "https://site.example/robots.txt": "User-agent: *\nDisallow: /private"})
    page = asyncio.run(gw.fetch("http://site.example/"))
    assert page.ok and page.final_url == "https://site.example/"
    refused = asyncio.run(gw.fetch("http://site.example/private"))
    assert refused.outcome == "robots_refused" and refused.detail == "disallowed by robots.txt" and not refused.unreached


def test_rules_for_an_https_address_that_arrive_over_http_are_not_relied_on(settings, store):
    gw = _web(settings, store, {"https://site.example/": "-> http://site.example/", "http://site.example/": "<p>hello</p>"})
    page = asyncio.run(gw.fetch("https://site.example/"))
    assert page.outcome == "robots_refused" and "without https" in page.detail and page.unreached and not page.transient


_GONE = httpx.ConnectError("refused")


@pytest.mark.parametrize("asked,answers,lands", [
    # only at www.; no https at all; both; www. written for a site that has none; https that only leads back to http
    ("https://site.example/", {"https://site.example/": _GONE, "https://www.site.example/": "<p>us</p>"},
     "https://www.site.example/"),
    ("https://site.example/", {"https://site.example/": _GONE, "https://www.site.example/": _GONE,
                               "http://site.example/": "<p>us</p>"}, "http://site.example/"),
    ("https://site.example/", {"https://site.example/": _GONE, "https://www.site.example/": _GONE,
                               "http://site.example/": _GONE, "http://www.site.example/": "<p>us</p>"},
     "http://www.site.example/"),
    ("https://www.site.example/", {"https://www.site.example/": _GONE, "https://site.example/": "<p>us</p>"},
     "https://site.example/"),
    ("https://site.example/", {"https://site.example/": "-> http://site.example/", "https://www.site.example/": _GONE,
                               "http://site.example/": "<p>us</p>"}, "http://site.example/"),
    ("http://site.example/sv?a=1", {"http://site.example/": _GONE, "http://site.example/sv?a=1": _GONE,
                                    "https://site.example/sv?a=1": "<p>us</p>"}, "https://site.example/sv?a=1"),
])
def test_a_front_page_is_found_at_the_sites_other_address(settings, store, asked, answers, lands):
    from phiuto.gateway import front_page
    page = asyncio.run(front_page(_web(settings, store, answers), asked))
    assert page.ok and page.final_url == lands


def test_the_first_server_that_answers_settles_the_front_page(settings, store):
    """A refusal at one address is never gone around at another, a site with one host is asked at that host only, and a
    site that answers nowhere is reported by the address that was asked for."""
    from phiuto.gateway import _other_doors, front_page
    asked: list[str] = []

    def gateway(answers) -> Gateway:
        gw = _web(settings, store, answers)
        fetch = gw.fetch

        async def noted(url: str, **kw):
            asked.append(url)
            return await fetch(url, **kw)
        gw.fetch = noted
        return gw

    us = {f"{scheme}://{host}/": "<p>us</p>" for scheme in ("http", "https") for host in ("site.example", "www.site.example")}
    rules = gateway({**us, "https://site.example/robots.txt": "User-agent: *\nDisallow: /"})
    assert asyncio.run(front_page(rules, "https://site.example/")).detail == "disallowed by robots.txt"
    busy = gateway({**us, "https://site.example/robots.txt": httpx.Response(503)})
    assert asyncio.run(front_page(busy, "https://site.example/")).transient
    assert asked == ["https://site.example/"] * 2
    refused_there = gateway({**us, "https://site.example/": _GONE,
                             "https://www.site.example/robots.txt": "User-agent: *\nDisallow: /"})
    assert asyncio.run(front_page(refused_there, "https://site.example/")).detail == "disallowed by robots.txt"
    asked.clear()
    nowhere = asyncio.run(front_page(gateway(dict.fromkeys(us, _GONE)), "https://site.example/"))
    assert nowhere.url == "https://site.example/" and nowhere.unreached and len(asked) == 4
    assert _other_doors("https://shop.site.example/") == ["http://shop.site.example/"]
    assert _other_doors("https://acme.netlify.app/") == ["http://acme.netlify.app/"]
    assert _other_doors("https://site.example:443/") == _other_doors("upload://x/y") == []


def test_a_site_whose_connection_broke_off_is_read_again(settings, store):
    """robots.txt is the first thing asked of a site, so a broken connection is nearly always met there; the one more
    reading of a company whose page gave out passed over it as if the site had refused."""
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] <= 4:                 # every address of the site, once
            raise httpx.ConnectError("reset")
        return httpx.Response(404) if request.url.path == "/robots.txt" else httpx.Response(
            200, text="<p>hello</p>", headers={"content-type": "text/html"})

    async def scenario() -> None:
        from phiuto.gateway import front_page
        gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
        assert (await front_page(gw, "https://site.example/")).transient
        assert gw.forget_passing_failure("https://site.example/")
        assert (await front_page(gw, "https://site.example/")).ok
        assert not gw.forget_passing_failure("https://site.example/")          # nothing passing is left to forget
        ruled = _web(settings, store, {"https://ruled.example/robots.txt": "User-agent: *\nDisallow: /"})
        assert not (await ruled.fetch("https://ruled.example/")).ok
        assert not ruled.forget_passing_failure("https://ruled.example/")      # a rule is not a failure
    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["binary/octet-stream", "application/octet-stream"])
def test_robots_rules_sent_without_saying_what_they_are_are_read(settings, store, kind):
    """A storage bucket's default type: refusing the whole site for it left out companies whose rules allow the visit."""
    gw = _web(settings, store, {
        "https://site.example/robots.txt": httpx.Response(200, headers={"content-type": kind}, text="User-agent: *\nDisallow: /private"),
        "https://site.example/": "Vi bygger bryggor. " * 20})
    assert asyncio.run(gw.fetch("https://site.example/")).ok
    assert asyncio.run(gw.fetch("https://site.example/private")).detail == "disallowed by robots.txt"


@pytest.mark.parametrize("status", [500, 503, 429])
def test_robots_txt_we_could_not_read_disallows_rather_than_allows(settings, store, status):
    """RFC 9309 §2.3.1.4 — 5xx means a complete disallow, and 429 is the same answer wearing a
    different number. "No rules published" (404) and "we could not read the rules" are different
    facts; collapsing both to "fetch everything" is the fail-open direction."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(status, text="try later", headers={"content-type": "text/plain"})
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://unwell.example/anything")).outcome == "robots_refused"


def test_a_momentary_robots_txt_failure_is_not_remembered_for_the_whole_run(settings, store):
    """The disallow-all above is right for the fetch that met the 503 — but a 503, a 429 or a reset
    is a fact about one second, not about the origin. Caching it would refuse every later page of
    that host for the rest of the run, losing a whole domain to one hiccup. So the transient
    verdict applies to that fetch and the next one asks again; only a parsed parser and the 4xx
    "no rules published" are remembered."""
    asked = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            asked["n"] += 1
            if asked["n"] == 1:
                return httpx.Response(503, text="try later", headers={"content-type": "text/plain"})
            return httpx.Response(200, text="User-agent: *\nDisallow: /private",
                                  headers={"content-type": "TEXT/PLAIN"})
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://flaky.example/first")).outcome == "robots_refused"
    assert asyncio.run(gw.fetch("https://flaky.example/public")).ok                              # re-asked
    assert asyncio.run(gw.fetch("https://flaky.example/private/x")).outcome == "robots_refused"  # rules honoured
    assert asked["n"] == 2, "the rules that did arrive were not cached"


def test_the_one_url_in_flight_during_a_robots_hiccup_is_not_retried_in_the_same_run(settings, store):
    """The deliberate edge of the rule above, pinned so a later reader does not mistake it for the
    bug it looks like. The origin's rules are re-asked for every *other* URL, but ``fetch`` memoises
    every verdict in ``_run_cache`` by URL — so the single URL that was in flight while robots.txt
    returned 503 keeps its refusal for the run, even once the real rules arrive and allow it. One
    attempt per URL per run is the intent: several stages ask for the same page and must get the
    same answer at the cost of one fetch. Widening this is a decision, not a bug fix."""
    asked = {"robots": 0, "pages": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            asked["robots"] += 1
            if asked["robots"] == 1:
                return httpx.Response(503, text="try later", headers={"content-type": "text/plain"})
            return httpx.Response(200, text="User-agent: *\nAllow: /", headers={"content-type": "text/plain"})
        asked["pages"] += 1
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://flaky.example/caught-out")).outcome == "robots_refused"
    assert asyncio.run(gw.fetch("https://flaky.example/later")).ok, "the rules were not re-asked for"
    again = asyncio.run(gw.fetch("https://flaky.example/caught-out"))
    assert again.outcome == "robots_refused", "behaviour changed: update the comment in _robots_allows too"
    assert asked["pages"] == 1 and asked["robots"] == 2, "the refused url was re-fetched"
    assert gw.cache_hits == 1, "the second ask was not served from the run cache"


def test_a_robots_txt_that_never_arrives_disallows(settings, store):
    """A connection reset or a timeout is not consent either."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            raise httpx.ConnectError("connection reset", request=request)
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://silent.example/anything")).outcome == "robots_refused"


def test_a_robots_txt_redirect_chain_that_never_terminates_disallows(settings, store):
    """Five hops, then stop — and stopping means "we could not read the rules", not "there are none"."""
    hops = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            hops["n"] += 1
            return httpx.Response(302, headers={"location": f"https://h{hops['n']}.example/robots.txt"})
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://loop.example/anything")).outcome == "robots_refused"
    assert hops["n"] <= 6                       # the first request plus at most five redirects


def test_a_missing_robots_txt_still_means_no_rules_not_a_refusal(settings, store):
    """The other half of the same distinction: 404/410 is a host saying it published nothing."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://bare.example/anything")).ok


def test_the_gateway_client_ignores_environment_proxy_variables(settings, store):
    """Whatever HTTP(S)_PROXY happens to be set where the engine runs must not get to route a
    client's traffic — the egress path is chosen here, not by the environment."""
    gw = Gateway(settings, store, trust_transport=True)
    assert gw._client.trust_env is False


def test_oversized_and_non_html_bodies_are_refused(settings, store):
    settings.fetch_max_bytes = 1000

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/big":
            return httpx.Response(200, text="x" * 5000, headers={"content-type": "text/html"})
        if request.url.path == "/pdf":
            return httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})
        return httpx.Response(404)
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://site.example/big")).outcome == "too_large"
    assert asyncio.run(gw.fetch("https://site.example/pdf")).outcome == "not_html"


def test_rss_and_atom_are_pages_to_the_gateway_and_are_capped_like_any_other(settings, store):
    """The newsroom study reads a company's feed (X1 wiring, 2026-09-30): rss and atom are read, and the same size cap and
    content check apply — a feed is somebody else's bytes like any page."""
    settings.fetch_max_bytes = 1000

    def handler(request: httpx.Request) -> httpx.Response:
        kinds = {"/rss": "application/rss+xml; charset=UTF-8", "/atom": "application/atom+xml", "/bytes": "application/octet-stream"}
        body = "<rss>" + "x" * (5000 if request.url.path == "/huge" else 10) + "</rss>"
        ctype = "application/rss+xml" if request.url.path == "/huge" else kinds.get(request.url.path, "text/html")
        return httpx.Response(200, text=body, headers={"content-type": ctype})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert [asyncio.run(gw.fetch(f"https://site.example{p}")).outcome for p in ("/rss", "/atom")] == ["ok", "ok"]
    assert asyncio.run(gw.fetch("https://site.example/huge")).outcome == "too_large"
    assert asyncio.run(gw.fetch("https://site.example/bytes")).outcome == "not_html"


def test_a_domain_that_does_not_exist_is_an_error_not_a_refusal(settings, store, monkeypatch):
    gw = Gateway(settings, store)

    async def scenario():
        async def fake(host, port, **kw):
            raise OSError("nodename nor servname provided")
        monkeypatch.setattr(gw.resolver, "_lookup", fake)
        return await gw.fetch("https://no-such-company.example/")
    result = asyncio.run(scenario())
    assert result.outcome == "error" and "does not exist" in result.detail and gw.refused == 0


@pytest.mark.parametrize("literal,public", [
    ("93.184.216.34", True), ("2606:2800:220:1:248:1893:25c8:1946", True),
    ("169.254.169.254", False), ("10.0.0.5", False), ("127.0.0.1", False), ("100.64.0.1", False),
    ("::1", False), ("fe80::1", False), ("fd00:ec2::254", False),
    ("::ffff:169.254.169.254", False),       # v4-mapped: judged by the address inside
    ("64:ff9b::a9fe:a9fe", False),           # NAT64 of the metadata service — `ipaddress` alone calls this global
    ("64:ff9b::5db8:d822", True),            # NAT64 of a public address stays public
    ("224.0.0.251", False), ("ff02::fb", False),   # multicast, v4 and v6
])
def test_one_definition_of_a_public_address_for_the_gateway_and_the_browser_guard(literal, public):
    from phiuto.scraping import is_public_address
    assert is_public_address(literal) is public


def test_a_name_resolving_to_the_nat64_form_of_the_metadata_service_is_refused(settings, store, monkeypatch):
    gw = Gateway(settings, store)

    async def scenario() -> str:
        async def fake(host, port, **kw):
            return [(30, 1, 6, "", ("64:ff9b::a9fe:a9fe", 0, 0, 0))]
        monkeypatch.setattr(gw.resolver, "_lookup", fake)
        try:
            await gw._check_url("https://meta.attacker.example/")
        except GatewayRefused as exc:
            return str(exc)
        return ""
    assert "non-public address" in asyncio.run(scenario())


def test_an_endless_robots_txt_costs_a_bounded_read_not_the_process_memory(settings, store):
    from phiuto import gateway as gateway_module
    served = {"bytes": 0}

    class Endless(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"User-agent: *\nDisallow: /private\n"
            while True:                                   # a host that never stops talking
                served["bytes"] += 65536
                yield b"#" * 65535 + b"\n"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, stream=Endless(), headers={"content-type": "text/plain"})
        return httpx.Response(200, text="<p>hello</p>", headers={"content-type": "text/html"})
    gw = Gateway(settings, store, transport=httpx.MockTransport(handler), trust_transport=True)
    assert asyncio.run(gw.fetch("https://chatty.example/private/x")).outcome == "robots_refused"   # the rules it did read still hold
    assert served["bytes"] <= gateway_module._ROBOTS_MAX_BYTES + 2 * 65536


def test_a_fixture_page_prints_the_date_its_days_ago_marker_stands_for(tmp_path):
    """Offline fixtures write dates as ``@-Nd``, as the model's fixtures do (``offline._days_ago``): the page prints the
    SAME date the signal carries, so the golden run keeps the signal's date on any day (Q1 item 1 drops a date the page
    does not print)."""
    from datetime import date, timedelta

    from phiuto.gateway import fixture_transport

    page = tmp_path / "news.example"
    page.mkdir()
    (page / "post.html").write_text("<p>Publicerad @-20d och @-9d, men inte @-d, @20d eller @-20dagar</p>", encoding="utf-8")

    async def fetch() -> str:
        async with httpx.AsyncClient(transport=fixture_transport(tmp_path)) as client:
            return (await client.get("https://news.example/post")).text

    printed = asyncio.run(fetch())
    old, new = (date.today() - timedelta(days=20)).isoformat(), (date.today() - timedelta(days=9)).isoformat()
    assert printed == f"<p>Publicerad {old} och {new}, men inte @-d, @20d eller @-20dagar</p>"


def test_a_flood_of_fetches_to_one_domain_never_waits_longer_than_the_politeness_cap(monkeypatch):
    from phiuto import gateway
    slept: list[float] = []

    async def fake_sleep(d):
        slept.append(d)
    monkeypatch.setattr(gateway.asyncio, "sleep", fake_sleep)
    gateway._DOMAIN_NEXT_SLOT.clear()
    g = gateway.Gateway.__new__(gateway.Gateway)
    g.s = type("S", (), {"per_domain_interval_s": 5.0})()
    g._skip_dns = False
    refused = 0
    for _ in range(40):
        try:
            asyncio.run(g._politeness("https://flood.example/x"))
        except gateway.GatewayRefused:
            refused += 1
    assert slept and max(slept) <= gateway._MAX_POLITE_WAIT_S + 0.5
    # a full queue REFUSES: clamping would release every later fetch at the same instant (a burst at one prospect)
    assert refused >= 30 and len({round(d, 1) for d in slept}) == len(slept)


def test_tenants_of_one_hosting_platform_do_not_queue_behind_each_other(monkeypatch):
    """The politeness slot is the SITE's (``urls.isolated_site``): with one slot a second for all of herokuapp.com across every
    visitor, the small companies that live on a platform queued behind strangers and the full queue refused their pages as
    "busy". The same tenant still waits for itself."""
    from phiuto import gateway
    slept: list[float] = []

    async def fake_sleep(d):
        slept.append(d)
    monkeypatch.setattr(gateway.asyncio, "sleep", fake_sleep)
    gateway._DOMAIN_NEXT_SLOT.clear()
    g = gateway.Gateway.__new__(gateway.Gateway)
    g.s = type("S", (), {"per_domain_interval_s": 1.0})()
    g._skip_dns = False
    for i in range(40):
        asyncio.run(g._politeness(f"https://tenant{i}.herokuapp.com/x"))    # none refused, none made to wait
    assert slept == []
    asyncio.run(g._politeness("https://tenant0.herokuapp.com/y"))            # one tenant is one server: it is spaced
    assert len(slept) == 1


@pytest.mark.parametrize("raw", ["http://[::1", "https://a\uff03b.com/", "http://[x/y.xml", "https://good.test/\ud800"])
def test_a_malformed_address_named_by_a_page_is_a_refusal_not_an_exception(settings, store, raw):
    """A seller's sitemap or link can name any string; one that is not a URL must cost that fetch, not the company's whole assessment."""
    gw = Gateway(settings, store, trust_transport=True)
    result = asyncio.run(gw.fetch(raw))
    assert result.outcome == "gateway_refused"


def test_a_real_domain_with_a_numeric_label_is_not_mistaken_for_an_address():
    from phiuto.gateway import check_url_shape
    check_url_shape("https://123.se/")
    check_url_shape("https://1.2.3.4.se/")
