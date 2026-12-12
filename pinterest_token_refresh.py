"""Scheduled Pinterest token refresh (1st and 15th). The ONLY caller of the refresh endpoint.

Writes PINTEREST_REFRESH_TOKEN and PINTEREST_ACCESS_TOKEN back to the repo secrets with `gh secret set`
(GH_TOKEN = SECRETS_WRITE_PAT). A Resend alert goes out if the refresh fails, a new token cannot be saved,
the refresh token expires within 20 days, or SECRETS_WRITE_PAT expires within 30 days.
"""

import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone

from core import approval, http, pinterest_auth

REFRESH_WARN_DAYS = 20
PAT_WARN_DAYS = 30
PAT_EXPIRES = date(2027, 12, 11)  # used only if GitHub does not report the token's expiry
NEEDED = ["PINTEREST_APP_ID", "PINTEREST_APP_SECRET", "PINTEREST_REFRESH_TOKEN", "GH_TOKEN", "GITHUB_REPOSITORY"]
RERUN = ("Run `python scripts/pinterest_auth.py --env {env}` and set PINTEREST_REFRESH_TOKEN and "
         "PINTEREST_ACCESS_TOKEN again.")


def alert(subject, text):
    print(f"ALERT: {subject}\n{http.redact(text)}")
    try:
        approval.send_failure_email(subject, text)
    except Exception as exc:
        print(f"  (the alert email also failed: {http.redact(exc)})")


def gh(*args, value=None):
    """Run gh. A secret value goes through stdin, never the command line."""
    return subprocess.run(["gh", *args], input=value, capture_output=True, text=True, timeout=60)


def check_pat(repo):
    """Prove the PAT can reach the secrets API BEFORE rotating anything. Returns its expiry date."""
    result = gh("api", "-i", f"repos/{repo}/actions/secrets/public-key")
    if result.returncode != 0:
        raise RuntimeError(f"gh cannot read the secrets API: {http.redact(result.stderr.strip())}")
    header = re.search(r"(?im)^github-authentication-token-expiration:\s*(\d{4}-\d{2}-\d{2})", result.stdout)
    return date.fromisoformat(header[1]) if header else PAT_EXPIRES


def set_secret(repo, name, value, attempts=3):
    for attempt in range(1, attempts + 1):
        try:
            result = gh("secret", "set", name, "--repo", repo, value=value)
            if result.returncode == 0:
                print(f"  secret {name} updated")
                return True
            error = result.stderr.strip()
        except Exception as exc:
            error = str(exc)
        print(f"  gh secret set {name} failed (attempt {attempt}): {http.redact(error)}")
    return False


def refresh_days_left(data, now):
    if data.get("refresh_token_expires_at"):
        expires = datetime.fromtimestamp(int(data["refresh_token_expires_at"]), timezone.utc)
    elif data.get("refresh_token_expires_in"):
        expires = now + timedelta(seconds=int(data["refresh_token_expires_in"]))
    else:
        return None
    return (expires - now).total_seconds() / 86400


def warn_pat(expires, today):
    left = (expires - today).days
    if left <= PAT_WARN_DAYS:
        alert(f"SECRETS_WRITE_PAT expires in {max(left, 0)} days ({expires})",
              "Create a new fine-grained token (this repo only, Secrets: read and write) and replace the secret "
              "SECRETS_WRITE_PAT. Without it the Pinterest refresh cannot save new tokens.")


def run(now=None):
    """Returns the process exit code."""
    now = now or datetime.now(timezone.utc)
    if not os.environ.get("PINTEREST_REFRESH_TOKEN"):
        print("Pinterest is not set up yet (no PINTEREST_REFRESH_TOKEN): nothing to refresh.")
        warn_pat(PAT_EXPIRES, now.date())
        return 0
    env = pinterest_auth.env_name()
    rerun = RERUN.format(env=env)
    missing = [n for n in NEEDED if not os.environ.get(n)]
    if missing:
        alert("Pinterest token refresh not started", f"Missing: {', '.join(missing)}")
        return 1
    repo = os.environ["GITHUB_REPOSITORY"]
    try:
        pat_expires = check_pat(repo)
    except Exception as exc:
        alert("Pinterest token refresh skipped: SECRETS_WRITE_PAT does not work",
              f"{exc}\n\nNothing was refreshed, so the stored refresh token is unchanged. Replace SECRETS_WRITE_PAT "
              "and run the Social Pinterest Token workflow again.")
        return 1
    warn_pat(pat_expires, now.date())

    old = os.environ["PINTEREST_REFRESH_TOKEN"]
    pinterest_auth.mask(old)
    try:
        data = pinterest_auth.token_request({"grant_type": "refresh_token", "refresh_token": old},
                                            os.environ["PINTEREST_APP_ID"], os.environ["PINTEREST_APP_SECRET"])
        access = data["access_token"]
    except Exception as exc:
        alert(f"Pinterest token refresh failed ({env})",
              f"{exc}\n\nIf the refresh token expired or was revoked, or belongs to the other environment: {rerun}")
        return 1
    new = data.get("refresh_token")
    pinterest_auth.mask(access)
    pinterest_auth.mask(new)

    # Refresh token first: losing it needs a new sign-in, losing the access token only needs another refresh.
    to_save = ([("PINTEREST_REFRESH_TOKEN", new)] if new else []) + [("PINTEREST_ACCESS_TOKEN", access)]
    failed = [name for name, value in to_save if not set_secret(repo, name, value)]
    if failed:
        alert(f"Pinterest tokens refreshed but NOT saved: {', '.join(failed)}",
              f"Pinterest issued new tokens and `gh secret set` failed, so the stored ones may no longer work. {rerun}")
        return 1

    left = refresh_days_left(data, now)
    if left is not None and left <= REFRESH_WARN_DAYS:
        alert(f"Pinterest refresh token expires in {max(left, 0):.0f} days", rerun)
    granted = set(str(data.get("scope", "")).replace(",", " ").split())
    lacking = [s for s in pinterest_auth.SCOPES[env] if s not in granted]
    if granted and lacking:
        alert(f"Pinterest token is missing scope(s): {', '.join(lacking)}", rerun)
        return 1
    print(f"Pinterest tokens refreshed ({env})." + (f" Refresh token valid for {left:.0f} more days." if left else ""))
    return 0


def main():
    try:
        code = run()
    except Exception as exc:
        alert("Pinterest token refresh crashed", str(exc))
        code = 1
    if code:
        sys.exit(code)


if __name__ == "__main__":
    main()
