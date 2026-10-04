"""Fixture mode (``identity/12`` §5, ``13`` M0): the whole loop with no network and no key.

``PHIUTO_OFFLINE=1`` swaps three things and nothing else: the gateway serves a
**synthetic** web from ``tests/fixtures/web`` (every company, person and address in
it is invented — no real person's data in git or CI), this class answers each
model seam from ``tests/fixtures/llm``, and the one keyless API a study asks in fixture
mode — Hacker News's search (:func:`hackernews_transport`) — answers from
``tests/fixtures/api``. The engine, the grounding gates, the confidence arithmetic,
routing and delivery are the real code paths.

The canned answers deliberately include things the engine must *refuse*: a person
who is not on the page, a signal whose source is a deny-listed host, an aggregator
returned as a company website. The golden run asserts they are refused.

The playbook's seams (``strategy.*``, spec §8) and ``doc.transcribe`` (§7) are answered the same
way, from ``tests/fixtures/llm/strategy`` and ``doc_transcripts.json``. Their canned answers carry
the traps ``tests/test_strategy.py`` asserts are refused by code: a customer that is in none of the
seller's material, a competitor weakness quoted from no page, another with a real sentence attached
that does not say it, a recipe pointing at a deny-listed host, a "has budget" criterion, and what a
page's injected instruction asked for.

``seed.search`` is answered from an ORDERED file — ``candidates.json``, one batch per call — so which
angle gets which batch depends on nothing but the order of the calls. A playbook's search angles
(``strategy.ANGLE_PREFIX``) are therefore answered from a file of their own,
``strategy/angle_candidates.json`` (keyed by segment name, ``*`` for any other), WITHOUT taking a
batch: a run with a playbook gives the plan's own angles exactly the batches a run without one does.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from .config import BACKEND_DIR, FAST_MODELS, STRONG_MODELS, Settings
from .deliver import PLAYBOOK_FACT
from .llm import HitsCallback, Meter, ProvenanceSink, SearchHit, SearchOptions, Tier, ToolSpec
from .strategy import ANGLE_PREFIX
from .urls import registrable_domain

T = TypeVar("T", bound=BaseModel)
LLM_FIXTURES = BACKEND_DIR / "tests" / "fixtures" / "llm"
API_FIXTURES = BACKEND_DIR / "tests" / "fixtures" / "api"
_ANGLE_MARK = "SEARCH ANGLE FOR THIS CALL: "       # how seed.seed_wave hands ONE angle to seed.search


def _load(name: str) -> Any:
    path = LLM_FIXTURES / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _days_ago(text: str) -> str:
    """Fixtures write dates as ``@-20d`` so decay tests do not rot with the calendar."""
    m = re.fullmatch(r"@-(\d+)d", text or "")
    return (date.today() - timedelta(days=int(m.group(1)))).isoformat() if m else text


def _approx_tokens(user: str | list[Any]) -> int:
    """``user`` is a string for every seam but ``doc.transcribe``, where it is a list of input
    messages carrying an ``input_file`` part. Text is metered at four characters a token; a file
    gets a flat stand-in per kilobyte — fixture money, never a claim about what a PDF costs."""
    if isinstance(user, str):
        return len(user) // 4
    total = 0
    for message in user:
        content = message.get("content") if isinstance(message, dict) else None
        for part in ([content] if isinstance(content, str) else content or []):
            if isinstance(part, str):
                total += len(part) // 4
            elif isinstance(part, dict):
                total += len(str(part.get("text", ""))) // 4 + len(str(part.get("file_data", ""))) // 64
    return total


def _user_text(user: str | list[Any]) -> str:
    """What a prompt SAYS: the string itself, or the text parts of ``doc.transcribe``'s message list — never the file."""
    if isinstance(user, str):
        return user
    texts: list[str] = []
    for message in user:
        content = message.get("content") if isinstance(message, dict) else None
        for part in ([content] if isinstance(content, str) else content or []):
            if isinstance(part, str):
                texts.append(part)
            elif isinstance(part, dict) and part.get("text"):
                texts.append(str(part["text"]))
    return "\n".join(texts)


def _input_filename(user: str | list[Any]) -> str:
    if isinstance(user, str):
        return ""
    for message in user:
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get("filename"):
                return str(part["filename"])
    return ""


def _transcript(schema: type[T], user: str | list[Any]) -> T:
    """Keyed by the uploaded file's name; ``*`` answers for any other file. The entries are written
    in the shape of :class:`phiuto.documents.DocTranscriptOut` — pages, complete, note."""
    table = _load("doc_transcripts.json") or {}
    entry = table.get(_input_filename(user)) or table.get("*")
    if entry is None:
        raise ValueError("offline mode has no transcript fixture (tests/fixtures/llm/doc_transcripts.json)")
    return schema.model_validate(entry)


def _product_model(user: str) -> Any:
    """What ``product.model`` reads off the seller's site: the entry of ``product_model_by_site.json`` for the site the
    prompt names — a kiosk that sells to consumers, a parked domain: sites the understanding gate stops (ledger Ruling
    66(a)) — else ``product_model.json``, the golden run's seller, whatever site a test reads."""
    site = re.search(r"^Seller website: (\S+)", user, flags=re.M)
    by_site = _load("product_model_by_site.json") or {}
    return by_site.get(registrable_domain(site.group(1)) if site else "") or _load("product_model.json")


def _playbook_candidates(user: str) -> list[dict[str, Any]] | None:
    """What a PLAYBOOK angle finds — or None when this call runs one of the plan's own angles, which
    are answered from the ordered batches. The segment is read from the angle's own label."""
    angle = user.rpartition(_ANGLE_MARK)[2]
    if not angle.startswith(ANGLE_PREFIX):
        return None
    table = _load("strategy/angle_candidates.json") or {}
    segment = angle[len(ANGLE_PREFIX):].partition(": ")[0]
    found = table.get(segment, table.get("*", []))
    return list(found) if isinstance(found, list) else []


_STRATEGY_STRUCTURED = {"strategy.segments", "strategy.critic", "strategy.synthesis", "strategy.lite"}
_STRATEGY_AGENTS = {"strategy.market", "strategy.rivals", "strategy.buyers"}


class OfflineLLM:
    def __init__(self, settings: Settings, budget_eur: float) -> None:
        self.meter = Meter(budget_eur=budget_eur, settings=settings)
        self._seed_calls = 0
        self.playbook_angles_answered = 0
        self.search_options_seen: list[SearchOptions | None] = []
        self.search_calls: list[tuple[str, SearchOptions | None]] = []    # each metered search, by seam
        self.tool_outputs: list[str] = []
        self.strategy_tool_outputs: list[str] = []      # kept apart: the golden run counts people.explore's
        # every prompt a seam received, as ``(seam, its user text)``: what the tests read to see what a model was shown
        # (task U1 — a page's instruction must never reach one). A tool's answer is in ``tool_outputs``.
        self.received: list[tuple[str, str]] = []
        # the provenance seam, as OpenAILLM has it: every metered search below tells it what the fixture "found". A
        # fixture reports no query text — the provider's search is not simulated, only its answer — so the record
        # gets the query row a real search without a reported query gets.
        self.provenance_sink: ProvenanceSink | None = None

    def _searched(self, seam: str, hits: list[SearchHit]) -> list[SearchHit]:
        if self.provenance_sink is not None:
            self.provenance_sink(hits, {"seam": seam, "queries": []})
        return hits

    async def describe(self) -> dict[str, Any]:
        return {"provider": "offline-fixtures", "strong": "fixture", "fast": "fixture"}

    async def structured(self, seam: str, system: str, user: str | list[Any], schema: type[T], *,
                         tier: Tier = "fast", max_output_tokens: int | None = None) -> T:
        self.received.append((seam, _user_text(user)))
        self.meter.check()
        self.meter.add(seam, (STRONG_MODELS if tier == "strong" else FAST_MODELS)[0], _approx_tokens(user), 300)
        if seam == "doc.transcribe":        # the one seam whose ``user`` is a message list, not a string
            return _transcript(schema, user)
        if seam in _STRATEGY_STRUCTURED:
            data = _load(f"strategy/{seam.removeprefix('strategy.')}.json")
            if data is None:
                raise ValueError(f"no strategy fixture for seam {seam}")
            return schema.model_validate(data)
        assert isinstance(user, str), f"seam {seam} takes a string prompt"
        if seam == "product.model":
            return schema.model_validate(_product_model(user))
        if seam == "company.assess":
            domain = re.search(r"Domain: (\S+)", user)
            data = _load(f"assess/{domain.group(1) if domain else ''}.json")
            if data is None:
                raise ValueError(f"no assess fixture for {domain.group(1) if domain else '?'}")
            return schema.model_validate(data)
        if seam == "page.find_people":
            url = re.search(r"PAGE: (\S+)", user)
            people = (_load("people.json") or {}).get(url.group(1) if url else "", [])
            return schema.model_validate({"people": people})
        if seam == "directory.extract":
            # a list page's links → what the model picks out of them (docs/adr/0010). The fixture's
            # picks include the page's own injected instruction and an invented company: discover.py
            # keeps only what is really a link on the page, which is what the golden run asserts.
            url = re.search(r"PAGE: (\S+)", user)
            picks = (_load("directory.json") or {}).get(url.group(1) if url else "", [])
            return schema.model_validate({"candidates": picks})
        if seam == "signal.quote_check":
            return schema.model_validate({"supported": False, "quote": "", "date": ""})
        if seam in ("reddit.themes", "hackernews.themes"):
            # the canned themes carry the traps phiuto.studies.market must refuse: a theme pointing at no post, one at
            # none that exists, one naming a website, one addressed to a model, one pointing at a deny-listed platform
            # — and Hacker News's one naming a person, which a visitor's scout drops
            return schema.model_validate(_load(f"{seam.partition('.')[0]}_themes.json") or {"themes": []})
        if seam == "approach.draft":
            return schema.model_validate(self._approach(user))
        if seam == "replan.angles":
            return schema.model_validate(_load("replan_angles.json") or {"angles": []})
        raise ValueError(f"offline mode has no fixture for seam {seam}")

    async def search(self, seam: str, system: str, user: str, schema: type[T], *,
                     options: SearchOptions | None = None) -> tuple[T, list[SearchHit]]:
        self.received.append((seam, user))
        self.meter.check()
        self.meter.add(seam, STRONG_MODELS[0], len(user) // 4, 400, searches=2)
        self.search_options_seen.append(options)
        self.search_calls.append((seam, options))
        if seam == "seed.search":
            from_playbook = _playbook_candidates(user)
            if from_playbook is not None:       # never takes a batch: see the module docstring
                self.playbook_angles_answered += 1
                return schema.model_validate({"candidates": from_playbook}), self._searched(seam, [])
            waves = _load("candidates.json") or []
            batch = waves[self._seed_calls] if self._seed_calls < len(waves) else []
            self._seed_calls += 1
            return schema.model_validate({"candidates": batch}), self._searched(seam, [])
        company = re.search(r"COMPANY: .*? — https?://([^/\s]+)", user)
        domain = company.group(1).removeprefix("www.") if company else ""
        if seam == "signals.research":
            data = (_load("research.json") or {}).get(domain, {"signals": [], "person_mentions": []})
            for s in data["signals"]:
                s["date"] = _days_ago(s["date"])
            # `consulted` = URLs the search touched but did not cite: leads for free corroboration
            hits = [SearchHit(url=u, cited=False) for u in data.get("consulted", [])]
            return schema.model_validate({k: data[k] for k in ("signals", "person_mentions")}), \
                self._searched(seam, hits)
        if seam in ("reddit.search", "linkedin.company"):
            # a study's provider search restricted to one platform (B5): what the search touched and what the model
            # listed of it — with a user's own page, a person's profile and a link the search never returned among them
            table = _load(f"{seam.replace('.', '_')}.json") or {}
            data = table.get(domain, {}) if seam == "linkedin.company" else table
            hits = [SearchHit(url=h["url"], title=h.get("title", ""), cited=h.get("cited", True))
                    for h in data.get("hits", [])]
            return schema.model_validate({"links": data.get("links", [])}), self._searched(seam, hits)
        raise ValueError(f"offline mode has no fixture for search seam {seam}")

    async def agent(self, seam: str, system: str, user: str, schema: type[T], *, tools: list[ToolSpec],
                    options: SearchOptions | None = None, max_rounds: int = 6, tier: Tier = "strong",
                    max_tool_calls: int | None = None,
                    on_hits: HitsCallback | None = None) -> tuple[T, list[SearchHit]]:
        """A scripted stand-in for the tool-using loop: it really calls the handlers it is given,
        so the gateway, the fetch cap and the grounding gates downstream are all the real code. Its
        search shows the model nothing, so ``on_hits`` is never told anything."""
        self.received.append((seam, user))
        self.meter.check()
        self.meter.add(seam, (STRONG_MODELS if tier == "strong" else FAST_MODELS)[0], len(user) // 4, 500, searches=1)
        self._searched(seam, [])
        if seam in _STRATEGY_AGENTS:
            # {"fetch": [urls…], "output": {…}} — the fetches REALLY go through the handler the
            # specialist was given, so the gateway, the fetch cap and the evidence ledger are real
            script = _load(f"strategy/{seam.removeprefix('strategy.')}.json")
            if script is None:
                raise ValueError(f"no strategy fixture for seam {seam}")
            self.search_options_seen.append(options)
            fetch_page = {t.name: t for t in tools}["fetch_page"].handler
            self.strategy_tool_outputs += [await fetch_page({"url": url}) for url in script.get("fetch", [])]
            return schema.model_validate(script.get("output", {})), []
        company = re.search(r"COMPANY: .*? — https?://([^/\s]+)", user)
        script = (_load("explore.json") or {}).get(company.group(1).removeprefix("www.") if company else "", {})
        fetch = {t.name: t for t in tools}["fetch_page"].handler
        self.tool_outputs += [await fetch({"url": url}) for url in script.get("fetch", [])]
        return schema.model_validate({"mentions": script.get("mentions", [])}), []

    async def deep_search(self, seam: str, system: str, user: str, schema: type[T], *,
                          options: SearchOptions | None = None, max_tool_calls: int = 40,
                          max_wait_s: float = 600.0) -> tuple[T, list[SearchHit]]:
        self.received.append((seam, user))
        self.meter.check()
        self.meter.add(seam, STRONG_MODELS[0], 60_000, 4_000, searches=25)
        return schema.model_validate({"candidates": _load("deep_candidates.json") or []}), self._searched(seam, [])

    @staticmethod
    def _approach(user: str) -> dict[str, Any]:
        facts = re.findall(r"^(F\d+)\. (.+)$", user, flags=re.M)
        about_them = next((f for f in facts if "describes itself" in f[1]), facts[0])
        signal = next((f for f in facts if f[1].startswith("Signal")), None)
        rival = next((f for f in facts if f[1].startswith("Competitor")), None)
        person = next((f for f in facts if f[1].startswith("The contact is")), None)
        # a run with a playbook offers the seller's own grounded messaging as labelled facts (deliver.py)
        pillar = next((f for f in facts if f[1].startswith(PLAYBOOK_FACT)), None)
        used = [f[0] for f in (about_them, signal, rival, person, pillar) if f]
        hook = signal[1].split(": ", 1)[1] if signal else about_them[1].split(": ", 1)[1]
        return {
            "channel": "Email first — a published work address exists" if "Published work email" in user
                       else "Switchboard or contact form — no personal route is published",
            "angle": f"Lead with what is verifiably happening at the company ({used[0]}).",
            "opener": f"I noticed this about you: {hook} That is usually when the reporting workload lands on one team. "
                      "We help manufacturers of your size get it done without a consultant. Worth a short call?",
            "fact_ids_used": used,
            "facts_to_mention": [f[1] for f in (signal, rival, pillar) if f][:3] or [about_them[1]],
            "avoid": ["Do not imply you know their internal process — only the public facts above are verified."],
            "success_factors": [f"A live, verified signal ({signal[0]})" if signal else f"Clear company fit ({about_them[0]})"],
            "risk_factors": ["The role's start date is unknown; they may be new and not yet own the budget."],
        }


def hackernews_transport() -> httpx.MockTransport:
    """Algolia's Hacker News search in fixture mode (``phiuto.studies.hackernews``): every question is answered from
    ``tests/fixtures/api/hn_algolia.json`` — by its query, ``*`` for any other. The canned hits carry what the study
    must never read (a submitter, a story's own text, a comment's, the address a story links to) and what it must not
    keep (the same story twice, an id that is not one, a comment, a title naming an account — and one naming a person,
    which a visitor's scout drops)."""
    table = json.loads((API_FIXTURES / "hn_algolia.json").read_text(encoding="utf-8"))

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path != "/api/v1/search":
            return httpx.Response(404, json={"message": "not found"})
        return httpx.Response(200, json=table.get(request.url.params.get("query", ""), table["*"]))

    return httpx.MockTransport(handler)
