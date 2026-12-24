#!/usr/bin/env python3
"""Shared Turkish-aware text processing, slugify, HTML stripping, and n-gram helpers."""

from __future__ import annotations

import difflib
import html
import json
import re
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable

TR_LOWER_MAP = str.maketrans({
    "İ": "i",
    "I": "ı",
    "Ğ": "ğ",
    "Ü": "ü",
    "Ş": "ş",
    "Ö": "ö",
    "Ç": "ç",
})

TR_ASCII_MAP = str.maketrans({
    "ç": "c",
    "ğ": "g",
    "ı": "i",
    "i": "i",
    "ö": "o",
    "ş": "s",
    "ü": "u",
    "Ç": "c",
    "Ğ": "g",
    "İ": "i",
    "I": "i",
    "Ö": "o",
    "Ş": "s",
    "Ü": "u",
})

TR_STOPWORDS = {
    "ve", "veya", "ile", "icin", "için", "bir", "bu", "su", "şu", "o", "da", "de",
    "ki", "mi", "mu", "mı", "mü", "ne", "nasil", "nasıl", "neden", "kim", "nerede",
    "son", "dakika", "haber", "haberleri", "guncel", "güncel", "iste", "işte",
    "detaylar", "belli", "oldu", "aciklandi", "açıklandı", "yeni", "en", "cok", "çok",
    "daha", "gibi", "kadar", "olan", "olarak", "gore", "göre", "hakkinda", "hakkında",
    "her", "tum", "tüm", "ama", "fakat", "ancak", "hem", "ya", "ise", "var", "yok",
}


def tr_lower(text: str) -> str:
    """Lowercase text with Turkish dotted/dotless I handling."""
    return (text or "").translate(TR_LOWER_MAP).lower()


def slugify(text: str, max_len: int = 70) -> str:
    """Convert Turkish text to a clean URL/filename slug."""
    s = tr_lower(text).translate(TR_ASCII_MAP)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > max_len:
        s = s[:max_len].rsplit("-", 1)[0] or s[:max_len]
    return s or "yazi"


def tokenize(text: str, remove_stopwords: bool = True) -> list[str]:
    """Tokenize text into normalized lowercase words."""
    lowered = tr_lower(text)
    words = re.findall(r"[a-zçğıöşü0-9]{2,}", lowered)
    if remove_stopwords:
        return [w for w in words if w not in TR_STOPWORDS]
    return words


def ngrams(tokens: list[str], n: int = 5) -> set[tuple[str, ...]]:
    """Generate word n-grams for plagiarism / overlap verification."""
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def ngram_overlap_ratio(text_a: str, text_b: str, n: int = 5) -> float:
    """Compute overlap ratio of n-grams in text_a that appear in text_b."""
    tok_a = tokenize(text_a, remove_stopwords=False)
    tok_b = tokenize(text_b, remove_stopwords=False)
    ng_a = ngrams(tok_a, n=n)
    ng_b = ngrams(tok_b, n=n)
    if not ng_a or not ng_b:
        return 0.0
    return len(ng_a & ng_b) / min(len(ng_a), len(ng_b))


def title_similarity(title_a: str, title_b: str) -> float:
    """Combine token Jaccard similarity and SequenceMatcher ratio for dedup."""
    ta = set(tokenize(title_a, remove_stopwords=True))
    tb = set(tokenize(title_b, remove_stopwords=True))
    jaccard = (len(ta & tb) / len(ta | tb)) if (ta and tb) else 0.0
    seq = difflib.SequenceMatcher(None, tr_lower(title_a), tr_lower(title_b)).ratio()
    return max(jaccard, seq * 0.85)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag.lower() in {"p", "h1", "h2", "h3", "h4", "li", "tr", "br", "div"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self.parts.append(data)


def strip_html(raw_html: str) -> str:
    """Strip HTML tags, scripts, and styles to return readable plain text."""
    parser = _TextExtractor()
    parser.feed(raw_html or "")
    text = html.unescape("".join(parser.parts))
    return re.sub(r"\s+", " ", text).strip()


def count_words(text: str) -> int:
    """Count Turkish/Latin words in plain text."""
    return len(re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü0-9]+", text or ""))


def load_json(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: str | Path, data: dict[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    tmp.replace(p)


def find_blocked_terms(text: str, blocked_keywords: Iterable[str]) -> list[str]:
    """Return any AdSense-blocked terms found in text (word-boundary aware)."""
    haystack = tr_lower(text)
    hits: list[str] = []
    for kw in blocked_keywords:
        k = tr_lower(kw).strip()
        if not k:
            continue
        pattern = r"(?<![a-zçğıöşü0-9])" + re.escape(k) + r"(?![a-zçğıöşü0-9])"
        if re.search(pattern, haystack):
            hits.append(kw)
    return hits
