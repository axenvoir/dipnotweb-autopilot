#!/usr/bin/env python3
"""Optimize generated cover images to 1200x675 WebP and publish to GitHub + jsDelivr CDN."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from text_utils import load_json, slugify

TARGET_WIDTH = 1200
TARGET_HEIGHT = 675


def optimize_to_webp(
    input_path: str | Path,
    output_path: str | Path,
    width: int = TARGET_WIDTH,
    height: int = TARGET_HEIGHT,
    max_kb: int = 140,
) -> dict[str, Any]:
    """Center-crop to 16:9, resize to 1200x675, and encode as crisp WebP under max_kb."""
    src = Path(input_path)
    dst = Path(output_path)
    if not src.exists():
        raise FileNotFoundError(f"Input image not found: {src}")

    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        if img.mode == "RGBA":
            bg = Image.new("RGB", img.size, (15, 23, 42))
            bg.paste(img, mask=img.split()[-1])
            img = bg

        fitted = ImageOps.fit(
            img,
            (width, height),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )

        chosen_quality = 84
        for quality in (84, 78, 72, 66, 60):
            chosen_quality = quality
            fitted.save(dst, format="WEBP", quality=quality, method=6)
            size_kb = dst.stat().st_size / 1024.0
            if size_kb <= max_kb:
                break

    final_kb = round(dst.stat().st_size / 1024.0, 2)
    return {
        "output_path": str(dst),
        "width": width,
        "height": height,
        "size_kb": final_kb,
        "quality": chosen_quality,
    }


def _run_git(repo_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def publish_image(
    input_path: str | Path,
    slug: str,
    config: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    clean_slug = slugify(slug, max_len=64)
    rel_path = Path("images") / f"{now.year:04d}" / f"{now.month:02d}" / f"{clean_slug}.webp"

    repos_cfg = config.get("repos", {})
    media_local = Path(repos_cfg.get("media_local_path", "/home/antigravity/axenvoir/dipnotweb-media"))
    cdn_base = repos_cfg.get("cdn_base_url", "https://cdn.jsdelivr.net/gh/axenvoir/dipnotweb-media@main").rstrip("/")
    media_repo = repos_cfg.get("media_repo", "axenvoir/dipnotweb-media")
    max_kb = int(config.get("quality_rules", {}).get("max_image_kb", 140))

    if dry_run:
        out_path = ROOT_DIR / "state" / "dry_run_preview.webp"
        meta = optimize_to_webp(input_path, out_path, max_kb=max_kb)
        meta["cdn_url"] = f"{cdn_base}/{rel_path.as_posix()}"
        meta["raw_url"] = f"https://raw.githubusercontent.com/{media_repo}/main/{rel_path.as_posix()}"
        meta["dry_run"] = True
        return meta

    if not media_local.exists():
        media_local.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", f"https://github.com/{media_repo}.git", str(media_local)],
            check=True,
        )

    _run_git(media_local, "pull", "--rebase", "origin", "main")
    target_file = media_local / rel_path
    meta = optimize_to_webp(input_path, target_file, max_kb=max_kb)

    _run_git(media_local, "add", rel_path.as_posix())
    status = _run_git(media_local, "status", "--porcelain")
    if status:
        _run_git(media_local, "commit", "-m", f"Add cover image: {clean_slug}")
        _run_git(media_local, "push", "origin", "main")

    commit_sha = _run_git(media_local, "rev-parse", "--short", "HEAD")
    # Pinning commit SHA or branch guarantees immediate CDN freshness without stale cache
    meta["cdn_url"] = f"https://cdn.jsdelivr.net/gh/{media_repo}@{commit_sha}/{rel_path.as_posix()}"
    meta["branch_cdn_url"] = f"{cdn_base}/{rel_path.as_posix()}"
    meta["raw_url"] = f"https://raw.githubusercontent.com/{media_repo}/{commit_sha}/{rel_path.as_posix()}"
    meta["commit_sha"] = commit_sha
    meta["dry_run"] = False
    return meta


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb WebP kapak görseli optimizasyon ve CDN yükleyici")
    parser.add_argument("--input", required=True, help="Kaynak görsel yolu (.png/.jpg/.webp)")
    parser.add_argument("--slug", required=True, help="Yazı slug adı")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--dry-run", action="store_true", help="Git push yapmadan yerel WebP testi")
    args = parser.parse_args()

    config = load_json(args.config)
    result = publish_image(args.input, args.slug, config, dry_run=args.dry_run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
