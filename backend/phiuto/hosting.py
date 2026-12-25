"""Deployment mode — the local demo, the hosted product, or the public scout (``docs/adr/0011``, ``0013``).

``PHIUTO_MODE=local`` (the default) is the demo ``docs/adr/0009`` describes: loopback only, no
login, the key from ``backend/.env``. ``PHIUTO_MODE=hosted`` is the product for external clients:
accounts, one workspace per client. ``PHIUTO_MODE=public`` is the v1.0 scout
(``docs/superpowers/plans/2026-09-28-phiuto-v1-public-scout.md``): no accounts and no cookie — anyone
starts a run with only a website, each run in a workspace of its own, from the one site origin that
may call it cross-origin, under a service-wide daily € ceiling.

Every run in every mode spends the **operator's own** ``OPENAI_API_KEY``
(``docs/superpowers/specs/2026-09-23-phiuto-key-zero-cost-client-design.md`` §12); no
request carries a key, and both internet-facing modes need one to boot at all.

``hosted`` keeps meaning "accounts". What hosted and public share — they answer the internet — is
:attr:`Hosting.internet_facing`, and every guard that protects an internet-facing server reads that,
never ``hosted``: read as "not hosted", a public server would fall back to the local demo's rules.

These settings are deliberately *not* fields on :class:`phiuto.config.Settings`. ``Settings``
travels into every run and every stage; nothing in here may — above all not ``secret``.

Both internet-facing modes refuse to boot when they are misconfigured. A half-configured
internet-facing service is worse than one that does not start, so every check below is a hard error
with a plain message, and every problem is reported at once.

Both render pages they did not choose, so both must say how Chromium runs — its sandbox on, or off by a recorded
acknowledgement (:func:`_sandbox_answer`; B1c REVISION 6). A public server runs whatever website a stranger types,
so it has gates of its own (ledger Rulings 18 REVISED, 49, 66; ``_public_fields``): the operator's word that the
egress firewall is in force, no Fly, no proxy trust that believes every address, a crawler contact, and a run
envelope one visitor's share of the day can pay for — then, once all of that holds, a tripwire that dials the cloud
metadata address (:func:`metadata_reachable`).
"""

from __future__ import annotations

import ipaddress
import math
import socket
from dataclasses import dataclass, field
from typing import Any, Literal, Mapping
from urllib.parse import urlparse, urlsplit

from .config import FLAG_YES, OFFLINE_YES, Settings, env_flag, env_float, load_env
from .publicplane import LIVE_STREAMS_MAX
from .redact import looks_like_key

_FALSY = {"0", "false", "no", "off"}
_LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}
MIN_SECRET_CHARS = 32
TERMS_VERSION = "2026-12-25-draft"   # bump when docs/legal/processor-terms or the sign-up acceptance text changes


class HostingConfigError(RuntimeError):
    """Hosted mode was asked for but cannot be started safely."""


@dataclass(frozen=True)
class Hosting:
    mode: Literal["local", "hosted", "public"] = "local"
    public_url: str = ""
    allowed_hosts: tuple[str, ...] = ()
    secret: str = field(default="", repr=False)
    # PHIUTO_SECRET_PREVIOUS (comma list). The erasure index holds only peppered hashes, and the
    # pepper is derived from the secret — so rotating the secret would silently forget every person
    # who asked to be erased, and nothing can re-apply an erasure from a hash. Secrets listed here
    # keep their old hashes recognised. Sessions are NOT honoured under an old secret: a rotation
    # signs everyone out, which is the point of rotating.
    previous_secrets: tuple[str, ...] = field(default=(), repr=False)
    signup: Literal["invite", "open"] = "invite"
    session_days: int = 14
    session_max_days: int = 90      # absolute lifetime: a stolen cookie kept warm must still die
    # one Chromium per run, roughly half a gigabyte each — the cap is a memory decision
    max_runs_global: int = 3
    max_runs_per_workspace: int = 1
    runs_per_day: int = 20
    # clamps on what a client may ask for; the client's own ceiling still applies below these
    max_budget_eur: float = 25.0
    max_minutes: float = 45.0
    upload_max_bytes: int = 25 * 1024 * 1024
    workspace_upload_bytes: int = 200 * 1024 * 1024
    max_documents: int = 40
    # retention classes (identity/12 §6.4): person-bearing results for months, page bodies for days
    retention_days: int = 180
    # Cached page bodies. One is served as it is for 24 hours (``Settings.cache_ttl_hours``) and after that only
    # when its site answers 304, so keeping them for a fortnight was retention with little use — and a fetched
    # page can name anybody. Cached REGISTER answers are company data and keep their own week
    # (``store._REGISTER_CACHE_DAYS``).
    payload_retention_days: int = 2
    chromium_sandbox: bool = False
    # Internet-facing modes, B1c REVISION 6: the operator booted a rendering server WITHOUT Chromium's sandbox by the
    # recorded acknowledgement PHIUTO_CHROMIUM_SANDBOX=0 + PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1 (_sandbox_answer). The
    # server says so at WARNING on every boot.
    sandbox_off_acknowledged: bool = False
    # Requests inside the app at once, every path but the health probe (PHIUTO_LIMIT_CONCURRENCY, 10 .. 10000; in public
    # mode at least the event streams' places plus PUBLIC_REQUEST_ROOM, _room_beside_streams); past it
    # api.middleware.Guards answers 503 at once instead of holding every slow client (HANDOFF §6 "Streams and bodies"). It was
    # uvicorn's limit_concurrency, which refused the health probe too (audit, B1c review G1).
    limit_concurrency: int = 200
    # FORWARDED_ALLOW_IPS: the proxies whose X-Forwarded-For uvicorn believes as the client's address — read HERE,
    # once, and handed to uvicorn exactly (__main__), so the boot gates check the value uvicorn uses (audit boot-02).
    # uvicorn's own default when unset. Public mode requires a list that names a proxy and trusts no one else
    # (_proxy_trust).
    forwarded_allow_ips: str = "127.0.0.1"
    # PHIUTO_CLIENT_IP_HEADER (spec §5.2): a platform's own header believed as the client's address (auth.client_ip);
    # "" believes none. Refused in public mode, where it would let every visitor name their own address (boot-01).
    client_ip_header: str = ""
    contact_url: str = ""
    # Where the operator publishes the processor terms and the privacy notice a client accepts at
    # sign-up (docs/legal/). Shown as links beside the acceptance text. load_hosting refuses to boot a
    # live hosted server without both, and a live public server without the privacy notice (the only
    # disclosure an anonymous visitor gets); "" is left only to offline fixtures and hand-built test configs.
    terms_url: str = ""
    privacy_url: str = ""
    # Public mode only. The Next.js site's origin (scheme://host[:port], as a browser writes its Origin
    # header): the one origin granted cross-origin access. "" everywhere else, which switches every
    # cross-origin branch off.
    client_origin: str = ""
    # The service-wide ceiling on the operator's spend per UTC day: a new scout is admitted only while today's
    # spend — every running scout counted at its whole budget until its real cost settles it — plus its own
    # budget does not pass it (tenancy.Runs._gate). It bounds what is reserved, not yet the worst-case bill
    # (tenancy.SETTLE_SAFETY, until ledger Ruling 37's metering lands). No default — boot refuses without it.
    max_daily_spend_eur: float = 0.0
    anon_retention_days: int = 30       # an anonymous scout's whole workspace, then deleted (Runs.sweep_public)
    # per-address start limits (auth.PUBLIC_RATE_LIMITS), in memory only: no address is stored anywhere
    runs_per_ip_hour: int = 5
    runs_per_ip_day: int = 20
    # projections of ONE scout's run view a minute, whoever reads it — a finished scout's repeat reads are not
    # counted (auth "public_read.run"; B2 review access-1; ledger Ruling 101: about ten viewers of one live link)
    public_reads_per_minute: int = 120               # PHIUTO_PUBLIC_READS_PER_MINUTE
    # Booking links (K1, ledger Ruling 77): how an owner may check a booking a prospect's browser reported.
    # "calendly_token" — a Calendly personal access token posted once per check, used in memory for that call and
    # never stored — is on in public mode unless PHIUTO_BOOKING_VERIFY=off (""), because it stores nothing.
    booking_verify: str = "calendly_token"
    # ... and how many calls to Calendly those checks may make a minute, all owners together (auth
    # "booking_verify.calls"; K1g M3: the service's share of Calendly, which one owner's checks must not take whole)
    booking_verify_calls_per_min: int = 60           # PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN
    # Ledger Ruling 17 REVISED — so one address cannot take the whole day: at most this share of
    # max_daily_spend_eur per visitor, reserved or spent, and one live scout per visitor. A visitor is a keyed
    # tag of their address's rate-limit bucket, held in memory only (tenancy.Runs._visitor_tag).
    max_visitor_share: float = 0.25                  # PHIUTO_MAX_VISITOR_SHARE, 0.05 .. 1.0
    runs_per_visitor_live: int = 1                   # a constant, not read from the environment
    # Public mode's storage gate (audit, B1c review R9): nothing else bounds how many scouts are kept — a scout that
    # settles cheap costs the day little — and every one costs disk and a share of each sweep. Past either bound a new
    # scout is refused "storage" (tenancy.Runs._gate), as /api/health says, until retention frees room.
    max_stored_scouts: int = 5000                    # PHIUTO_MAX_STORED_SCOUTS
    min_free_disk_mb: int = 512                      # PHIUTO_MIN_FREE_DISK_MB, on the data volume
    # Ruling 19: how long past its own wall clock (Settings.max_minutes, under max_minutes) the supervisor lets a
    # scout run before it cancels it — for an await that never hands control back to the engine's own checks.
    watchdog_grace_s: float = 120.0                  # a constant, not read from the environment
    # ... and how long after that cancel it waits for the task to end before it ABANDONS it (tenancy.Runs._abandon):
    # a teardown that never returns (a Chromium that will not close) must not hold a run slot and the visitor for
    # the life of the process. The slot and the visitor are freed; the run's reservation stays whole.
    watchdog_abandon_s: float = 60.0                 # a constant, not read from the environment

    @property
    def hosted(self) -> bool:
        """Accounts, sessions and workspaces that belong to users. NOT "answers the internet": that is
        :attr:`internet_facing`, which public mode is too."""
        return self.mode == "hosted"

    @property
    def public(self) -> bool:
        return self.mode == "public"

    @property
    def internet_facing(self) -> bool:
        """Every guard that protects a server reachable from the internet reads this."""
        return self.mode in {"hosted", "public"}

    @property
    def origin(self) -> str:
        """``scheme://host[:port]`` of the public URL — what a same-origin ``Origin`` header carries."""
        parsed = urlparse(self.public_url)
        return f"{parsed.scheme}://{parsed.netloc}".lower() if parsed.scheme and parsed.netloc else ""

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.lower().startswith("https://")


def _float(env: Mapping[str, str], key: str, default: float, *, low: float = 0.0,
           high: float = float("inf")) -> float:
    """A number from the environment, clamped, or the default — ``config.env_float``, the one parser, with this module's
    floor of 0 (a negative limit is nonsense here)."""
    return env_float(env, key, default, low=low, high=high)


def _int(env: Mapping[str, str], key: str, default: int, *, low: int = 0, high: int = 2**31 - 1) -> int:
    return int(_float(env, key, default, low=low, high=high))


# The official OpenAI endpoint, and the destination every client this package builds is given
# EXPLICITLY (``llm.OpenAILLM``, ``keycheck.check_key``). The SDK's own default is this same URL —
# but only after it has fallen back to ``os.environ["OPENAI_BASE_URL"]`` (openai/_client.py), so a
# client constructed without ``base_url`` addresses whatever endpoint the environment names, its
# owner's key and every prompt with it. ``trust_env=False`` does not reach that: it decides the
# ROUTE, this decides the DESTINATION. The refusal below is the visible half and covers hosted mode
# only; passing this constant is the half local mode has too. A caller may still choose another
# endpoint in CODE (a test, a future Azure decision) — what cannot choose it is the environment.
OPENAI_BASE_URL = "https://api.openai.com/v1"

# Read by the OpenAI SDK itself (openai/_client.py), behind our back, whenever a client is built. Every
# run now spends the OPERATOR's key, so an org or project id is the operator's own attribution and is
# allowed. What stays refused is anything no code here reads — an operator's leftover from another
# project would silently change where Phiuto's own spend goes, or which endpoint it is sent to.
_OPENAI_ENV = ("OPENAI_BASE_URL", "OPENAI_ADMIN_KEY", "OPENAI_CUSTOM_HEADERS", "OPENAI_WEBHOOK_SECRET",
               "OPENAI_API_TYPE", "OPENAI_API_VERSION",
               "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_AD_TOKEN",
               # not a routing variable: OPENAI_LOG=debug makes the SDK log every request's options —
               # the prompts, and so the pages and people in them — into the container log, which no
               # erasure and no retention sweep reaches
               "OPENAI_LOG")

# Read by httpx itself (trust_env is on by default), and by libcurl under Scrapling, so every
# client's OpenAI request and every page fetch would go through an endpoint the operator chose, TLS
# terminated there if it asks. That is the one thing the bring-your-own-key promise cannot survive,
# and no code in this package asks for it, so an operator cannot have set it on purpose for us.
# Refused rather than disabled, so it is visible.
# LOWER-CASED names, matched against a lower-cased environment name: httpx and urllib both resolve
# these case-INsensitively, so listing the two usual spellings of each refused nothing — "Https_Proxy"
# in a unit file or a `fly secrets set` booted cleanly and still routed every key. The refusal is the
# visible half; trust_env=False is the half that does not depend on this list being complete — but
# only for the clients this package builds with httpx: apiclient, the gateway's own client (which on
# a live run carries the robots.txt hop and nothing else), keycheck, registers_se, and llm. A LIVE
# page fetch is NOT among them: Gateway._hop hands every live request to Scraper.http, i.e.
# Scrapling's AsyncFetcher over curl_cffi/libcurl, which this package cannot tell to distrust the
# environment (Scrapling takes a proxy, not a `trust_env`). Those fetches, and the browser's, now name their
# own proxy — Scraper's egress proxy, which pins every connection to a vetted address — and an explicit
# proxy beats HTTPS_PROXY & co. in libcurl; this refusal plus the deployment's egress firewall still stand
# behind it, which is why the refusal is a boot error, not a log line.
_PROXY_ENV = frozenset({"https_proxy", "http_proxy", "all_proxy"})
# NOT a proxy — the opposite: libcurl reads it itself, even when a proxy is named, and connects DIRECTLY to
# every host it lists, past the egress proxy and so past the connect-time address check (shown in
# tests/test_security_egress.py). One wildcard there and DNS-rebinding protection is off for the fetches it matches.
_NO_PROXY_ENV = frozenset({"no_proxy"})


def _host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


# The public boot tripwire (ledger Ruling 18 REVISED; HANDOFF §4.2): the cloud metadata address, which the egress
# firewall of DEPLOY.md step 9 drops for every container. A module-level function so a test replaces it — no test
# may dial it (tests/conftest.py replaces it for every test).
METADATA_ADDRESS = ("169.254.169.254", 80)


def metadata_reachable() -> bool:
    """Whether a TCP connection to :data:`METADATA_ADDRESS` succeeds within 1.5 s. Refused, unreachable and timed
    out (``TimeoutError`` is an ``OSError``) are all "no": the firewall held, or there is no metadata service here.
    Only a connection that opens says the firewall is not in force on this host."""
    try:
        connection = socket.create_connection(METADATA_ADDRESS, timeout=1.5)
    except OSError:
        return False
    connection.close()
    return True


def load_hosting(env: Mapping[str, str] | None = None) -> Hosting:
    env = load_env() if env is None else env
    mode = (env.get("PHIUTO_MODE", "") or "local").strip().lower()
    if mode not in {"local", "hosted", "public"}:
        raise HostingConfigError(f"PHIUTO_MODE must be 'local', 'hosted' or 'public', not {mode!r}.")
    contact = env.get("PHIUTO_CONTACT_URL", "").strip()
    sandbox = env_flag(env, "PHIUTO_CHROMIUM_SANDBOX")
    client_ip_header = env.get("PHIUTO_CLIENT_IP_HEADER", "").strip()
    if mode == "local":
        return Hosting(mode="local", chromium_sandbox=sandbox, contact_url=contact, client_ip_header=client_ip_header)

    public_url = env.get("PHIUTO_PUBLIC_URL", "").strip().rstrip("/")
    secret = env.get("PHIUTO_SECRET", "").strip()
    problems = _internet_facing_problems(env, mode, public_url, secret)
    # exactly the values config.get_settings reads as offline ("on" is not one): a server this lets boot
    # without the links must really be serving fixtures
    offline = env_flag(env, "PHIUTO_OFFLINE", yes=OFFLINE_YES)
    acknowledged = _sandbox_answer(env, offline, problems, mode)
    numbers = _Numbers(env, problems, strict=mode == "public")
    max_budget_eur = numbers.real("PHIUTO_MAX_BUDGET_EUR", 25.0, "the most one run's budget may be, in euros", low=0.5)
    own = _hosted_fields(env, offline, problems, client_ip_header) if mode == "hosted" else \
        _public_fields(env, offline, problems, numbers, max_budget_eur=max_budget_eur,
                       client_ip_header=client_ip_header)
    # read before the verdict, so a refused number is reported with every other problem
    counts = {
        "max_runs_global": numbers.whole("PHIUTO_MAX_RUNS", 3, "the scouts or runs that may run at once"),
        "max_minutes": numbers.real("PHIUTO_MAX_RUN_MINUTES", 45.0, "the most minutes one run may take", low=1.0),
        "limit_concurrency": numbers.whole("PHIUTO_LIMIT_CONCURRENCY", 200, "the requests the app answers at once",
                                           low=10, high=10_000),
        "retention_days": numbers.days("PHIUTO_RETENTION_DAYS", 180, "the days a run's results are kept"),
        "payload_retention_days": numbers.days("PHIUTO_PAYLOAD_RETENTION_DAYS", 2, "the days a fetched page is kept"),
    }
    if mode == "public":
        _room_beside_streams(counts["limit_concurrency"], problems)
    if problems:
        raise HostingConfigError(f"{mode.capitalize()} mode cannot start:\n  - " + "\n  - ".join(problems))
    # Public mode's tripwire (Ruling 18 REVISED): once, after every configuration check has passed — a refused
    # configuration dials nothing — and never on offline fixtures, which reach no network at all.
    if mode == "public" and not offline and metadata_reachable():
        raise HostingConfigError(f"Public mode cannot start:\n  - {_METADATA_REACHED}")

    extra = [h.strip().lower() for h in env.get("PHIUTO_ALLOWED_HOSTS", "").split(",") if h.strip()]
    previous = tuple(dict.fromkeys(s.strip() for s in env.get("PHIUTO_SECRET_PREVIOUS", "").split(",")
                                   if len(s.strip()) >= MIN_SECRET_CHARS and s.strip() != secret))
    return Hosting(
        mode=mode,  # type: ignore[arg-type]  # one of the three, checked above
        public_url=public_url, allowed_hosts=tuple(dict.fromkeys([_host_of(public_url), *extra])),
        secret=secret, previous_secrets=previous,
        session_max_days=_int(env, "PHIUTO_SESSION_MAX_DAYS", 90, low=1, high=3650),
        session_days=_int(env, "PHIUTO_SESSION_DAYS", 14, low=1, high=3650),   # ten years is "forever"; more overflows a date
        max_runs_per_workspace=_int(env, "PHIUTO_MAX_RUNS_PER_WORKSPACE", 1, low=1),
        runs_per_day=_int(env, "PHIUTO_RUNS_PER_DAY", 20, low=1),
        max_budget_eur=max_budget_eur,
        upload_max_bytes=_int(env, "PHIUTO_UPLOAD_MAX_MB", 25, low=1) * 1024 * 1024,
        workspace_upload_bytes=_int(env, "PHIUTO_WORKSPACE_UPLOAD_MB", 200, low=1) * 1024 * 1024,
        max_documents=_int(env, "PHIUTO_MAX_DOCUMENTS", 40, low=1),
        chromium_sandbox=sandbox, sandbox_off_acknowledged=acknowledged, contact_url=contact, **counts, **own,
    )


# Why PHIUTO_PUBLIC_URL must be https, per mode: public mode sets no cookie, so hosted's reason is not its.
_HTTPS_BECAUSE = {"hosted": "session cookies are Secure-only",
                  "public": "the scout page calls it from every visitor's browser"}


def _internet_facing_problems(env: Mapping[str, str], mode: str, public_url: str, secret: str) -> list[str]:
    """What BOTH internet-facing modes refuse, in one place, so public mode can never quietly lose a
    check hosted mode has: the address, the secret, the operator's key, and every environment variable
    that would re-route the key or the fetches behind this package's back."""
    problems: list[str] = []
    host = _host_of(public_url)
    if not host:
        problems.append("PHIUTO_PUBLIC_URL is required (the https:// address clients open).")
    elif not public_url.lower().startswith("https://") and host not in _LOOPBACK:
        problems.append(f"PHIUTO_PUBLIC_URL must be https:// — {_HTTPS_BECAUSE[mode]}.")
    if len(secret) < MIN_SECRET_CHARS:
        problems.append(f"PHIUTO_SECRET is required and must be at least {MIN_SECRET_CHARS} characters "
                        "(python -c 'import secrets; print(secrets.token_urlsafe(48))').")
    key = env.get("OPENAI_API_KEY", "").strip()
    if not key:
        problems.append("OPENAI_API_KEY is required: every run spends Phiuto's own key (docs/superpowers/specs/"
                        "2026-09-23-phiuto-key-zero-cost-client-design.md section 12). Put it in backend/.env locally; "
                        "in production it is a secret of the deployment (DEPLOY.md).")
    elif not looks_like_key(key):
        problems.append("OPENAI_API_KEY does not look like an OpenAI API key (keys start with sk- and are copied "
                        "whole from the API keys page).")
    # OPENAI_LOG gets its own sentence: it re-routes nothing, and an operator told their requests
    # would be "re-routed" by a logging switch learns the wrong thing — and may think the check
    # over-broad and look for a way round it.
    leftovers = [name for name in _OPENAI_ENV if name != "OPENAI_LOG" and env.get(name, "").strip()]
    if leftovers:
        problems.append(f"{', '.join(leftovers)} must NOT be set in {mode} mode: the OpenAI SDK reads them from the "
                        "environment by itself, and they would re-route Phiuto's own requests without any code asking "
                        "for it.")
    if env.get("PHIUTO_PIXELRAG_URL", "").strip():
        problems.append(f"PHIUTO_PIXELRAG_URL must NOT be set in {mode} mode: it sends the search queries of every "
                        "client's run to a third party, which docs/adr/0014 allows only in the local demo.")
    # TypeSafe (Jev) receives page excerpts and company text. It was allowed on by the founder (security plan D3) and is LOCAL
    # ONLY since decision D5 (2026-10-06, refused further down) until its terms are signed, so the
    # one thing the environment must not do is point the bearer key and those excerpts somewhere else.
    from .jev import TYPESAFE_API_URL
    jev_url = env.get("TYPESAFE_BASE_URL", "").strip()
    if jev_url and jev_url != TYPESAFE_API_URL:
        problems.append(f"TYPESAFE_BASE_URL must NOT be set to anything but {TYPESAFE_API_URL} in {mode} mode: it is "
                        "where the TypeSafe key and every run's page excerpts are sent.")
    # founder decision D5 (2026-10-06): the two third-party vendors with no read-and-signed processor terms yet are the
    # local demo's, where the operator holds the keys and answers for what is sent; a client's or a visitor's run never
    # reaches them until the terms exist (docs/security/SUBPROCESSORS.md)
    if env.get("TYPESAFE_API_KEY", "").strip():
        problems.append(f"TYPESAFE_API_KEY must NOT be set in {mode} mode: it would send page excerpts, company names and "
                        "signal summaries of every run to TypeSafe, whose processor terms are not signed (decision D5).")
    if env.get("SCB_API_KEY", "").strip():
        problems.append(f"SCB_API_KEY must NOT be set in {mode} mode: the key is issued to the operator under SCB's terms, which "
                        "have not been read for passing its register on to a client's run (phiuto/scb_api.py: the local demo's).")
    if env.get("GOOGLE_MAPS_API_KEY", "").strip() or env_flag(env, "PHIUTO_GOOGLE_MAPS_CHECK"):
        problems.append(f"GOOGLE_MAPS_API_KEY and PHIUTO_GOOGLE_MAPS_CHECK must NOT be set in {mode} mode: the Google Maps "
                        "check is the local demo's, on the operator's own Google account and terms (docs/adr/0022).")
    if env_flag(env, "PHIUTO_SCHEDULER"):
        problems.append(f"PHIUTO_SCHEDULER must NOT be set in {mode} mode: standing scouts run on the local demo only; whose "
                        "key would pay for an unattended run here is not decided (docs/adr/0025).")
    for name in ("LINKUP_API_KEY", "MOJEEK_API_KEY"):
        if env.get(name, "").strip():
            problems.append(f"{name} must NOT be set in {mode} mode: a keyed search provider receives the run's search "
                            "queries, its terms have not been confirmed for a client's run, and every request is billed to "
                            "the operator (docs/adr/0026: the local demo's).")
    if env.get("PHIUTO_PEOPLE_PROVIDER", "").strip():
        problems.append(f"PHIUTO_PEOPLE_PROVIDER must NOT be set in {mode} mode: the people-data provider is the local "
                        "demo's (docs/adr/0013, decision D5).")
    if env.get("TREG_TOKEN", "").strip():
        problems.append(f"TREG_TOKEN must NOT be set in {mode} mode: the people-data provider is the local demo's "
                        "(docs/adr/0013), and a key in the environment is one setting from a client's run buying "
                        "personal data.")
    # CAPTURE_XHR is a regex that config reads as ON whenever it is non-empty (so "0" is a pattern, not "off"); DOH is a flag
    for name, off_words in (("PHIUTO_CAPTURE_XHR", ("",)), ("PHIUTO_DOH", ("", "0", "false", "no", "off"))):
        if env.get(name, "").strip().lower() not in off_words:
            problems.append(f"{name} must NOT be set in {mode} mode: it widens what the browser keeps or where it "
                            "resolves names, which the egress design does not account for.")
    if env.get("OPENAI_LOG", "").strip():
        problems.append(f"OPENAI_LOG must NOT be set in {mode} mode: the OpenAI SDK reads it by itself, and at "
                        "'debug' it writes every request's options — the prompts, so the page text and the "
                        "people named in it — into the container log, which no erasure and no retention "
                        "sweep reaches.")
    # named back in the spelling the operator actually wrote, so they can find the line they wrote it on
    proxies = [name for name, value in env.items() if name.lower() in _PROXY_ENV and str(value).strip()]
    if proxies:
        problems.append(f"{', '.join(sorted(set(proxies)))} must NOT be set in {mode} mode: httpx reads them "
                        "from the environment by itself, so every client's OpenAI request and every page "
                        "fetch would pass through an endpoint the operator chose. Use the egress firewall "
                        "(DEPLOY.md step 9), which does not sit inside the TLS session.")
    bypasses = [name for name, value in env.items() if name.lower() in _NO_PROXY_ENV and str(value).strip()]
    if bypasses:
        problems.append(f"{', '.join(sorted(set(bypasses)))} must NOT be set in {mode} mode: libcurl reads it by itself "
                        "and connects straight to every host it lists, past the egress proxy that pins each page "
                        "fetch to the address the network guard approved (DNS rebinding).")
    if env_flag(env, "PHIUTO_STEALTH") or env.get("PHIUTO_PROXIES", "").strip():
        problems.append(f"PHIUTO_STEALTH / PHIUTO_PROXIES are not available in {mode} mode (docs/adr/0009: "
                        "a site that refuses automated clients is reported as blocked, not circumvented).")
    return problems


def _links(env: Mapping[str, str], required: Mapping[str, str], offline: bool, problems: list[str]) -> dict[str, str]:
    """The operator's published documents, each ``name → why it is required``: https only, since each is
    shown as a link. Offline fixtures (the keyless smoke test, a demo) serve nobody real and need none."""
    links = {name: env.get(name, "").strip() for name in required}
    for name, value in links.items():
        if not value and not offline:
            problems.append(f"{name} is required: {required[name]}")
        elif value and not _is_https_link(value):
            problems.append(f"{name} must be an https:// address (it is shown to clients as a link).")
    return links


def _is_https_link(value: str) -> bool:
    """An https address with a host, a client could open: the prefix alone let "https://", "https://#" and "https://a b"
    boot, and a privacy notice nobody can open is the gate failing quietly."""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return (parsed.scheme == "https" and bool(parsed.hostname) and value.isprintable() and not any(c.isspace() for c in value)
            and not (parsed.username or parsed.password))


# A live hosted server records every client's acceptance of the processor terms at sign-up — a legal
# artefact, and worth nothing when the client could not open what they accepted.
_ACCEPTED_AT_SIGNUP = ("clients accept these terms at sign-up, and the sign-up screen links them (an https:// "
                       "address where they are published).")


def _hosted_fields(env: Mapping[str, str], offline: bool, problems: list[str], client_ip_header: str) -> dict[str, Any]:
    """Accounts and their links, and the crawler's identity: an optional contact and the operator's own
    ``PHIUTO_USER_AGENT`` are sent as a User-Agent by every hosted run, so each must be one a header can carry
    (audit boot-03, boot-04). The proxy trust keeps uvicorn's default when unset — the posture fly.toml documents:
    every caller in one bucket rather than an address a client can forge — read here, once (boot-02)."""
    signup = (env.get("PHIUTO_SIGNUP", "") or "invite").strip().lower()
    if signup not in {"invite", "open"}:
        problems.append(f"PHIUTO_SIGNUP must be 'invite' or 'open', not {signup!r}.")
    links = _links(env, {"PHIUTO_TERMS_URL": _ACCEPTED_AT_SIGNUP, "PHIUTO_PRIVACY_URL": _ACCEPTED_AT_SIGNUP},
                   offline, problems)
    _contact(env, problems, required=False)
    agent = env.get("PHIUTO_USER_AGENT", "").strip()
    if agent and not _header_safe(agent):
        problems.append("PHIUTO_USER_AGENT must be printable ASCII: every hosted run sends it as its User-Agent "
                        "header, and a header that cannot be encoded fails the run before its first fetch.")
    return {"signup": signup, "terms_url": links["PHIUTO_TERMS_URL"], "privacy_url": links["PHIUTO_PRIVACY_URL"],
            "client_ip_header": client_ip_header,
            "forwarded_allow_ips": env.get("FORWARDED_ALLOW_IPS", "").strip() or _UVICORN_TRUSTS}


def _public_fields(env: Mapping[str, str], offline: bool, problems: list[str], numbers: _Numbers, *,
                   max_budget_eur: float, client_ip_header: str) -> dict[str, Any]:
    """Nobody signs up and nobody accepts processor terms, so ``PHIUTO_SIGNUP`` and ``PHIUTO_TERMS_URL``
    are not read. The privacy notice stays required (ledger Ruling 5): with no terms to accept it is the
    only disclosure an anonymous visitor gets, and the scout page must be able to link it.

    Then the gates a server that runs anyone's website must pass (ledger Rulings 18 REVISED, 49, 66; B1c, B1d), beside
    the browser's sandbox both internet-facing modes answer (:func:`_sandbox_answer`): the egress firewall, the
    platform and its proxy, the crawler's contact, and a run envelope one visitor's share of the day can pay for.
    Offline fixtures fetch nothing and name no crawler, so they are exempt from the egress firewall and the
    contact — never from the platform, the proxy or the numbers, which decide who a visitor is and what the day
    may spend. Every number is read strictly (:class:`_Numbers`), so the day, the visitor and the retention are the
    numbers the operator wrote, or the server does not start."""
    links = _links(env, {"PHIUTO_PRIVACY_URL": "an anonymous visitor accepts no terms, so the privacy notice the "
                                               "scout page links is the only disclosure they get (an https:// "
                                               "address where it is published)."}, offline, problems)
    ceiling = _daily_ceiling(env, problems)
    share = numbers.real("PHIUTO_MAX_VISITOR_SHARE", 0.25, "the share of the day's ceiling one visitor may hold",
                         low=0.05, high=1.0)
    if not offline:
        _egress_attested(env, problems)
        _contact(env, problems, required=True)
    _platform(env, problems)
    if client_ip_header:
        problems.append("PHIUTO_CLIENT_IP_HEADER must not be set in public mode: the app would believe that header "
                        "from any caller, so each visitor would write the address that their start limits, their "
                        "share of the day and their one live scout are keyed on. Behind the compose file's Caddy the "
                        "visitor's address arrives through FORWARDED_ALLOW_IPS.")
    forwarded = _proxy_trust(env, problems)
    fields = {"privacy_url": links["PHIUTO_PRIVACY_URL"],
              "client_origin": _client_origin(env.get("PHIUTO_CLIENT_ORIGIN", ""), problems),
              "max_daily_spend_eur": ceiling, "forwarded_allow_ips": forwarded,
              "anon_retention_days": numbers.days("PHIUTO_ANON_RETENTION_DAYS", 30,
                                                  "the days an anonymous scout is kept, whole"),
              "runs_per_ip_hour": numbers.whole("PHIUTO_RUNS_PER_IP_HOUR", 5, "the scouts one address may start in "
                                                "an hour"),
              "runs_per_ip_day": numbers.whole("PHIUTO_RUNS_PER_IP_DAY", 20, "the scouts one address may start in "
                                               "a day"),
              "public_reads_per_minute": numbers.whole("PHIUTO_PUBLIC_READS_PER_MINUTE", 120, "the reads of one scout "
                                                       "a minute, whoever reads it"),
              "max_stored_scouts": numbers.whole("PHIUTO_MAX_STORED_SCOUTS", 5000, "the scouts kept before new ones "
                                                 "are refused"),
              "min_free_disk_mb": numbers.whole("PHIUTO_MIN_FREE_DISK_MB", 512, "the megabytes the data volume keeps "
                                                "free before new scouts are refused"),
              "max_visitor_share": share, "booking_verify": _booking_verify(env, problems),
              "booking_verify_calls_per_min": numbers.whole("PHIUTO_BOOKING_VERIFY_CALLS_PER_MIN", 60, "the calls "
                                                            "to Calendly a minute that checking bookings may make, "
                                                            "all owners together")}
    _visitor_can_pay(env, ceiling, share, max_budget_eur, numbers, problems)
    _public_extras(env, problems)
    return fields


def _public_extras(env: Mapping[str, str], problems: list[str]) -> None:
    """The extras switches a public server may not have, read exactly as every run reads them
    (``config.get_settings`` → ``ExtrasFlags.from_env``: ``0/false/no/off`` is off, other words keep the default).

    The content check: a public scout shows model-written lines only once the moderation net has cleared them, and
    withholds what it could not check (security plan D11, fail closed). With the switch off there is no net at all,
    so nothing is checked and everything is shown. And the two extras that send each prospect's domain to a recipient
    docs/security/SUBPROCESSORS.md does not list for the public scout — DNS over HTTPS to ``dns.google`` (Google; the
    module's integration note: blocking before a public default-on) and the Internet Archive's index (its terms
    unread) — which stay founder decisions, made in the local demo. The other extras read the prospect's own pages,
    its own job board, or a public register or statistics office."""
    from .extras import ExtrasFlags         # here, not at the top: extras → llm → config, as config.get_settings does
    flags = ExtrasFlags.from_env(env)
    if not flags.moderation:
        problems.append("PHIUTO_MODERATION must NOT be set to off in public mode: the content check is what clears the "
                        "model-written lines a public scout shows, and with it off nothing is checked and everything "
                        "is shown.")
    if flags.dns:
        problems.append("PHIUTO_EXTRA_DNS must NOT be set in public mode: it sends every prospect's domain to dns.google "
                        "(Google), a recipient docs/security/SUBPROCESSORS.md does not list for the public scout.")
    if env_flag(env, "PHIUTO_OSM_PLACES"):
        problems.append("PHIUTO_OSM_PLACES must NOT be set in public mode: it queries a free public service (Overpass, "
                        "OpenStreetMap) for businesses in a sector, a recipient docs/security/SUBPROCESSORS.md does not list "
                        "for the public scout; what it sends is only a country code and a sector tag set.")
    if flags.wayback:
        problems.append("PHIUTO_EXTRA_WAYBACK must NOT be set in public mode: it sends every prospect's site to the "
                        "Internet Archive (web.archive.org), a recipient docs/security/SUBPROCESSORS.md does not list "
                        "for the public scout and whose terms were not read.")


_BOOKING_VERIFY = {"calendly_token": "calendly_token", "off": ""}


def _booking_verify(env: Mapping[str, str], problems: list[str]) -> str:
    """PHIUTO_BOOKING_VERIFY (K1): ``calendly_token`` (the default) or ``off``, in any case; anything else is refused
    with the rest of the configuration's problems."""
    raw = (env.get("PHIUTO_BOOKING_VERIFY", "") or "calendly_token").strip().lower()
    if raw not in _BOOKING_VERIFY:
        problems.append(f"PHIUTO_BOOKING_VERIFY must be 'calendly_token' or 'off', not {raw!r}.")
        return ""
    return _BOOKING_VERIFY[raw]


def _sandbox_answer(env: Mapping[str, str], offline: bool, problems: list[str], mode: str = "hosted") -> bool:
    """How Chromium runs on an internet-facing server, hosted or public (B1c REVISION 6; audit ``ssrf-05``, ledger
    Ruling 79). It renders pages the operator did not choose — a stranger's website, a client's prospects — and
    only a compose environment line switched its sandbox on, so a hand-edited file or fly.toml booted it with
    ``--no-sandbox`` without a word (HANDOFF §4.1). So there is no default: ``PHIUTO_CHROMIUM_SANDBOX=1``, or ``=0``
    together with ``PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1`` — exactly ``1``: a decision to render such pages unsandboxed
    is spelled one way — which the server repeats at every boot (``server._lifespan``). ``True`` for that
    acknowledgement.

    No Chromium, nothing to answer: offline fixtures render nothing, and ``PHIUTO_RENDER`` off — read exactly as
    ``config.get_settings`` reads it — closes the one door to it (``Gateway._fetch_live``'s rendering rung; the
    stealth rung is refused at boot)."""
    if offline or not env_flag(env, "PHIUTO_RENDER", True):
        return False
    sandbox = env.get("PHIUTO_CHROMIUM_SANDBOX", "").strip().lower()
    if sandbox in FLAG_YES:
        return False
    if sandbox in _FALSY and env.get("PHIUTO_ACK_UNSANDBOXED_CHROMIUM", "").strip() == "1":
        if mode == "public":
            # decision D2 of the 2026-10 security plan: anonymous strangers choose what this browser renders, so the
            # public service does not run it unsandboxed on a recorded say-so; the sandbox is proven on the host
            # (DEPLOY.md step 10) or rendering is switched off (PHIUTO_RENDER=0)
            problems.append("Public mode requires Chromium's sandbox: PHIUTO_CHROMIUM_SANDBOX=0 with an acknowledgement "
                            "is not accepted here, because anonymous visitors choose the pages it renders. Prove the "
                            "sandbox on this host (DEPLOY.md step 10) and set PHIUTO_CHROMIUM_SANDBOX=1, or set "
                            "PHIUTO_RENDER=0 to serve without rendering.")
            return False
        return True
    problems.append("PHIUTO_CHROMIUM_SANDBOX must say how Chromium runs, and has no default: this server renders "
                    "pages it did not choose. Set PHIUTO_CHROMIUM_SANDBOX=1 once the sandbox is proven on this host "
                    "(DEPLOY.md step 10); or record the decision to render without it with PHIUTO_CHROMIUM_SANDBOX=0 "
                    "and PHIUTO_ACK_UNSANDBOXED_CHROMIUM=1, which the server repeats at every boot; or set "
                    "PHIUTO_RENDER=0 to serve without rendering.")
    return False


def _egress_attested(env: Mapping[str, str], problems: list[str]) -> None:
    """The operator's word that DEPLOY.md step 9 is in force on this host (ledger Ruling 18 REVISED, Note 22:25): the
    one defence against DNS rebinding the fetch stack leaves, backed by the boot tripwire
    (:func:`metadata_reachable`)."""
    if env.get("PHIUTO_EGRESS_FIREWALL", "").strip().lower() != "attested":
        problems.append("PHIUTO_EGRESS_FIREWALL=attested is required: the gateway resolves a URL and vets the address "
                        "it gets, then curl_cffi and Chromium resolve the name again to fetch it (the rebinding gap "
                        "gateway.py documents), and a public scout's website is chosen by a stranger. Only the egress "
                        "firewall of DEPLOY.md step 9 keeps such a page from an internal or cloud-metadata address. "
                        "Set the value once you have applied that firewall on this host and seen its proofs pass.")


# The tripwire's refusal: the attestation said one thing, the network another.
_METADATA_REACHED = ("this host opened a connection to the cloud metadata address 169.254.169.254:80, so the egress "
                     "firewall of DEPLOY.md step 9 is not in force here, whatever PHIUTO_EGRESS_FIREWALL says. Apply "
                     "it, run step 9's proofs, then start again.")


def _header_safe(value: str) -> bool:
    """Whether ``value`` can go into an HTTP header as it is: printable ASCII. httpx and curl_cffi encode a header
    as ASCII, so anything else fails the request that carries it — each of a run's fetches (audit boot-03)."""
    return value.isascii() and value.isprintable()


def _contact(env: Mapping[str, str], problems: list[str], *, required: bool) -> None:
    """``PHIUTO_CONTACT_URL`` (ledger Ruling 66(c)): the crawler's User-Agent carries it
    (``tenancy.production_user_agent``), so a site owner whose pages a scout reads can reach the operator. Written
    into a header's comment, so nothing that could end the comment, the header or the line gets in — and nothing but
    printable ASCII (audit boot-03): a non-ASCII contact booted, and then every run died building its HTTP client.
    Required in public mode; checked in hosted mode whenever it is set."""
    value = env.get("PHIUTO_CONTACT_URL", "").strip()
    if not value:
        if required:
            problems.append("PHIUTO_CONTACT_URL is required: the crawler's User-Agent carries it, so the owner of a "
                            "site a scout reads can reach you — an https:// address or a mailto: address.")
        return
    lowered = value.lower()
    rest = value[len("https://"):] if lowered.startswith("https://") else \
        value[len("mailto:"):] if lowered.startswith("mailto:") else ""
    if not rest or not _header_safe(value) or any(c.isspace() or c in "();,\\\"" for c in value):
        problems.append("PHIUTO_CONTACT_URL must be an https:// or mailto: address in printable ASCII, with no spaces, "
                        "brackets, commas, semicolons, backslashes or quotes: it is written into the crawler's "
                        "User-Agent header.")


def checked_contact(env: Mapping[str, str]) -> str:
    """``PHIUTO_CONTACT_URL`` when the public boot gate would accept it (:func:`_contact`), else ``""``. For a process
    that names the crawler without booting the server — the register-sync sidecar, which lacks the app's own keys, so
    ``load_hosting`` refuses there (``registers_se.sync_user_agent``; B1d review I-1)."""
    problems: list[str] = []
    _contact(env, problems, required=True)
    return "" if problems else env.get("PHIUTO_CONTACT_URL", "").strip()


def _platform(env: Mapping[str, str], problems: list[str]) -> None:
    """On Fly the proxy's own client header is unverified (HANDOFF §4.3), so public mode refuses Fly outright."""
    if env.get("FLY_APP_NAME", "").strip():
        problems.append("FLY_APP_NAME is set: public mode is supported on the compose path only. Behind Fly's proxy a "
                        "client address cannot be verified, so every per-visitor limit would be keyed on an address "
                        "one client can forge or every visitor shares (DEPLOY.md).")


# uvicorn's own FORWARDED_ALLOW_IPS default (uvicorn/config.py): a hosted server that sets none keeps it
_UVICORN_TRUSTS = "127.0.0.1"


def _proxy_trust(env: Mapping[str, str], problems: list[str]) -> str:
    """``FORWARDED_ALLOW_IPS`` for a public server, which is handed to uvicorn exactly (``Hosting.forwarded_allow_ips``;
    audit boot-02, boot-07, G4). Who a visitor is, for every per-visitor limit, is the peer uvicorn reports, and
    behind the reverse proxy uvicorn takes it from ``X-Forwarded-For`` when — and only when — the proxy is one this
    list names. So the list must name a proxy (an IP address or network that is not this machine's loopback: unset,
    empty or loopback-only, every visitor arrives as the proxy's own address, one bucket for the whole internet),
    every entry must be an address or a network (a typo trusts nobody for it, the same way), and it must not trust
    every address — not by ``*``, and not by networks that together cover all of IPv4 or IPv6
    (:func:`_trusts_everyone`). Empty entries (a trailing comma) are skipped, as uvicorn does."""
    raw = env.get("FORWARDED_ALLOW_IPS", "").strip()
    entries = [entry.strip() for entry in raw.split(",") if entry.strip()]
    if _trusts_everyone(entries):
        problems.append("FORWARDED_ALLOW_IPS must not trust every address ('*', '0.0.0.0/0', '::/0', or networks that "
                        "together cover them): uvicorn would take any client's own X-Forwarded-For as its address, and "
                        "each visitor's start limits, share of the day and one live scout would be keyed on a value "
                        "the visitor chooses. Name the reverse proxy's network — the compose file's 172.28.0.0/24.")
        return raw
    networks = []
    for entry in entries:
        try:
            networks.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            networks = []
            break
    if not networks or all(network.is_loopback for network in networks):
        problems.append("FORWARDED_ALLOW_IPS must name the reverse proxy in front of this server by its IP address or "
                        "network — the compose file's 172.28.0.0/24 — and every entry must be one: unset, empty, "
                        "loopback-only or unreadable, uvicorn believes no proxy here, so every visitor arrives as the "
                        "proxy's own address and all of them share one set of start limits, one share of the day and "
                        "one live scout.")
    return raw


# IPv4-mapped IPv6 (RFC 4291 §2.5.5.2): how a dual-stack socket reports an IPv4 peer
_MAPPED = ipaddress.ip_network("::ffff:0:0/96")


def _trusts_everyone(entries: list[str]) -> bool:
    """Whether uvicorn's ``forwarded_allow_ips`` would trust every peer: ``*`` anywhere in the list, or networks that
    TOGETHER cover the whole of IPv4 or of IPv6 — 0.0.0.0/1 plus 128.0.0.0/1 is 0.0.0.0/0 (audit boot-07). IPv4 also
    counts as covered through its IPv4-mapped IPv6 form. Entries that are not networks cover nothing here."""
    if "*" in entries:
        return True
    v4: list[ipaddress.IPv4Network] = []
    v6: list[ipaddress.IPv6Network] = []
    for entry in entries:
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if isinstance(network, ipaddress.IPv4Network):
            v4.append(network)
            continue
        v6.append(network)
        if _MAPPED.subnet_of(network):
            v4.append(ipaddress.IPv4Network("0.0.0.0/0"))
        elif network.subnet_of(_MAPPED):
            mapped = ipaddress.IPv4Address(int(network.network_address) & 0xFFFFFFFF)
            v4.append(ipaddress.IPv4Network((mapped, network.prefixlen - 96)))
    everything4, everything6 = ipaddress.IPv4Network("0.0.0.0/0"), ipaddress.IPv6Network("::/0")
    return list(ipaddress.collapse_addresses(v4)) == [everything4] or \
        list(ipaddress.collapse_addresses(v6)) == [everything6]


def _positive(env: Mapping[str, str], key: str, default: float, what: str, problems: list[str], *,
              whole: bool = False) -> float | None:
    """A number the operator set — the default when unset — that must be finite and above 0, and with ``whole`` a
    whole number: ``None`` after saying so. ``config._f`` would quietly fall back to the default for ``nan``, '0,5' or
    '10%' while the operator read their own number; at a public boot a value that says something else than the
    operator meant is refused instead (B1c REVISION 3; B1d, audit boot-06)."""
    raw = env.get(key, "").strip()
    try:
        value = float(raw) if raw else default
    except (ValueError, OverflowError):
        value = math.nan
    if not math.isfinite(value) or value <= 0 or (whole and value != int(value)):
        kind = "a whole number" if whole else "a number"
        problems.append(f"{key} must be {kind} above 0: {what}. Unset, it is {default:g}.")
        return None
    return value


_MAX_RETENTION_DAYS = 365

# Places inside a public server beyond every event stream's, for its starts, reads and deletes (B1d review M-3).
PUBLIC_REQUEST_ROOM = 50


def _room_beside_streams(limit_concurrency: int, problems: list[str]) -> None:
    """Guards' cap (``PHIUTO_LIMIT_CONCURRENCY``) counts every request inside the app, and up to
    ``publicplane.LIVE_STREAMS_MAX`` of them are event streams, open as long as a scout runs: at that cap or near it,
    watchers hold every place and each start answers 503 while only the health probe answers. So a public server keeps
    :data:`PUBLIC_REQUEST_ROOM` places beside them — a floor, refused like any number the operator did not mean."""
    least = LIVE_STREAMS_MAX + PUBLIC_REQUEST_ROOM
    if limit_concurrency < least:
        problems.append(f"PHIUTO_LIMIT_CONCURRENCY must be at least {least} in public mode: up to {LIVE_STREAMS_MAX} "
                        f"of the requests inside the app are event streams, open while a scout runs, and "
                        f"{PUBLIC_REQUEST_ROOM} more places keep starts, reads and deletes answering. Unset, it is "
                        "200.")


class _Numbers:
    """How ``load_hosting`` reads an operator's number, for the mode it boots. ``strict`` (public mode): a value that
    is not a number above 0 — or not whole, for a count — is refused, never the default in its place (audit boot-06);
    otherwise (hosted) it is the default, as it always was. Either way a number is then clamped to its bounds, and a
    retention to at most a year (:meth:`days`). ``refused`` names every key refused here, so a check that combines
    numbers (:func:`_visitor_can_pay`) does not refuse again about one already refused."""

    def __init__(self, env: Mapping[str, str], problems: list[str], *, strict: bool) -> None:
        self.env, self.problems, self.strict = env, problems, strict
        self.refused: set[str] = set()

    def real(self, key: str, default: float, what: str, *, low: float = 0.0, high: float = math.inf) -> float:
        if not self.strict:
            return _float(self.env, key, default, low=low, high=high)
        value = _positive(self.env, key, default, what, self.problems)
        if value is None:
            self.refused.add(key)
            return default
        return min(high, max(low, value))

    def whole(self, key: str, default: int, what: str, *, low: int = 1, high: int = 2**31 - 1) -> int:
        if not self.strict:
            return _int(self.env, key, default, low=low, high=high)
        value = _positive(self.env, key, default, what, self.problems, whole=True)
        if value is None:
            self.refused.add(key)
            return default
        return int(min(high, max(low, value)))

    def days(self, key: str, default: int, what: str) -> int:
        """A retention in days, in every internet-facing mode at most :data:`_MAX_RETENTION_DAYS` (audit boot-05): a
        larger one booted, and then every sweep raised OverflowError computing its cutoff — so the pages and results
        it should have removed outlived the retention the privacy notice promises."""
        value = self.whole(key, default, what)
        if value > _MAX_RETENTION_DAYS:
            self.problems.append(f"{key} must be a whole number above 0, at most {_MAX_RETENTION_DAYS}: {what}. Unset, "
                                 f"it is {default}.")
            self.refused.add(key)
            return default
        return value


def _visitor_can_pay(env: Mapping[str, str], ceiling: float, share: float, max_budget_eur: float, numbers: _Numbers,
                     problems: list[str]) -> None:
    """The run envelope, and whether one visitor's share of the day pays for one scout (review B1b concern 1). A
    scout reserves ``min(PHIUTO_BUDGET_EUR, PHIUTO_MAX_BUDGET_EUR)`` (``tenancy._run_budget``); a visitor may hold
    ``share × ceiling`` of the day (``share`` ≤ 1, so that is also the smaller of the two). Below one budget, EVERY
    visitor would be refused ``visitor_share`` — while the health route said the service was accepting."""
    budget = _positive(env, "PHIUTO_BUDGET_EUR", Settings.budget_eur, "the euros each scout may spend", problems)
    _positive(env, "PHIUTO_MAX_MINUTES", Settings.max_minutes, "the minutes each scout may run", problems)
    if budget is None or ceiling <= 0 or numbers.refused & {"PHIUTO_MAX_VISITOR_SHARE", "PHIUTO_MAX_BUDGET_EUR"}:
        return                     # already refused: no second sentence about the same number
    budget = min(budget, max_budget_eur)
    if share * ceiling < budget:
        problems.append(f"A visitor's share of the day cannot pay for one scout: PHIUTO_MAX_VISITOR_SHARE {share:g} of "
                        f"PHIUTO_MAX_DAILY_SPEND_EUR {ceiling:g} is €{share * ceiling:.2f}, less than one scout's "
                        f"budget of €{budget:.2f} (PHIUTO_BUDGET_EUR, at most PHIUTO_MAX_BUDGET_EUR), so every "
                        "visitor would be refused. Raise the ceiling or the share, or lower the budget.")


_DEFAULT_PORTS = {"http": 80, "https": 443}


def _origin_of(value: str) -> tuple[str, str, int | None] | None:
    """``(scheme, host, port)`` when ``value`` is an http(s) origin and nothing more — no user name, path,
    query or fragment — else ``None``. ``urlparse`` raises on ``https://[::1`` and on a port out of
    range; either is "not an origin", never a traceback at boot."""
    try:
        parsed = urlparse(value)
        scheme, host, port = parsed.scheme.lower(), (parsed.hostname or "").lower(), parsed.port
    except ValueError:
        return None
    if scheme not in _DEFAULT_PORTS or not host or parsed.username is not None or \
            parsed.path not in {"", "/"} or parsed.params or parsed.query or parsed.fragment:
        return None
    return scheme, host, port


def _client_origin(raw: str, problems: list[str]) -> str:
    """The site's origin as a browser writes its ``Origin`` header — lower case, no default port, no
    trailing slash — because CORS compares that header with the allowed origin as TEXT: a value kept as
    typed (``https://Phiuto.example:443/``) would boot and then refuse every request the site makes.
    Plain http only for a loopback host, which is a developer's ``next dev``."""
    value = raw.strip()
    if not value:
        problems.append("PHIUTO_CLIENT_ORIGIN is required: the origin of the site the scout runs on "
                        "(https://phiuto.example), the one origin this API answers cross-origin.")
        return ""
    origin = _origin_of(value)
    if origin is None:
        problems.append("PHIUTO_CLIENT_ORIGIN must be an origin — scheme://host[:port], with no path, query, "
                        "fragment or user name (https://phiuto.example).")
        return ""
    scheme, host, port = origin
    if scheme != "https" and host not in _LOOPBACK:
        problems.append("PHIUTO_CLIENT_ORIGIN must be https:// — plain http:// only for a loopback address such as "
                        "http://localhost:3000.")
        return ""
    netloc = f"[{host}]" if ":" in host else host
    return f"{scheme}://{netloc}" + (f":{port}" if port is not None and port != _DEFAULT_PORTS[scheme] else "")


def _daily_ceiling(env: Mapping[str, str], problems: list[str]) -> float:
    """``PHIUTO_MAX_DAILY_SPEND_EUR`` has no default, so it is not read through :func:`_float`, which
    falls back to one: an anonymous service with no ceiling spends whatever the internet asks of the
    operator's key. ``nan`` and ``inf`` are refused like any other nonsense — a ``nan`` ceiling is one
    no sum ever reaches."""
    try:
        value = float(env.get("PHIUTO_MAX_DAILY_SPEND_EUR", "").strip())
    except (ValueError, OverflowError):
        value = math.nan
    if not math.isfinite(value) or value <= 0:
        problems.append("PHIUTO_MAX_DAILY_SPEND_EUR is required and must be a number of euros above 0: a new "
                        "scout is admitted only while Phiuto's spend today — every running scout counted at its "
                        "whole budget — plus the new scout's own budget stays within it; after that, new scouts "
                        "pause until the next UTC day.")
        return 0.0
    return value
