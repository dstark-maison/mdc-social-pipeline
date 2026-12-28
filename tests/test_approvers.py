"""Only the listed GitHub accounts may approve; everybody else is turned away without platform secrets."""

import os
import re
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import not_approved
import publish
from core import approval
from tests.test_pipeline import InTmp

WORKFLOW = (Path(__file__).resolve().parent.parent / ".github/workflows/social-publish.yml").read_text(encoding="utf-8")
ENV = {"GITHUB_TOKEN": "g" * 12, "ISSUE_NUMBER": "60"}


class Workflow(unittest.TestCase):
    def test_every_list_in_the_workflow_is_the_python_list(self):
        lists = re.findall(r"fromJSON\('\[(.*?)\]'\)", WORKFLOW)
        self.assertEqual(len(lists), 3)
        for found in lists:
            self.assertEqual(tuple(re.findall(r'"([^"]+)"', found)), approval.APPROVERS)
        self.assertNotIn("dstark-hoodrex", WORKFLOW)
        self.assertNotIn("COLLABORATOR", WORKFLOW)

    def test_the_not_approved_job_has_no_platform_secrets(self):
        job = WORKFLOW.split("\n  not-approved:")[1]
        self.assertEqual(set(re.findall(r"secrets\.(\w+)", job)), {"RESEND_API_KEY", "RESEND_FROM_IG", "RESEND_TO"})
        self.assertNotIn("contents: write", job)


class Accounts(unittest.TestCase):
    def test_who_may_approve(self):
        self.assertTrue(approval.is_approver("dstark-maison"))
        for login in ("dstark-hoodrex", "a-stranger", "", None):
            self.assertFalse(approval.is_approver(login))

    def test_email_says_which_account(self):
        self.assertTrue(approval.button_block("1", [("Approve", "approve", "ig")]).startswith(approval.ACCOUNT_HINT))


class PublishScript(InTmp):
    def run_main(self, who, title="approve:1:ig"):
        with mock.patch.dict(os.environ, {"APPROVER": who, "TITLE": title, "RESULT_FILE": "r.md"}), \
                mock.patch.object(publish, "do_approve") as do, self.assertRaises(SystemExit):
            publish.main()
        do.assert_not_called()
        return Path("r.md").read_text(encoding="utf-8")

    def test_hoodrex_and_stranger_are_refused(self):
        for who in ("dstark-hoodrex", "a-stranger"):
            self.assertIn("wrong GitHub account", self.run_main(who))

    def test_owner_with_a_wrong_title_fails(self):
        self.assertIn("does not match", self.run_main("dstark-maison", "approve:1:tiktok"))


@mock.patch.dict(os.environ, ENV)
class NotApproved(unittest.TestCase):
    def issue(self, number, login, title="approve:1:ig"):
        return {"number": number, "title": title, "user": {"login": login},
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}

    def run_job(self, who, listed):
        with mock.patch.dict(os.environ, {"ISSUE_AUTHOR": who}), \
                mock.patch.object(not_approved, "_github", side_effect=lambda m, p, **k: listed) as gh, \
                mock.patch.object(approval, "_send") as send:
            not_approved.main()
        return gh, send

    def test_hoodrex_and_stranger_get_closed_and_one_email(self):
        for who in ("dstark-hoodrex", "a-stranger"):
            gh, send = self.run_job(who, [self.issue(60, who), self.issue(59, "dstark-maison")])
            self.assertEqual(gh.call_args_list[0].kwargs["json"], {"body": not_approved.COMMENT})
            self.assertEqual(gh.call_args_list[1].kwargs["json"]["state"], "closed")
            send.assert_called_once()

    def test_flood_is_closed_without_more_email(self):
        gh, send = self.run_job("a-stranger", [self.issue(60, "a-stranger"), self.issue(59, "dstark-hoodrex")])
        self.assertEqual(gh.call_args_list[1].args[0], "PATCH")
        send.assert_not_called()

    def test_owner_is_left_alone(self):
        gh, send = self.run_job("dstark-maison", [])
        gh.assert_not_called()
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
