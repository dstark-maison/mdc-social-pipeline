"""An approve:/reject: issue from an account that may not approve: close it, say why, email the owner.

Publishes nothing and needs no platform secrets. The repo is public, so the email is limited: only the
first such issue within 24 hours sends one. The issue's title and body are never used.
"""

import html
import os
from datetime import datetime, timedelta, timezone

from core import approval, config, http

COMMENT = "Not approved: wrong GitHub account. Please switch to dstark-maison."
WINDOW = timedelta(hours=24)
REQUIRED_ENV = ["GITHUB_REPOSITORY", "GITHUB_TOKEN", "ISSUE_NUMBER", "ISSUE_AUTHOR",
                "RESEND_API_KEY", "RESEND_FROM", "RESEND_TO"]


def _github(method, path, **kwargs):
    return http.request(method, f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
                        "github", headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                           "Accept": "application/vnd.github+json"}, **kwargs).json()


def emailed_recently(number, now=None):
    """True if an earlier foreign approve:/reject: issue was opened within the window (it sent the email)."""
    since = (now or datetime.now(timezone.utc)) - WINDOW
    issues = _github("GET", "/issues", params={"state": "all", "sort": "created", "direction": "desc",
                                               "since": since.strftime("%Y-%m-%dT%H:%M:%SZ"), "per_page": 100})
    return any(
        i["number"] < number and "pull_request" not in i
        and i["title"].lower().startswith(("approve:", "reject:"))
        and not approval.is_approver(i["user"]["login"])
        and datetime.fromisoformat(i["created_at"].replace("Z", "+00:00")) >= since
        for i in issues)


def main():
    config.require_env(REQUIRED_ENV)
    number, author = int(os.environ["ISSUE_NUMBER"]), os.environ["ISSUE_AUTHOR"]
    if approval.is_approver(author):
        return
    _github("POST", f"/issues/{number}/comments", json={"body": COMMENT})
    _github("PATCH", f"/issues/{number}", json={"state": "closed", "state_reason": "not_planned"})
    if emailed_recently(number):
        print("  email already sent within 24 h")
        return
    url = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/issues/{number}"
    approval._send("Not approved: wrong GitHub account",
                   f"<p>{html.escape(author)} opened an approval issue: <a href=\"{url}\">#{number}</a>. "
                   f"Nothing was posted. Please switch to dstark-maison.</p>"
                   f"<p style='color:#666;font-size:12px'>At most one such email per 24 hours.</p>")


if __name__ == "__main__":
    main()
