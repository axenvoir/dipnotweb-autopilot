#!/usr/bin/env python3
"""Fetch, filter, deduplicate, and score live Turkish trends for DipnotWeb."""

from __future__ import annotations

import argparse
import email.utils
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from text_utils import find_blocked_terms, load_json, title_similarity, tr_lower

HT_NS = {"ht": "https://trends.google.com/trending/rss"}


def fetch_xml(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; DipnotWebAutopilot/1.0)",
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_traffic(raw: str) -> int:
    """Parse Google Trends traffic strings like '200+', '50,000+', '10K+'."""
    if not raw:
        return 100
    s = raw.strip().upper().replace(",", "").replace(".", "").replace("+", "")
    mult = 1
    if s.endswith("K"):
        mult = 1000
        s = s[:-1]
    elif s.endswith("M"):
        mult = 1_000_000
        s = s[:-1]
    digits = re.sub(r"[^0-9]", "", s)
    return (int(digits) * mult) if digits else 100


def parse_pubdate(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def classify_category(text: str, config: dict[str, Any]) -> str:
    lowered = tr_lower(text)
    best_cat = "Gündem"
    best_hits = 0
    for cat, kws in config.get("category_keywords", {}).items():
        hits = 0
        for kw in kws:
            k = tr_lower(kw).strip()
            if not k:
                continue
            if re.search(r"(?<![a-zçğıöşü0-9])" + re.escape(k) + r"(?![a-zçğıöşü0-9])", lowered):
                hits += 1
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    return best_cat


def parse_google_trends(xml_text: str, feed_name: str, weight: float) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    root = ET.fromstring(xml_text)
    for item in root.findall("./channel/item"):
        query = (item.findtext("title") or "").strip()
        if not query:
            continue
        traffic = parse_traffic(item.findtext("ht:approx_traffic", default="", namespaces=HT_NS))
        pub_dt = parse_pubdate(item.findtext("pubDate") or "")
        news_list: list[dict[str, str]] = []
        for ni in item.findall("ht:news_item", namespaces=HT_NS):
            n_title = (ni.findtext("ht:news_item_title", default="", namespaces=HT_NS) or "").strip()
            n_url = (ni.findtext("ht:news_item_url", default="", namespaces=HT_NS) or "").strip()
            n_source = (ni.findtext("ht:news_item_source", default="", namespaces=HT_NS) or "").strip()
            if n_title:
                news_list.append({"title": n_title, "url": n_url, "source": n_source})

        display_title = news_list[0]["title"] if news_list else query
        items.append({
            "query": query,
            "headline": display_title,
            "source_feed": feed_name,
            "feed_weight": weight,
            "approx_traffic": traffic,
            "published_at": pub_dt.isoformat() if pub_dt else None,
            "news_items": news_list[:4],
        })
    return items


def parse_google_news(xml_text: str, feed_name: str, weight: float) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    root = ET.fromstring(xml_text)
    for item in root.findall("./channel/item")[:25]:
        raw_title = (item.findtext("title") or "").strip()
        if not raw_title:
            continue
        # Google News format is usually "Headline - Source"
        source = ""
        headline = raw_title
        if " - " in raw_title:
            parts = raw_title.rsplit(" - ", 1)
            headline, source = parts[0].strip(), parts[1].strip()
        link = (item.findtext("link") or "").strip()
        pub_dt = parse_pubdate(item.findtext("pubDate") or "")
        items.append({
            "query": headline,
            "headline": headline,
            "source_feed": feed_name,
            "feed_weight": weight,
            "approx_traffic": 500,
            "published_at": pub_dt.isoformat() if pub_dt else None,
            "news_items": [{"title": headline, "url": link, "source": source}] if headline else [],
        })
    return items


def score_candidate(cand: dict[str, Any], config: dict[str, Any], now: datetime) -> float:
    # Base traffic score (logarithmic feel without math import bloat)
    traffic = max(100, int(cand.get("approx_traffic", 100)))
    if traffic >= 50000:
        t_score = 45.0
    elif traffic >= 10000:
        t_score = 38.0
    elif traffic >= 2000:
        t_score = 32.0
    elif traffic >= 500:
        t_score = 26.0
    else:
        t_score = 20.0

    # Freshness score
    fresh_score = 10.0
    pub_iso = cand.get("published_at")
    if pub_iso:
        try:
            pub_dt = datetime.fromisoformat(pub_iso)
            age_hours = max(0.0, (now - pub_dt).total_seconds() / 3600.0)
            if age_hours <= 3:
                fresh_score = 25.0
            elif age_hours <= 8:
                fresh_score = 20.0
            elif age_hours <= 24:
                fresh_score = 14.0
            elif age_hours <= 48:
                fresh_score = 6.0
            else:
                fresh_score = 1.0
        except Exception:
            pass

    # Multi-source richness bonus
    sources_bonus = min(12.0, len(cand.get("news_items", [])) * 4.0)

    # High RPM category bonus
    cat = cand["category"]
    rpm_bonus = float(config.get("high_rpm_categories", {}).get(cat, 10))

    # Penalize ultra-ephemeral utility lookups with low editorial depth
    low_depth_terms = ("ezan", "namaz vakit", "bölüm izle", "fragman izle", "canlı skor", "saat kaç", "hava durumu")
    headline_low = tr_lower(f"{cand.get('query', '')} {cand.get('headline', '')}")
    utility_penalty = 35.0 if any(t in headline_low for t in low_depth_terms) else 0.0

    weight = float(cand.get("feed_weight", 1.0))
    return round(max(1.0, (t_score + fresh_score + sources_bonus + rpm_bonus - utility_penalty) * weight), 2)


def is_duplicate(
    headline: str,
    query: str,
    existing_titles: list[str],
    existing_queries: list[str] | None = None,
    threshold: float = 0.52,
) -> bool:
    q_norm = tr_lower(query).strip()
    h_norm = tr_lower(headline).strip()

    # 1. Exact or substring match against previous trend queries
    if existing_queries:
        for eq in existing_queries:
            eq_norm = tr_lower(eq).strip()
            if not eq_norm:
                continue
            if q_norm == eq_norm or (len(q_norm) >= 4 and q_norm in eq_norm) or (len(eq_norm) >= 4 and eq_norm in q_norm):
                return True

    # 2. Check query as substring of previous titles (e.g. 'xbox game pass' in title)
    if len(q_norm) >= 4:
        for prev in existing_titles:
            if q_norm in tr_lower(prev):
                return True

    # 3. Fuzzy title similarity
    for prev in existing_titles:
        if title_similarity(headline, prev) >= threshold or title_similarity(query, prev) >= threshold:
            return True
    return False


def collect_candidates(
    config: dict[str, Any],
    published_state: dict[str, Any],
    limit: int = 5,
    category_filter: str | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    blocked_kws = config.get("adsense_blocked_keywords", [])
    threshold = float(config.get("quality_rules", {}).get("dedup_similarity_threshold", 0.52))
    existing_titles = [p.get("title", "") for p in published_state.get("posts", []) if p.get("title")]
    existing_queries = [p.get("trend_query", "") for p in published_state.get("posts", []) if p.get("trend_query")]

    raw_items: list[dict[str, Any]] = []
    feed_errors: list[str] = []

    for feed in config.get("trend_feeds", []):
        try:
            xml_text = fetch_xml(feed["url"])
            if feed.get("type") == "google_trends":
                raw_items.extend(parse_google_trends(xml_text, feed["name"], float(feed.get("weight", 1.0))))
            else:
                raw_items.extend(parse_google_news(xml_text, feed["name"], float(feed.get("weight", 1.0))))
        except Exception as exc:
            feed_errors.append(f"{feed['name']}: {exc}")

    accepted: list[dict[str, Any]] = []
    rejected_adsense = 0
    rejected_duplicate = 0
    seen_headlines: list[str] = []

    for item in raw_items:
        combined_text = " ".join(
            [item["query"], item["headline"]] + [n.get("title", "") for n in item.get("news_items", [])]
        )

        # 1. AdSense safety check
        blocked_hits = find_blocked_terms(combined_text, blocked_kws)
        if blocked_hits:
            rejected_adsense += 1
            continue

        # 2. Deduplication against published history & current batch
        if is_duplicate(item["headline"], item["query"], existing_titles, existing_queries, threshold):
            rejected_duplicate += 1
            continue
        if is_duplicate(item["headline"], item["query"], seen_headlines, None, 0.55):
            continue

        category = classify_category(combined_text, config)
        if category_filter and tr_lower(category) != tr_lower(category_filter):
            continue

        item["category"] = category
        item["score"] = score_candidate(item, config, now)
        accepted.append(item)
        seen_headlines.append(item["headline"])

    accepted.sort(key=lambda x: x["score"], reverse=True)
    return {
        "fetched_at": now.isoformat(),
        "total_raw": len(raw_items),
        "rejected_adsense": rejected_adsense,
        "rejected_duplicate": rejected_duplicate,
        "feed_errors": feed_errors,
        "candidates": accepted[:limit],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb canlı Türkiye gündem tarayıcısı")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--state", default=str(ROOT_DIR / "state" / "published.json"))
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--category", default=None, help="Belirli bir kategoriye filtrele")
    parser.add_argument("--dry-run", action="store_true", help="Salt okunur test çıktısı")
    args = parser.parse_args()

    config = load_json(args.config)
    state = load_json(args.state) if Path(args.state).exists() else {"posts": []}
    result = collect_candidates(config, state, limit=args.limit, category_filter=args.category)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["candidates"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
