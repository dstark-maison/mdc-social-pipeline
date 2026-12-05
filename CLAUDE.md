# mdc-social-pipeline (formerly mdc-instagram-pipeline)

## Session start: repo sync check

At the start of every session, run the repo sync check script from the theme repo's `tools/` folder (`check-repos.ps1`).
If any repo reports BEHIND, `git pull --ff-only` it before doing other work. Report anything ahead, untracked, modified, or
not on its default branch to the user rather than fixing it silently.

## Customer-facing output: no internal business data (owner rule, 5 December 2026)

NEVER reveal internal business data in customer-facing output: no stock quantities, no item counts per size/variant, no counts of sold-out items, no sales figures, no catalog depth. Per-product availability on a product or in a product table ("available / sold out") is the only exception. Any visual or text that summarises stock across products is forbidden.

## Public repositories: no internal business data (owner rule, 5 December 2026)

No internal business data (costs, margins, stock, sales, supplier terms) in any public repo. This covers files, test fixtures, reports, logs, workflow artifacts, commit messages and PR text, and the git history. Check a repo's visibility before committing data to it; if it is public, keep such data in a private repo or out of git.
