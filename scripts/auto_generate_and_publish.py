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
from datetime import datetime, timedelta, timezone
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

KRİTİK KURALLAR (TELİF, HUKUK VE DOĞRULAMA):
1. %100 Özgünlük ve Telif Güvenliği: Hiçbir haber kaynağından, ajans metninden veya web sayfasından tek bir cümle, ifade dizisi ya da başlık kopyalama; bilgileri yalnızca olgu düzeyinde doğrula ve tamamen sıfırdan kendi Türkçe anlatımınla yaz.
2. Masumiyet Karinesi ve Dava/İftira Güvenliği: Kesinleşmiş mahkeme kararı olmayan hiçbir soruşturma, dava, gözaltı veya suçlamada kişi ya da kurumları kesin olarak suçlu/sorumlu ilan etme. Kesinleşmemiş iddiaları mutlaka kaynak atfıyla ve ihtiyatlı dille ver ("iddia edildi", "soruşturma kapsamında ileri sürüldü", "ilgili kurum açıklamasına göre", "henüz kesinleşmeyen bilgilere göre"). Hakaret, iftira veya özel hayat ihlali yaratabilecek ifadelerden kesinlikle kaçın.
3. Canlı Doğrulama: Google Arama (Google Search) ile güncel resmi kaynakları kontrol ederek tarih, sayı, oran ve karar bilgilerini doğrula; doğrulanmamış sayı, tarih veya iddia uydurma.
4. Google AdSense politikalarına %100 uy: tıklama tuzağı (clickbait, BÜYÜK HARF, "ŞOK ŞOK", "!!!") kullanma; şiddet, kumar, telif ihlali, yanıltıcı tıbbi/yatırım tavsiyesi verme.
5. Toplam uzunluk KESİNLİKLE **950 ile 1.350 kelime** arasında olsun (en az 5 adet H2 bölüm, her bölümde 3'er adet 75-100 kelimelik doyurucu paragraf ve 4 adet detaylı SSS cevabı yaz; asla 800 kelimenin altında kalma).
6. Başlık 45–68 karakter, doğal, merak uyandıran ve SEO uyumlu olsun.
7. Sadece geçerli bir JSON nesnesi döndür (ekstra açıklama yazma). Şema:

{{
  "title": "45-68 karakter doğal SEO başlığı",
  "meta_description": "135-155 karakter özet meta açıklama",
  "cover_image_keywords": ["2-3 word English stock photo keyword 1", "2-3 word English keyword 2", "2-3 word English keyword 3"],
  "cover_image_prompt": "English prompt for a clean, magazine-editorial 16:9 photograph-style illustration representing the article topic, strictly NO text, NO letters, NO numbers, NO watermarks, NO logos",
  "cover_image_alt": "Görseli tanımlayan 20-80 karakter Türkçe alt metni",
  "cover_image_caption": "Kısa Türkçe görsel altı açıklaması",
  "labels": ["{candidate.get('category')}", "Gündem"],
  "intro_paragraphs": ["İlk 100 kelimede okurun sorusuna net yanıt veren güçlü 1. paragraf", "Bağlamı ve arka planı genişleten 2. paragraf"],
  "highlights": ["Kısa öne çıkan madde 1", "Madde 2", "Madde 3", "Madde 4"],
  "sections": [
    {{
      "heading": "Bilgilendirici H2 başlık 1",
      "paragraphs": ["Detaylı özgün paragraf 1 (75-100 kelime)", "Detaylı özgün paragraf 2 (75-100 kelime)", "Detaylı özgün paragraf 3 (75-100 kelime)"]
    }},
    {{
      "heading": "Bilgilendirici H2 başlık 2",
      "paragraphs": ["Detaylı özgün paragraf 1 (75-100 kelime)", "Detaylı özgün paragraf 2 (75-100 kelime)", "Detaylı özgün paragraf 3 (75-100 kelime)"],
      "bullets": ["Önemli madde 1", "Önemli madde 2", "Önemli madde 3"]
    }},
    {{
      "heading": "Arka Plan ve Piyasa / Sektör Yansımaları",
      "paragraphs": ["Detaylı özgün paragraf 1 (75-100 kelime)", "Detaylı özgün paragraf 2 (75-100 kelime)", "Detaylı özgün paragraf 3 (75-100 kelime)"]
    }},
    {{
      "heading": "Vatandaşı / Kullanıcıyı Nasıl Etkiliyor?",
      "paragraphs": ["Analiz paragraf 1 (75-100 kelime)", "Analiz paragraf 2 (75-100 kelime)", "Analiz paragraf 3 (75-100 kelime)"]
    }},
    {{
      "heading": "Önümüzdeki Süreçte Neler Bekleniyor?",
      "paragraphs": ["Beklenti paragraf 1 (75-100 kelime)", "Resmi kaynak hatırlatmalı kapanış paragrafı (75-100 kelime)"]
    }}
  ],
  "summary_table": {{
    "title": "Özet Bilgiler Tablosu",
    "headers": ["Başlık", "Detay", "Durum"],
    "rows": [["Kalem 1", "Değer 1", "Durum 1"], ["Kalem 2", "Değer 2", "Durum 2"], ["Kalem 3", "Değer 3", "Durum 3"]]
  }},
  "faq": [
    {{"question": "Soru 1?", "answer": "Net, açıklayıcı ve kapsamlı yanıt 1 (40-60 kelime)."}},
    {{"question": "Soru 2?", "answer": "Net, açıklayıcı ve kapsamlı yanıt 2 (40-60 kelime)."}},
    {{"question": "Soru 3?", "answer": "Net, açıklayıcı ve kapsamlı yanıt 3 (40-60 kelime)."}},
    {{"question": "Soru 4?", "answer": "Net, açıklayıcı ve kapsamlı yanıt 4 (40-60 kelime)."}}
  ]
}}

Geçerli ana kategoriler: {valid_cats}.
"""

    base_payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.6,
            "maxOutputTokens": 8192,
        },
    }
    grounded_payload = {
        **base_payload,
        "tools": [{"google_search": {}}],
    }

    last_err: Exception | None = None
    for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
        for use_grounding, req_payload in ((True, grounded_payload), (False, base_payload)):
            try:
                resp = _gemini_post(model, api_key, req_payload, timeout=120)
                cand = resp.get("candidates", [{}])[0]
                parts = cand.get("content", {}).get("parts", [])
                full_text = "\n".join(p.get("text", "") for p in parts if "text" in p)
                article = _extract_json_object(full_text)
                article["trend_query"] = query
                article["source_snippets"] = all_context

                grounding_meta = cand.get("groundingMetadata") or {}
                chunks = grounding_meta.get("groundingChunks") or []
                grounded_sources = []
                for ch in chunks:
                    web = ch.get("web") or {}
                    if web.get("uri"):
                        grounded_sources.append({
                            "title": (web.get("title") or "").strip(),
                            "url": web["uri"].strip(),
                        })
                article["search_grounded"] = use_grounding
                article["grounded_sources"] = grounded_sources[:8]
                if use_grounding:
                    print(f"Gemini Google Search Grounding aktif ({model}): {len(grounded_sources)} kaynak doğrulandı.")
                else:
                    print(f"UYARI: Grounding desteklenmedi/başarısız oldu, RSS bağlamlı yedek mod kullanıldı ({model}).")
                return article
            except Exception as exc:
                last_err = exc
                if use_grounding:
                    print(f"UYARI: {model} için Google Search Grounding hatası ({exc}); yedek moda geçiliyor.")
                continue
    raise RuntimeError(f"All Gemini models failed to generate article: {last_err}")


def _generate_fallback_editorial_image(out_png: Path, category: str) -> None:
    """Create a crisp 1200x675 geometric editorial visual if image API quota is unavailable."""
    palettes = {
        "Ekonomi": ((15, 23, 42), (37, 99, 235), (245, 158, 11)),
        "Teknoloji": ((15, 23, 42), (14, 165, 233), (99, 102, 241)),
        "Otomobil": ((17, 24, 39), (220, 38, 38), (249, 115, 22)),
        "Eğitim": ((15, 23, 42), (16, 185, 129), (59, 130, 246)),
        "Yaşam": ((15, 23, 42), (20, 184, 166), (56, 189, 248)),
        "Spor": ((17, 24, 39), (22, 163, 74), (250, 204, 21)),
        "Kültür-Sanat": ((30, 27, 75), (124, 58, 237), (236, 72, 153)),
        "Gündem": ((15, 23, 42), (30, 64, 175), (56, 189, 248)),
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


def _save_cropped_16x9(raw_data: bytes, out_path: Path) -> bool:
    """Validate downloaded image bytes via Pillow and smart-crop to 1200x675 PNG."""
    with Image.open(BytesIO(raw_data)) as im:
        if im.width < 600 or im.height < 340:
            return False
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
        return True


def _generate_pollinations_ai_image(prompt: str, out_path: Path) -> bool:
    """Generate a 100% original 1200x675 editorial cover via Pollinations AI (no API key required)."""
    try:
        short_prompt = prompt[:260].strip()
        encoded = urllib.parse.quote(short_prompt, safe="")
        seed = abs(hash(short_prompt)) % 999999
        url = f"https://image.pollinations.ai/prompt/{encoded}?width=1200&height=675&nologo=true&seed={seed}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "DipnotWebAutopilot/1.0 (+https://dipnotweb.blogspot.com)"},
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            raw_data = resp.read()
            if "image" not in ctype or len(raw_data) < 15000:
                return False
            if _save_cropped_16x9(raw_data, out_path):
                print("Pollinations AI ile %100 özgün 16:9 editoryal kapak görseli üretildi.")
                return True
    except Exception as exc:
        print(f"DEBUG: Pollinations AI: {exc}")
    return False


_STOP_WORDS = {
    "a", "an", "the", "of", "in", "on", "at", "for", "with", "and", "or", "to", "by", "from",
    "modern", "editorial", "magazine", "photograph", "photo", "image", "illustration", "style",
    "clean", "cinematic", "lighting", "realistic", "detail", "crisp", "focus", "representing",
    "sophisticated", "sleek", "dynamic", "vibrant", "abstract", "minimal", "high", "quality",
    "strictly", "no", "text", "letters", "numbers", "words", "watermark", "logos", "turkey", "turkish",
}

_CATEGORY_STOCK_QUERIES = {
    "Ekonomi": "finance economy chart",
    "Teknoloji": "technology digital server",
    "Otomobil": "modern car automotive",
    "Eğitim": "university library education",
    "Yaşam": "city street lifestyle",
    "Spor": "stadium sport arena",
    "Kültür-Sanat": "art museum gallery",
    "Gündem": "city skyline news",
}


def _clean_query_tokens(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z0-9ğüşıöçĞÜŞİÖÇ]+", (text or "").lower())
    return [w for w in words if len(w) >= 3 and w not in _STOP_WORDS]


def _build_stock_search_terms(
    prompt: str,
    category: str,
    keywords: list[str] | None = None,
    ai_keywords: list[str] | None = None,
) -> list[str]:
    """Build clean, short 2-4 word search queries (never truncated 80-char sentences or clickbait headlines)."""
    terms: list[str] = []

    def _add(term: str) -> None:
        cleaned = re.sub(r"[!?,.;:()\[\]\"'’“”]+", " ", (term or "")).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        words = cleaned.split()
        if len(words) > 4:
            words = words[:4]
        final = " ".join(words).strip()
        if len(final) >= 4 and final.lower() not in {t.lower() for t in terms}:
            terms.append(final)

    # 1. Preferred: short English stock keywords generated by Gemini
    if ai_keywords:
        for kw in ai_keywords:
            if isinstance(kw, str) and kw.strip():
                _add(kw)

    # 2. Extract 3 concise meaningful English words from cover_image_prompt (never raw [:80] prose)
    if prompt:
        ptokens = _clean_query_tokens(prompt)
        if len(ptokens) >= 2:
            _add(" ".join(ptokens[:3]))
        if len(ptokens) >= 4:
            _add(" ".join(ptokens[1:4]))

    # 3. Clean short topic keywords (skip generic category labels and long exclamation headlines)
    generic_tr = {
        "gündem", "yaşam", "ekonomi", "teknoloji", "eğitim", "spor", "otomobil", "kültür-sanat",
        "haber", "haberleri", "son dakika", "yeni", "detaylar", "açıklandı",
    }
    if keywords:
        for kw in keywords:
            if not kw or "!" in kw or len(kw.split()) > 5:
                continue
            if tr_lower(kw.strip()) in generic_tr:
                continue
            _add(kw)

    # 4. Safe category-level English fallback
    cat_q = _CATEGORY_STOCK_QUERIES.get(category)
    if cat_q:
        _add(cat_q)

    return terms[:6]


def _score_candidate(query: str, meta_text: str) -> int:
    q_tokens = set(_clean_query_tokens(query))
    m_tokens = set(_clean_query_tokens(meta_text))
    if not q_tokens:
        return 0
    return len(q_tokens & m_tokens)


def _fetch_pixabay_image(keywords: list[str], out_path: Path) -> bool:
    """Fetch high-res, relevance-verified landscape photo from Pixabay API when PIXABAY_API_KEY is configured."""
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        return False
    for kw in keywords:
        clean_kw = kw.strip()[:60]
        if len(clean_kw) < 4:
            continue
        try:
            url = (
                f"https://pixabay.com/api/?key={urllib.parse.quote(key)}"
                f"&q={urllib.parse.quote(clean_kw)}&image_type=photo&orientation=horizontal&safesearch=true&per_page=10"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "DipnotWebAutopilot/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                hits = data.get("hits", [])
                scored = []
                for hit in hits:
                    w = int(hit.get("imageWidth") or 0)
                    h = int(hit.get("imageHeight") or 0)
                    if w < 800 or h <= 0 or w <= h:
                        continue
                    tags = hit.get("tags") or ""
                    sc = _score_candidate(clean_kw, tags)
                    scored.append((sc, hit))
                # Require at least 1 matching tag token to prevent random off-topic photos
                scored = [x for x in scored if x[0] >= 1]
                scored.sort(key=lambda x: x[0], reverse=True)
                for sc, hit in scored[:3]:
                    img_url = hit.get("largeImageURL") or hit.get("webformatURL")
                    if not img_url:
                        continue
                    with urllib.request.urlopen(urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as ir:
                        if _save_cropped_16x9(ir.read(), out_path):
                            print(f"Pixabay konu uyumlu fotoğraf seçildi ({clean_kw}, skor={sc}, etiketler='{hit.get('tags', '')[:60]}').")
                            return True
        except Exception:
            continue
    return False


def _fetch_unsplash_image(keywords: list[str], out_path: Path) -> bool:
    """Fetch magazine-quality, relevance-verified landscape photo from Unsplash API when UNSPLASH_ACCESS_KEY is configured."""
    key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not key:
        return False
    for kw in keywords:
        clean_kw = kw.strip()[:60]
        if len(clean_kw) < 4:
            continue
        try:
            url = (
                f"https://api.unsplash.com/search/photos?query={urllib.parse.quote(clean_kw)}"
                "&orientation=landscape&per_page=10&content_filter=high"
            )
            req = urllib.request.Request(
                url,
                headers={"Authorization": f"Client-ID {key}", "User-Agent": "DipnotWebAutopilot/1.0"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                results = data.get("results", [])
                scored = []
                for item in results:
                    w = int(item.get("width") or 0)
                    h = int(item.get("height") or 0)
                    if w < 800 or h <= 0 or w <= h:
                        continue
                    meta = " ".join([
                        str(item.get("alt_description") or ""),
                        str(item.get("description") or ""),
                    ])
                    sc = _score_candidate(clean_kw, meta)
                    scored.append((sc, item, meta))
                # Require at least 1 matching token in description/alt_description to avoid unrelated photos
                scored = [x for x in scored if x[0] >= 1]
                scored.sort(key=lambda x: x[0], reverse=True)
                for sc, item, meta in scored[:3]:
                    img_url = (item.get("urls") or {}).get("regular")
                    if not img_url:
                        continue
                    with urllib.request.urlopen(urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as ir:
                        if _save_cropped_16x9(ir.read(), out_path):
                            print(f"Unsplash konu uyumlu fotoğraf seçildi ({clean_kw}, skor={sc}, alt='{meta[:60]}').")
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
    ai_keywords: list[str] | None = None,
) -> Path:
    """Fetch a watermark-free, relevance-verified 16:9 cover image: Unsplash -> Pixabay -> Wikimedia -> geometric fallback."""
    search_terms = _build_stock_search_terms(
        prompt=prompt,
        category=category,
        keywords=keywords,
        ai_keywords=ai_keywords,
    )
    print(f"Kapak görseli arama terimleri: {search_terms}")

    # Unsplash -> Pixabay -> Wikimedia Commons (pollinations.ai skipped to avoid watermark risk)
    if _fetch_unsplash_image(search_terms, out_path):
        return out_path
    if _fetch_pixabay_image(search_terms, out_path):
        return out_path
    if fetch_topic_image_from_commons(search_terms, out_path):
        return out_path

    # Clean category-branded geometric fallback cover (zero watermark risk)
    print(f"Kategoriye özel temiz geometrik kapak görseli oluşturuluyor ({category}).")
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


def _should_skip_by_cooldown(state: dict[str, Any], min_interval_hours: float) -> tuple[bool, str]:
    """Skip scheduled heartbeat runs outside TR daytime (08:00-23:59) or within cooldown window."""
    if min_interval_hours <= 0:
        return False, ""
    now_utc = datetime.now(timezone.utc)
    now_tr = now_utc + timedelta(hours=3)
    if now_tr.hour < 8:
        return True, f"Gece sessiz saat ({now_tr.strftime('%H:%M')} TR); 08:00 sonrası yayınlanacak."
    for post in state.get("posts", []):
        if post.get("is_draft"):
            continue
        pub_str = post.get("published_at")
        if not pub_str:
            continue
        try:
            pub_dt = datetime.fromisoformat(pub_str)
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
            elapsed_h = (now_utc - pub_dt.astimezone(timezone.utc)).total_seconds() / 3600.0
            if elapsed_h < min_interval_hours:
                return True, f"Son yayından bu yana {elapsed_h:.2f} saat geçti (eşik: {min_interval_hours} saat)."
            break
        except Exception:
            continue
    return False, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb tam otonom gündem -> Gemini -> Blogger yayın motoru")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--state", default=str(ROOT_DIR / "state" / "published.json"))
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--min-interval-hours", type=float, default=0.0)
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print(json.dumps({"ok": False, "error": "GEMINI_API_KEY ortam değişkeni tanımlı değil."}, ensure_ascii=False))
        return 1

    config = load_json(args.config)
    state_path = Path(args.state)
    state = load_json(state_path) if state_path.exists() else {"posts": []}

    skip, reason = _should_skip_by_cooldown(state, args.min_interval_hours)
    if skip:
        print(json.dumps({"ok": True, "status": "skipped_cooldown", "reason": reason}, ensure_ascii=False))
        return 0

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
                    ai_keywords=article.get("cover_image_keywords"),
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
