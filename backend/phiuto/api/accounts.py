"""The account routes, ``/api/auth/*`` (hosted only; spec §5.1) — moved verbatim from ``server.py`` (WP23). Public mode has
a control plane and still no accounts: every route here answers 404 there (``deps.hosted_only``, ``auth.NoAccounts``)."""

from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException, Request

from .. import auth
from ..auth import Principal
from ..control import ControlError, EmailTaken, InviteInvalid
from ..hosting import TERMS_VERSION, Hosting
from .bodies import LoginBody, PasswordBody, ResetBody, SignupBody
from .deps import client_ip, enforce, give_back, hosted_only, require_principal
from .errors import Problem
from .registry import Routes
from .responses import JSONResponse
from .session import session_payload

routes = Routes()         # registered directly on every app built (api/registry.py)


def install(app: FastAPI) -> None:
    routes.install(app)


_BAD_LOGIN = "That e-mail address and password do not match."


def _signed_in(request: Request, user_id: str) -> JSONResponse:
    """A fresh session for ``user_id``: the row, the cookie, and the session payload as the answer."""
    state = request.app.state
    token = state.control.create_session(user_id, state.hosting.session_days)
    user = state.control.get_user(user_id)
    workspace = state.control.get_workspace(user.workspace_id) if user else None
    if user is None or workspace is None:
        raise Problem(401, "Sign in to continue.", code="sign_in")
    principal = Principal(user_id=user.id, email=user.email, workspace_id=workspace.id, workspace_name=workspace.name)
    response = JSONResponse(session_payload(request, principal))
    auth.set_session_cookie(response, state.hosting, token)
    return response


async def check_password(request: Request, principal: Principal, password: str) -> None:
    """Re-entry of the signed-in user's own password (changing it, deleting the workspace). Failed
    attempts are charged to the SAME buckets as failed logins — the 10/hour one keyed by e-mail and
    the caller's /64, and the 100/hour per-account cap — so a stolen session is never a better
    password oracle than the login form: rotating addresses buys it nothing past that cap."""
    control = hosted_only(request)
    key = auth.login_email_key(principal.email, client_ip(request))
    enforce(request, "login_any_ip.email", principal.email)
    try:
        enforce(request, "login.email", key)
    except HTTPException:
        give_back(request, "login_any_ip.email", principal.email)
        raise
    user = control.get_user(principal.user_id)
    try:
        matches = await auth.verify_password_async(password, user.pw_hash if user else auth.DUMMY_HASH)
    except auth.SignInBusy:
        give_back(request, "login.email", key)        # our queue was full; that is not a wrong password
        give_back(request, "login_any_ip.email", principal.email)
        raise
    if user is None or not matches:
        raise Problem(403, "That is not your current password.", code="wrong_password")
    give_back(request, "login.email", key)
    give_back(request, "login_any_ip.email", principal.email)


# ── accounts (hosted only; spec §5.1) ────────────────────────────────────────


@routes.post("/api/auth/signup")
async def signup(request: Request, body: SignupBody) -> JSONResponse:
    control = hosted_only(request)
    hosting: Hosting = request.app.state.hosting
    enforce(request, "signup.ip", client_ip(request))
    # everything that can refuse does so BEFORE a scrypt is spent on the password
    problem = auth.validate_email(body.email) or auth.validate_password(body.password, body.email)
    if problem:
        raise Problem(400, problem, code="invalid_account")
    if not body.accept_terms:
        raise Problem(400, "Accept the terms to create an account.", code="terms_required")
    invite = (body.invite or "").strip() or None
    if invite is None and hosting.signup != "open":
        raise Problem(403, "Accounts are created by invitation. Ask us for an invitation link.", code="invite_required")
    if invite is not None and control.peek_invite(invite) is None:
        raise Problem(400, str(InviteInvalid()), code="invite_invalid")
    pw_hash = await auth.hash_password_async(body.password)
    try:
        user, _workspace = control.sign_up(body.email, pw_hash, invite_token=invite,
                                           workspace_name=body.workspace_name, terms_version=TERMS_VERSION)
    except EmailTaken as exc:
        raise Problem(409, str(exc), code="email_taken") from None
    except InviteInvalid as exc:
        raise Problem(400, str(exc), code="invite_invalid") from None
    except ControlError as exc:
        raise Problem(400, str(exc), code="invalid_account") from None
    return _signed_in(request, user.id)     # control.sign_up wrote the audit row inside its transaction


@routes.post("/api/auth/login")
async def login(request: Request, body: LoginBody) -> JSONResponse:
    control = hosted_only(request)
    ip = client_ip(request)
    # The address first: an address that is refused never reaches — and so can neither fill nor
    # drain — an e-mail bucket. The e-mail buckets count FAILED attempts only: spent here, handed
    # back on success (spec §5.1, decision 2).
    enforce(request, "login.ip", ip)
    pair = auth.login_email_key(body.email, ip)
    enforce(request, "login_any_ip.email", body.email)
    try:
        enforce(request, "login.email", pair)
    except HTTPException:
        give_back(request, "login_any_ip.email", body.email)
        raise
    try:
        user = await auth.authenticate(control, body.email, body.password)
    except auth.SignInBusy:
        give_back(request, "login.email", pair)       # our queue was full; that is not a wrong password
        give_back(request, "login_any_ip.email", body.email)
        raise
    workspace = control.get_workspace(user.workspace_id) if user else None
    if user is None or workspace is None or not workspace.active:
        raise Problem(401, _BAD_LOGIN, code="bad_login")     # a disabled workspace is refused without saying so
    give_back(request, "login.email", pair)
    give_back(request, "login_any_ip.email", body.email)
    control.touch_login(user.id)
    control.audit(workspace.id, user.id, "user.logged_in", {})
    return _signed_in(request, user.id)


@routes.post("/api/auth/logout")
def logout(request: Request) -> JSONResponse:
    state = request.app.state
    if state.hosting.public:
        raise auth.NoAccounts()             # Ruling 2: no account route answers in public mode
    response = JSONResponse({"ok": True})
    if state.control is not None and state.hosting.hosted:
        token = auth.session_token(request, state.hosting)
        found = state.control.get_session(token)
        if state.control.delete_session(token) and found is not None:
            state.control.audit(found[2].id, found[1].id, "user.logged_out", {})
        auth.clear_session_cookie(response, state.hosting)
    return response


@routes.post("/api/auth/password")
async def change_password(request: Request, body: PasswordBody,
                          principal: Principal = Depends(require_principal)) -> JSONResponse:
    """Every session of the user ends — this one included, which is replaced by a fresh token in
    the answer's cookie. Changing the password is what a client does after a compromise, and a copy
    of THIS browser's cookie (an extension, a shared machine) must not survive it."""
    control = hosted_only(request)
    hosting: Hosting = request.app.state.hosting
    await check_password(request, principal, body.current)
    problem = auth.validate_password(body.new, principal.email)
    if problem:
        raise Problem(400, problem, code="invalid_password")
    control.set_password_hash(principal.user_id, await auth.hash_password_async(body.new))
    current = auth.session_token(request, hosting)
    ended = control.delete_other_sessions(principal.user_id, current)     # the count the client is told
    control.delete_session(current)
    control.audit(principal.workspace_id, principal.user_id, "user.password_changed", {"other_sessions_ended": ended})
    response = JSONResponse({"ok": True, "other_sessions_ended": ended})
    auth.set_session_cookie(response, hosting, control.create_session(principal.user_id, hosting.session_days))
    return response


@routes.post("/api/auth/reset")
async def reset_password(request: Request, body: ResetBody) -> JSONResponse:
    """Consumes an operator-issued link (``python -m phiuto admin reset-link``). No e-mail is sent, ever."""
    control = hosted_only(request)
    enforce(request, "reset.ip", client_ip(request))
    try:
        user = await auth.reset_password(control, body.token, body.password)
    except auth.ResetRefused as exc:
        raise Problem(400, str(exc), code="reset_refused") from None
    control.audit(user.workspace_id, user.id, "user.password_reset", {})
    response = JSONResponse({"ok": True})
    auth.clear_session_cookie(response, request.app.state.hosting)      # the reset signed them out everywhere
    return response
