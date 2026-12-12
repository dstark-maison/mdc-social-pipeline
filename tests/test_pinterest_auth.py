"""Pinterest environment, credential loading, the scheduled refresh, the auth script and the secret check."""

import base64
import contextlib
import io
import os
import re
import subprocess
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

import pinterest_token_refresh as refresh
from core import approval, http, pinterest_auth
from scripts import check_secrets, pinterest_auth as auth_script

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
# built by concatenation so the secret check does not flag this file
OLD, NEW, ACCESS = "pinr_" + "o" * 30, "pinr_" + "n" * 30, "pina_" + "a" * 30
ENV = {"PINTEREST_APP_ID": "appid", "PINTEREST_APP_SECRET": "appsecret-value", "PINTEREST_REFRESH_TOKEN": OLD,
       "GH_TOKEN": "pat-value-123456", "GITHUB_REPOSITORY": "o/r", "PINTEREST_ENV": "", "GITHUB_ACTIONS": "false",
       "PINTEREST_ACCESS_TOKEN": "", "RESEND_API_KEY": "x" * 12, "RESEND_FROM": "a@b.c", "RESEND_TO": "d@e.f"}


def done(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


class Base(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, ENV)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(http._runtime_secrets.clear)
        pinterest_auth._masked.clear()
        self.output = io.StringIO()
        redirect = contextlib.redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)


class Environment(Base):
    def test_sandbox_is_the_default_and_the_host_follows_the_variable(self):
        self.assertEqual(pinterest_auth.api("/pins"), "https://api-sandbox.pinterest.com/v5/pins")
        with mock.patch.dict(os.environ, {"PINTEREST_ENV": "Production"}):
            self.assertEqual(pinterest_auth.api("/pins"), "https://api.pinterest.com/v5/pins")
        with self.assertRaises(pinterest_auth.PinterestAuthError):
            pinterest_auth.env_name("prod")

    def test_only_sandbox_may_create_boards(self):
        self.assertIn("boards:write", pinterest_auth.SCOPES["sandbox"])
        self.assertEqual(pinterest_auth.SCOPES["production"],
                         ["boards:read", "pins:read", "pins:write", "user_accounts:read"])

    def test_no_other_file_hard_codes_a_host_or_calls_the_refresh_grant(self):
        sources = [p for p in ROOT.rglob("*.py") if "tests" not in p.parts]
        for path in sources:
            if path != ROOT / "core" / "pinterest_auth.py":
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"api(-sandbox)?\.pinterest\.com", path.name)
        callers = [p.name for p in sources
                   if re.search(r"""["']grant_type["']: ["']refresh_token""", p.read_text(encoding="utf-8"))]
        self.assertEqual(callers, ["pinterest_token_refresh.py"])

    def test_access_token_is_only_read_never_refreshed(self):
        with mock.patch.object(http, "request") as request:
            with self.assertRaises(pinterest_auth.PinterestAuthError):
                pinterest_auth.access_token()
            with mock.patch.dict(os.environ, {"PINTEREST_ACCESS_TOKEN": ACCESS}):
                self.assertEqual(pinterest_auth.access_token(), ACCESS)
        request.assert_not_called()
        self.assertEqual(http.redact(f"t {ACCESS}"), "t ***")
        self.assertNotIn("add-mask", self.output.getvalue())   # never printed outside Actions

    def test_access_token_is_masked_in_actions(self):
        with mock.patch.dict(os.environ, {"PINTEREST_ACCESS_TOKEN": ACCESS, "GITHUB_ACTIONS": "true"}):
            pinterest_auth.access_token()
        self.assertIn(f"::add-mask::{ACCESS}", self.output.getvalue())


class Refresh(Base):
    def run_job(self, response=None, gh_results=None, data=None):
        data = data if data is not None else {"access_token": ACCESS, "refresh_token": NEW,
                                              "refresh_token_expires_in": 5184000,
                                              "scope": ",".join(pinterest_auth.SCOPES["sandbox"])}
        self.calls = []

        def gh(*args, value=None):
            self.calls.append((args, value))
            if args[0] == "api":
                return (gh_results or {}).get("api", done(out="HTTP/2.0 200 OK\n"))
            return (gh_results or {}).get(args[2], done())

        with mock.patch.object(refresh, "gh", side_effect=gh), \
                mock.patch.object(pinterest_auth, "token_request", side_effect=response or (lambda *a, **k: data)) as token, \
                mock.patch.object(approval, "_send") as send:
            code = refresh.run(NOW)
        self.token_calls = token.call_count
        self.alerts = [c.args[0] for c in send.call_args_list]
        return code

    def saved(self):
        return [(args[2], value) for args, value in self.calls if args[0] == "secret"]

    def test_success_saves_the_refresh_token_first_and_never_on_the_command_line(self):
        self.assertEqual(self.run_job(), 0)
        self.assertEqual(self.saved(), [("PINTEREST_REFRESH_TOKEN", NEW), ("PINTEREST_ACCESS_TOKEN", ACCESS)])
        for args, _ in self.calls:
            self.assertNotIn(NEW, args)
            self.assertNotIn(ACCESS, args)
        self.assertEqual(self.alerts, [])

    def test_save_failure_masks_fails_and_alerts_at_once(self):
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            code = self.run_job(gh_results={"PINTEREST_REFRESH_TOKEN": done(1, err="HTTP 403")})
        self.assertEqual(code, 1)
        self.assertEqual(len(self.alerts), 1)
        self.assertIn("NOT saved: PINTEREST_REFRESH_TOKEN", self.alerts[0])
        out = self.output.getvalue()
        self.assertLess(out.index(f"::add-mask::{NEW}"), out.index("failed (attempt 1)"))
        self.assertEqual(sum(1 for name, _ in self.saved() if name == "PINTEREST_REFRESH_TOKEN"), 3)

    def test_a_broken_pat_stops_before_anything_rotates(self):
        self.assertEqual(self.run_job(gh_results={"api": done(1, err="HTTP 401")}), 1)
        self.assertEqual(self.token_calls, 0)
        self.assertEqual(self.saved(), [])
        self.assertEqual(len(self.alerts), 1)

    def test_failed_refresh_alerts(self):
        def boom(*a, **k):
            raise http.ApiError("pinterest-token failed: HTTP 401")
        self.assertEqual(self.run_job(response=boom), 1)
        self.assertEqual(self.saved(), [])
        self.assertIn("refresh failed", self.alerts[0])

    def test_alerts_when_the_refresh_token_expires_within_20_days(self):
        for days, expected in ((20, 1), (21, 0)):
            self.run_job(data={"access_token": ACCESS, "refresh_token": NEW,
                               "refresh_token_expires_in": days * 86400})
            self.assertEqual(len(self.alerts), expected, days)

    def test_alerts_30_days_before_the_pat_expires(self):
        def header(day):
            return {"api": done(out=f"HTTP/2.0 200 OK\nGithub-Authentication-Token-Expiration: {day} 10:00:00 UTC\n")}
        self.run_job(gh_results=header("2027-01-14"))          # 30 days after NOW
        self.assertIn("SECRETS_WRITE_PAT expires in 30 days", self.alerts[0])
        self.run_job(gh_results=header("2027-01-15"))
        self.assertEqual(self.alerts, [])
        self.assertEqual(refresh.PAT_EXPIRES, date(2027, 12, 11))

    def test_nothing_happens_before_setup(self):
        with mock.patch.dict(os.environ, {"PINTEREST_REFRESH_TOKEN": ""}):
            self.assertEqual(self.run_job(), 0)
        self.assertEqual((self.token_calls, self.calls, self.alerts), (0, [], []))

    def test_workflow_schedule_concurrency_and_branch(self):
        text = (ROOT / ".github/workflows/social-pinterest-token.yml").read_text(encoding="utf-8")
        for needle in ('cron: "37 5 1,15 * *"', "cancel-in-progress: false", "refs/heads/main",
                       "GH_TOKEN: ${{ secrets.SECRETS_WRITE_PAT }}", "PINTEREST_ENV: ${{ vars.PINTEREST_ENV }}"):
            self.assertIn(needle, text)


class AuthScript(Base):
    def test_authorize_url_carries_the_scopes_of_the_environment(self):
        sandbox = auth_script.authorize_url("sandbox", "1", "s")
        production = auth_script.authorize_url("production", "1", "s")
        self.assertIn("redirect_uri=http%3A%2F%2Flocalhost%3A8080%2Fcallback", sandbox)
        self.assertIn("boards%3Awrite", sandbox)
        self.assertNotIn("boards%3Awrite", production)

    def test_hide_tokens_never_prints_a_value(self):
        data = {"refresh_token": OLD, "access_token": ACCESS}
        auth_script.print_tokens(data, hide=True)
        self.assertNotIn(OLD, self.output.getvalue())
        self.assertNotIn(ACCESS, self.output.getvalue())
        auth_script.print_tokens(data, hide=False)
        self.assertIn(ACCESS, self.output.getvalue())

    def test_callback_checks_the_state(self):
        self.assertEqual(auth_script.read_callback("/callback?code=abc&state=s", "s"), "abc")
        self.assertIsNone(auth_script.read_callback("/favicon.ico", "s"))
        for bad in ("/callback?code=abc&state=x", "/callback?error=access_denied&state=s"):
            with self.assertRaises(RuntimeError):
                auth_script.read_callback(bad, "s")

    def test_token_request_uses_the_environment_host_and_basic_auth(self):
        with mock.patch.object(http, "request") as request:
            pinterest_auth.token_request({"grant_type": "authorization_code"}, "appid", "sec", "production")
        self.assertEqual(request.call_args.args[1], "https://api.pinterest.com/v5/oauth/token")
        self.assertEqual(request.call_args.kwargs["headers"]["Authorization"],
                         "Basic " + base64.b64encode(b"appid:sec").decode())


class SecretCheck(unittest.TestCase):
    def test_finds_tokens_and_ignores_placeholders(self):
        for text in (ACCESS, OLD, "PINTEREST_APP_SECRET=" + "a1" * 20, "github_pat_" + "x" * 50):
            self.assertTrue(check_secrets.scan_text(text), text[:12])
        for text in ("PINTEREST_APP_SECRET=", "PINTEREST_APP_SECRET: ${{ secrets.PINTEREST_APP_SECRET }}",
                     "pinr-fake-test-token-111", "PINTEREST_REFRESH_TOKEN=\nPINTEREST_ACCESS_TOKEN="):
            self.assertEqual(check_secrets.scan_text(text), [], text)

    def test_added_lines_and_token_state_files_are_reported_without_the_value(self):
        patch = f"+++ b/state/pinterest_token.json\n+{OLD}\n-{ACCESS}\n"
        findings = check_secrets.scan_patch(patch)
        self.assertEqual(len(findings), 2)
        self.assertFalse(any(OLD in f for f in findings))


if __name__ == "__main__":
    unittest.main()
