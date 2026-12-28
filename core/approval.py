"""Approval email (Resend) and the issue-based Approve / Reject buttons.

Email buttons are plain links, so they cannot call the workflow_dispatch API.
Each button opens a prefilled GitHub issue (label "approval", title
"<action>:<handle>:<channels>"); submitting it triggers social-publish.yml,
which only trusts the accounts in APPROVERS.
"""

import html
import os
import re
from urllib.parse import quote, urlencode

from core import config, http

# The ONLY accepted shape of an approval title. fullmatch(), never match():
# `$` would accept a trailing newline.
ACTION_RE = re.compile(
    r"(?:(approve|reject):[0-9]+:(ig|fb|ig\+fb|pin|reddit|story)"
    r"|(approve-batch|reject-batch):[0-9]{8}:pin)"   # weekly Pinterest backfill batch, id = YYYYMMDD
)


# The only GitHub accounts whose approval counts. social-publish.yml repeats this list (a test keeps them equal).
APPROVERS = ("dstark-maison", "drostark")
ACCOUNT_HINT = ('<p style="font-family:sans-serif;font-weight:bold">Check first: GitHub must be signed in as '
                'dstark-maison (COCON logo).</p>')


def is_approver(login):
    return (login or "").lower() in APPROVERS


def approval_link(action, article_id, channels):
    """article_id is the NUMERIC Shopify id (handles get renamed; ids do not). For the weekly
    Pinterest batch, action is approve-batch / reject-batch and article_id is the batch date YYYYMMDD."""
    title = f"{action}:{article_id}:{channels}"
    if not ACTION_RE.fullmatch(title):
        raise ValueError(f"Approval title would be rejected by the workflow: {title!r}")
    query = urlencode(
        {
            "labels": "approval",
            "title": title,
            "body": "Submit this issue to confirm. Do not edit the title.",
        },
        quote_via=quote,
    )
    return f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/issues/new?{query}"


def _send(subject, body_html):
    http.request(
        "POST", "https://api.resend.com/emails", "resend",
        headers={
            "Authorization": f"Bearer {os.environ['RESEND_API_KEY']}",
            "Content-Type": "application/json",
        },
        json={
            "from": os.environ["RESEND_FROM"],
            "to": [os.environ["RESEND_TO"]],
            "subject": subject,
            "html": body_html,
        },
    )


def _button(label, url, color):
    return (
        f'<a href="{html.escape(url, quote=True)}" style="display:inline-block;'
        f'padding:10px 18px;margin:4px 6px 4px 0;background:{color};color:#fff;'
        f'text-decoration:none;font-family:sans-serif">{html.escape(label)}</a>'
    )


def _big_button(label, url):
    return (
        f'<a href="{html.escape(url, quote=True)}" style="display:inline-block;'
        f'padding:16px 40px;margin:6px 0;background:#2e6b3a;color:#fff;font-size:20px;font-weight:bold;'
        f'text-decoration:none;font-family:sans-serif;border-radius:4px">{html.escape(label)}</a>'
    )


def _small_button(label, url, color):
    return (
        f'<a href="{html.escape(url, quote=True)}" style="display:inline-block;'
        f'padding:5px 10px;margin:2px 6px 2px 0;background:{color};color:#fff;font-size:12px;'
        f'text-decoration:none;font-family:sans-serif;border-radius:3px">{html.escape(label)}</a>'
    )


def button_block(article_id, buttons):
    """buttons: [(label, action, channels)]. The all-channels approval is the one big primary button;
    single-channel approvals and Reject are small and set apart, so they are not clicked by mistake."""
    link = lambda action, channels: approval_link(action, article_id, channels)
    approves = [b for b in buttons if b[1] == "approve"]
    primary = next((b for b in approves if "+" in b[2]), approves[0] if approves else None)
    partial = [b for b in approves if b is not primary]
    rejects = [b for b in buttons if b[1] != "approve"]
    out = ACCOUNT_HINT
    if primary:
        out += f"<p>{_big_button(primary[0], link(primary[1], primary[2]))}</p>"
    if partial:
        out += ("<p style='margin:18px 0 4px;color:#666;font-size:12px'>Only one channel "
                "(the other stays a draft):</p><p>"
                + "".join(_small_button(l, link(a, c), "#6b7d6f") for l, a, c in partial) + "</p>")
    if rejects:
        out += ("<p style='margin:18px 0 4px;color:#666;font-size:12px'>Discard:</p><p>"
                + "".join(_small_button(l, link(a, c), "#8a2f2f") for l, a, c in rejects) + "</p>")
    return out


def pending_section(pending):
    """pending: [(article_id, channels "ig" / "ig+fb", title, handle)] -> HTML list with Approve links."""
    if not pending:
        return ""
    e = html.escape
    items = "".join(
        f"<li>{e(title or handle or aid)} <span style='color:#666'>({e(handle or aid)}, "
        f"{e(channels.replace('+', ' + ').upper())})</span> "
        f"{_button('Approve both' if channels == 'ig+fb' else 'Approve ' + channels.upper(), approval_link('approve', aid, channels), '#2e6b3a')}</li>"
        for aid, channels, title, handle in pending
    )
    return (f"<hr><h3>Pending approvals ({len(pending)})</h3>"
            f"<p style='color:#666;font-size:12px'>Other drafts still waiting. They stay approvable; "
            f"newer drafts never replace them.</p><ul>{items}</ul>")


def _images(preview):
    """One picture, or all pictures of a carousel side by side in posting order."""
    urls = preview.get("image_urls") or [preview["image_url"]]
    width = 400 if len(urls) == 1 else 260
    return " ".join(f'<img src="{html.escape(u, quote=True)}" style="max-width:{width}px" />' for u in urls)


def send_draft_email(article, previews, buttons, pending=None, note="", subject_prefix=""):
    """previews: [{label, image_url or image_urls, text, target, link}], buttons: [(label, action, channels)],
    pending: see pending_section()."""
    e = html.escape
    blocks = "".join(
        f"""
        <h3>{e(p['label'])}</h3>
        <p>{_images(p)}</p>
        <p style="white-space:pre-wrap">{e(p['text'])}</p>
        <p style="color:#666">Target: {e(p['target'])}<br>Link: {e(p['link'])}</p>
        """
        for p in previews
    )
    btns = button_block(article["article_id"], buttons)
    body = f"""
    {note}
    <h2>Review: {e(article['title'])}</h2>
    {blocks}
    <hr>
    {btns}
    <p style="color:#666;font-size:12px">A button opens a prefilled GitHub issue.
    Click "Submit new issue" to confirm. Nothing publishes on its own.</p>
    {pending_section(pending)}
    """
    _send(f"{subject_prefix}Review + Approve: {article['title']}", body)


def send_failure_email(context, error_text):
    e = html.escape
    _send(
        f"[FAILED] {context}",
        f"<h2>Social pipeline failure</h2><p><strong>{e(context)}</strong></p>"
        f"<pre style='white-space:pre-wrap'>{e(http.redact(error_text))}</pre>",
    )


# --- Reddit emails ------------------------------------------------------------

def _source_line(d):
    sig = d.get("signals") or {}
    if d["source"] == "gsc":
        return (f"Search Console (last 7 days): {sig.get('impressions')} impressions, {sig.get('clicks')} clicks, "
                f"CTR {sig.get('ctr', 0):.1%}, average position {sig.get('position', 0):.1f}")
    if d["source"] == "findquestions":
        return "findquestions list pasted by you"
    return "FAQ block of the matching blog article"


def send_reddit_draft_email(d, redraft=False):
    """One review email per Reddit draft (Approve / Reject). d is the draft dict (see reddit_draft.py)."""
    e = html.escape
    note = ('<p style="background:#e8f1fb;border:1px solid #9bbbe0;padding:8px 12px;font-family:sans-serif">'
            "<strong>Re-draft</strong> with the updated prompt. It replaces the earlier version of this draft; "
            "the Approve link is the same.</p>") if redraft else ""
    flags = "".join(f"<li>{e(f)}</li>" for f in d["flags"])
    flag_block = (f'<div style="background:#fff3cd;border:1px solid #e0c36a;padding:10px 14px;margin:12px 0">'
                  f'<strong>Check before approving</strong><ul style="margin:6px 0 0">{flags}</ul></div>') if flags else (
        '<p style="color:#2e6b3a">No flags: every number and claim traces to the article.</p>')
    link = d.get("link")
    btns = (_button("Approve", approval_link("approve", d["id"], "reddit"), "#2e6b3a")
            + _button("Reject", approval_link("reject", d["id"], "reddit"), "#8a2f2f"))
    body = f"""
    {note}
    <h2>Reddit draft: {e(d['question'])}</h2>
    <p style="color:#666;font-family:sans-serif">Language: <strong>{e(d['lang'].upper())}</strong> &middot;
       Source: {e(_source_line(d))}<br>
       Matching article: {e(d.get('article_title') or 'none')} {('&middot; ' + e(link) + ' (reference only: the post has no link)') if link and not config.REDDIT_INCLUDE_LINK else ('&middot; ' + e(link) if link else '')}</p>
    {flag_block}
    <h3>Post title</h3>
    <p style="font-size:16px"><strong>{e(d['title'])}</strong></p>
    <h3>Post body</h3>
    <div style="white-space:pre-wrap;border:1px solid #ddd;padding:12px 16px;background:#faf9f7">{e(d['body'])}</div>
    <hr>{ACCOUNT_HINT}<p>{btns}</p>
    <p style="color:#666;font-size:12px">Approve sends you a copy-ready email with a suggested posting day. Nothing is posted
    for you: Reddit's API is closed, so you post it by hand to r/{e(config.REDDIT_SUBREDDIT)} and send the URL back.</p>
    """
    _send(f"Reddit {'RE-DRAFT' if redraft else 'draft'} ({d['lang'].upper()}): {d['question'][:80]}", body)


def send_reddit_ready_email(d, post_on, weekday):
    """After Approve: title + body ready to copy, the suggested day, how to report the URL."""
    e = html.escape
    from core import reddit_copy  # lazy: keeps approval importable on its own
    repo = os.environ["GITHUB_REPOSITORY"]
    if not reddit_copy.needs_disclosure():  # older drafts may still carry the disclosure line: never in our own subreddit
        d = {**d, "body": reddit_copy.strip_disclosure(d["body"])}
    body = f"""
    <h2>Ready to post: r/{e(config.REDDIT_SUBREDDIT)}</h2>
    <p style="font-family:sans-serif"><strong>Suggested posting day: {e(weekday)} {e(post_on)}</strong>
       (one Reddit post per day). Language: {e(d['lang'].upper())}.</p>
    <h3>Title (copy)</h3>
    <div style="white-space:pre-wrap;border:1px solid #ddd;padding:10px 14px;background:#faf9f7;font-size:16px">{e(d['title'])}</div>
    <h3>Body (copy)</h3>
    <div style="white-space:pre-wrap;border:1px solid #ddd;padding:12px 16px;background:#faf9f7">{e(d['body'])}</div>
    <hr>
    <p style="font-family:sans-serif"><strong>After you posted it</strong>, send the URL back:
    <a href="https://github.com/{e(repo)}/actions/workflows/social-publish.yml">Actions &rarr; Social Publish &rarr; Run workflow</a>
    with <code>article</code> = <code>{e(d['id'])}</code>, <code>channel</code> = <code>reddit</code>,
    <code>url</code> = the post URL (https://www.reddit.com/r/{e(config.REDDIT_SUBREDDIT)}/comments/...).
    The ledger then marks it published.</p>
    """
    _send(f"Ready to post ({weekday} {post_on}): {d['title'][:80]}", body)


def send_reddit_published_email(url, info):
    """The ONE short confirmation after the owner submitted the URL of a post."""
    e = html.escape
    sub = config.REDDIT_SUBREDDIT
    article = ""
    if info.get("article_title"):
        article = (f"<p style='font-family:sans-serif'>Article: <a href=\"{e(info.get('article_link') or '#', quote=True)}\">"
                   f"{e(info['article_title'])}</a></p>")
    _send(
        f"Published on r/{sub}",
        f"<h2>Published on r/{e(sub)}</h2>"
        f"<p style='font-family:sans-serif'><a href=\"{e(url, quote=True)}\">{e(url)}</a></p>{article}"
        f"<p style='color:#666;font-size:12px;font-family:sans-serif'>Recorded in the ledger from the URL you sent "
        f"(Reddit cannot be read back).</p>",
    )


# --- Pinterest emails ---------------------------------------------------------

def _pin_block(draft, image_url, width=280):
    e = html.escape
    return f"""
    <table style="border-collapse:collapse"><tr>
      <td style="vertical-align:top;padding-right:16px"><img src="{e(image_url, quote=True)}" style="width:{width}px" /></td>
      <td style="vertical-align:top;font-family:sans-serif">
        <p style="margin:0 0 6px"><strong>{e(draft['title'])}</strong> <span style="color:#666">({len(draft['title'])}/100)</span></p>
        <p style="margin:0 0 8px;white-space:pre-wrap">{e(draft['description'])} <span style="color:#666">({len(draft['description'])}/500)</span></p>
        <p style="margin:0;color:#666">Board: <strong>{e(draft['board'])}</strong><br>Link: {e(draft['article_url'])}</p>
      </td></tr></table>"""


def send_pin_email(article, draft, image_url):
    """Own Pinterest draft email for one article: separate Approve / Reject."""
    aid = article["article_id"]
    btns = (_button("Approve", approval_link("approve", aid, "pin"), "#2e6b3a")
            + _button("Reject", approval_link("reject", aid, "pin"), "#8a2f2f"))
    body = f"""
    <h2>Pinterest: {html.escape(article['title'])}</h2>
    {_pin_block(draft, image_url, 300)}
    <hr>{ACCOUNT_HINT}<p>{btns}</p>
    <p style="color:#666;font-size:12px">A button opens a prefilled GitHub issue. Click "Submit new issue" to confirm.
    Nothing is created on Pinterest until you approve. (Trial access: pins are visible only to the app owner.)</p>
    """
    _send(f"Review + Approve (Pinterest): {article['title']}", body)


def send_pin_batch_email(batch, items, image_url_of):
    """Weekly backfill email. items: [{article_id, draft, publish_on}]. One approval for the week
    (approve all) or per pin; approved pins are published at most PIN_DAILY_CAP per day on publish_on."""
    e = html.escape
    rows = "".join(
        f"""<tr><td style="padding:10px 0;border-top:1px solid #ddd">
          <div style="color:#666;font-family:sans-serif;margin-bottom:6px">Publish on {e(i['publish_on'])}</div>
          {_pin_block(i['draft'], image_url_of(i['draft']), 160)}
          <p style="margin:8px 0 0">{_button('Approve', approval_link('approve', i['article_id'], 'pin'), '#2e6b3a')}
             {_button('Reject', approval_link('reject', i['article_id'], 'pin'), '#8a2f2f')}</p>
        </td></tr>"""
        for i in items
    )
    all_btns = (_button(f"Approve all {len(items)}", approval_link("approve-batch", batch, "pin"), "#2e6b3a")
                + _button("Reject all", approval_link("reject-batch", batch, "pin"), "#8a2f2f"))
    body = f"""
    <h2>Pinterest backfill, week of {e(batch)}: {len(items)} pins</h2>
    <p style="font-family:sans-serif">Approving schedules a pin; the daily job publishes at most
    {config.PIN_DAILY_CAP} per day on the date shown. Held articles are never included.</p>
    {ACCOUNT_HINT}<p>{all_btns}</p>
    <table style="border-collapse:collapse;width:100%">{rows}</table>
    <hr><p>{all_btns}</p>
    """
    _send(f"Pinterest backfill {batch}: approve {len(items)} pins", body)
