#!/usr/bin/env python3
"""End-to-end publisher: build HTML -> quality gate -> Blogger API v3 -> update state & git sync."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from article_builder import build_article_html
from blogger_client import BloggerClient
from quality_gate import validate_article
from text_utils import load_json, save_json, slugify, tokenize


def sync_state_to_git(repo_dir: Path, title: str) -> bool:
    try:
        subprocess.run(["git", "-C", str(repo_dir), "add", "state/published.json"], check=True)
        status = subprocess.run(
            ["git", "-C", str(repo_dir), "status", "--porcelain", "state/published.json"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        if status:
            subprocess.run(
                ["git", "-C", str(repo_dir), "commit", "-m", f"Record published post: {slugify(title, 50)}"],
                check=True,
            )
            subprocess.run(["git", "-C", str(repo_dir), "push", "origin", "main"], check=True)
        return True
    except Exception:
        return False


def publish_article(
    article: dict[str, Any],
    config: dict[str, Any],
    state_path: Path,
    is_draft: bool = False,
    dry_run: bool = False,
    check_remote_image: bool = True,
    git_sync: bool = True,
) -> dict[str, Any]:
    state = load_json(state_path) if state_path.exists() else {"schema_version": 1, "posts": []}

    title = article["title"].strip()
    labels = [l.strip() for l in article.get("labels", ["Gündem"]) if l.strip()]

    html_content = article.get("html_content")
    if not html_content:
        html_content = build_article_html(article, config, published_state=state)

    # 1. Run Quality & Originality Gate
    report = validate_article(
        title=title,
        html_content=html_content,
        labels=labels,
        config=config,
        published_state=state,
        source_snippets=article.get("source_snippets", []),
        check_remote_image=check_remote_image and not dry_run,
    )
    if not report["passed"]:
        return {
            "status": "rejected_by_quality_gate",
            "quality_report": report,
        }

    if dry_run:
        return {
            "status": "dry_run_passed",
            "title": title,
            "labels": labels,
            "html_length": len(html_content),
            "quality_report": report,
        }

    # 2. Publish to Blogger API v3
    client = BloggerClient()
    blog_id = str(config["blog_id"])
    created = client.create_post(
        blog_id=blog_id,
        title=title,
        content_html=html_content,
        labels=labels,
        is_draft=is_draft,
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    record = {
        "post_id": created.get("id", ""),
        "title": created.get("title", title),
        "slug": slugify(title),
        "url": created.get("url", ""),
        "labels": created.get("labels", labels),
        "keywords": tokenize(title)[:8],
        "cover_image_url": article.get("cover_image_url", ""),
        "trend_query": article.get("trend_query", ""),
        "published_at": created.get("published", now_iso),
        "is_draft": is_draft,
        "quality_score": report["score"],
    }

    state.setdefault("posts", []).insert(0, record)
    state["last_updated"] = now_iso
    save_json(state_path, state)

    synced = sync_state_to_git(ROOT_DIR, title) if git_sync else False

    return {
        "status": "draft_created" if is_draft else "published",
        "post": record,
        "quality_report": report,
        "git_synced": synced,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb makale doğrulama ve Blogger API v3 yayın aracı")
    parser.add_argument("--article", required=True, help="Yapılandırılmış makale JSON yolu")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--state", default=str(ROOT_DIR / "state" / "published.json"))
    parser.add_argument("--draft", action="store_true", help="Taslak (Draft) olarak gönder")
    parser.add_argument("--dry-run", action="store_true", help="API çağrısı yapmadan sadece doğrula")
    parser.add_argument("--skip-remote-image-check", action="store_true")
    parser.add_argument("--no-git-sync", action="store_true")
    args = parser.parse_args()

    article = load_json(args.article)
    config = load_json(args.config)
    result = publish_article(
        article=article,
        config=config,
        state_path=Path(args.state),
        is_draft=args.draft,
        dry_run=args.dry_run,
        check_remote_image=not args.skip_remote_image_check,
        git_sync=not args.no_git_sync,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"published", "draft_created", "dry_run_passed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
