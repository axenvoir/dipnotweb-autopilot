#!/usr/bin/env python3
"""Render structured Turkish article JSON into SEO, Discover, and AdSense-ready Blogger HTML."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from text_utils import tokenize


def select_related_posts(
    title: str,
    labels: list[str],
    published_state: dict[str, Any],
    max_links: int = 3,
) -> list[dict[str, str]]:
    """Pick up to max_links relevant non-legacy published posts for internal linking."""
    cur_tokens = set(tokenize(title))
    cur_labels = {l.lower() for l in labels}
    scored: list[tuple[float, dict[str, str]]] = []

    for post in published_state.get("posts", []):
        if post.get("is_draft") or post.get("is_legacy"):
            continue
        url = post.get("url", "").strip()
        ptitle = post.get("title", "").strip()
        if not url or not ptitle:
            continue
        p_tokens = set(tokenize(ptitle + " " + " ".join(post.get("keywords", []))))
        p_labels = {l.lower() for l in post.get("labels", [])}
        label_overlap = len(cur_labels & p_labels) * 3.0
        token_overlap = len(cur_tokens & p_tokens) * 1.5
        score = label_overlap + token_overlap + 0.1
        scored.append((score, {"title": ptitle, "url": url}))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:max_links]]


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def build_article_html(
    article: dict[str, Any],
    config: dict[str, Any],
    published_state: dict[str, Any] | None = None,
) -> str:
    """Build clean, responsive Blogger HTML with NewsArticle + FAQPage JSON-LD and internal links."""
    title = article["title"].strip()
    meta_desc = (article.get("meta_description") or article.get("summary_lead") or title).strip()
    cover_url = article["cover_image_url"].strip()
    cover_alt = article.get("cover_image_alt", title).strip()
    cover_caption = article.get("cover_image_caption", "").strip()
    labels = article.get("labels", ["Gündem"])
    published_iso = article.get("published_at") or datetime.now(timezone.utc).isoformat()
    author_name = article.get("author") or config.get("author_name", "DipnotWeb Editör Ekibi")
    site_name = config.get("site_name", "DipnotWeb")
    blog_url = config.get("blog_url", "https://dipnotweb.blogspot.com").rstrip("/")

    parts: list[str] = []

    # Inline scoped styling fallback so articles look sharp on ANY Blogger theme
    parts.append(
        "<div class='dw-article' style='font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;"
        "line-height:1.78;color:#1e293b;font-size:17px;'>"
    )

    # 1. Cover figure (1200x675 WebP for Google Discover)
    parts.append(
        "<figure class='dw-cover' style='margin:0 0 24px 0;'>"
        f"<img src='{_esc(cover_url)}' alt='{_esc(cover_alt)}' width='1200' height='675' "
        "fetchpriority='high' loading='eager' decoding='async' "
        "style='width:100%;height:auto;border-radius:12px;display:block;object-fit:cover;'/>"
    )
    if cover_caption:
        parts.append(
            f"<figcaption style='font-size:13px;color:#64748b;margin-top:8px;text-align:center;'>"
            f"{_esc(cover_caption)}</figcaption>"
        )
    parts.append("</figure>")

    # 2. Lead / Intro paragraphs
    intro_paragraphs = article.get("intro_paragraphs", [])
    for p in intro_paragraphs:
        if p.strip():
            parts.append(f"<p style='margin:0 0 18px 0;'>{_esc(p.strip())}</p>")

    # 3. Key Takeaways Box ("Kısaca / Öne Çıkanlar")
    highlights = [h.strip() for h in article.get("highlights", []) if h.strip()]
    if highlights:
        parts.append(
            "<div class='dw-highlights' style='background:#f8fafc;border-left:4px solid #2563eb;"
            "padding:18px 20px;border-radius:0 10px 10px 0;margin:24px 0;'>"
            "<div style='font-weight:700;font-size:16px;color:#0f172a;margin-bottom:10px;'>"
            "Kısaca Öne Çıkanlar</div>"
            "<ul style='margin:0;padding-left:20px;'>"
        )
        for bullet in highlights:
            parts.append(f"<li style='margin-bottom:6px;'>{_esc(bullet)}</li>")
        parts.append("</ul></div>")

    # 4. Main H2/H3 Sections
    for sec in article.get("sections", []):
        heading = (sec.get("heading") or "").strip()
        if heading:
            parts.append(
                f"<h2 style='font-size:23px;font-weight:800;color:#0f172a;margin:32px 0 14px 0;"
                f"line-height:1.35;'>{_esc(heading)}</h2>"
            )
        for para in sec.get("paragraphs", []):
            if para.strip():
                parts.append(f"<p style='margin:0 0 16px 0;'>{_esc(para.strip())}</p>")
        sec_bullets = [b.strip() for b in sec.get("bullets", []) if b.strip()]
        if sec_bullets:
            parts.append("<ul style='margin:0 0 18px 0;padding-left:22px;'>")
            for b in sec_bullets:
                parts.append(f"<li style='margin-bottom:6px;'>{_esc(b)}</li>")
            parts.append("</ul>")
        for sub in sec.get("subsections", []):
            sub_h = (sub.get("heading") or "").strip()
            if sub_h:
                parts.append(
                    f"<h3 style='font-size:19px;font-weight:700;color:#1e293b;margin:22px 0 10px 0;'>"
                    f"{_esc(sub_h)}</h3>"
                )
            for sp in sub.get("paragraphs", []):
                if sp.strip():
                    parts.append(f"<p style='margin:0 0 14px 0;'>{_esc(sp.strip())}</p>")

    # 5. Optional Structured Summary Table
    table = article.get("summary_table")
    if isinstance(table, dict) and table.get("headers") and table.get("rows"):
        table_title = (table.get("title") or "Özet Karşılaştırma Tablosu").strip()
        parts.append(
            f"<h2 style='font-size:22px;font-weight:800;color:#0f172a;margin:30px 0 12px 0;'>"
            f"{_esc(table_title)}</h2>"
            "<div style='overflow-x:auto;margin:0 0 24px 0;'>"
            "<table style='width:100%;border-collapse:collapse;font-size:15px;'>"
            "<thead><tr style='background:#0f172a;color:#ffffff;'>"
        )
        for th in table["headers"]:
            parts.append(
                f"<th style='padding:11px 14px;text-align:left;border:1px solid #cbd5e1;'>{_esc(str(th))}</th>"
            )
        parts.append("</tr></thead><tbody>")
        for idx, row in enumerate(table["rows"]):
            bg = "#f8fafc" if idx % 2 else "#ffffff"
            parts.append(f"<tr style='background:{bg};'>")
            for cell in row:
                parts.append(
                    f"<td style='padding:10px 14px;border:1px solid #cbd5e1;'>{_esc(str(cell))}</td>"
                )
            parts.append("</tr>")
        parts.append("</tbody></table></div>")

    # 6. FAQ Section
    faqs = [
        f for f in article.get("faq", [])
        if isinstance(f, dict) and f.get("question") and f.get("answer")
    ]
    if faqs:
        parts.append(
            "<section class='dw-faq' style='margin:32px 0 24px 0;padding:20px;background:#f8fafc;"
            "border:1px solid #e2e8f0;border-radius:12px;'>"
            "<h2 style='font-size:21px;font-weight:800;color:#0f172a;margin:0 0 16px 0;'>"
            "Sıkça Sorulan Sorular</h2>"
        )
        for item in faqs:
            parts.append(
                "<div style='margin-bottom:14px;'>"
                f"<h3 style='font-size:17px;font-weight:700;color:#0f172a;margin:0 0 6px 0;'>"
                f"{_esc(item['question'].strip())}</h3>"
                f"<p style='margin:0;color:#334155;'>{_esc(item['answer'].strip())}</p>"
                "</div>"
            )
        parts.append("</section>")

    # 6.5. Contextual Interactive Calculator CTA (Programmatic SEO Funnel)
    registry_path = Path(__file__).resolve().parent.parent / "state" / "tools_registry.json"
    if registry_path.exists():
        try:
            reg = json.loads(registry_path.read_text(encoding="utf-8"))
            title_low = title.lower()
            label_set = {l.lower() for l in labels}
            best_tool = None
            best_hits = 0
            for t in reg.get("tools", []):
                if not t.get("url"):
                    continue
                hits = sum(2 for kw in t.get("keywords", []) if kw.lower() in title_low)
                if any(c.lower() in label_set for c in t.get("categories", [])):
                    hits += 1
                if hits > best_hits:
                    best_hits = hits
                    best_tool = t
            if not best_tool and reg.get("hub", {}).get("url") and (label_set & {"ekonomi", "otomobil", "yaşam"}):
                best_tool = {
                    "title": reg["hub"]["title"],
                    "short_desc": "Emekli maaşı, kıdem tazminatı, kredi taksiti, araç ÖTV ve net maaş hesaplamalarını ücretsiz yapın.",
                    "url": reg["hub"]["url"],
                }
            if best_tool and best_tool.get("url"):
                parts.append(
                    "<aside class='dw-tool-cta' style='margin:28px 0;padding:20px 22px;"
                    "border:1px solid #bfdbfe;background:linear-gradient(135deg,#eff6ff 0%,#f0f9ff 100%);"
                    "border-radius:14px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:14px;'>"
                    "<div style='flex:1;min-width:220px;'>"
                    "<div style='font-size:11.5px;font-weight:800;letter-spacing:0.04em;color:#2563eb;text-transform:uppercase;margin-bottom:4px;'>"
                    "Ücretsiz İnteraktif Araç</div>"
                    f"<div style='font-size:17px;font-weight:800;color:#0f172a;margin-bottom:4px;'>{_esc(best_tool['title'])}</div>"
                    f"<div style='font-size:13.5px;color:#475569;line-height:1.5;'>{_esc(best_tool.get('short_desc', ''))}</div>"
                    "</div>"
                    f"<a href='{_esc(best_tool['url'])}' style='display:inline-block;padding:11px 18px;border-radius:10px;"
                    "background:#2563eb;color:#ffffff;font-weight:800;font-size:13.5px;text-decoration:none;white-space:nowrap;'>"
                    "Hemen Hesapla &#8594;</a>"
                    "</aside>"
                )
        except Exception:
            pass

    # 7. Automatic Internal Links ("İlginizi Çekebilir")
    related = select_related_posts(title, labels, published_state or {}, max_links=3)
    if related:
        parts.append(
            "<aside class='dw-related' style='margin:28px 0;padding:18px 20px;"
            "border:1px solid #dbeafe;background:#eff6ff;border-radius:12px;'>"
            "<div style='font-weight:800;font-size:16px;color:#1e3a8a;margin-bottom:10px;'>"
            "İlginizi Çekebilir</div><ul style='margin:0;padding-left:20px;'>"
        )
        for rel in related:
            parts.append(
                f"<li style='margin-bottom:6px;'>"
                f"<a href='{_esc(rel['url'])}' style='color:#1d4ed8;text-decoration:none;font-weight:600;'>"
                f"{_esc(rel['title'])}</a></li>"
            )
        parts.append("</ul></aside>")

    # 8. Editorial transparency footer (E-E-A-T signal)
    parts.append(
        "<div class='dw-editorial-note' style='font-size:13px;color:#64748b;"
        "border-top:1px solid #e2e8f0;padding-top:14px;margin-top:28px;'>"
        f"<strong>Editör Notu:</strong> Bu içerik {_esc(site_name)} editör ekibi tarafından kamuya açık "
        "güncel veriler derlenerek özgün analiz formatında hazırlanmıştır. Resmi kurum duyuruları ve "
        "güncel gelişmeler doğrultusunda bilgiler güncellenebilir."
        "</div></div>"
    )

    # 9. Embedded JSON-LD (NewsArticle + FAQPage)
    graph: list[dict[str, Any]] = [
        {
            "@type": "NewsArticle",
            "headline": title[:110],
            "description": meta_desc[:220],
            "image": [cover_url],
            "datePublished": published_iso,
            "dateModified": published_iso,
            "inLanguage": "tr-TR",
            "articleSection": labels[0] if labels else "Gündem",
            "author": {
                "@type": "Organization",
                "name": author_name,
                "url": blog_url,
            },
            "publisher": {
                "@type": "Organization",
                "name": site_name,
                "url": blog_url,
            },
        }
    ]
    if faqs:
        graph.append({
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": item["question"].strip(),
                    "acceptedAnswer": {
                        "@type": "Answer",
                        "text": item["answer"].strip(),
                    },
                }
                for item in faqs
            ],
        })

    jsonld_obj = {"@context": "https://schema.org", "@graph": graph}
    jsonld_str = json.dumps(jsonld_obj, ensure_ascii=False).replace("</", "<\\/")
    parts.append(f"<script type='application/ld+json'>{jsonld_str}</script>")

    return "\n".join(parts)
