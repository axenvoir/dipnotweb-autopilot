#!/usr/bin/env python3
"""Fully autonomous trend -> Gemini (Google Search grounded) -> WebP cover -> Blogger API publisher."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from article_builder import build_article_html
from fetch_trends import collect_candidates
from image_pipeline import optimize_to_webp
from publish_post import publish_article
from quality_gate import validate_article
from text_utils import load_json, slugify, tr_lower

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _gemini_post(model: str, api_key: str, payload: dict[str, Any], timeout: int = 90) -> dict[str, Any]:
    url = f"{GEMINI_API_BASE}/{model}:generateContent?key={api_key}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        print(f"DEBUG: Gemini API call failed for {model}: HTTP {exc.code} -> {err_body}")
        raise RuntimeError(f"Gemini API {model} HTTP {exc.code}: {err_body}") from exc


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        first = cleaned.find("{")
        last = cleaned.rfind("}")
        if first != -1 and last != -1 and last > first:
            cleaned = cleaned[first : last + 1]
    return json.loads(cleaned)


def fetch_extra_news_context(query: str, max_items: int = 6) -> list[str]:
    """Fetch live Turkish headlines from Google News RSS search (zero API key or billing required)."""
    try:
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=tr&gl=TR&ceid=TR:tr"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            root = ET.fromstring(r.read())
        results: list[str] = []
        for item in root.findall("./channel/item")[:max_items]:
            t = (item.findtext("title") or "").strip()
            if t:
                results.append(t)
        return results
    except Exception:
        return []


def generate_article_with_gemini(
    candidate: dict[str, Any],
    config: dict[str, Any],
    api_key: str,
) -> dict[str, Any]:
    """Use Gemini Flash with live Google News RSS context to author a 100% original Turkish article."""
    query = candidate.get("query", "")
    existing_items = [n.get("title", "") for n in candidate.get("news_items", []) if n.get("title")]
    extra_items = fetch_extra_news_context(query)
    all_context = list(dict.fromkeys(existing_items + extra_items))[:8]

    news_lines = "\n".join(f"- {title}" for title in all_context) if all_context else f"- {candidate.get('headline', query)}"
    valid_cats = ", ".join(config.get("categories", ["Gündem"]))

    prompt = f"""Sen Türkiye'nin en profesyonel, güvenilir ve AdSense standartlarına tam uyumlu dijital haber ve analiz platformu DipnotWeb'in kıdemli ekonomi/gündem editörüsün.

Aşağıdaki güncel Türkiye gündem konusunu güvenilir resmi verilere dayanarak **%100 özgün, akıcı, haber-analiz ve rehber formatında** bir Türkçe makale hazırla:

- Gündem Sorgusu: {query}
- Örnek Başlık: {candidate.get('headline')}
- Tahmini Kategori: {candidate.get('category')}
- Güncel Haber ve Kaynak Başlıkları:
{news_lines}

KRİTİK KURALLAR:
1. Hiçbir kaynaktan tek bir cümle bile kopyalama; tüm metni kendi özgün anlatımınla sıfırdan yaz.
2. Asla doğrulanmamış sayı, tarih veya iddia uydurma.
3. Google AdSense politikalarına %100 uy: tıklama tuzağı (clickbait, BÜYÜK HARF, "ŞOK ŞOK", "!!!") kullanma; şiddet, kumar, telif ihlali, yanıltıcı tıbbi/yatırım tavsiyesi verme.
4. Toplam uzunluk **950 ile 1.350 kelime** arasında olsun.
5. Başlık 45–68 karakter, doğal, merak uyandıran ve SEO uyumlu olsun.
6. Sadece geçerli bir JSON nesnesi döndür (ekstra açıklama yazma). Şema:

{{
  "title": "45-68 karakter doğal SEO başlığı",
  "meta_description": "135-155 karakter özet meta açıklama",
  "cover_image_prompt": "English prompt for a clean, magazine-editorial 16:9 photograph-style illustration representing the article topic, strictly NO text, NO letters, NO numbers, NO watermarks, NO logos",
  "cover_image_alt": "Görseli tanımlayan 20-80 karakter Türkçe alt metni",
  "cover_image_caption": "Kısa Türkçe görsel altı açıklaması",
  "labels": ["{candidate.get('category')}", "Gündem"],
  "intro_paragraphs": ["İlk 100 kelimede okurun sorusuna net yanıt veren 1. paragraf", "Bağlamı genişleten 2. paragraf"],
  "highlights": ["Kısa öne çıkan madde 1", "Madde 2", "Madde 3", "Madde 4"],
  "sections": [
    {{
      "heading": "Bilgilendirici H2 başlık 1",
      "paragraphs": ["Detaylı özgün paragraf 1", "Detaylı özgün paragraf 2"]
    }},
    {{
      "heading": "Bilgilendirici H2 başlık 2",
      "paragraphs": ["Detaylı özgün paragraf 1", "Detaylı özgün paragraf 2"],
      "bullets": ["Önemli madde 1", "Önemli madde 2", "Önemli madde 3"]
    }},
    {{
      "heading": "Vatandaşı / Kullanıcıyı Nasıl Etkiliyor?",
      "paragraphs": ["Analiz paragraf 1", "Analiz paragraf 2"]
    }},
    {{
      "heading": "Önümüzdeki Süreçte Neler Bekleniyor?",
      "paragraphs": ["Beklenti paragraf 1", "Resmi kaynak hatırlatmalı kapanış paragrafı"]
    }}
  ],
  "summary_table": {{
    "title": "Özet Bilgiler Tablosu",
    "headers": ["Başlık", "Detay", "Durum"],
    "rows": [["Kalem 1", "Değer 1", "Durum 1"], ["Kalem 2", "Değer 2", "Durum 2"]]
  }},
  "faq": [
    {{"question": "Soru 1?", "answer": "Net ve doğru yanıt 1."}},
    {{"question": "Soru 2?", "answer": "Net ve doğru yanıt 2."}},
    {{"question": "Soru 3?", "answer": "Net ve doğru yanıt 3."}}
  ]
}}

Geçerli ana kategoriler: {valid_cats}.
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": 8192,
        },
    }

    last_err: Exception | None = None
    for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
        try:
            resp = _gemini_post(model, api_key, payload, timeout=120)
            parts = resp.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            full_text = "\n".join(p.get("text", "") for p in parts if "text" in p)
            article = _extract_json_object(full_text)
            article["trend_query"] = query
            article["source_snippets"] = all_context
            return article
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(f"All Gemini models failed to generate article: {last_err}")


def _generate_fallback_editorial_image(out_png: Path, category: str) -> None:
    """Create a crisp 1200x675 geometric editorial visual if image API quota is unavailable."""
    palettes = {
        "Ekonomi": ((15, 23, 42), (37, 99, 235), (245, 158, 11)),
        "Teknoloji": ((15, 23, 42), (14, 165, 233), (99, 102, 241)),
        "Otomobil": ((17, 24, 39), (220, 38, 38), (249, 115, 22)),
        "Eğitim": ((15, 23, 42), (16, 185, 129), (59, 130, 246)),
    }
    c1, c2, c3 = palettes.get(category, ((15, 23, 42), (30, 64, 175), (56, 189, 248)))
    img = Image.new("RGB", (1200, 675), c1)
    draw = ImageDraw.Draw(img)
    for y in range(675):
        ratio = y / 675.0
        r = int(c1[0] * (1 - ratio) + c2[0] * ratio)
        g = int(c1[1] * (1 - ratio) + c2[1] * ratio)
        b = int(c1[2] * (1 - ratio) + c2[2] * ratio)
        draw.line([(0, y), (1200, y)], fill=(r, g, b))
    draw.ellipse([760, -140, 1340, 440], fill=c3)
    draw.ellipse([-180, 360, 460, 920], fill=c1)
    img.save(out_png, "PNG")


def fetch_topic_image_from_commons(keywords: list[str], out_path: Path) -> bool:
    """Search Wikimedia Commons for an authentic editorial photo matching topic keywords, crop to 16:9 1200x675."""
    headers = {"User-Agent": "DipnotWebAutopilot/1.0 (contact@dipnotweb.blogspot.com)"}
    for kw in keywords:
        clean_kw = kw.strip()
        if not clean_kw or len(clean_kw) < 3:
            continue
        url = (
            f"https://commons.wikimedia.org/w/api.php?action=query&generator=search"
            f"&gsrsearch={urllib.parse.quote(clean_kw)}&gsrnamespace=6&gsrlimit=5"
            f"&prop=imageinfo&iiprop=url|size|mime&format=json"
        )
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                pages = data.get("query", {}).get("pages", {})
                for pid, p in pages.items():
                    ii = p.get("imageinfo", [{}])[0]
                    mime = ii.get("mime", "")
                    width = ii.get("width", 0)
                    height = ii.get("height", 0)
                    img_url = ii.get("url")
                    if mime in ("image/jpeg", "image/png") and width >= 800 and width > height and img_url:
                        img_req = urllib.request.Request(img_url, headers=headers)
                        with urllib.request.urlopen(img_req, timeout=20) as img_resp:
                            raw_data = img_resp.read()
                        with Image.open(BytesIO(raw_data)) as im:
                            if im.mode != "RGB":
                                im = im.convert("RGB")
                            target_w, target_h = 1200, 675
                            target_ratio = target_w / target_h
                            current_ratio = im.width / im.height
                            if current_ratio > target_ratio:
                                new_w = int(im.height * target_ratio)
                                offset = (im.width - new_w) // 2
                                im = im.crop((offset, 0, offset + new_w, im.height))
                            else:
                                new_h = int(im.width / target_ratio)
                                offset = (im.height - new_h) // 3
                                im = im.crop((0, offset, im.width, offset + new_h))
                            final_im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
                            final_im.save(out_path, "PNG")
                            print(f"Konuyla tam uyumlu editoryal fotoğraf bulundu ({clean_kw}): {p.get('title')}")
                            return True
        except Exception:
            continue
    return False


def generate_cover_image(
    prompt: str,
    category: str,
    api_key: str,
    out_path: Path,
    keywords: list[str] | None = None,
) -> Path:
    """Generate a 16:9 original image representing the article topic via Imagen 3 or relevant photo search."""
    clean_prompt = (
        f"Editorial magazine photograph, cinematic lighting, realistic detail, 8k resolution, crisp focus: {prompt}. "
        "Strictly no text, no letters, no numbers, no words, no watermark, no logos."
    )
    # 1. Try Imagen 3.0 via Generative Language API :predict
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={api_key}"
        payload = {
            "instances": [{"prompt": clean_prompt}],
            "parameters": {
                "sampleCount": 1,
                "aspectRatio": "16:9",
                "outputMimeType": "image/jpeg",
            },
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
            predictions = resp_data.get("predictions", [])
            if predictions and predictions[0].get("bytesBase64Encoded"):
                raw_bytes = base64.b64decode(predictions[0]["bytesBase64Encoded"])
                out_path.write_bytes(raw_bytes)
                print("Imagen 3 ile 16:9 özgün kapak görseli başarıyla üretildi.")
                return out_path
    except Exception as exc:
        print(f"DEBUG: Imagen 3 API: {exc}")

    # 2. Try authentic Wikimedia Commons editorial photo matching specific topic keywords
    GENERIC_TERMS = {
        "gündem", "yaşam", "ekonomi", "teknoloji", "eğitim", "spor", "otomobil", "kültür-sanat",
        "haber", "haberleri", "son dakika", "yeni", "detaylar", "açıklandı"
    }
    search_terms: list[str] = []
    if prompt:
        clean_p = re.sub(
            r"(?i)^(editorial magazine photograph|photograph|illustration|cinematic lighting)[\s,:]*",
            "",
            prompt,
        ).strip()
        if clean_p and len(clean_p) >= 4:
            search_terms.append(clean_p[:80])
    if keywords:
        for kw in keywords:
            clean_k = kw.strip()
            if clean_k and tr_lower(clean_k) not in GENERIC_TERMS and len(clean_k) >= 3:
                search_terms.append(clean_k)

    if fetch_topic_image_from_commons(search_terms, out_path):
        return out_path

    # 3. Fallback to category-branded geometric cover
    print(f"Kategoriye özel editoryal grafik kapak görseli oluşturuluyor ({category}).")
    _generate_fallback_editorial_image(out_path, category)
    return out_path


def upload_cover_to_media_repo(
    raw_image_path: Path,
    slug: str,
    config: dict[str, Any],
) -> str:
    """Optimize to 1200x675 WebP and push to axenvoir/dipnotweb-media via GH_MEDIA_TOKEN or existing git."""
    now = datetime.now(timezone.utc)
    clean_slug = slugify(slug, max_len=64)
    rel_path = Path("images") / f"{now.year:04d}" / f"{now.month:02d}" / f"{clean_slug}.webp"
    media_repo = config.get("repos", {}).get("media_repo", "axenvoir/dipnotweb-media")
    max_kb = int(config.get("quality_rules", {}).get("max_image_kb", 140))

    token = os.environ.get("GH_MEDIA_TOKEN", "").strip()
    clone_url = (
        f"https://x-access-token:{token}@github.com/{media_repo}.git"
        if token
        else f"https://github.com/{media_repo}.git"
    )

    with tempfile.TemporaryDirectory() as tmp:
        repo_dir = Path(tmp) / "media"
        subprocess.run(["git", "clone", "--depth", "1", clone_url, str(repo_dir)], check=True)
        subprocess.run(["git", "-C", str(repo_dir), "config", "user.name", "DipnotWeb Autopilot"], check=True)
        subprocess.run(["git", "-C", str(repo_dir), "config", "user.email", "autopilot@dipnotweb.local"], check=True)

        target_file = repo_dir / rel_path
        optimize_to_webp(raw_image_path, target_file, max_kb=max_kb)

        subprocess.run(["git", "-C", str(repo_dir), "add", rel_path.as_posix()], check=True)
        status = subprocess.run(
            ["git", "-C", str(repo_dir), "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        if status:
            subprocess.run(["git", "-C", str(repo_dir), "commit", "-m", f"Add cover image: {clean_slug}"], check=True)
            subprocess.run(["git", "-C", str(repo_dir), "push", "origin", "main"], check=True)

        sha = subprocess.run(
            ["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        return f"https://cdn.jsdelivr.net/gh/{media_repo}@{sha}/{rel_path.as_posix()}"


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb tam otonom gündem -> Gemini -> Blogger yayın motoru")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--state", default=str(ROOT_DIR / "state" / "published.json"))
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print(json.dumps({"ok": False, "error": "GEMINI_API_KEY ortam değişkeni tanımlı değil."}, ensure_ascii=False))
        return 1

    config = load_json(args.config)
    state_path = Path(args.state)
    state = load_json(state_path) if state_path.exists() else {"posts": []}

    trends = collect_candidates(config, state, limit=6)
    candidates = trends.get("candidates", [])
    if not candidates:
        print(json.dumps({"ok": False, "error": "Uygun yeni gündem adayı bulunamadı."}, ensure_ascii=False))
        return 1

    last_error: Any = None
    for cand_idx, chosen in enumerate(candidates):
        cand_query = chosen.get("query", "")
        cand_cat = chosen.get("category", "Gündem")
        print(f"[{cand_idx+1}/{len(candidates)}] Aday işleniyor: '{cand_query}' ({cand_cat}) - {chosen.get('headline')}")
        try:
            article = generate_article_with_gemini(chosen, config, api_key)

            # Kalite kapısı ön testi (görsel oluşturup CDN'e basmadan önce içerik, başlık benzerliği ve AdSense kurallarını sına)
            temp_article = dict(article)
            temp_article["cover_image_url"] = "https://cdn.jsdelivr.net/gh/axenvoir/dipnotweb-media@main/images/dry-run.webp"
            draft_html = build_article_html(temp_article, config, state)
            pre_check = validate_article(
                title=temp_article["title"],
                html_content=draft_html,
                labels=temp_article.get("labels", []),
                config=config,
                published_state=state,
                source_snippets=temp_article.get("source_snippets", []),
                check_remote_image=False,
            )
            if not pre_check["passed"]:
                print(f"UYARI: Kalite kapısı reddetti ({cand_query}): {pre_check['errors']}. Sıradaki adaya geçiliyor.")
                last_error = f"Kalite kapısı: {pre_check['errors']}"
                continue

            with tempfile.TemporaryDirectory() as tmp:
                raw_img = Path(tmp) / "cover.png"
                keywords = [cand_query, chosen.get("headline", ""), cand_cat]
                generate_cover_image(
                    article.get("cover_image_prompt", article["title"]),
                    cand_cat,
                    api_key,
                    raw_img,
                    keywords=keywords,
                )
                if args.dry_run:
                    article["cover_image_url"] = "https://cdn.jsdelivr.net/gh/axenvoir/dipnotweb-media@main/images/dry-run.webp"
                else:
                    article["cover_image_url"] = upload_cover_to_media_repo(raw_img, article["title"], config)

            result = publish_article(
                article=article,
                config=config,
                state_path=state_path,
                is_draft=args.draft,
                dry_run=args.dry_run,
                check_remote_image=not args.dry_run,
                git_sync=False,
            )
            if result.get("status") in {"published", "draft_created", "dry_run_passed"}:
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0
            else:
                last_error = result.get("error", "Bilinmeyen yayın hatası")
                print(f"Yayınlama başarısız ({cand_query}): {last_error}. Sıradaki adaya geçiliyor.")
        except Exception as exc:
            print(f"Aday '{cand_query}' işlenirken hata: {exc}. Sıradaki adaya geçiliyor...")
            last_error = exc
            continue

    print(json.dumps({"ok": False, "error": f"Tüm adaylar başarısız oldu: {last_error}"}, ensure_ascii=False))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
