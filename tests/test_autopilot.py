#!/usr/bin/env python3
"""Unit tests for DipnotWeb Blogger Autopilot pipeline."""

from __future__ import annotations

import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from article_builder import build_article_html
from image_pipeline import optimize_to_webp
from legal_pages import build_legal_pages
from publish_post import publish_article
from quality_gate import validate_article
from text_utils import load_json, slugify, tr_lower


def _make_valid_article() -> dict:
    # ~900 Turkish words of original placeholder prose across 4 sections
    para_a = (
        "Türkiye ekonomisinde yıl sonu yaklaşırken merkez bankasının politika kararları, "
        "enflasyon beklentileri ve hanehalkı bütçe planlamaları yeniden gündemin üst sıralarına taşındı. "
        "Uzmanlar, özellikle temel tüketim kalemlerindeki fiyat istikrarının sağlanmasının hem üretim "
        "maliyetleri hem de perakende sektörü açısından belirleyici olacağını vurguluyor. "
        "Son çeyrekte açıklanan sanayi üretimi ve istihdam verileri, iç talepte dengelenme sinyallerini "
        "güçlendirirken ihracat odaklı sektörlerde rekabetçilik arayışları hız kazandı."
    )
    para_b = (
        "Dijital ödeme sistemlerinin yaygınlaşması ve finansal okuryazarlığın artmasıyla birlikte "
        "bireysel tasarruf sahipleri farklı yatırım araçlarını daha yakından karşılaştırmaya başladı. "
        "Mevduat faizleri, yatırım fonları ve uzun vadeli bireysel emeklilik planları arasındaki getiri "
        "farkları, aylık bütçe yönetiminde karar alma süreçlerini doğrudan şekillendiriyor. "
        "Piyasa analistleri, tek bir enstrümana bağlı kalmak yerine dengeli dağılım yapılmasının "
        "dalgalanma dönemlerinde riski azalttığını ifade ediyor."
    )
    para_c = (
        "Kamu kurumları tarafından duyurulan yeni düzenlemeler ve vergi takvimi güncellemeleri de "
        "küçük ve orta ölçekli işletmelerin nakit akışı planlarını etkiliyor. "
        "Özellikle e-ticaret ve lojistik alanında faaliyet gösteren girişimler, yeni yılda maliyet "
        "optimizasyonu sağlamak adına otomasyon yazılımlarına ve enerji verimliliği çözümlerine yöneliyor. "
        "Sektör temsilcileri, şeffaf fiyatlama politikalarının tüketici güvenini pekiştirdiğini belirtiyor."
    )
    para_d = (
        "Önümüzdeki aylarda küresel merkez bankalarının faiz patikası ve enerji piyasalarındaki seyir, "
        "Türkiye'nin dış ticaret dengesi üzerinde önemli bir referans noktası oluşturacak. "
        "Vatandaşların güncel duyuruları resmi kaynaklardan takip etmesi ve harcama takvimlerini "
        "gelir artış dönemlerine göre güncellemesi, finansal dayanıklılık açısından kritik görülüyor."
    )

    return {
        "title": "2027 Öncesi Ekonomi ve Bütçe Planlamasında Dikkat Çeken Yeni Eğilimler",
        "meta_description": "Yıl sonu ekonomik göstergeleri, tasarruf alışkanlıkları ve işletmeler için maliyet planlama rehberi.",
        "cover_image_url": "https://cdn.jsdelivr.net/gh/axenvoir/dipnotweb-media@main/images/2026/12/sample.webp",
        "cover_image_alt": "Türkiye ekonomisi ve finansal planlama analizini temsil eden özgün kapak görseli",
        "cover_image_caption": "DipnotWeb Ekonomi Analiz Masası",
        "labels": ["Ekonomi", "Gündem"],
        "intro_paragraphs": [para_a, para_b],
        "highlights": [
            "İç talepte dengelenme ve ihracat odaklı büyüme sinyalleri öne çıkıyor.",
            "Tasarruf sahipleri dengeli portföy ve fon dağılımına yöneliyor.",
            "KOBİ'lerde dijital otomasyon ve maliyet yönetimi öncelik kazandı.",
        ],
        "sections": [
            {"heading": "Güncel Ekonomik Göstergeler Ne Söylüyor?", "paragraphs": [para_a, para_c, para_b]},
            {"heading": "Bireysel Tasarruf ve Aile Bütçesinde Yeni Dönem", "paragraphs": [para_b, para_d, para_a]},
            {"heading": "İşletmeler ve KOBİ'ler İçin Maliyet Yönetimi", "paragraphs": [para_c, para_a, para_d]},
            {"heading": "Önümüzdeki Aylar İçin Beklentiler ve Öneriler", "paragraphs": [para_d, para_b, para_c]},
        ],
        "summary_table": {
            "title": "Temel Başlıklar ve Özet Değerlendirme",
            "headers": ["Alan", "Mevcut Eğilim", "Beklenen Etki"],
            "rows": [
                ["Hanehalkı Bütçesi", "Dengeli harcama ve planlama", "Tasarruf oranında artış"],
                ["KOBİ Operasyonları", "Dijitalleşme ve verimlilik", "Birim maliyette iyileşme"],
            ],
        },
        "faq": [
            {
                "question": "Yıl sonu bütçe planlamasında nelere dikkat edilmeli?",
                "answer": "Sabit giderlerin netleştirilmesi, acil durum fonu ayrılması ve borç vadelerinin gelir akışına uyarlanması önerilir.",
            },
            {
                "question": "Yeni düzenlemeler küçük işletmeleri nasıl etkiliyor?",
                "answer": "Dijital faturalandırma ve süreç otomasyonu kullanan işletmeler maliyet artışlarını daha kolay yönetebiliyor.",
            },
            {
                "question": "Resmi ekonomi verileri nereden takip edilmeli?",
                "answer": "TÜİK, TCMB ve Hazine ve Maliye Bakanlığı resmi duyuru kanalları birincil kaynak olarak kullanılmalıdır.",
            },
        ],
        "source_snippets": [
            "Bu tamamen farklı bir harici haber kaynağı cümlesidir ve makale ile kopya ilişkisi yoktur."
        ],
    }


class TestDipnotWebAutopilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = load_json(ROOT_DIR / "config" / "blog_config.json")
        cls.state = {
            "posts": [
                {
                    "post_id": "100",
                    "title": "Merkez Bankası Faiz Kararı Sonrası Mevduat Oranları",
                    "url": "https://dipnotweb.blogspot.com/2026/12/merkez-bankasi-faiz.html",
                    "labels": ["Ekonomi"],
                    "keywords": ["merkez", "bankasi", "faiz", "ekonomi"],
                    "is_draft": False,
                    "is_legacy": False,
                }
            ]
        }

    def test_turkish_slugify_and_lower(self) -> None:
        self.assertEqual(tr_lower("İSTANBUL ŞEHİR IŞIKLARI"), "istanbul şehir ışıkları")
        self.assertEqual(slugify("İstanbul'da Şok Değişiklik: Öğrenciler İçin Yeni Karar!"), "istanbul-da-sok-degisiklik-ogrenciler-icin-yeni-karar")

    def test_theme_xml_is_valid(self) -> None:
        theme_path = ROOT_DIR / "theme" / "dipnotweb-pro-theme.xml"
        tree = ET.parse(theme_path)
        root = tree.getroot()
        self.assertTrue(root.tag.endswith("html"))
        raw = theme_path.read_text(encoding="utf-8")
        self.assertIn("max-image-preview:large", raw)
        self.assertIn("G-3ZGMGM6DV6", raw)

    def test_valid_article_passes_quality_gate_with_internal_links(self) -> None:
        art = _make_valid_article()
        html = build_article_html(art, self.config, published_state=self.state)
        self.assertIn("İlginizi Çekebilir", html)
        self.assertIn("merkez-bankasi-faiz.html", html)
        self.assertIn("application/ld+json", html)

        report = validate_article(
            title=art["title"],
            html_content=html,
            labels=art["labels"],
            config=self.config,
            published_state=self.state,
            source_snippets=art["source_snippets"],
            check_remote_image=False,
        )
        self.assertTrue(report["passed"], msg=f"Errors: {report['errors']}")
        self.assertGreaterEqual(report["score"], 95)

    def test_adsense_blocked_content_is_rejected(self) -> None:
        art = _make_valid_article()
        art["title"] = "Süper Lig Maçını Şifresiz Canlı İzle ve Bahis Oranları Rehberi"
        html = build_article_html(art, self.config, published_state=self.state)
        report = validate_article(
            title=art["title"],
            html_content=html,
            labels=art["labels"],
            config=self.config,
            published_state=self.state,
        )
        self.assertFalse(report["passed"])
        self.assertTrue(any("AdSense" in e for e in report["errors"]))

    def test_plagiarism_ngram_overlap_is_rejected(self) -> None:
        art = _make_valid_article()
        html = build_article_html(art, self.config, published_state=self.state)
        # Feed an exact paragraph from the article as a source snippet -> must fail
        copied_snippet = art["intro_paragraphs"][0]
        report = validate_article(
            title=art["title"],
            html_content=html,
            labels=art["labels"],
            config=self.config,
            published_state=self.state,
            source_snippets=[copied_snippet],
        )
        self.assertFalse(report["passed"])
        self.assertTrue(any("5-gram" in e for e in report["errors"]))

    def test_duplicate_title_is_rejected(self) -> None:
        art = _make_valid_article()
        art["title"] = "Merkez Bankası Faiz Kararı Sonrası Mevduat Oranları Güncellendi"
        html = build_article_html(art, self.config, published_state=self.state)
        report = validate_article(
            title=art["title"],
            html_content=html,
            labels=art["labels"],
            config=self.config,
            published_state=self.state,
        )
        self.assertFalse(report["passed"])
        self.assertTrue(any("benzerlik" in e for e in report["errors"]))

    def test_webp_image_optimization_1200x675(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "raw.png"
            dst = Path(tmp) / "out.webp"
            Image.new("RGB", (1600, 1000), color=(37, 99, 235)).save(src, "PNG")
            meta = optimize_to_webp(src, dst, max_kb=140)
            self.assertEqual(meta["width"], 1200)
            self.assertEqual(meta["height"], 675)
            self.assertLessEqual(meta["size_kb"], 140)
            with Image.open(dst) as check_img:
                self.assertEqual(check_img.size, (1200, 675))

    def test_dry_run_publish_pipeline(self) -> None:
        art = _make_valid_article()
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "published.json"
            res = publish_article(
                article=art,
                config=self.config,
                state_path=state_path,
                is_draft=True,
                dry_run=True,
                check_remote_image=False,
                git_sync=False,
            )
            self.assertEqual(res["status"], "dry_run_passed")
            self.assertTrue(res["quality_report"]["passed"])

    def test_legal_pages_templates(self) -> None:
        pages = build_legal_pages(self.config)
        self.assertEqual(len(pages), 5)
        titles = [p["title"] for p in pages]
        self.assertIn("Gizlilik Politikası", titles)
        self.assertIn("Hakkımızda ve Yayın İlkeleri", titles)


if __name__ == "__main__":
    unittest.main()
