"""One-time Pinterest sign-in, run on your own machine. Prints the access and refresh token; writes nothing.

    python scripts/pinterest_auth.py --env sandbox
    python scripts/pinterest_auth.py --env production
    python scripts/pinterest_auth.py --env sandbox --hide-tokens   # for screen recordings

App ID and secret come from PINTEREST_APP_ID / PINTEREST_APP_SECRET, or a prompt. Needs `pip install requests`.
The app must list http://localhost:8080/callback as a redirect URI.
"""

import argparse
import getpass
import os
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import http, pinterest_auth  # noqa: E402

REDIRECT_URI = "http://localhost:8080/callback"
REPO = "dstark-maison/mdc-social-pipeline"


def authorize_url(env, app_id, state):
    query = urlencode({"client_id": app_id, "redirect_uri": REDIRECT_URI, "response_type": "code",
                       "scope": ",".join(pinterest_auth.SCOPES[env]), "state": state})
    return f"{pinterest_auth.AUTHORIZE_URLS[env]}?{query}"


def read_callback(path, state):
    """Code from the redirect, None for unrelated requests. Raises on refusal or a wrong state."""
    url = urlparse(path)
    if url.path != "/callback":
        return None
    query = {k: v[0] for k, v in parse_qs(url.query).items()}
    if query.get("state") != state:
        raise RuntimeError("The redirect carried a wrong `state`; start again.")
    if "code" not in query:
        raise RuntimeError(f"Pinterest did not return a code: {query.get('error', 'no error given')}")
    return query["code"]


def wait_for_code(state, timeout=300):
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            message = "Not found."
            try:
                code = read_callback(self.path, state)
                if code:
                    result["code"] = code
                    message = "Done. Return to the terminal."
            except RuntimeError as exc:
                result["error"] = message = str(exc)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(message.encode())

        def log_message(self, *args):  # the request line contains the code
            pass

    server = HTTPServer(("localhost", 8080), Handler)
    server.timeout = 1
    deadline = time.monotonic() + timeout
    try:
        while not result and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    if "code" not in result:
        raise RuntimeError(result.get("error", "Timed out waiting for the Pinterest redirect."))
    return result["code"]


def print_boards(token, env):
    data = http.request("GET", pinterest_auth.api("/boards", env), "pinterest-boards",
                        headers={"Authorization": f"Bearer {token}"}, params={"page_size": 250}).json()
    print("\nBoard IDs (for production_board_ids in config/pinterest_boards.json):")
    for board in data.get("items", []):
        print(f"  {board['id']}  {board['name']}")


def print_tokens(data, hide):
    for name, key in (("PINTEREST_REFRESH_TOKEN", "refresh_token"), ("PINTEREST_ACCESS_TOKEN", "access_token")):
        value = str(data.get(key))
        print(f"\n{name}:\n" + ("(received, hidden)" if hide else value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", required=True, choices=sorted(pinterest_auth.HOSTS))
    parser.add_argument("--hide-tokens", action="store_true", help="do not print the tokens (screen recordings)")
    args = parser.parse_args()
    env = args.env
    app_id = os.environ.get("PINTEREST_APP_ID") or input("Pinterest app ID: ").strip()
    app_secret = os.environ.get("PINTEREST_APP_SECRET") or getpass.getpass("Pinterest app secret (hidden): ").strip()

    state = secrets.token_urlsafe(16)
    url = authorize_url(env, app_id, state)
    print(f"\nOpening the Pinterest sign-in. If no browser opens, visit:\n{url}\n")
    webbrowser.open(url)
    code = wait_for_code(state)
    data = pinterest_auth.token_request(
        {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI}, app_id, app_secret, env)

    print(f"\nSigned in ({env}). Scopes granted: {data.get('scope')}")
    print_tokens(data, args.hide_tokens)
    print("\nSet both secrets (each command prompts for the value, so it stays out of your shell history):")
    print(f"  gh secret set PINTEREST_REFRESH_TOKEN --repo {REPO}")
    print(f"  gh secret set PINTEREST_ACCESS_TOKEN --repo {REPO}")
    print("Then clear this terminal.")
    if env == "production":
        print_boards(data["access_token"], env)


if __name__ == "__main__":
    main()
