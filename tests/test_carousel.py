"""Carousel posts: draft, approval email, Instagram + Facebook publish. Single posts are covered elsewhere."""

import json
import os
import unittest
from pathlib import Path
from unittest import mock

import carousel_draft
from core import approval, http, ledger
from channels import facebook, instagram
from tests.test_pipeline import InTmp

POST = carousel_draft.load_post("aqua-carousel")   # read before InTmp changes the directory
PID = str(POST["id"])
URLS = ["https://x/1.jpg", "https://x/2.jpg", "https://x/3.jpg"]
IG_DRAFT = {"image_urls": URLS, "full_caption": "Hallo"}
FB_DRAFT = {"image_urls": URLS, "message": "Hallo\n\nhttps://x/sets"}


class Resp:
    def __init__(self, body):
        self.body, self.text = body, json.dumps(body)

    def json(self):
        return self.body


def graph(calls, readback):
    """Fake http.request: POSTs get ids 1, 2, ...; GETs get the container status or the read-back."""
    def request(method, url, label, **kw):
        if method == "POST":
            calls.append((label, kw.get("data")))
            return Resp({"id": str(len(calls))})
        return Resp({"status_code": "FINISHED"} if label == "ig-container-status" else readback)
    return request


class Draft(InTmp):
    def make_images(self):
        for p in POST["images"]:
            Path(p).parent.mkdir(exist_ok=True)
            Path(p).write_bytes(b"jpg")

    def test_captions_order_and_bio_line(self):
        self.make_images()
        d = carousel_draft.build_drafts(POST)
        self.assertEqual(d["ig"]["full_caption"], POST["caption"].rstrip("\n"))
        self.assertEqual(d["fb"]["message"], d["ig"]["full_caption"].replace(
            POST["bio_line"], "https://www.maisondecocon.com/pages/aqua-sets"))
        self.assertEqual([p[-5] for p in d["ig"]["image_paths"]], ["1", "2", "3"])
        self.assertNotIn("campaign", d["ig"])   # so the publish repoints the bio link
        for word in ("pantone", "aqua splash", "farbe des jahres"):
            self.assertNotIn(word, d["ig"]["full_caption"].lower())

    def test_image_count_is_checked(self):
        for images in (["a.jpg"], ["a.jpg"] * 11):
            with self.assertRaisesRegex(ValueError, "2-10"):
                carousel_draft.build_drafts({**POST, "images": images})

    def test_one_email_and_never_twice_after_publish(self):
        self.make_images()
        with mock.patch.object(approval, "_send") as send:
            carousel_draft.create(POST)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args[0][1].count("<img "), 6)   # 3 per channel
        data = ledger.load()
        self.assertEqual({c: e["status"] for c, e in data[PID].items()}, {"ig": "draft", "fb": "draft"})
        data[PID]["ig"]["status"] = ledger.PUBLISHED
        ledger.save(data)
        with mock.patch.object(approval, "_send") as send, self.assertRaises(RuntimeError):
            carousel_draft.create(POST)
        send.assert_not_called()


@mock.patch.dict(os.environ, {"IG_USER_ID": "ig", "ACCESS_TOKEN": "t"})
class Publish(unittest.TestCase):
    def test_instagram_carousel(self):
        calls, marked = [], []
        readback = {"permalink": "https://ig/p", "caption": "Hallo", "media_type": "CAROUSEL_ALBUM",
                    "children": {"data": [{}, {}, {}]}}
        with mock.patch.object(http, "request", graph(calls, readback)):
            result = instagram.publish(IG_DRAFT, marked.append, mock.Mock())
        self.assertEqual([c[1].get("image_url") for c in calls[:3]], URLS)
        self.assertEqual(calls[3][1], {"media_type": "CAROUSEL", "children": "1,2,3", "caption": "Hallo"})
        self.assertEqual((calls[4][0], marked, result["url"]), ("ig-media-publish", ["4"], "https://ig/p"))

    def test_instagram_readback_with_a_missing_image_fails(self):
        readback = {"permalink": "https://ig/p", "caption": "Hallo", "media_type": "CAROUSEL_ALBUM",
                    "children": {"data": [{}, {}]}}
        with mock.patch.object(http, "request", graph([], readback)), self.assertRaises(RuntimeError):
            instagram.publish(IG_DRAFT, mock.Mock(), mock.Mock())

    def test_facebook_one_post_with_all_photos(self):
        calls = []
        readback = {"permalink_url": "https://fb/p", "message": FB_DRAFT["message"],
                    "attachments": {"data": [{"subattachments": {"data": [{}, {}, {}]}}]}}
        with mock.patch.object(facebook.meta, "page_credentials", return_value=("page", "n", "tok")), \
                mock.patch.object(http, "request", graph(calls, readback)):
            result = facebook.publish(FB_DRAFT, mock.Mock(), mock.Mock())
        self.assertEqual([c[1] for c in calls[:3]], [{"url": u, "published": "false"} for u in URLS])
        label, data = calls[3]
        self.assertEqual(label, "fb-feed-publish")
        self.assertEqual([json.loads(data[f"attached_media[{i}]"])["media_fbid"] for i in range(3)], ["1", "2", "3"])
        self.assertEqual(result["url"], "https://fb/p")

    def test_facebook_refused_post_goes_back_to_draft(self):
        def request(method, url, label, **kw):
            if label == "fb-feed-publish":
                raise http.ApiError("no")
            return Resp({"id": "1"})
        revert = mock.Mock()
        with mock.patch.object(facebook.meta, "page_credentials", return_value=("page", "n", "tok")), \
                mock.patch.object(http, "request", request), self.assertRaises(http.ApiError):
            facebook.publish(FB_DRAFT, mock.Mock(), revert)
        revert.assert_called_once()


if __name__ == "__main__":
    unittest.main()
