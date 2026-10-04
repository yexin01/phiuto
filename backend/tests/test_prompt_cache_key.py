"""The provider is told which prompts share a prefix (docs/PIPELINE-STEP-3-4 D9)."""
import asyncio

import httpx

from phiuto.llm import PROMPT_VERSION
from phiuto.schemas import QuoteCheckOut
from tests.test_llm_hardening import SYS, USER, _error, _llm, _wire, _body


def _ask(llm, seam="signal.quote_check"):
    return asyncio.run(llm.structured(seam, SYS, USER, QuoteCheckOut, tier="fast"))


def test_the_key_names_the_seam_and_the_prompt_version_and_nothing_else():
    llm, sent = _llm(lambda r: httpx.Response(200, json=_wire(_body(r)["model"])), model_fast="gpt-6-luna")
    _ask(llm, "company.assess")
    assert sent[0]["prompt_cache_key"] == f"phiuto:company.assess:v{PROMPT_VERSION}"
    assert len(sent[0]["prompt_cache_key"]) <= 64
    assert SYS not in sent[0]["prompt_cache_key"] and USER not in sent[0]["prompt_cache_key"]


def test_with_the_flag_off_the_request_carries_no_key():
    llm, sent = _llm(lambda r: httpx.Response(200, json=_wire(_body(r)["model"])), model_fast="gpt-6-luna",
                     prompt_cache_key=False)
    _ask(llm)
    assert "prompt_cache_key" not in sent[0]


def test_a_provider_that_refuses_the_key_is_not_asked_again_and_the_call_still_succeeds():
    def handler(request):
        if "prompt_cache_key" in _body(request):
            return _error(400, "Unknown parameter: 'prompt_cache_key'.", code="unknown_parameter",
                          param="prompt_cache_key")
        return httpx.Response(200, json=_wire(_body(request)["model"]))
    llm, sent = _llm(handler, model_fast="gpt-6-luna")
    _ask(llm)
    _ask(llm)
    keyed = ["prompt_cache_key" in body for body in sent]
    assert keyed == [True, False, False]                  # refused once, then dropped for the rest of the run
    assert "prompt_cache_key" in llm._dropped


def test_the_prompts_of_the_busy_seams_put_what_is_fixed_first_and_the_pages_last():
    """A provider can only cache a PREFIX. Two assessments of different companies must share everything up to the
    pages: the criteria and the hints come first (D9)."""
    from phiuto.context import Ctx
    from phiuto.config import Settings
    from phiuto.gateway import FetchResult
    from phiuto.models import Criterion
    from phiuto.qualify import _assessment_prompt

    def page(text):
        return FetchResult(url="https://a.se/", final_url="https://a.se/", status=200, content_type="text/html",
                           html=f"<html><body><p>{text}</p></body></html>", fetched_at="x")
    ctx = Ctx(run_id="r", s=Settings(offline=True), store=None, gw=None, llm=None)  # type: ignore[arg-type]
    criteria = [Criterion(id="C-q1", kind="hard", status="stated", text="Runs a warehouse", test_hint="its pages")]
    one = _assessment_prompt(ctx, criteria, [page("Alpha builds things. " * 10)], "hint")
    two = _assessment_prompt(ctx, criteria, [page("Beta sells other things. " * 10)], "hint")
    marker = "COMPANY PAGES:"
    assert one.split(marker)[0] == two.split(marker)[0] and one != two
