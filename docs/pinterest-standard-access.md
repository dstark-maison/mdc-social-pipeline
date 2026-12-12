# Pinterest Standard access: demo video

Pinterest asks for a screen recording that shows the OAuth sign-in and a live integration. Target length: under
2 minutes. Cut the waiting time while the workflows run.

## Before recording

1. Sandbox tokens are set up (`PINTEREST_REFRESH_TOKEN`, `PINTEREST_ACCESS_TOKEN`) and `PINTEREST_ENV` is `sandbox`.
2. The app lists `http://localhost:8080/callback` as a redirect URI.
3. Pick one published article that has a featured image and no pin yet. Note its numeric id.
4. Open in separate tabs: a terminal in the repo, GitHub Actions, your email inbox, your Pinterest profile.
5. Close anything that shows secrets. Set `PINTEREST_APP_ID` and `PINTEREST_APP_SECRET` in the terminal **before**
   recording, so neither is typed on camera.

## Script

| Time | Screen | Say |
|---|---|---|
| 0:00-0:10 | Website blog page | "Maison de Cocon sells bedding. This tool turns our own blog articles into Pins on our own Pinterest account. We are its only user." |
| 0:10-0:40 | Terminal: `python scripts/pinterest_auth.py --env sandbox --hide-tokens`. Browser opens, show the consent screen with the scopes, approve, return to the terminal showing "Signed in" | "We sign in with OAuth. Pinterest asks for permission to read boards, read and write Pins, and read the account. In the sandbox we also create boards. The tokens are stored as encrypted secrets, never in code." |
| 0:40-0:55 | GitHub Actions > Social Draft > Run workflow: `article_id` = the article, `channels` = `pin` | "For a new article the tool drafts a German title, description and image. Nothing is posted yet." |
| 0:55-1:15 | Email "Review + Approve (Pinterest)": show image, title, description, board and link | "Every Pin is reviewed by a person. This email shows exactly what would be published." |
| 1:15-1:40 | Approve (see below), then the successful run with "published and verified" | "Only after approval does the tool create the Pin through the API, then reads it back to check board, title and link." |
| 1:40-1:55 | The Pin on Pinterest, click through to the article | "The Pin is on our board and links to the article." |

## Approving, depending on whether PR #7 is merged

- **Merged:** click **Approve** in the email, then **Submit new issue** on GitHub.
- **Not merged yet:** do **not** click the email button. Issue events always run the code on `main`, which has no
  Pinterest channel, so it would fail. Instead run both workflows on the branch `pinterest-phase3`
  ("Use workflow from"): for publishing, GitHub Actions > Social Publish > Run workflow with `article` = the article
  id and `channel` = `pin`. Show the email first, then this step, and say "I approve this draft".
  The draft and ledger entry are then committed to that branch; drop those commits before merging.

## Notes

- Sandbox Pins and boards are visible only to you. Record while signed in to the same account.
- Sandbox boards are named `<board> (Sandbox)`, because the sandbox refuses a name one of your real boards has.
- If the run fails with 401, the access token is older than 30 days: run the sign-in again.
- Do not show the token values, the app secret or the Actions secrets page.
- Upload: Pinterest developer portal > My apps > Upgrade, attach the video and check the privacy policy link.
