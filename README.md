# DipnotWeb Blogger Autopilot

**DipnotWeb** (`https://dipnotweb.blogspot.com`) için geliştirilmiş; Türkiye gündemini canlı takip eden, %100 özgün makale ve telifsiz `1200x675` WebP kapak görseli üreten, Google AdSense ve Google Keşfet (Discover) standartlarına uyumlu tam otomatik yayın sistemi.

## Bileşenler

- `config/blog_config.json` — Blog ID (`7174697905746528602`), kategori taksonomisi, yüksek TBM ağırlıkları, AdSense güvenlik filtresi ve kalite eşikleri.
- `scripts/fetch_trends.py` — Google Trends TR + Google News TR RSS tarayıcı, skorlayıcı, AdSense filtresi ve tekrar engelleyici.
- `scripts/article_builder.py` — SEO, Google Discover, dahili link ("İlginizi Çekebilir"), SSS ve `NewsArticle` + `FAQPage` JSON-LD oluşturucu.
- `scripts/quality_gate.py` — 5-gram özgünlük denetimi, kelime sayısı, HTML/JSON-LD, görsel ve AdSense politika kapısı.
- `scripts/image_pipeline.py` — `1200x675` WebP görsel optimizasyonu ve `axenvoir/dipnotweb-media` + jsDelivr HTTPS CDN yükleyici.
- `scripts/blogger_client.py` — Saf Python Google Blogger API v3 (OAuth 2.0) istemcisi.
- `scripts/publish_post.py` — Uçtan uca doğrulama, yayınlama ve `state/published.json` GitHub senkronizasyonu.
- `scripts/legal_pages.py` — 5 zorunlu AdSense/KVKK yasal sayfasını Blogger API ile otomatik oluşturucu.
- `theme/dipnotweb-pro-theme.xml` — GA4 (`G-3ZGMGM6DV6`), `max-image-preview:large` ve CLS-güvenli AdSense yuvalı Blogger XML teması.
- `docs/SETUP_GUIDE.md` — Tek seferlik OAuth 2.0, tema, `robots.txt` ve `ads.txt` rehberi.

## Test Komutları

```bash
python3 -m unittest discover -s tests -v
python3 scripts/fetch_trends.py --dry-run --limit 5
python3 scripts/oauth_helper.py --verify
```
