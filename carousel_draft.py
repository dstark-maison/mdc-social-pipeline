"""Draft one hand-made carousel post (posts/<name>.yml) for Instagram + Facebook and send ONE approval email.

Publishing is the normal flow: approval issue -> publish.py. Nothing is created on a platform here.
Input: env POST_FILE, the file name without folder and extension (e.g. "aqua-carousel").
"""

import os
import re
from pathlib import Path

from core import approval, config, ledger, meta
from channels import facebook, instagram
from draft import buttons_for

POSTS_DIR = Path("posts")
CHANNELS = (instagram.CODE, facebook.CODE)
REQUIRED_ENV = ["GITHUB_REPOSITORY", "GITHUB_REF_NAME", "RESEND_API_KEY", "RESEND_FROM", "RESEND_TO",
                "ACCESS_TOKEN"]


def load_post(name):
    import yaml
    if not re.fullmatch(r"[a-z0-9-]+", name or ""):
        raise ValueError(f"Bad post name: {name!r}")
    return yaml.safe_load((POSTS_DIR / f"{name}.yml").read_text(encoding="utf-8"))


def build_drafts(post):
    """{channel: draft}. The caption is used as written; Facebook gets the link instead of the bio line."""
    paths = post["images"]
    if not 2 <= len(paths) <= 10:
        raise ValueError(f"A carousel needs 2-10 images, got {len(paths)}")
    missing = [p for p in paths if not Path(p).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing image(s): {', '.join(missing)}")
    caption = post["caption"].rstrip("\n")
    if caption.count(post["bio_line"]) != 1:
        raise ValueError(f"Caption must contain the bio line exactly once: {post['bio_line']!r}")
    base = {"article_id": str(post["id"]), "handle": post["handle"], "title": post["title"],
            "article_url": post["link"], "image_paths": paths}
    return {
        instagram.CODE: {**base, "channel": instagram.CODE, "full_caption": caption,
                         "target": "Instagram carousel (@maisondecocon)"},
        facebook.CODE: {**base, "channel": facebook.CODE, "message": caption.replace(post["bio_line"], post["link"]),
                        "target": "Facebook Page (Maison de Cocon), one post with all photos"},
    }


def create(post):
    """Persist first, email second. Refuses a post that already has a ledger entry (one post per channel);
    an entry that is still a draft is only re-written and re-emailed."""
    drafts = build_drafts(post)
    pid = str(post["id"])
    taken = {c: e["status"] for c, e in ledger.load().get(pid, {}).items() if e.get("status") != ledger.DRAFT}
    if taken:
        raise RuntimeError(f"Post {pid} is already {taken}; not drafting it again.")

    def mutate(data):
        for ch in drafts:
            ledger.set_entry(data, pid, ch, status=ledger.DRAFT, article_id=pid, handle=post["handle"],
                             post_id=None, url=None, container_id=None, timestamp=ledger.now())

    ledger.update(mutate, f"Draft carousel {pid} (ig+fb) [skip ci]",
                  {ledger.draft_path(pid, c): ledger.draft_text(d) for c, d in drafts.items()})
    previews = [{"label": {"ig": "Instagram", "fb": "Facebook"}[ch], "target": d["target"], "link": d["article_url"],
                 "image_urls": [config.public_raw_url(p) for p in d["image_paths"]],
                 "text": d["full_caption" if ch == instagram.CODE else "message"]}
                for ch, d in drafts.items()]
    approval.send_draft_email({"title": post["title"], "article_id": pid}, previews, buttons_for(list(drafts)))


def main():
    config.require_env(REQUIRED_ENV)
    name = os.environ.get("POST_FILE", "")
    try:
        meta.preflight(meta.scopes_for(CHANNELS))
        create(load_post(name))
    except Exception as exc:
        approval.send_failure_email(f"Carousel draft failed: {name}", str(exc))
        raise
    print("  carousel draft saved, approval email sent")


if __name__ == "__main__":
    main()
