#!/usr/bin/env python3
"""Verify Blogger API v3 OAuth 2.0 credentials and inspect live blog metadata."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from blogger_client import BloggerAPIError, BloggerClient
from text_utils import load_json


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb Blogger API v3 OAuth doğrulama aracı")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--verify", action="store_true", help="OAuth ve Blog erişimini doğrula")
    args = parser.parse_args()

    config = load_json(args.config)
    client = BloggerClient()

    if not client.has_credentials():
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "OAuth kimlik bilgileri bulunamadı. BLOGGER_CLIENT_ID, "
                    "BLOGGER_CLIENT_SECRET ve BLOGGER_REFRESH_TOKEN tanımlanmalıdır.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    try:
        blog_id = str(config["blog_id"])
        blog = client.get_blog(blog_id)
        posts = client.list_posts(blog_id, max_results=10, status="live")
        pages = client.list_pages(blog_id)
        summary = {
            "ok": True,
            "blog_id": blog.get("id"),
            "name": blog.get("name"),
            "url": blog.get("url"),
            "total_posts": blog.get("posts", {}).get("totalItems"),
            "total_pages": blog.get("pages", {}).get("totalItems"),
            "recent_posts": [{"id": p.get("id"), "title": p.get("title"), "url": p.get("url")} for p in posts[:5]],
            "existing_pages": [{"id": p.get("id"), "title": p.get("title"), "url": p.get("url")} for p in pages],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except BloggerAPIError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
