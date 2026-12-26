#!/usr/bin/env python3
"""Create and sync high-RPM interactive Turkish calculator pages on Blogger (Programmatic SEO)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from blogger_client import BloggerClient
from text_utils import load_json, save_json, tr_lower

TOOLS_STYLE = """
<style>
.dw-tool-box{background:var(--surface,#ffffff);border:1px solid var(--border,#e2e8f0);border-radius:16px;padding:24px;margin:0 0 28px 0;box-shadow:0 6px 24px rgba(15,23,42,0.06)}
.dw-tool-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-bottom:18px}
.dw-tool-field{display:flex;flex-direction:column;gap:6px}
.dw-tool-field label{font-size:13.5px;font-weight:700;color:var(--text,#0f172a)}
.dw-tool-field input,.dw-tool-field select{width:100%;padding:11px 13px;border-radius:10px;border:1px solid var(--border,#cbd5e1);background:var(--surface-alt,#f8fafc);color:var(--text,#0f172a);font-size:15px;font-weight:600;outline:none}
.dw-tool-field input:focus,.dw-tool-field select:focus{border-color:var(--accent,#2563eb);box-shadow:0 0 0 3px rgba(37,99,235,0.14)}
.dw-tool-btn{width:100%;padding:13px 20px;border:none;border-radius:12px;background:linear-gradient(135deg,#2563eb 0%,#0ea5e9 100%);color:#ffffff;font-size:15.5px;font-weight:800;cursor:pointer;transition:transform 0.12s ease,opacity 0.15s ease}
.dw-tool-btn:hover{opacity:0.95;transform:translateY(-1px)}
.dw-tool-results{margin-top:20px;padding:18px;border-radius:12px;background:var(--surface-alt,#f1f5f9);border:1px solid var(--border,#e2e8f0)}
.dw-res-main{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px;padding-bottom:12px;margin-bottom:12px;border-bottom:1px solid var(--border,#cbd5e1)}
.dw-res-label{font-size:14px;font-weight:700;color:var(--text-muted,#475569)}
.dw-res-val{font-size:26px;font-weight:800;color:var(--accent,#2563eb)}
.dw-res-rows{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.dw-res-item{background:var(--surface,#ffffff);border:1px solid var(--border,#e2e8f0);border-radius:10px;padding:10px 12px}
.dw-res-item span{display:block;font-size:12px;color:var(--text-muted,#64748b);margin-bottom:2px}
.dw-res-item strong{font-size:15px;color:var(--text,#0f172a)}
.dw-tool-presets{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
.dw-preset-btn{padding:6px 12px;border-radius:999px;border:1px solid var(--border,#cbd5e1);background:var(--surface-alt,#f8fafc);color:var(--text-secondary,#334155);font-size:12.5px;font-weight:700;cursor:pointer}
.dw-preset-btn:hover{border-color:var(--accent,#2563eb);color:var(--accent,#2563eb)}
.dw-tool-note{font-size:12.5px;color:var(--text-muted,#64748b);margin-top:12px;line-height:1.55}
.dw-hub-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px;margin:20px 0 28px}
.dw-hub-card{display:flex;flex-direction:column;justify-content:space-between;padding:20px;border-radius:14px;background:var(--surface,#ffffff);border:1px solid var(--border,#e2e8f0);box-shadow:0 4px 16px rgba(15,23,42,0.05);text-decoration:none!important;transition:transform 0.16s ease,border-color 0.16s ease}
.dw-hub-card:hover{transform:translateY(-2px);border-color:var(--accent,#2563eb)}
.dw-hub-badge{display:inline-block;align-self:flex-start;padding:4px 10px;border-radius:999px;background:var(--accent-soft,#eff6ff);color:var(--accent,#2563eb);font-size:11.5px;font-weight:800;margin-bottom:10px}
.dw-hub-card h3{margin:0 0 8px;font-size:18px;color:var(--text,#0f172a)}
.dw-hub-card p{margin:0 0 14px;font-size:14px;color:var(--text-muted,#64748b);line-height:1.55}
.dw-hub-cta{font-size:13.5px;font-weight:800;color:var(--accent,#2563eb)}
@media(max-width:640px){.dw-tool-grid,.dw-res-rows,.dw-hub-grid{grid-template-columns:1fr}.dw-tool-box{padding:16px}.dw-res-val{font-size:22px}}
</style>
""".strip()


def _jsonld_script(name: str, description: str, url: str, faqs: list[tuple[str, str]]) -> str:
    graph: list[dict[str, Any]] = [
        {
            "@type": "WebApplication",
            "name": name,
            "description": description,
            "url": url,
            "applicationCategory": "FinanceApplication",
            "operatingSystem": "All",
            "inLanguage": "tr-TR",
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "TRY"},
        }
    ]
    if faqs:
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a},
                    }
                    for q, a in faqs
                ],
            }
        )
    raw = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
    return f"<script type='application/ld+json'>{raw}</script>"


def _faq_html(faqs: list[tuple[str, str]]) -> str:
    blocks = [
        "<section class='dw-faq' style='margin:28px 0 20px;padding:20px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;'>",
        "<h2 style='font-size:20px;font-weight:800;margin:0 0 14px;'>Sıkça Sorulan Sorular</h2>",
    ]
    for q, a in faqs:
        blocks.append(
            f"<div style='margin-bottom:12px;'><h3 style='font-size:16px;font-weight:700;margin:0 0 4px;'>{q}</h3>"
            f"<p style='margin:0;color:#334155;'>{a}</p></div>"
        )
    blocks.append("</section>")
    return "\n".join(blocks)


def _assemble_tool(body_html: str, js_code: str, faqs: list[tuple[str, str]], name: str, desc: str, blog_url: str) -> str:
    return "\n".join(
        [
            TOOLS_STYLE,
            "<div class='dw-article'>",
            body_html.strip(),
            _faq_html(faqs),
            "</div>",
            "<script>\n//<![CDATA[\n" + js_code.strip() + "\n//]]>\n</script>",
            _jsonld_script(name, desc, blog_url, faqs),
        ]
    )


def build_tool_pages(config: dict[str, Any]) -> list[dict[str, Any]]:
    blog_url = config.get("blog_url", "https://dipnotweb.blogspot.com").rstrip("/")

    # 1. Emekli Maaşı & Zam Hesaplama
    emekli_faqs = [
        (
            "SSK ve Bağ-Kur emekli zammı nasıl hesaplanır?",
            "SSK ve Bağ-Kur emekli aylıkları, Ocak ve Temmuz dönemlerinde geriye dönük 6 aylık TÜFE (enflasyon) oranı esas alınarak kök maaşa uygulanır ve ardından %4 ek ödeme eklenir.",
        ),
        (
            "Kök maaş ile en düşük emekli aylığı farkı nedir?",
            "Zam oranı doğrudan kök maaşa uygulanır. Zamlı kök maaş + %4 ek ödeme toplamı yasal en düşük emekli aylığının altında kalırsa aradaki fark Hazine desteğiyle taban aylığa tamamlanır.",
        ),
    ]
    emekli_body = """
<p>Güncel kök maaşınızı, tahmini zam oranını ve taban aylık tutarını girerek yeni dönemde elinize geçecek <strong>tahmini net emekli maaşınızı</strong> saniyeler içinde hesaplayın.</p>
<div class="dw-tool-box">
  <div class="dw-tool-presets">
    <button class="dw-preset-btn" type="button" onclick="dwSetEmekliRate(12)">%12 Zam</button>
    <button class="dw-preset-btn" type="button" onclick="dwSetEmekliRate(15.75)">%15,75 Zam</button>
    <button class="dw-preset-btn" type="button" onclick="dwSetEmekliRate(20)">%20 Zam</button>
    <button class="dw-preset-btn" type="button" onclick="dwSetEmekliRate(25)">%25 Zam</button>
  </div>
  <div class="dw-tool-grid">
    <div class="dw-tool-field">
      <label for="emKok">Mevcut Kök Maaş (TL)</label>
      <input id="emKok" type="number" min="1000" step="100" value="18500"/>
    </div>
    <div class="dw-tool-field">
      <label for="emRate">Zam / Enflasyon Oranı (%)</label>
      <input id="emRate" type="number" min="0" max="200" step="0.1" value="15.75"/>
    </div>
    <div class="dw-tool-field">
      <label for="emEk">Ek Ödeme Oranı (%)</label>
      <select id="emEk">
        <option value="4" selected="selected">%4 (Standart)</option>
        <option value="5">%5 (Düşük Aylık)</option>
      </select>
    </div>
    <div class="dw-tool-field">
      <label for="emTaban">En Düşük Emekli Aylığı Tabanı (TL)</label>
      <input id="emTaban" type="number" min="0" step="100" value="16500"/>
    </div>
  </div>
  <button class="dw-tool-btn" type="button" onclick="dwCalcEmekli()">Yeni Emekli Maaşını Hesapla</button>
  <div class="dw-tool-results" id="emRes">
    <div class="dw-res-main">
      <span class="dw-res-label">Elinize Geçecek Tahmini Aylık</span>
      <span class="dw-res-val" id="emOutNet">—</span>
    </div>
    <div class="dw-res-rows">
      <div class="dw-res-item"><span>Zamlı Kök Maaş</span><strong id="emOutKok">—</strong></div>
      <div class="dw-res-item"><span>Ek Ödeme Tutarı</span><strong id="emOutEk">—</strong></div>
      <div class="dw-res-item"><span>Aylık Net Artış</span><strong id="emOutArtis">—</strong></div>
      <div class="dw-res-item"><span>Taban Aylık Desteği</span><strong id="emOutDestek">—</strong></div>
    </div>
  </div>
  <p class="dw-tool-note">Not: Bu hesaplama aracı bilgilendirme amaçlıdır. Kesin emekli aylığı tutarı SGK e-Devlet dökümü ve Resmi Gazete kararlarına göre belirlenir.</p>
</div>
<h2>Emekli Maaşı Zam Hesaplaması Nasıl Yapılır?</h2>
<p>Türkiye'de SSK (4A) ve Bağ-Kur (4B) emeklilerinin aylıkları her yıl Ocak ve Temmuz aylarında TÜİK tarafından açıklanan 6 aylık enflasyon oranına göre güncellenir. Memur emeklilerinde (4C) ise toplu sözleşme zammına ek olarak enflasyon farkı uygulanır. Kök maaşınız zamlandıktan sonra %4 veya %5 ek ödeme eklenir ve toplam tutar yasal taban aylığın altındaysa taban aylığa tamamlanır.</p>
"""
    emekli_js = """
function dwFmtTR(n){return new Intl.NumberFormat('tr-TR',{style:'currency',currency:'TRY',maximumFractionDigits:2}).format(n||0);}
function dwSetEmekliRate(r){document.getElementById('emRate').value=r;dwCalcEmekli();}
function dwCalcEmekli(){
  var kok=parseFloat(document.getElementById('emKok').value)||0;
  var rate=parseFloat(document.getElementById('emRate').value)||0;
  var ekPct=parseFloat(document.getElementById('emEk').value)||4;
  var taban=parseFloat(document.getElementById('emTaban').value)||0;
  var eskiToplam=Math.max(kok*(1+ekPct/100),taban);
  var zamliKok=kok*(1+rate/100);
  var ekTutar=zamliKok*(ekPct/100);
  var hamToplam=zamliKok+ekTutar;
  var destek=hamToplam<taban?(taban-hamToplam):0;
  var net=hamToplam+destek;
  document.getElementById('emOutNet').textContent=dwFmtTR(net);
  document.getElementById('emOutKok').textContent=dwFmtTR(zamliKok);
  document.getElementById('emOutEk').textContent=dwFmtTR(ekTutar);
  document.getElementById('emOutArtis').textContent='+'+dwFmtTR(Math.max(0,net-eskiToplam));
  document.getElementById('emOutDestek').textContent=dwFmtTR(destek);
}
dwCalcEmekli();
"""
    emekli_html = _assemble_tool(
        emekli_body,
        emekli_js,
        emekli_faqs,
        "Emekli Maaşı ve Zam Hesaplama Aracı",
        "SSK, Bağ-Kur ve memur emeklileri için güncel kök maaş, ek ödeme ve zam oranı hesaplama aracı.",
        blog_url,
    )

    # 2. Kıdem ve İhbar Tazminatı Hesaplama
    kidem_faqs = [
        (
            "Kıdem tazminatından hangi vergiler kesilir?",
            "Kıdem tazminatından gelir vergisi veya SGK primi kesilmez; yalnızca binde 7,59 (%0,759) oranında damga vergisi kesintisi yapılır.",
        ),
        (
            "Kıdem tazminatı tavanı nasıl uygulanır?",
            "Brüt ücretiniz devlet tarafından her 6 ayda bir belirlenen kıdem tazminatı tavanını aşıyorsa, her tam çalışma yılı için hesaplama tavan tutar üzerinden yapılır.",
        ),
    ]
    kidem_body = """
<p>Son brüt maaşınızı ve toplam çalışma sürenizi girerek damga vergisi düşülmüş <strong>net kıdem tazminatı</strong> ve yasal <strong>ihbar süresi / tazminatı</strong> tutarınızı anında hesaplayın.</p>
<div class="dw-tool-box">
  <div class="dw-tool-grid">
    <div class="dw-tool-field">
      <label for="kdBrut">Son Brüt Maaş (TL)</label>
      <input id="kdBrut" type="number" min="1000" step="500" value="45000"/>
    </div>
    <div class="dw-tool-field">
      <label for="kdTavan">Kıdem Tazminatı Tavanı (TL)</label>
      <input id="kdTavan" type="number" min="1000" step="500" value="53919.68"/>
    </div>
    <div class="dw-tool-field">
      <label for="kdYil">Çalışma Süresi (Yıl)</label>
      <input id="kdYil" type="number" min="0" max="50" step="1" value="5"/>
    </div>
    <div class="dw-tool-field">
      <label for="kdAy">Ek Çalışma Süresi (Ay)</label>
      <input id="kdAy" type="number" min="0" max="11" step="1" value="6"/>
    </div>
  </div>
  <button class="dw-tool-btn" type="button" onclick="dwCalcKidem()">Kıdem ve İhbar Tazminatını Hesapla</button>
  <div class="dw-tool-results">
    <div class="dw-res-main">
      <span class="dw-res-label">Net Kıdem Tazminatı</span>
      <span class="dw-res-val" id="kdOutNet">—</span>
    </div>
    <div class="dw-res-rows">
      <div class="dw-res-item"><span>Brüt Kıdem Tazminatı</span><strong id="kdOutBrut">—</strong></div>
      <div class="dw-res-item"><span>Damga Vergisi (%0,759)</span><strong id="kdOutDamga">—</strong></div>
      <div class="dw-res-item"><span>Yasal İhbar Süresi</span><strong id="kdOutIhSure">—</strong></div>
      <div class="dw-res-item"><span>Tahmini Brüt İhbar Tazminatı</span><strong id="kdOutIhBrut">—</strong></div>
    </div>
  </div>
  <p class="dw-tool-note">Not: Kıdem tazminatı hakkı en az 1 tam yıl çalışma şartına bağlıdır. Hesaplama genel bilgilendirme amaçlıdır.</p>
</div>
<h2>Kıdem ve İhbar Tazminatı Hesaplama Mantığı</h2>
<p>4857 sayılı İş Kanunu kapsamında aynı işverene bağlı olarak en az 1 yıl çalışan işçiler, haklı fesih veya işveren feshi gibi yasal durumlarda her tam yıl için 30 günlük brüt ücret tutarında kıdem tazminatına hak kazanır. İhbar süresi ise çalışma süresine göre 2, 4, 6 veya 8 hafta olarak uygulanır.</p>
"""
    kidem_js = """
function dwFmtTR(n){return new Intl.NumberFormat('tr-TR',{style:'currency',currency:'TRY',maximumFractionDigits:2}).format(n||0);}
function dwCalcKidem(){
  var brut=parseFloat(document.getElementById('kdBrut').value)||0;
  var tavan=parseFloat(document.getElementById('kdTavan').value)||brut;
  var yil=parseFloat(document.getElementById('kdYil').value)||0;
  var ay=parseFloat(document.getElementById('kdAy').value)||0;
  var toplamYil=yil+(ay/12);
  var esas=Math.min(brut,tavan);
  var brutKidem=toplamYil>=1?(esas*toplamYil):0;
  var damga=brutKidem*0.00759;
  var netKidem=brutKidem-damga;
  var toplamAy=yil*12+ay;
  var hafta=toplamAy<6?2:(toplamAy<18?4:(toplamAy<36?6:8));
  var ihbarBrut=(brut/30)*(hafta*7);
  document.getElementById('kdOutNet').textContent=dwFmtTR(netKidem);
  document.getElementById('kdOutBrut').textContent=dwFmtTR(brutKidem);
  document.getElementById('kdOutDamga').textContent=dwFmtTR(damga);
  document.getElementById('kdOutIhSure').textContent=hafta+' Hafta ('+(hafta*7)+' Gün)';
  document.getElementById('kdOutIhBrut').textContent=dwFmtTR(ihbarBrut);
}
dwCalcKidem();
"""
    kidem_html = _assemble_tool(
        kidem_body,
        kidem_js,
        kidem_faqs,
        "Kıdem ve İhbar Tazminatı Hesaplama Aracı",
        "Brüt maaş, çalışma süresi ve kıdem tavanına göre net kıdem ve ihbar tazminatı hesaplama aracı.",
        blog_url,
    )

    # 3. Kredi Taksit ve Faiz Maliyeti Hesaplama
    kredi_faqs = [
        (
            "İhtiyaç, taşıt ve konut kredisinde KKDF ve BSMV oranları nedir?",
            "İhtiyaç ve taşıt kredilerinde faiz tutarı üzerinden %15 KKDF ve %15 BSMV vergisi alınır. Konut kredileri ise KKDF ve BSMV'den muaftır (%0).",
        ),
        (
            "Aylık faiz oranı efektif taksiti nasıl etkiler?",
            "Vergili kredilerde aylık nominal faiz oranı 1,30 çarpanı ile efektif faize dönüşür ve eşit taksitli (annüite) formülle aylık ödeme hesaplanır.",
        ),
    ]
    kredi_body = """
<p>İhtiyaç, taşıt veya konut kredisi için tutar, vade ve aylık faiz oranını girerek <strong>KKDF ve BSMV dahil gerçek aylık taksit</strong> ve toplam geri ödeme tutarını hesaplayın.</p>
<div class="dw-tool-box">
  <div class="dw-tool-grid">
    <div class="dw-tool-field">
      <label for="krTip">Kredi Türü</label>
      <select id="krTip" onchange="dwCalcKredi()">
        <option value="ihtiyac" selected="selected">İhtiyaç / Taşıt Kredisi (%15 KKDF + %15 BSMV)</option>
        <option value="konut">Konut Kredisi (%0 Vergi Muaf)</option>
      </select>
    </div>
    <div class="dw-tool-field">
      <label for="krTutar">Kredi Tutarı (TL)</label>
      <input id="krTutar" type="number" min="1000" step="5000" value="250000"/>
    </div>
    <div class="dw-tool-field">
      <label for="krFaiz">Aylık Faiz Oranı (%)</label>
      <input id="krFaiz" type="number" min="0.1" max="20" step="0.05" value="3.49"/>
    </div>
    <div class="dw-tool-field">
      <label for="krVade">Vade (Ay)</label>
      <input id="krVade" type="number" min="1" max="180" step="1" value="24"/>
    </div>
  </div>
  <button class="dw-tool-btn" type="button" onclick="dwCalcKredi()">Kredi Taksitini Hesapla</button>
  <div class="dw-tool-results">
    <div class="dw-res-main">
      <span class="dw-res-label">Aylık Taksit Tutarı</span>
      <span class="dw-res-val" id="krOutTaksit">—</span>
    </div>
    <div class="dw-res-rows">
      <div class="dw-res-item"><span>Toplam Geri Ödeme</span><strong id="krOutToplam">—</strong></div>
      <div class="dw-res-item"><span>Toplam Faiz + Vergi</span><strong id="krOutMaliyet">—</strong></div>
      <div class="dw-res-item"><span>Efektif Aylık Maliyet</span><strong id="krOutEfektif">—</strong></div>
      <div class="dw-res-item"><span>Maliyet Çarpanı</span><strong id="krOutCarpan">—</strong></div>
    </div>
  </div>
  <p class="dw-tool-note">Not: Dosya masrafı ve sigorta primleri bankadan bankaya değiştiği için tutara dahil edilmemiştir.</p>
</div>
<h2>Kredi Maliyeti Hesaplarken Nelere Dikkat Edilmeli?</h2>
<p>Bankaların ilan ettiği aylık faiz oranı nominal orandır. İhtiyaç ve taşıt kredilerinde bu oranın üzerine %15 KKDF ve %15 BSMV eklendiği için aylık efektif faiz %30 daha yüksek işler. Karşılaştırma yaparken mutlaka toplam geri ödeme tutarına bakılmalıdır.</p>
"""
    kredi_js = """
function dwFmtTR(n){return new Intl.NumberFormat('tr-TR',{style:'currency',currency:'TRY',maximumFractionDigits:2}).format(n||0);}
function dwCalcKredi(){
  var tip=document.getElementById('krTip').value;
  var P=parseFloat(document.getElementById('krTutar').value)||0;
  var nom=parseFloat(document.getElementById('krFaiz').value)||0;
  var n=parseInt(document.getElementById('krVade').value,10)||1;
  var vergiCarpan=(tip==='konut')?1.0:1.30;
  var r=(nom/100)*vergiCarpan;
  var taksit=r>0?(P*(r*Math.pow(1+r,n))/(Math.pow(1+r,n)-1)):(P/n);
  var toplam=taksit*n;
  var maliyet=Math.max(0,toplam-P);
  document.getElementById('krOutTaksit').textContent=dwFmtTR(taksit);
  document.getElementById('krOutToplam').textContent=dwFmtTR(toplam);
  document.getElementById('krOutMaliyet').textContent=dwFmtTR(maliyet);
  document.getElementById('krOutEfektif').textContent='%'+(r*100).toFixed(2);
  document.getElementById('krOutCarpan').textContent=(P>0?(toplam/P).toFixed(2):'0')+'x';
}
dwCalcKredi();
"""
    kredi_html = _assemble_tool(
        kredi_body,
        kredi_js,
        kredi_faqs,
        "Kredi Taksit ve Faiz Maliyeti Hesaplama Aracı",
        "İhtiyaç, taşıt ve konut kredileri için KKDF ve BSMV dahil aylık taksit ve toplam geri ödeme hesaplayıcısı.",
        blog_url,
    )

    # 4. Araç ÖTV ve Anahtar Teslim Fiyat Hesaplama
    otv_faqs = [
        (
            "Araçlarda ÖTV ve KDV nasıl sırayla hesaplanır?",
            "Önce aracın vergisiz matrahı üzerinden ÖTV hesaplanır. Ardından (Vergisiz Matrah + ÖTV) toplamının %20'si alınarak KDV eklenir; yani KDV, ÖTV dahil tutar üzerinden işler.",
        ),
        (
            "Elektrikli araçlarda (Togg vb.) ÖTV dilimleri nelerdir?",
            "Elektrikli otomobillerde motor gücü (160 kW altı/üstü) ve vergisiz matrah eşiğine göre ÖTV oranları %10, %40, %50 veya %60 olarak uygulanır.",
        ),
    ]
    otv_body = """
<p>Elektrikli (EV / Togg) veya içten yanmalı sıfır otomobilin vergisiz matrahını ve ÖTV dilimini seçerek <strong>ÖTV, %20 KDV, toplam vergi yükü ve anahtar teslim satış fiyatını</strong> hesaplayın.</p>
<div class="dw-tool-box">
  <div class="dw-tool-presets">
    <button class="dw-preset-btn" type="button" onclick="dwSetOtv(10)">Elektrikli %10 ÖTV</button>
    <button class="dw-preset-btn" type="button" onclick="dwSetOtv(40)">Elektrikli %40 ÖTV</button>
    <button class="dw-preset-btn" type="button" onclick="dwSetOtv(80)">Binek %80 ÖTV</button>
    <button class="dw-preset-btn" type="button" onclick="dwSetOtv(150)">Üst Segment %150</button>
  </div>
  <div class="dw-tool-grid">
    <div class="dw-tool-field">
      <label for="otvMatrah">Vergisiz Araç Matrahı (TL)</label>
      <input id="otvMatrah" type="number" min="100000" step="25000" value="1250000"/>
    </div>
    <div class="dw-tool-field">
      <label for="otvOran">ÖTV Oranı (%)</label>
      <select id="otvOran" onchange="dwCalcOtv()">
        <option value="10" selected="selected">%10 (Elektrikli Alt Dilim)</option>
        <option value="25">%25</option>
        <option value="40">%40 (Elektrikli Orta Dilim)</option>
        <option value="50">%50</option>
        <option value="60">%60 (Elektrikli Üst Dilim)</option>
        <option value="80">%80 (Binek 1.6L Altı)</option>
        <option value="150">%150 (1.6L - 2.0L)</option>
        <option value="220">%220 (2.0L Üzeri)</option>
      </select>
    </div>
  </div>
  <button class="dw-tool-btn" type="button" onclick="dwCalcOtv()">Anahtar Teslim Fiyatı Hesapla</button>
  <div class="dw-tool-results">
    <div class="dw-res-main">
      <span class="dw-res-label">Anahtar Teslim Fiyat (Vergiler Dahil)</span>
      <span class="dw-res-val" id="otvOutFinal">—</span>
    </div>
    <div class="dw-res-rows">
      <div class="dw-res-item"><span>ÖTV Tutarı</span><strong id="otvOutOtv">—</strong></div>
      <div class="dw-res-item"><span>KDV Tutarı (%20)</span><strong id="otvOutKdv">—</strong></div>
      <div class="dw-res-item"><span>Toplam Vergi Yükü</span><strong id="otvOutVergi">—</strong></div>
      <div class="dw-res-item"><span>Fiyat İçindeki Vergi Payı</span><strong id="otvOutPay">—</strong></div>
    </div>
  </div>
  <p class="dw-tool-note">Not: MTV ve trafik tescil/plaka masrafları hariç, standart ÖTV + %20 KDV formülü uygulanır.</p>
</div>
<h2>Sıfır Araç Fiyatında Vergi Yükü Nasıl Oluşur?</h2>
<p>Türkiye'de otomobil fiyatlarında kümülatif vergilendirme geçerlidir. Vergisiz matrah önce ÖTV oranıyla çarpılır, ardından elde edilen ÖTV dahil tutara %20 KDV uygulanır. Örneğin %80 ÖTV dilimindeki bir araçta efektif toplam vergi oranı %116'ya ulaşır.</p>
"""
    otv_js = """
function dwFmtTR(n){return new Intl.NumberFormat('tr-TR',{style:'currency',currency:'TRY',maximumFractionDigits:0}).format(n||0);}
function dwSetOtv(r){document.getElementById('otvOran').value=String(r);dwCalcOtv();}
function dwCalcOtv(){
  var m=parseFloat(document.getElementById('otvMatrah').value)||0;
  var o=parseFloat(document.getElementById('otvOran').value)||0;
  var otv=m*(o/100);
  var kdv=(m+otv)*0.20;
  var finalFiyat=m+otv+kdv;
  var toplamVergi=otv+kdv;
  var pay=finalFiyat>0?((toplamVergi/finalFiyat)*100):0;
  document.getElementById('otvOutFinal').textContent=dwFmtTR(finalFiyat);
  document.getElementById('otvOutOtv').textContent=dwFmtTR(otv);
  document.getElementById('otvOutKdv').textContent=dwFmtTR(kdv);
  document.getElementById('otvOutVergi').textContent=dwFmtTR(toplamVergi);
  document.getElementById('otvOutPay').textContent='%'+pay.toFixed(1);
}
dwCalcOtv();
"""
    otv_html = _assemble_tool(
        otv_body,
        otv_js,
        otv_faqs,
        "Araç ÖTV ve Anahtar Teslim Fiyat Hesaplama",
        "Elektrikli ve içten yanmalı araçlarda vergisiz matrah üzerinden ÖTV, %20 KDV ve anahtar teslim fiyat hesaplayıcı.",
        blog_url,
    )

    # 5. Brütten Nete Maaş Hesaplama
    maas_faqs = [
        (
            "Brüt maaştan hangi yasal kesintiler yapılır?",
            "Brüt ücretten %14 SGK işçi primi, %1 işsizlik sigortası primi, gelir vergisi dilimine göre (%15–%40) gelir vergisi ve binde 7,59 damga vergisi kesilir.",
        ),
        (
            "Asgari ücret vergi istisnası maaşı nasıl etkiler?",
            "Tüm çalışanların maaşının brüt asgari ücrete kadar olan kısmı gelir vergisi ve damga vergisinden istisnadır; bu istisna net maaşı doğrudan artırır.",
        ),
    ]
    maas_body = """
<p>Aylık brüt maaşınızı ve bulunduğunuz gelir vergisi dilimini seçerek SGK, işsizlik primi, gelir vergisi ve damga vergisi sonrası <strong>elinize geçecek tahmini net maaşı</strong> hesaplayın.</p>
<div class="dw-tool-box">
  <div class="dw-tool-grid">
    <div class="dw-tool-field">
      <label for="msBrut">Aylık Brüt Maaş (TL)</label>
      <input id="msBrut" type="number" min="1000" step="1000" value="65000"/>
    </div>
    <div class="dw-tool-field">
      <label for="msDilim">Gelir Vergisi Dilimi (%)</label>
      <select id="msDilim" onchange="dwCalcMaas()">
        <option value="15" selected="selected">%15 (1. Dilim)</option>
        <option value="20">%20 (2. Dilim)</option>
        <option value="27">%27 (3. Dilim)</option>
        <option value="35">%35 (4. Dilim)</option>
        <option value="40">%40 (5. Dilim)</option>
      </select>
    </div>
  </div>
  <button class="dw-tool-btn" type="button" onclick="dwCalcMaas()">Net Maaşı Hesapla</button>
  <div class="dw-tool-results">
    <div class="dw-res-main">
      <span class="dw-res-label">Tahmini Net Maaş</span>
      <span class="dw-res-val" id="msOutNet">—</span>
    </div>
    <div class="dw-res-rows">
      <div class="dw-res-item"><span>SGK + İşsizlik (%15)</span><strong id="msOutSgk">—</strong></div>
      <div class="dw-res-item"><span>Gelir Vergisi</span><strong id="msOutGv">—</strong></div>
      <div class="dw-res-item"><span>Damga Vergisi (%0,759)</span><strong id="msOutDv">—</strong></div>
      <div class="dw-res-item"><span>Toplam Yasal Kesinti</span><strong id="msOutTop">—</strong></div>
    </div>
  </div>
  <p class="dw-tool-note">Not: Asgari ücret gelir ve damga vergisi istisnası, kümülatif vergi matrahına ve cari yıl asgari ücretine göre bordroda ek avantaj sağlayabilir.</p>
</div>
<h2>Brütten Nete Maaş Hesaplama Rehberi</h2>
<p>Brüt maaş, işverenin çalışana ödediği vergi ve primler dahil tutardır. Yıl içinde kümülatif gelir vergisi matrahı arttıkça çalışanlar %15'ten %20, %27 ve %35 dilimlerine geçer; bu nedenle yılın ikinci yarısında brüt maaş sabit kalsa dahi net ele geçen tutar değişebilir.</p>
"""
    maas_js = """
function dwFmtTR(n){return new Intl.NumberFormat('tr-TR',{style:'currency',currency:'TRY',maximumFractionDigits:2}).format(n||0);}
function dwCalcMaas(){
  var brut=parseFloat(document.getElementById('msBrut').value)||0;
  var dilim=parseFloat(document.getElementById('msDilim').value)||15;
  var sgk=brut*0.15;
  var gvMatrah=Math.max(0,brut-sgk);
  var gv=gvMatrah*(dilim/100);
  var dv=brut*0.00759;
  var kesinti=sgk+gv+dv;
  var net=Math.max(0,brut-kesinti);
  document.getElementById('msOutNet').textContent=dwFmtTR(net);
  document.getElementById('msOutSgk').textContent=dwFmtTR(sgk);
  document.getElementById('msOutGv').textContent=dwFmtTR(gv);
  document.getElementById('msOutDv').textContent=dwFmtTR(dv);
  document.getElementById('msOutTop').textContent=dwFmtTR(kesinti);
}
dwCalcMaas();
"""
    maas_html = _assemble_tool(
        maas_body,
        maas_js,
        maas_faqs,
        "Brütten Nete Maaş Hesaplama Aracı",
        "Brüt maaş üzerinden SGK, işsizlik, gelir vergisi dilimi ve damga vergisi kesintileriyle net maaş hesaplayıcı.",
        blog_url,
    )

    return [
        {
            "key": "emekli",
            "title": "Emekli Maaşı ve Zam Hesaplama Aracı",
            "badge": "Ekonomi & SGK",
            "short_desc": "Kök maaş, zam oranı, %4 ek ödeme ve taban aylık desteğine göre yeni emekli maaşınızı hesaplayın.",
            "keywords": ["emekli", "kök maaş", "ssk", "bağ-kur", "en düşük emekli", "taban aylık", "sgk", "zam"],
            "categories": ["Ekonomi", "Yaşam"],
            "content": emekli_html,
        },
        {
            "key": "kidem",
            "title": "Kıdem ve İhbar Tazminatı Hesaplama Aracı",
            "badge": "Çalışma Hayatı",
            "short_desc": "Brüt maaş, kıdem tavanı ve çalışma sürenize göre net kıdem ve ihbar tazminatınızı hesaplayın.",
            "keywords": ["kıdem", "tazminat", "ihbar", "işten çıkış", "çalışan", "işçi", "memur", "asgari ücret"],
            "categories": ["Ekonomi", "Yaşam"],
            "content": kidem_html,
        },
        {
            "key": "kredi",
            "title": "Kredi Taksit ve Faiz Maliyeti Hesaplama Aracı",
            "badge": "Bankacılık & Finans",
            "short_desc": "İhtiyaç, taşıt ve konut kredilerinde KKDF ve BSMV dahil aylık taksit ve toplam geri ödemeyi görün.",
            "keywords": ["kredi", "faiz", "merkez bankası", "tcmb", "konut", "toki", "banka", "taksit", "enflasyon", "ekonomi"],
            "categories": ["Ekonomi"],
            "content": kredi_html,
        },
        {
            "key": "otv",
            "title": "Araç ÖTV ve Anahtar Teslim Fiyat Hesaplama",
            "badge": "Otomobil & Vergi",
            "short_desc": "Elektrikli (Togg/EV) ve içten yanmalı araçlarda matrah, ÖTV, %20 KDV ve anahtar teslim fiyatı hesaplayın.",
            "keywords": ["ötv", "otomobil", "araç", "togg", "elektrikli", "sıfır araç", "ikinci el", "suv", "mtv", "araba"],
            "categories": ["Otomobil"],
            "content": otv_html,
        },
        {
            "key": "maas",
            "title": "Brütten Nete Maaş Hesaplama Aracı",
            "badge": "Maaş & Vergi",
            "short_desc": "SGK işçi, işsizlik, gelir vergisi dilimi ve damga vergisi kesintileri sonrası net maaşınızı görün.",
            "keywords": ["maaş", "brüt", "net maaş", "vergi dilimi", "gelir vergisi", "asgari ücret", "bordro"],
            "categories": ["Ekonomi"],
            "content": maas_html,
        },
    ]


def build_hub_page(tools_with_urls: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, str]:
    cards: list[str] = []
    for t in tools_with_urls:
        cards.append(
            f"<a class='dw-hub-card' href='{t['url']}'>"
            f"<div><span class='dw-hub-badge'>{t['badge']}</span>"
            f"<h3>{t['title']}</h3>"
            f"<p>{t['short_desc']}</p></div>"
            f"<span class='dw-hub-cta'>Hesaplamaya Başla &#8594;</span>"
            f"</a>"
        )
    html_content = (
        TOOLS_STYLE
        + "\n<div class='dw-article'>\n"
        "<p><strong>DipnotWeb Hesaplama Araçları</strong> ile emekli maaşı zammından kıdem tazminatına, kredi taksit maliyetinden sıfır araç ÖTV hesaplamasına kadar en çok ihtiyaç duyulan finansal ve günlük hesaplamaları ücretsiz ve anında yapabilirsiniz.</p>\n"
        "<div class='dw-hub-grid'>\n"
        + "".join(cards)
        + "\n</div>\n"
        "<h2>Neden DipnotWeb Hesaplama Araçları?</h2>\n"
        "<p>Tüm araçlarımız güncel Türkiye mevzuatı (SGK, İş Kanunu, KKDF/BSMV ve ÖTV/KDV kümülatif vergi formülleri) dikkate alınarak hazırlanmıştır. Tarayıcınız içinde anında çalışır, kişisel verilerinizi kaydetmez ve mobil cihazlarda yüksek hızla açılır.</p>\n"
        "</div>"
    )
    return {
        "title": "Hesaplama Araçları Merkezi",
        "content": html_content,
    }


def sync_tools_pages(
    config: dict[str, Any],
    registry_path: Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    tools = build_tool_pages(config)
    if dry_run:
        return {
            "status": "dry_run",
            "tools": [t["title"] for t in tools] + ["Hesaplama Araçları Merkezi"],
        }

    client = BloggerClient()
    blog_id = str(config["blog_id"])
    existing_pages = client.list_pages(blog_id)
    by_title = {tr_lower(p.get("title", "")): p for p in existing_pages}

    synced_tools: list[dict[str, Any]] = []
    for tool in tools:
        t_key = tr_lower(tool["title"])
        if t_key in by_title:
            page_id = str(by_title[t_key]["id"])
            res = client.update_page(blog_id, page_id, tool["title"], tool["content"])
            action = "updated"
        else:
            res = client.create_page(blog_id, tool["title"], tool["content"], is_draft=False)
            action = "created"
        synced_tools.append(
            {
                "key": tool["key"],
                "title": tool["title"],
                "badge": tool["badge"],
                "short_desc": tool["short_desc"],
                "keywords": tool["keywords"],
                "categories": tool["categories"],
                "page_id": str(res.get("id", "")),
                "url": res.get("url", ""),
                "action": action,
            }
        )

    hub = build_hub_page(synced_tools, config)
    hub_key = tr_lower(hub["title"])
    if hub_key in by_title:
        hub_res = client.update_page(blog_id, str(by_title[hub_key]["id"]), hub["title"], hub["content"])
        hub_action = "updated"
    else:
        hub_res = client.create_page(blog_id, hub["title"], hub["content"], is_draft=False)
        hub_action = "created"

    registry = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "hub": {
            "title": hub["title"],
            "page_id": str(hub_res.get("id", "")),
            "url": hub_res.get("url", ""),
            "action": hub_action,
        },
        "tools": synced_tools,
    }
    save_json(registry_path, registry)
    return {"status": "synced", **registry}


def main() -> int:
    parser = argparse.ArgumentParser(description="DipnotWeb interaktif hesaplama araçları yayınlayıcısı")
    parser.add_argument("--config", default=str(ROOT_DIR / "config" / "blog_config.json"))
    parser.add_argument("--registry", default=str(ROOT_DIR / "state" / "tools_registry.json"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    config = load_json(args.config)
    result = sync_tools_pages(config, Path(args.registry), dry_run=args.dry_run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
