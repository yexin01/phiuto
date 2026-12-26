"""The rules a workspace learns from its marks, and what one run learned (docs/adr/0031). Signed-in routes only: none is
under ``/api/public/``, and a public scout neither proposes nor reads a rule. A rule is named in the request body, not in
the path: its number is a row of the caller's own database."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from .. import rules
from ..auth import Principal
from .deps import app_settings, require_principal, run_or_404, store_of
from .errors import Problem
from .registry import Routes

routes = Routes()


class RuleBody(BaseModel):
    id: int = Field(ge=1, le=2**62)


def install(app: FastAPI) -> None:
    routes.install(app)


@routes.get("/api/rules")
def list_rules(request: Request, run_id: str = "",
               principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    """The rules for the website ``run_id`` was made for; without it, those of every website, each with its ``site``.
    ``enabled`` False: ``PHIUTO_RULES`` is off — nothing is proposed and no run applies a rule."""
    store, settings = store_of(request, principal), app_settings(request)
    website = run_or_404(store, run_id)["website"] if run_id else ""
    rules.propose_quietly(store, settings, website)     # marks taken back while rules were off have been read by nothing
    return {"enabled": rules.enabled(settings), "rules": rules.view(store, website)}


def _decide(request: Request, principal: Principal, rule_id: int, action: str) -> dict[str, str]:
    store = store_of(request, principal)
    try:
        rule = rules.decide(store, rule_id, action)
    except rules.UnknownRule:
        raise Problem(404, "There is no such rule in this workspace.", code="not_found") from None
    except rules.WrongState as exc:
        raise Problem(409, str(exc), code="conflict") from None
    # what is still offered beside a rule depends on which are on
    rules.propose_quietly(store, app_settings(request), rule.site)
    return {"state": rule.state}


@routes.post("/api/rules/activate")
def activate_rule(request: Request, body: RuleBody,
                  principal: Principal = Depends(require_principal)) -> dict[str, str]:
    return _decide(request, principal, body.id, "activate")


@routes.post("/api/rules/retire")
def retire_rule(request: Request, body: RuleBody,
                principal: Principal = Depends(require_principal)) -> dict[str, str]:
    return _decide(request, principal, body.id, "retire")


@routes.post("/api/rules/dismiss")
def dismiss_rule(request: Request, body: RuleBody,
                 principal: Principal = Depends(require_principal)) -> dict[str, str]:
    return _decide(request, principal, body.id, "dismiss")


@routes.get("/api/runs/{run_id}/lessons")
def run_lessons(request: Request, run_id: str,
                principal: Principal = Depends(require_principal)) -> dict[str, Any]:
    store = store_of(request, principal)
    run = run_or_404(store, run_id)
    return rules.lessons(store, run)
