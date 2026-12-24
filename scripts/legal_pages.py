#!/usr/bin/env python3
"""Create AdSense, Google News/Discover, and KVKK-compliant legal static pages via Blogger API v3."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from blogger_client import BloggerClient
from text_utils import load_json, tr_lower


def build_legal_pages(config: dict[str, Any]) -> list[dict[str, str]]:
    site = config.get("site_name", "DipnotWeb")
    url = config.get("blog_url", "https://dipnotweb.blogspot.com")
    email = config.get("contact_email", "iletisim@dipnotweb.blogspot.com")

    return [
        {
            "title": "Hakkımızda ve Yayın İlkeleri",
            "content": f"""
<div style="font-family:system-ui,-apple-system,sans-serif;line-height:1.8;color:#1e293b;font-size:16px;">
  <p><strong>{site}</strong> ({url}), Türkiye ve dünya gündemindeki gelişmeleri; ekonomi, teknoloji, otomobil, eğitim, spor ve yaşam kategorilerinde hızlı, anlaşılır ve doğrulanmış bir bakış açısıyla okurlarına sunan bağımsız bir dijital yayın platformudur.</p>
  <h2>Yayın Politikamız ve Özgünlük İlkemiz</h2>
  <ul>
    <li><strong>Doğruluk ve Çoklu Kaynak:</strong> Yayınlanan her analiz ve gündem içeriği, kamuya açık resmi duyurular ve birden fazla güvenilir kaynak teyit edilerek hazırlanır.</li>
    <li><strong>%100 Özgün İçerik:</strong> Hiçbir basın bülteni veya haber sitesi kopyalanmaz; her başlık okurun sorusuna doğrudan yanıt veren özgün özet, bağlam ve sıkça sorulan sorular yapısıyla derlenir.</li>
    <li><strong>Şeffaflık ve Düzeltme Hakkı:</strong> Olgusal bir hata veya güncelleme ihtiyacı fark edildiğinde içerikler ivedilikle revize edilir.</li>
    <li><strong>Google Politikalarına Uyum:</strong> Tüm yayınlarımız Google Arama, Google Keşfet ve Google AdSense içerik standartlarına tam uyumludur.</li>
  </ul>
  <p>Görüş, öneri ve düzeltme talepleriniz için <a href="{url}/p/iletisim-ve-kunye.html">İletişim ve Künye</a> sayfamızdan bize ulaşabilirsiniz.</p>
</div>
""".strip(),
        },
        {
            "title": "Gizlilik Politikası",
            "content": f"""
<div style="font-family:system-ui,-apple-system,sans-serif;line-height:1.8;color:#1e293b;font-size:16px;">
  <p><strong>{site}</strong> olarak ziyaretçilerimizin gizliliğini korumak önceliğimizdir. Bu Gizlilik Politikası, <strong>{url}</strong> adresini ziyaret ettiğinizde hangi verilerin toplandığını ve nasıl işlendiğini açıklar.</p>
  <h2>Toplanan Bilgiler ve Günlük Dosyaları</h2>
  <p>Sitemiz, standart web sunucusu günlükleri kapsamında IP adresi, tarayıcı türü, erişim zamanı ve ziyaret edilen sayfalar gibi anonim istatistiksel verileri hizmet kalitesini artırmak ve güvenliği sağlamak amacıyla işleyebilir.</p>
  <h2>Google Analytics ve Google AdSense</h2>
  <p>Sitemizde trafik analizi için <strong>Google Analytics</strong> ve reklam gösterimi için <strong>Google AdSense</strong> kullanılmaktadır. Google ve üçüncü taraf reklam iş ortakları, kullanıcıların bu siteye veya internetteki diğer sitelere yaptıkları önceki ziyaretlere dayalı reklamlar sunmak için çerezler (DART çerezi dahil) kullanabilir.</p>
  <p>Kullanıcılar, <a href="https://adssettings.google.com/" rel="noopener noreferrer" target="_blank">Google Reklam Ayarları</a> sayfasını ziyaret ederek kişiselleştirilmiş reklamları devre dışı bırakabilirler.</p>
  <h2>6698 Sayılı KVKK Kapsamında Haklarınız</h2>
  <p>Kişisel verilerinizle ilgili her türlü bilgi, düzeltme veya silme talebinizi <strong>{email}</strong> adresine iletebilirsiniz.</p>
</div>
""".strip(),
        },
        {
            "title": "Çerez Politikası",
            "content": f"""
<div style="font-family:system-ui,-apple-system,sans-serif;line-height:1.8;color:#1e293b;font-size:16px;">
  <p><strong>{site}</strong> ({url}), kullanıcı deneyimini iyileştirmek, site performansını ölçmek ve ilgi alanlarına uygun reklamlar sunmak amacıyla çerezler (cookies) kullanmaktadır.</p>
  <h2>Kullanılan Çerez Türleri</h2>
  <ul>
    <li><strong>Zorunlu Çerezler:</strong> Sitenin temel navigasyon ve güvenlik işlevlerinin çalışması için gereklidir.</li>
    <li><strong>Analitik Çerezler:</strong> Google Analytics aracılığıyla ziyaretçi sayısını, okunma sürelerini ve en çok ilgi gören konuları anonim olarak ölçer.</li>
    <li><strong>Reklam Çerezleri:</strong> Google AdSense tarafından reklam gösterim sıklığını yönetmek ve alakalı reklamlar sunmak için kullanılır.</li>
  </ul>
  <h2>Çerezleri Nasıl Yönetebilirsiniz?</h2>
  <p>Tarayıcınızın ayarlar menüsünden çerezleri dilediğiniz zaman silebilir veya engelleyebilirsiniz. Çerezlerin engellenmesi halinde sitenin bazı bölümleri beklenen performansta çalışmayabilir.</p>
</div>
""".strip(),
        },
        {
            "title": "Kullanım Şartları ve Telif Hakkı",
            "content": f"""
<div style="font-family:system-ui,-apple-system,sans-serif;line-height:1.8;color:#1e293b;font-size:16px;">
  <p><strong>{url}</strong> web sitesini kullanarak aşağıdaki kullanım şartlarını kabul etmiş sayılırsınız.</p>
  <h2>İçerik ve Sorumluluk Reddi</h2>
  <p>{site} üzerinde yayınlanan ekonomi, finans, teknoloji ve gündem analizleri yalnızca <strong>genel bilgilendirme amaçlıdır</strong>. Hiçbir içerik yatırım, hukuki veya tıbbi danışmanlık niteliği taşımaz.</p>
  <h2>Fikri Mülkiyet ve Telif Hakları (DMCA / 5846)</h2>
  <p>Sitede yer alan tüm özgün metinler, derlemeler ve özel üretilmiş görseller {site} yayınına aittir; aktif kaynak linki verilmeden izinsiz kopyalanamaz. Telif hakkı ihlali veya düzeltme bildirimi için <strong>{email}</strong> adresine resmi başvuru yapıldığında içerik 24 saat içinde incelenir.</p>
</div>
""".strip(),
        },
        {
            "title": "İletişim ve Künye",
            "content": f"""
<div style="font-family:system-ui,-apple-system,sans-serif;line-height:1.8;color:#1e293b;font-size:16px;">
  <p><strong>{site}</strong> ile ilgili her türlü görüş, iş birliği, reklam, düzeltme ve telif bildirimleriniz için aşağıdaki kanallardan bizimle iletişime geçebilirsiniz.</p>
  <h2>Yayın Künyesi</h2>
  <ul>
    <li><strong>Yayın Adı:</strong> {site}</li>
    <li><strong>Web Adresi:</strong> {url}</li>
    <li><strong>Yayın Türü:</strong> Bağımsız Güncel Gündem, Ekonomi ve Teknoloji Yayını</li>
    <li><strong>Editör Ekibi:</strong> {site} Editör Ekibi</li>
    <li><strong>E-posta:</strong> {email}</li>
  </ul>
  <p>Mesajlarınıza en geç 48 iş saati içinde yanıt verilmektedir.</p>
</div>
""".strip(),
        },
    ]


def ensure_legal_pages(config: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    pages = build_legal_pages(config)
    if dry_run:
        return {"status": "dry_run", "pages_to_create": [p["title"] for p in pages]}

    client = BloggerClient()
    blog_id = str(config["blog_id"])
    existing = client.list_pages(blog_id)
    existing_titles = {tr_lower(p.get("title", "")) for p in existing}

    created: list[dict[str, str]] = []
    skipped: list[str] = []

    for page in pages:
        if tr_lower(page["title"]) in existing_titles:
            skipped.append(page["title"])
            continue
        res = client.create_page(blog_id, page["title"], page["content"], is_draft=False)
        created.append({"title": res.get("title", page["title"]), "url": res.get("url", "")})

    return {"status": "ok", "created": created, "skipped": skipped}


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb yasal ve AdSense sayfaları oluşturucu")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config = load_json(args.config)
    result = ensure_legal_pages(config, dry_run=args.dry_run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
