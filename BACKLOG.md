# Backlog

## Open

- **Pinterest token state out of git** (branch `feat/pinterest-channel`, PR #7 `pinterest-phase3`). Approved target (owner, 2026-12-01): keep the rotating refresh token in the Actions secret `PINTEREST_REFRESH_TOKEN`, written back after each refresh via the GitHub API (`PUT /repos/{owner}/{repo}/actions/secrets/...`, needs a fine-grained PAT or GitHub App token with Secrets: write, stored as its own secret; `GITHUB_TOKEN` cannot write secrets), plus a workflow `concurrency` group so two runs cannot rotate the token at once. Drops the committed `state/pinterest_token.json` and the Fernet layer (`PINTEREST_STATE_KEY`); `.gitignore` already blocks the file. Not built yet.
- **Stories: live API confirmed 2026-11-09.** One neutral test Story (`action=teststory`, id `9269999001`, 4:5 image) was
  approved and published; the read-back returned a permalink with `media_product_type=STORY`. The owner deletes it by hand in the Instagram app.
  Posts `9261127002`, `9261130003`, `9261208005` stay scheduled (the 20 Nov time-box is met; no `skip` needed). The
  test used a 4:5 image, so the real 1080x1350 images are still unseen as Stories until 27 Nov.
- Blog drafts get a pending-approvals list that now also shows campaign drafts (and vice versa). Intended.

## Done

- 2026-12-28 Campaign workflow `social-campaign.yml` removed (no cron left). The campaign code and manifest stay as a template.
- 2026-11-09 Campaign Black Week + Christmas 2026 (manifest, scheduled draft/publish, Story channel, bio-link schedule): see README "Campaign".
