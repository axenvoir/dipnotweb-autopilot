#!/usr/bin/env python3
"""Automated quality, originality (n-gram), SEO, JSON-LD, and AdSense policy gate."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from text_utils import (
    count_words,
    find_blocked_terms,
    load_json,
    ngram_overlap_ratio,
    strip_html,
    title_similarity,
)

CLICKBAIT_PATTERNS = [
    r"!!!+",
    r"\?\?\?+",
    r"\bşok\s+şok\b",
    r"\binanamayacaksınız\b",
    r"\bgörenler\s+gözlerine\s+inanamadı\b",
    r"\btıkla\s+izle\b",
]


def _extract_jsonld_blocks(html_text: str) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for match in re.finditer(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_text,
        re.S | re.I,
    ):
        raw = match.group(1).strip()
        blocks.append(json.loads(raw))
    return blocks


def _check_remote_image(url: str) -> tuple[bool, str]:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if resp.status == 200 and ("image" in ctype or url.endswith((".webp", ".jpg", ".png"))):
                return True, f"HTTP 200 ({ctype})"
            return False, f"Unexpected response: HTTP {resp.status} ({ctype})"
    except Exception as exc:
        return False, str(exc)


def validate_article(
    title: str,
    html_content: str,
    labels: list[str],
    config: dict[str, Any],
    published_state: dict[str, Any] | None = None,
    source_snippets: list[str] | None = None,
    check_remote_image: bool = False,
) -> dict[str, Any]:
    rules = config.get("quality_rules", {})
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {}

    # 1. Title checks
    clean_title = (title or "").strip()
    t_len = len(clean_title)
    metrics["title_length"] = t_len
    min_t = int(rules.get("min_title_len", 35))
    max_t = int(rules.get("max_title_len", 75))
    if t_len < min_t:
        errors.append(f"Başlık çok kısa ({t_len} karakter; minimum {min_t}).")
    elif t_len > max_t:
        warnings.append(f"Başlık Google SERP için biraz uzun ({t_len} karakter; önerilen <= {max_t}).")

    # Check shouting uppercase ratio
    letters = [ch for ch in clean_title if ch.isalpha()]
    if letters and (sum(1 for ch in letters if ch.isupper()) / len(letters)) > 0.6:
        errors.append("Başlıkta aşırı büyük harf kullanımı (clickbait/spam riski).")

    for pat in CLICKBAIT_PATTERNS:
        if re.search(pat, clean_title, re.I):
            errors.append(f"Başlıkta tıklama tuzağı (clickbait) kalıbı tespit edildi: {pat}")

    # 2. Plain text & word count
    plain_text = strip_html(html_content)
    words = count_words(plain_text)
    metrics["word_count"] = words
    min_w = int(rules.get("min_words", 750))
    max_w = int(rules.get("max_words", 2400))
    if words < min_w:
        errors.append(f"Makale kelime sayısı yetersiz ({words}; minimum {min_w}).")
    elif words > max_w:
        warnings.append(f"Makale oldukça uzun ({words} kelime; önerilen <= {max_w}).")

    # 3. Structural HTML checks
    h2_count = len(re.findall(r"<h2\b[^>]*>", html_content, re.I))
    p_count = len(re.findall(r"<p\b[^>]*>", html_content, re.I))
    metrics["h2_count"] = h2_count
    metrics["p_count"] = p_count
    if h2_count < int(rules.get("min_h2_count", 3)):
        errors.append(f"En az {rules.get('min_h2_count', 3)} adet <h2> alt başlık gerekli (mevcut: {h2_count}).")
    if p_count < 6:
        errors.append(f"En az 6 paragraf (<p>) gerekli (mevcut: {p_count}).")

    # 4. Cover image checks
    img_match = re.search(r"<img\b([^>]+)>", html_content, re.I)
    if not img_match:
        errors.append("Makalede kapak görseli (<img>) bulunamadı.")
    else:
        attrs = img_match.group(1)
        src_m = re.search(r'src=["\']([^"\']+)["\']', attrs, re.I)
        alt_m = re.search(r'alt=["\']([^"\']+)["\']', attrs, re.I)
        img_url = src_m.group(1) if src_m else ""
        img_alt = alt_m.group(1).strip() if alt_m else ""
        metrics["cover_image_url"] = img_url
        if not img_url.startswith("https://"):
            errors.append("Kapak görseli HTTPS URL olmalıdır.")
        if len(img_alt) < 10:
            errors.append("Kapak görseli için açıklayıcı Türkçe alt etiketi (>=10 karakter) zorunludur.")
        if check_remote_image and img_url.startswith("https://"):
            ok, msg = _check_remote_image(img_url)
            metrics["cover_image_remote_check"] = msg
            if not ok:
                errors.append(f"Kapak görseli URL doğrulaması başarısız: {msg}")

    # 5. JSON-LD structured data checks
    try:
        jsonld_blocks = _extract_jsonld_blocks(html_content)
    except Exception as exc:
        jsonld_blocks = []
        errors.append(f"Geçersiz JSON-LD yapısal veri bloğu: {exc}")

    schema_types: set[str] = set()
    for blk in jsonld_blocks:
        if isinstance(blk, dict):
            t = blk.get("@type")
            if isinstance(t, str):
                schema_types.add(t)
            elif isinstance(t, list):
                schema_types.update(str(x) for x in t)
            for item in blk.get("@graph", []):
                if isinstance(item, dict) and item.get("@type"):
                    schema_types.add(str(item["@type"]))
    metrics["schema_types"] = sorted(schema_types)
    if not (schema_types & {"Article", "NewsArticle", "BlogPosting"}):
        errors.append("JSON-LD içinde Article veya NewsArticle şeması eksik.")
    if "FAQPage" not in schema_types:
        warnings.append("JSON-LD içinde FAQPage şeması bulunamadı (SEO için önerilir).")

    # 6. Labels check
    valid_cats = set(config.get("categories", []))
    clean_labels = [l.strip() for l in (labels or []) if l.strip()]
    metrics["labels"] = clean_labels
    if not clean_labels:
        errors.append("En az 1 kategori etiketi (label) gerekli.")
    elif valid_cats and not any(l in valid_cats for l in clean_labels):
        warnings.append(f"Etiketlerden en az biri ana kategori taksonomisinde olmalı: {sorted(valid_cats)}")

    # 7. AdSense policy safety check
    blocked_kws = config.get("adsense_blocked_keywords", [])
    hits = find_blocked_terms(f"{clean_title}\n{plain_text}", blocked_kws)
    metrics["adsense_blocked_hits"] = hits
    if hits:
        errors.append(f"AdSense politikasına aykırı terimler tespit edildi: {', '.join(hits)}")

    # 8. Originality (5-gram overlap) against source snippets
    max_overlap = float(rules.get("max_ngram_overlap", 0.09))
    highest_src_overlap = 0.0
    for snippet in (source_snippets or []):
        if count_words(snippet) >= 12:
            ratio = ngram_overlap_ratio(plain_text, snippet, n=5)
            highest_src_overlap = max(highest_src_overlap, ratio)
    metrics["max_source_5gram_overlap"] = round(highest_src_overlap, 4)
    if highest_src_overlap > max_overlap:
        errors.append(
            f"Kaynak metinle yüksek 5-gram benzerliği ({highest_src_overlap:.2%} > {max_overlap:.0%}). "
            "İçerik sıfırdan özgün cümlelerle yeniden yazılmalı."
        )

    # 8b. Presumption of innocence / source attribution warning for legal-sensitive topics
    lower_body = f"{clean_title}\n{plain_text}".lower()
    legal_risk_terms = ("soruşturma", "gözaltı", "tutuklama", "dava", "suçlama", "dolandırıcılık", "iddia")
    attribution_terms = ("göre", "iddia edildi", "ileri sürüldü", "açıklaması", "duyurdu", "bildirildi", "ifade etti", "kaynak", "yargı", "mahkeme")
    if any(t in lower_body for t in legal_risk_terms) and not any(a in lower_body for a in attribution_terms):
        warnings.append(
            "Hukuki/iddia içerikli ifadeler tespit edildi; masumiyet karinesi gereği kaynak atfı ve ihtiyatlı dil eklenmesi önerilir."
        )

    # 9. Duplicate check against published state
    if published_state:
        dedup_thr = float(rules.get("dedup_similarity_threshold", 0.52))
        for prev in published_state.get("posts", []):
            prev_title = prev.get("title", "")
            sim = title_similarity(clean_title, prev_title)
            if sim >= dedup_thr:
                errors.append(
                    f"Daha önce yayınlanan yazı ile yüksek benzerlik ({sim:.2f}): '{prev_title}'"
                )
                break

    score = max(0, 100 - len(errors) * 20 - len(warnings) * 5)
    return {
        "passed": len(errors) == 0,
        "score": score,
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb makale kalite, özgünlük ve AdSense kapısı")
    parser.add_argument("--article", required=True, help="Makale JSON dosya yolu")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--state", default=str(ROOT_DIR / "state" / "published.json"))
    parser.add_argument("--check-remote-image", action="store_true")
    args = parser.parse_args()

    article = load_json(args.article)
    config = load_json(args.config)
    state = load_json(args.state) if Path(args.state).exists() else {"posts": []}

    report = validate_article(
        title=article.get("title", ""),
        html_content=article.get("html_content", ""),
        labels=article.get("labels", []),
        config=config,
        published_state=state,
        source_snippets=article.get("source_snippets", []),
        check_remote_image=args.check_remote_image,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
