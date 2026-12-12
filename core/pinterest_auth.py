"""Pinterest environment and credentials.

Only pinterest_token_refresh.py (scheduled, 1st and 15th) calls the refresh endpoint: Pinterest returns a new
refresh token on every refresh, so a second caller would race it. Everything else only READS
PINTEREST_ACCESS_TOKEN. Tokens live in GitHub Actions secrets, never in git.

PINTEREST_ENV (repo variable) is `sandbox` (default) or `production` and picks every Pinterest API URL.
Sandbox and production tokens do not work on each other's host: after switching, run
scripts/pinterest_auth.py --env <env> again and replace both token secrets.
"""

import base64
import os

from core import http

HOSTS = {"sandbox": "https://api-sandbox.pinterest.com/v5", "production": "https://api.pinterest.com/v5"}
# Pinterest documents one consent page for both environments; only the token and API hosts differ.
AUTHORIZE_URLS = {"sandbox": "https://www.pinterest.com/oauth/", "production": "https://www.pinterest.com/oauth/"}
DEFAULT_ENV = "sandbox"
_PRODUCTION_SCOPES = ["boards:read", "pins:read", "pins:write", "user_accounts:read"]
# The sandbox starts without boards, so the pipeline creates them there (and only there).
SCOPES = {"production": _PRODUCTION_SCOPES, "sandbox": _PRODUCTION_SCOPES + ["boards:write"]}
REQUIRED_ENV = ["PINTEREST_ACCESS_TOKEN"]


class PinterestAuthError(RuntimeError):
    pass


def env_name(value=None):
    raw = os.environ.get("PINTEREST_ENV", "") if value is None else value
    name = (raw or "").strip().lower() or DEFAULT_ENV
    if name not in HOSTS:
        raise PinterestAuthError(f"PINTEREST_ENV must be 'sandbox' or 'production', got {raw!r}")
    return name


def scheduled_sandbox_run():
    """True for a cron run in sandbox, which must not draft pins (manual runs may, for testing)."""
    if os.environ.get("GITHUB_EVENT_NAME") != "schedule":
        return False
    try:
        return env_name() == "sandbox"
    except PinterestAuthError:
        return False  # let the pin step fail and report the bad value


def api(path, env=None):
    return HOSTS[env_name(env)] + path


def mask(value):
    """Redact from our own output and, in Actions, from the runner log."""
    if not value:
        return
    http.register_secret(value)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::add-mask::{value}", flush=True)


_masked = set()


def access_token():
    """The access token the scheduled refresh stored in the secret. Never refreshes."""
    token = os.environ.get("PINTEREST_ACCESS_TOKEN", "").strip()
    if not token:
        raise PinterestAuthError("PINTEREST_ACCESS_TOKEN is not set. Run the Social Pinterest Token workflow, "
                                 "or scripts/pinterest_auth.py for the first setup.")
    if token not in _masked:
        mask(token)
        _masked.add(token)
    return token


def preflight():
    """Start-of-run check: valid PINTEREST_ENV and a token to use. An expired token shows up on the first call."""
    env_name()
    access_token()


def token_request(data, app_id, app_secret, env=None):
    """POST /oauth/token (code exchange or refresh). Returns the response JSON."""
    basic = base64.b64encode(f"{app_id}:{app_secret}".encode()).decode()
    return http.request("POST", api("/oauth/token", env), "pinterest-token", data=data,
                        headers={"Authorization": "Basic " + basic,
                                 "Content-Type": "application/x-www-form-urlencoded"}).json()
