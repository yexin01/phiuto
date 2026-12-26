"""Is this OpenAI key usable — and if not, what should the client do about it, in their words.

Hosted Phiuto runs on the **client's own key** (``docs/adr/0011``), so the commonest first failure
is not ours to fix: a mistyped key, a restricted key without the Responses permission, an empty
balance, a project that blocks the model. Each of those has a different remedy in the client's
OpenAI dashboard, and "OpenAI rejected the API key" tells them none of it. This module turns a key
into a :class:`KeyReport` before any money is spent on a run, and turns a provider error into the
same plain sentences when a run fails later (:func:`explain_openai_error`).

Two calls, because one cannot answer the question:

1. ``GET /v1/models`` is free and catches a wrong key (401). It **cannot** be the whole check: a
   restricted key that is perfectly able to run the product may lack the list-models scope (403 —
   carry on), and a listing proves neither credit nor access to the Responses API.
2. One tiny ``responses.create`` on the fast model (``store=False``, 16 output tokens — a fraction
   of a cent, on the client's key, and the UI says so first) proves scope, model access and credit.
   Its ``x-ratelimit-limit-*`` headers give the account's usage tier.

Error codes, scope names and tier numbers are the ones verified against the live OpenAI docs on
2026-09-21 (error-codes, spend-limits, rbac, rate-limits). The legacy strings ``insufficient_quota``,
``invalid_api_key`` and ``model_not_found`` no longer appear there and are matched defensively only.

**The key never leaves this function's frame**: it is not in the report, not in a raised message
(nothing is raised — every failure becomes a report), not in a log line. Messages are our own
sentences, never the provider's text, which can echo part of a credential; they still pass through
:func:`phiuto.redact.scrub`.
"""

from __future__ import annotations

import logging
import math
import re
from typing import Any, Literal, Sequence

from pydantic import BaseModel, Field

from .config import FAST_MODELS, STRONG_MODELS
from .hosting import OPENAI_BASE_URL
from .redact import looks_like_key, scrub

log = logging.getLogger(__name__)

KeyCode = Literal["ok", "invalid_key", "missing_scope", "no_credit", "model_blocked", "rate_limited",
                  "region_unsupported", "unreachable"]

_TIMEOUT_S = 20.0
# 429s that are about money, not pace: "retrying billing, spend, or quota errors won't restore API access".
_NO_CREDIT: dict[str, str] = {
    "credit_balance_exhausted":
        "Your OpenAI account has no credit left. Add credit under Billing in your OpenAI dashboard, then check "
        "the key again. Waiting or retrying will not help.",
    "billing_not_active":
        "OpenAI reports that billing is not active for the account this key belongs to. Set up or reactivate "
        "billing under Billing in your OpenAI dashboard, then check the key again. Waiting or retrying will not help.",
    "api_key_spend_limit_exceeded":
        "This API key has reached its own spend limit. Raise that key's spend limit in your OpenAI dashboard, or "
        "use another key, then check it again. Waiting or retrying will not help.",
    "project_spend_limit_exceeded":
        "The OpenAI project this key belongs to has reached its spend limit. Raise that project's spend limit in "
        "your OpenAI dashboard, then check the key again. Waiting or retrying will not help.",
    "organization_spend_limit_exceeded":
        "Your OpenAI organization has reached its spend limit. An owner of the organization can raise it in the "
        "OpenAI dashboard. Waiting or retrying will not help.",
    "organization_usage_limit_exceeded":
        "Your OpenAI organization has reached the monthly usage limit of its usage tier. An owner of the "
        "organization can review its limits in the OpenAI dashboard. Retrying will not help.",
    "insufficient_quota":
        "OpenAI reports that this key's account is out of credit or quota. Check Billing in your OpenAI "
        "dashboard, then check the key again. Waiting or retrying will not help.",
}
_KNOWN_CODES = (*_NO_CREDIT, "invalid_api_key", "model_not_found", "slow_down", "server_is_overloaded")
_STATUS_IN_TEXT = re.compile(r"(?:error code:\s*|rejected the api key \()(\d{3})")
_SCOPES_IN_TEXT = re.compile(r"missing scopes?:\s*([a-z0-9_.]+(?:\s*,\s*[a-z0-9_.]+)*)")
# What makes a piece of TEXT the provider's: it starts with one of the SDK's error class names — how
# engine.py stores an exception, "RateLimitError: Error code: 429 - …" — or with one of the two sentences
# llm.py raises about a provider refusal. Nothing else is classified. Without this gate the heuristics
# below read "PermissionError: … insufficient permissions to write /data/…" as a restricted key, and a
# prospect's page that merely says "error code: 401" as a revoked one — and the client is told to rotate a
# key that is fine. Matched against lower-cased text; "permissionerror:" is not "permissiondeniederror:".
_SDK_ERRORS = ("apierror", "apistatuserror", "apiconnectionerror", "apitimeouterror", "apiresponsevalidationerror",
               "authenticationerror", "permissiondeniederror", "notfounderror", "badrequesterror", "conflicterror",
               "unprocessableentityerror", "ratelimiterror", "internalservererror")
_PROVIDER_TEXT = re.compile(r"\s*(?:llmunavailable:\s*)?(?:(?:" + "|".join(_SDK_ERRORS) + r"):"
                            r"|error code: \d{3} - "       # how the SDK words an APIStatusError: str(exc) starts with it
                            r"|openai rejected the api key \(|no usable \w+ model for seam )")


class KeyModels(BaseModel):
    strong: str = ""
    fast: str = ""


class KeyLimits(BaseModel):
    rpm: int | None = None      # requests per minute OpenAI allows this key on the fast model
    tpm: int | None = None      # tokens per minute
    hint: str = ""              # the same, as a sentence, with the usage tier when it is recognisable


class KeyReport(BaseModel):
    ok: bool
    code: KeyCode
    message: str
    models: KeyModels = Field(default_factory=KeyModels)
    limits: KeyLimits = Field(default_factory=KeyLimits)


# ── explaining a provider error ──────────────────────────────────────────────


def _provider_error(exc: BaseException) -> BaseException | None:
    """The OpenAI SDK's error behind ``exc``, or ``None``. ``llm.py`` wraps provider errors
    (``raise LLMUnavailable(...) from exc``), so the chain is walked: explain the cause."""
    from openai import OpenAIError

    seen: BaseException | None = exc
    for _ in range(6):
        if seen is None:
            break
        if isinstance(seen, OpenAIError):
            return seen
        seen = seen.__cause__ or seen.__context__
    return None


_NOT_THE_PROVIDERS: tuple[int, str, str, bool] = (0, "", "", False)


def _facts(error: BaseException | str) -> tuple[int, str, str, bool]:
    """``(http status or 0, provider error code, lower-cased text, is a transport failure)`` — all
    empty unless the error is recognisably the provider's: an SDK exception (or one raised from
    one), or text that :data:`_PROVIDER_TEXT` accepts."""
    exc_code, status, offline = "", 0, False
    provider = None if isinstance(error, str) else _provider_error(error)
    if provider is not None:
        from openai import APIConnectionError, APIStatusError

        text = str(provider).lower()
        offline = isinstance(provider, APIConnectionError)     # includes APITimeoutError; the SDK wraps httpx's errors
        # attributes are trusted on the SDK's own errors only: some other library's ``status_code`` is not OpenAI's
        answered = provider if isinstance(provider, APIStatusError) else None
        exc_code = " ".join(str(getattr(answered, name, "") or "") for name in ("code", "type")).lower()
        status = int(getattr(answered, "status_code", 0) or 0)
    else:
        # stored text, or an exception with no SDK error behind it (an LLMUnavailable rebuilt from a
        # run row): its words alone decide, and only if they are the provider's to begin with
        text = str(error).lower()
        if not _PROVIDER_TEXT.match(text):
            return _NOT_THE_PROVIDERS
        # the SDK's class names, as engine.py stores them — NOT any "connection error": a prospect's
        # site that refused a fetch must never be explained as "could not reach OpenAI"
        offline = "apiconnectionerror:" in text or "apitimeouterror:" in text
    found = _STATUS_IN_TEXT.search(text)
    code = next((known for known in _KNOWN_CODES if known in exc_code or known in text), "")
    return status or (int(found.group(1)) if found else 0), code, text, offline


def _classify(status: int, code: str, text: str, offline: bool) -> str:
    if offline:
        return "unreachable"
    if code in _NO_CREDIT:
        return "no_credit"
    # text before status: the docs do not state which status a missing scope arrives with
    if "missing scope" in text or "insufficient permissions" in text:
        return "missing_scope"
    if "country, region, or territory" in text:
        return "region_unsupported"
    if status == 401 or code == "invalid_api_key":
        return "invalid_key"
    model_named = "model" in text and any(s in text for s in ("not exist", "not found", "access", "not allowed"))
    if status == 404 or code == "model_not_found" or (status in {400, 403} and model_named):
        return "model_blocked"
    if status == 403:
        return "missing_scope"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "unreachable"
    return ""


def _count(value: Any) -> int | None:
    """A header that should be a positive number, or ``None`` — for a missing one, for text (a
    ``Retry-After`` may be a date), and for what a misbehaving provider or a proxy in front of it can
    send: zero, a negative, ``nan``, and ``inf``/``1e400``, on which ``int(float(...))`` raises
    ``OverflowError`` — not the ``ValueError`` one would guard against."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if math.isfinite(number) and number >= 1 else None


def _retry_after(error: BaseException | str) -> int:
    """Seconds, capped at an hour; ``0`` when the provider did not say."""
    provider = None if isinstance(error, str) else _provider_error(error)
    headers = getattr(getattr(provider, "response", None), "headers", None)
    return min(3600, _count(headers.get("retry-after")) or 0) if headers is not None else 0


def _message(kind: str, status: int, code: str, text: str, error: BaseException | str, models: Sequence[str]) -> str:
    if kind == "invalid_key":
        if "member of an organization" in text:
            return ("OpenAI says the account behind this key is not a member of an organization. In your OpenAI "
                    "dashboard, create or join an organization, then create a new project key and paste it here.")
        return ("OpenAI did not accept this key: it is mistyped, revoked or expired. Create a new key under API keys "
                "in your OpenAI dashboard and paste it here.")
    if kind == "missing_scope":
        found = _SCOPES_IN_TEXT.search(text)
        scopes = f" (OpenAI names: {', '.join(s.strip() for s in found.group(1).split(','))})" if found else ""
        return (f"This is a restricted key without a permission Phiuto needs{scopes}. In your OpenAI dashboard, open "
                "API keys, edit this key, and set Model capabilities to Request and Responses to Write and Read "
                "(List models: Read lets Phiuto confirm your models). Then check the key again.")
    if kind == "no_credit":
        return _NO_CREDIT[code]
    if kind == "model_blocked":
        wanted = f" ({', '.join(models)})" if models else ""
        return (f"The OpenAI project this key belongs to may not use the models Phiuto runs on{wanted}. In your "
                "OpenAI dashboard, check that project's allowed models, or create the key in a project without a "
                "model restriction.")
    if kind == "rate_limited":
        wait = _retry_after(error)
        when = f"in {wait} seconds" if wait else "in a minute"
        return (f"OpenAI is rate-limiting this key right now. That is temporary and is not a billing problem: try "
                f"again {when}.")
    if kind == "region_unsupported":
        return ("OpenAI does not accept API requests from the region this Phiuto server runs in. That is a problem "
                "on our side, not with your key — please tell us.")
    if status >= 500:
        return (f"OpenAI answered with a server error (HTTP {status}). That is on OpenAI's side, not your key: try "
                "again in a minute.")
    return ("Phiuto could not reach OpenAI just now, so the key was not checked. Nothing suggests a problem with "
            "your key: try again in a minute.")


def explain_openai_error(exc: BaseException | str, *, models: Sequence[str] = ()) -> tuple[str, str]:
    """``(code, plain message)`` for a provider failure, or ``("", "")`` when the error is not
    recognisably OpenAI's (a budget ceiling, a bug of ours). Accepts the exception or — for a run
    that failed earlier — the text stored in ``runs.error``. The message is our own sentence; the
    provider's text is read for classification only and never quoted."""
    status, code, text, offline = _facts(exc)
    kind = _classify(status, code, text, offline)
    if not kind:
        return "", ""
    return kind, scrub(_message(kind, status, code, text, exc, models))


# A fault of the model provider's that passes by itself: what a run that stopped on one says (engine._guarded), and what
# a client of a server running on the operator's key reads for one
PROVIDER_BUSY = "The AI provider did not answer or is limiting requests; try again in a few minutes."
# What that client reads for every other fault of the key or its account. The sentences above tell the key's OWNER what
# to change in their OpenAI dashboard, and a hosted client has neither the key nor the dashboard (hosting.py)
OPERATORS_FAULT = ("Phiuto could not use its AI service because of a fault on our side, not in anything you entered; "
                   "please tell us.")

# What the public watchdog writes on a scout's ledger when it stops a scout that ran past its time (ledger Ruling 19;
# tenancy.Runs._watchdog). Here, beside the classifier that has to recognise it (architecture plan §5 rule 11).
OVERTIME = "This scout ran past its time limit and was stopped. What it found is kept."

# What a failed run's stored text can say that is NOT the provider's, and what the client can do about
# it. Anchored at the start, like _PROVIDER_TEXT: a prospect's page quoted inside some other error must
# never be read as one of these.
_OUR_ERRORS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\s*the server restarted while this run was in progress"), "interrupted",
     "Phiuto was restarted while this run was in progress. What it had found is kept and can be exported. Run "
     "again to continue: pages it already read are cached, so the second run is cheaper."),
    (re.compile(r"\s*this run stopped without finishing"), "interrupted",
     "This run stopped without finishing: the program running it was closed, or could not save. What it had found is "
     "kept and can be exported. Run again to continue: pages it already read are cached, so the second run is cheaper."),
    (re.compile(r"\s*(?:llmunavailable:\s*)?could not read \S+:"), "site_unreadable",
     "Phiuto could not read your website, so it had nothing to derive your offer from. Check the address, and "
     "that the site answers an ordinary browser without a login. A site that refuses automated readers is "
     "reported as blocked, not worked around."),
    (re.compile(r"\s*this scout ran past its time limit"), "time_limit", OVERTIME),
    (re.compile(r"\s*the ai provider did not answer"), "provider_busy", PROVIDER_BUSY),
)


def explain_error_text(text: str | None) -> tuple[str, str] | None:
    """``(code, plain message)`` for the text a failed run left in ``runs.error`` — already scrubbed by
    the Store — or ``None`` when Phiuto has nothing more useful to say than the text itself. A small
    classifier over TEXT only (there is no exception left to inspect by the time a client opens the
    run): the provider's errors through :func:`explain_openai_error`, plus the endings of our own that
    have a remedy or a plain reason (:data:`_OUR_ERRORS`). ``GET /api/runs/{id}`` serves it as ``error_help``,
    and ``publicview`` maps its code to a visitor's sentence. Never raises."""
    if not text or not isinstance(text, str):
        return None
    code, message = explain_openai_error(text)
    if code:
        return code, message
    lowered = text[:400].lower()
    for pattern, ours, sentence in _OUR_ERRORS:
        if pattern.match(lowered):
            return ours, sentence
    return None


def for_operators_key(code: str) -> tuple[str, str]:
    """``(code, sentence)`` of a provider fault of ``code`` for a client who brought no key: busy, or ours to fix."""
    if code in {"rate_limited", "unreachable"}:
        return "provider_busy", PROVIDER_BUSY
    return "internal", OPERATORS_FAULT


def operators_fault(text: str | None) -> tuple[str, str] | None:
    """:func:`for_operators_key` of the text a failed run keeps, or ``None`` when that text is not the provider's."""
    if not isinstance(text, str) or not _PROVIDER_TEXT.match(text.lower()):
        return None
    return for_operators_key(explain_openai_error(text)[0])


# ── checking a key ───────────────────────────────────────────────────────────


def _report(code: str, message: str, *, models: KeyModels | None = None, limits: KeyLimits | None = None) -> KeyReport:
    log.info("key check: %s", code)     # the verdict only — never the key, never the provider's text
    return KeyReport(ok=code == "ok", code=code, message=scrub(message),  # type: ignore[arg-type]
                     models=models or KeyModels(), limits=limits or KeyLimits())


def _failure(exc: BaseException, models: Sequence[str]) -> KeyReport:
    code, message = explain_openai_error(exc, models=models)
    if not code:    # an answer we have no sentence for: say so without guessing at the key
        status = int(getattr(exc, "status_code", 0) or 0)
        code, message = "unreachable", (f"OpenAI answered in a way Phiuto did not expect (HTTP {status or 'error'}), "
                                        "so the key was not checked. Try again in a minute.")
    return _report(code, message)


def _limits(headers: Any, model: str) -> KeyLimits:
    rpm, tpm = _count(headers.get("x-ratelimit-limit-requests")), _count(headers.get("x-ratelimit-limit-tokens"))
    if rpm is None or tpm is None:
        return KeyLimits(rpm=rpm, tpm=tpm)
    hint = f"OpenAI allows this key {rpm:,} requests and {tpm:,} tokens per minute on {model}."
    # rate-limits guide, 2026-09-21: tier 1 is 500 requests/min on these models, tier 2 is 5,000
    if rpm <= 500:
        hint += " That matches OpenAI's usage tier 1, the tier of a newly funded account. Runs work at this tier."
    elif rpm >= 5000:
        hint += " That matches OpenAI's usage tier 2 or higher."
    return KeyLimits(rpm=rpm, tpm=tpm, hint=hint)


async def _ping(client: Any, model: str) -> Any:
    """One tiny call in the Standard tier, as every run sends it (``llm.py``: the project's own setting could be Fast
    mode). A server that refuses that parameter is asked once more without it."""
    ask = {"model": model, "input": "ping", "max_output_tokens": 16, "store": False}
    try:
        return await client.responses.with_raw_response.create(service_tier="default", **ask)
    except Exception as exc:  # noqa: BLE001 — anything but that one refusal goes to the caller unchanged
        if getattr(exc, "status_code", 0) != 400 or getattr(exc, "param", None) != "service_tier":
            raise
    return await client.responses.with_raw_response.create(**ask)


async def _probe(client: Any, models: list[str]) -> tuple[str, Any, BaseException | None]:
    """The tiny paid call on the first of ``models`` this account may use, walking past a model it
    lacks as ``llm.py`` does. ``(model, raw response, None)``, or ``("", None, why)``."""
    failure: BaseException | None = None
    for model in models:
        try:
            raw = await _ping(client, model)
        except Exception as exc:  # noqa: BLE001 — classified by the caller; nothing is re-raised with the key in scope
            failure = exc
            if explain_openai_error(exc)[0] != "model_blocked":
                break
            continue            # this account does not have that model: walk on
        return model, raw, None
    return "", None, failure


async def _check(client: Any, strong: list[str], fast: list[str], confirm_strong: bool) -> KeyReport:
    listed: set[str] | None = None
    try:
        listed = {model.id for model in (await client.models.list()).data}
    except Exception as exc:  # noqa: BLE001 — classified below; nothing is re-raised with the key in scope
        code, _ = explain_openai_error(exc)
        if code not in {"missing_scope", "model_blocked", ""}:
            return _failure(exc, fast)
        # a restricted key without the list-models scope can still run the product: step 2 decides

    strong_pick = strong[0] if listed is None else next((m for m in strong if m in listed), "")
    if not strong_pick and not confirm_strong:
        return _report("model_blocked", _message("model_blocked", 0, "", "", "", strong))

    fast_pick, raw, failure = await _probe(client, [m for m in fast if listed and m in listed] or fast)
    if failure is not None:
        return _failure(failure, fast)
    limits = _limits(raw.headers, fast_pick)
    if confirm_strong:
        strong_pick, _raw, failure = await _probe(client, [m for m in strong if listed and m in listed] or strong)
        if failure is not None:
            return _failure(failure, strong)
    assumed = ("" if listed is not None or confirm_strong else
               f" This restricted key cannot list models, so {strong_pick} is assumed rather than confirmed.")
    return _report("ok", f"This key works. Phiuto will use {strong_pick} for planning and search and {fast_pick} "
                         f"for reading pages.{assumed}",
                   models=KeyModels(strong=strong_pick, fast=fast_pick), limits=limits)


def _named(models: Sequence[str] | str | None, ours: Sequence[str]) -> list[str]:
    """The caller's model list, or ours. ``Settings.model_strong`` is ``""`` while ``PHIUTO_MODEL`` is
    unset, and ``[""]`` is truthy: passed straight through it reports a working key as ``model_blocked``
    (no model named ``""`` is listed) or sends ``model: ""``. Blanks are dropped, as ``llm.py`` drops them."""
    given = [models] if isinstance(models, str) else list(models or ())
    return list(dict.fromkeys(name.strip() for name in given if name and name.strip())) or list(ours)


async def check_key(api_key: str, *, http_client: Any = None, strong_models: Sequence[str] | None = None,
                    fast_models: Sequence[str] | None = None, confirm_strong: bool = False,
                    base_url: str | None = None) -> KeyReport:
    """Never raises and never retries. ``http_client`` is an ``httpx.AsyncClient`` (tests pass one on
    a ``MockTransport``); when given, the caller owns it and it is left open. ``base_url`` defaults to
    the official endpoint and exists so the destination stays a decision in code.

    By default the strong model is taken from the free listing and only the fast model is called, which
    is the check spec §5.3 describes. Whether ``GET /v1/models`` reflects a project's model allow-list was
    not verified live, so that can in principle report a blocked strong model as usable, or the reverse.
    ``confirm_strong=True`` settles it with the same tiny call on the strong tier — a second fraction of
    a cent on the client's key, so it is the caller's decision (and the UI's sentence to update)."""
    key = api_key.strip()
    if not (looks_like_key(key) and key.isascii()):
        return _report("invalid_key", "That does not look like an OpenAI API key. Keys start with sk- and are "
                                      "copied whole from API keys in your OpenAI dashboard.")
    from openai import AsyncOpenAI, DefaultAsyncHttpxClient  # imported here, as in llm.py, so offline mode never loads the SDK

    # The route and the destination are both decided here, as in ``llm.OpenAILLM``. The SDK would
    # otherwise build its own httpx client, and httpx trusts the environment: an
    # HTTPS_PROXY/HTTP_PROXY/ALL_PROXY anywhere in the process would send this check — the client's
    # key with it — through an endpoint the operator chose, TLS terminated there. And without an
    # explicit ``base_url`` the SDK reads OPENAI_BASE_URL from the environment (openai/_client.py)
    # and addresses that endpoint outright, which no ``trust_env`` setting can prevent — so the
    # official endpoint is named, from the one constant hosting.py also refuses as a variable.
    # hosting.load_hosting refuses both kinds of variable in hosted mode; this is the half that does
    # not depend on that list being complete. DefaultAsyncHttpxClient, not a bare AsyncClient, keeps
    # the SDK's own defaults (its connection limits and follow_redirects). A caller that passes
    # ``http_client`` or ``base_url`` owns that choice.
    owned = None if http_client is not None else DefaultAsyncHttpxClient(trust_env=False, timeout=_TIMEOUT_S)
    client = AsyncOpenAI(api_key=key, http_client=http_client or owned, max_retries=0, timeout=_TIMEOUT_S,
                         base_url=base_url or OPENAI_BASE_URL)
    try:
        return await _check(client, _named(strong_models, STRONG_MODELS), _named(fast_models, FAST_MODELS),
                            confirm_strong)
    except Exception as exc:  # noqa: BLE001 — a bug here must not surface an exception that holds the key
        log.warning("key check failed unexpectedly: %s", type(exc).__name__)
        return _report("unreachable", "Phiuto could not complete the key check. Try again in a minute.")
    finally:
        if http_client is None:
            await client.close()
