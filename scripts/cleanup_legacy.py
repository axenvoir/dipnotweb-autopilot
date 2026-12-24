#!/usr/bin/env python3
"""Delete legacy non-DipnotWeb pages/posts (Bot, SKT, old Excel posts) via Blogger API v3."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from blogger_client import BloggerClient
from text_utils import load_json, tr_lower

KEEP_PAGE_TITLES = {
    "hakkımızda ve yayın ilkeleri",
    "gizlilik politikası",
    "çerez politikası",
    "kullanım şartları ve telif hakkı",
    "i̇letişim ve künye",
    "iletişim ve künye",
}


def main() -> int:
    config = load_json(ROOT_DIR / "config" / "blog_config.json")
    blog_id = str(config["blog_id"])
    client = BloggerClient()

    deleted_pages: list[dict[str, str]] = []
    kept_pages: list[str] = []

    for page in client.list_pages(blog_id):
        pid = str(page.get("id", ""))
        title = (page.get("title") or "").strip()
        if tr_lower(title) in KEEP_PAGE_TITLES:
            kept_pages.append(title)
            continue
        client.delete_page(blog_id, pid)
        deleted_pages.append({"id": pid, "title": title, "url": page.get("url", "")})

    deleted_posts: list[dict[str, str]] = []
    for post in client.list_posts(blog_id, max_results=50, status="live"):
        pid = str(post.get("id", ""))
        title = (post.get("title") or "").strip()
        low = tr_lower(title)
        if "trendyol" in low or "excel" in low or "deneme" in low:
            client.delete_post(blog_id, pid)
            deleted_posts.append({"id": pid, "title": title})

    print(
        json.dumps(
            {
                "ok": True,
                "deleted_pages": deleted_pages,
                "kept_pages": kept_pages,
                "deleted_posts": deleted_posts,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
