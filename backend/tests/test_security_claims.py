"""The claims in docs/security/SECURITY-OVERVIEW.md are true of the code.

A security overview is only worth sending to a buyer if it cannot quietly go stale. Every figure it states is
read from the constant that enforces it, the sentence that states it is looked up in the document, and the
strongest claims are exercised, not just named - so changing either side without the other turns this red.
"""

import re
import sqlite3
from pathlib import Path

from phiuto import control, hosting, llm, store
from phiuto.control import ControlPlane

OVERVIEW = (Path(__file__).resolve().parents[2] / "docs" / "security" / "SECURITY-OVERVIEW.md").read_text(encoding="utf-8")
# assembled at runtime, never written as a literal: a quoted secret-shaped string trips the repo's secret scanner
SECRET = "dummy-" + "x" * 40


def _default(name: str):
    return hosting.Hosting.__dataclass_fields__[name].default


def test_the_scout_link_and_the_delete_secret_are_128_bit_and_only_their_hash_is_stored(tmp_path):
    assert "a 128-bit random token. Only its SHA-256 is stored" in OVERVIEW
    assert "deletion needs a second 128-bit secret, compared in constant time" in OVERVIEW
    assert control._PUBLIC_TOKEN.pattern == "[a-f0-9]{32}"                     # 32 hex characters = 128 bits
    path = tmp_path / "control.sqlite3"
    plane = ControlPlane(path, SECRET, require_secret=True)
    token, delete_token = plane.add_public_run("a" * 12, "b" * 12)
    assert re.fullmatch(r"[a-f0-9]{32}", token) and re.fullmatch(r"[a-f0-9]{32}", delete_token) and token != delete_token
    assert plane.public_run(token) == ("a" * 12, "b" * 12)
    # a malformed link, a prefix of a real one and an unknown one answer alike
    assert plane.public_run(token[:31]) is None and plane.public_run("f" * 32) is None and plane.public_run("x") is None
    assert plane.public_delete_allowed(token, delete_token) and not plane.public_delete_allowed(token, token)
    # "a copy of the database opens nothing": neither raw secret is anywhere in the control database
    raw = b"".join(p.read_bytes() for p in tmp_path.iterdir() if p.name.startswith("control.sqlite3"))
    assert token.encode() not in raw and delete_token.encode() not in raw
    rows = sqlite3.connect(path).execute("SELECT * FROM public_runs").fetchall()
    assert rows and not any(token in map(str, r) or delete_token in map(str, r) for r in rows)


def test_retention_periods():
    assert _default("anon_retention_days") == 30 and _default("payload_retention_days") == 2
    assert store._REGISTER_CACHE_DAYS == 7
    for row in ("| The client's website and scout results (companies, roles, signals) | 30 days",
                "| Cached copies of fetched pages (may incidentally contain names) | 2 days |",
                "| Cached register answers (company data) | 7 days |"):
        assert row in OVERVIEW, row


def test_every_model_call_has_an_output_ceiling():
    assert set(llm.MAX_OUTPUT_TOKENS) >= {"fast", "strong", "background"}
    assert "per-call output ceilings" in OVERVIEW


def test_the_overview_names_what_is_not_true_yet():
    # the section that keeps the document honest must not be deleted to make it read better
    assert re.search(r"^## 8\. What is \*\*not\*\* true yet", OVERVIEW, re.M)
    assert "No third-party penetration test, SOC 2 or ISO 27001" in OVERVIEW
    assert "The only hard cap is the OpenAI account setting" in OVERVIEW


def test_the_pinning_and_shown_address_claims_are_true_of_the_code():
    """§4's newest sentences, each tied to what enforces it: change the code or the sentence and this goes red."""
    from phiuto import egress, scraping, shown
    assert "connect through a per-scout local proxy that looks the name up once" in OVERVIEW
    assert "requires every answer to be public and connects to exactly that address" in OVERVIEW
    assert "their own bounded pool" in OVERVIEW or "own bounded pool" in OVERVIEW
    assert egress.EgressProxy.__doc__ and "resolve" in egress.__doc__ and scraping.Scraper.egress_proxy_url
    # "NO_PROXY included" — the boot refusal exists, and is what the sentence says
    assert "`NO_PROXY` included" in OVERVIEW and "no_proxy" in hosting._NO_PROXY_ENV
    # "downloads and WebRTC blocked", "wall-clock limit", "limit on the size of the page", "limit on what it may write"
    for phrase in ("service workers, downloads and WebRTC blocked", "a wall-clock limit that kills a page",
                   "a limit on the size of the page it may build", "a limit on what it may write to disk"):
        assert phrase in OVERVIEW, phrase
    assert scraping._RENDER_GRACE_S > 0 and scraping._DOM_NODES_MAX > 0 and scraping._PROFILE_MAX_BYTES > 0
    assert set(scraping._WEBRTC_OFF) <= set(scraping._BROWSER_FLAGS)
    # "only addresses that Phiuto's own tools showed it (or, with the provider's search, plain addresses with no query string)"
    assert "only addresses that Phiuto's own tools showed it" in OVERVIEW and "no query string" in OVERVIEW
    assert shown.PLAIN_PATH_MAX > 0 and shown.ShownUrls(provider_search=True).refusal("https://x.example/a?b=1")
    assert not shown.ShownUrls(provider_search=True).refusal("https://x.example/a")


def test_the_contact_and_line_break_claims_are_true_of_the_code():
    from phiuto import contact, namesafe
    assert "an e-mail address, phone number, handle or profile link in any text is withheld whole" in OVERVIEW
    assert "a name split over a line break is still a name" in OVERVIEW
    assert namesafe.safe_text("ring direkt 070-123 45 67") == "" and namesafe.safe_text("e-post lars@fiktivia.example") == ""
    assert namesafe.has_name("Anna\nSvensson") and contact.has_contact("@larsinkop")


# ── booking links (booking security review 2026-10-01, BK-M4) ─────────────────────────────────────────────────────────
SECURITY = Path(__file__).resolve().parents[2] / "docs" / "security"
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def _doc(name: str) -> str:
    return (SECURITY / name).read_text(encoding="utf-8")


def test_the_records_name_booking_its_data_subjects_and_its_recipient():
    """Prospects are a data-subject class, Calendly a recipient of the visitor's token and of the prospect's address: a
    record that omits them is the record a regulator reads first."""
    ropa, subs, dpia = _doc("ROPA.DRAFT.md"), _doc("SUBPROCESSORS.md"), _doc("DPIA.DRAFT.md")
    row = next(line for line in ropa.splitlines() if line.startswith("| 6 |"))
    for needle in ("Booking links", "prospects", "Calendly", "SHA-256", "never stored or logged", "30 days"):
        assert needle in row, needle
    assert "**Calendly**" in subs and "personal Calendly token" in subs
    assert "A prospect" in dpia and "Calendly" in dpia


def test_a_third_party_frame_on_the_site_is_only_ever_calendly_and_the_overview_says_so():
    """The overview claims "no third-party script" and names the one planned exception. The day the prospect's page ships
    a frame, its ``frame-src`` must name Calendly and nothing else, and the claim must already say why and when."""
    overview, evidence = OVERVIEW, _doc("EVIDENCE.md")
    assert "One planned exception, not built" in overview and "https://calendly.com" in overview and "frame-src" in overview
    assert "until the booking page's Calendly frame ships" in evidence
    sources = [FRONTEND / "next.config.ts", *(FRONTEND / "src").rglob("*.ts*")]
    sources = [path for path in sources if path.is_file()]
    text = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    for directive in re.findall(r"frame-src([^;\"'`]*)", text):
        assert set(directive.split()) <= {"https://calendly.com"}, f"frame-src allows more than Calendly: {directive!r}"
