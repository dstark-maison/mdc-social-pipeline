# mdc-social-pipeline (formerly mdc-instagram-pipeline)

## Session start: repo sync check

At the start of every session, run the repo sync check script from the theme repo's `tools/` folder (`check-repos.ps1`).
If any repo reports BEHIND, `git pull --ff-only` it before doing other work. Report anything ahead, untracked, modified, or
not on its default branch to the user rather than fixing it silently.

## Customer-facing output: no internal business data (owner rule, 5 December 2026)

NEVER reveal internal business data in customer-facing output: no stock quantities, no item counts per size/variant, no counts of sold-out items, no sales figures, no catalog depth. Per-product availability on a product or in a product table ("available / sold out") is the only exception. Any visual or text that summarises stock across products is forbidden.
