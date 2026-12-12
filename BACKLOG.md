# Backlog

## Open

- **GitHub Actions on Node 24**: bump `actions/checkout@v4` and `actions/setup-python@v5` in all workflows (GitHub warns that they target Node 20 and forces them onto Node 24; nothing breaks today).

- **Pinterest** (PR #7): tokens are in Actions secrets and only `pinterest_token_refresh.py` refreshes them (see README "Pinterest credentials"). Open: Standard access, then production board IDs and `PINTEREST_ENV=production`. Git ignores token files only (`state/*token*` and similar), deliberately not all of `state/`: the pipeline commits its ledger and drafts there.
- **28 Dec 2026 — merge the campaign cleanup PR** (`campaign-peak-2026-cleanup`): deletes
  `.github/workflows/social-campaign.yml` so no cron is left running. Until then the workflow is harmless:
  no post is due after 8 Dec, the bio link is reset on 26 Dec, and from 30 Dec `bio_decision` returns `none`
  (it does nothing). Afterwards the campaign code (`campaigns/`, `core/campaign.py`, `campaign_run.py`) can stay
  as a template or be removed in the same PR.
- **Stories are untested against the live API.** `channels/story.py` is covered by unit tests with a mocked Graph
  API only; owner approved one live test Story (2026-11-09, `action=teststory`, neutral image, deleted by hand
  afterwards). Record the result here. The first real story is 27 Nov. Time-box (owner, 2026-11-09): if Stories are not confirmed working by
  **20 Nov**, ship the two feed posts only and set `skip: true` on posts `9261127002`, `9261130003`, `9261208005`.
- Blog drafts get a pending-approvals list that now also shows campaign drafts (and vice versa). Intended.

## Done

- 2026-11-09 Campaign Black Week + Christmas 2026 (manifest, scheduled draft/publish, Story channel, bio-link schedule): see README "Campaign".
