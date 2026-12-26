#!/usr/bin/env python3
"""Replace the cover image URL in an existing live Blogger post and update state/published.json."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from blogger_client import BloggerClient
from text_utils import load_json, save_json


def main() -> int:
    parser = argparse.ArgumentParser(description="Update cover image URL of an existing Blogger post")
    parser.add_argument("--post-id", required=True)
    parser.add_argument("--new-cover-url", required=True)
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--state", default=str(ROOT_DIR / "state" / "published.json"))
    args = parser.parse_args()

    config = load_json(args.config)
    blog_id = str(config["blog_id"])
    client = BloggerClient()

    post = client.get_post(blog_id, args.post_id)
    content = post.get("content", "")
    pattern = r"https://cdn\.jsdelivr\.net/gh/axenvoir/dipnotweb-media@[^\"'\s<>]+"
    old_urls = re.findall(pattern, content)
    if not old_urls:
        print(json.dumps({"ok": False, "error": "Mevcut kapak görseli URL'si bulunamadı."}, ensure_ascii=False))
        return 1

    old_url = old_urls[0]
    updated_content = re.sub(pattern, args.new_cover_url, content)
    res = client.patch_post(blog_id, args.post_id, {"content": updated_content})

    state_path = Path(args.state)
    if state_path.exists():
        state = load_json(state_path)
        for p in state.get("posts", []):
            if str(p.get("post_id")) == str(args.post_id):
                p["cover_image_url"] = args.new_cover_url
        save_json(state_path, state)

    print(
        json.dumps(
            {
                "ok": True,
                "post_id": args.post_id,
                "url": res.get("url"),
                "old_cover_url": old_url,
                "new_cover_url": args.new_cover_url,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
