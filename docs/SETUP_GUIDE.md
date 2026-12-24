# DipnotWeb Tek Seferlik Kurulum Rehberi (3-5 Dakika)

Bu dosya yalnızca Google güvenlik politikaları gereği hesap sahibinin tek seferlik onaylaması gereken adımları içerir. Bu adımlar tamamlandığında sistem **7/24 sıfır müdahale ile tam otomatik** çalışacaktır.

---

## 1. Google Blogger API v3 OAuth 2.0 Anahtarlarını Alma (3 Dakika)

1. [Google Cloud Console](https://console.cloud.google.com/) adresine Blogger hesabınızın bağlı olduğu Gmail ile giriş yapın ve üst menüden yeni bir proje oluşturun (örnek ad: `DipnotWeb-Autopilot`).
2. Sol menüden **APIs & Services > Library** bölümüne girin, **Blogger API** aratın ve **Enable (Etkinleştir)** butonuna basın.
3. **APIs & Services > OAuth consent screen** bölümüne girin:
   - User Type: **External** seçin ve temel uygulama adını (`DipnotWeb Autopilot`) girip kaydedin.
   - **KRİTİK ADIM:** **Audience / Publishing status** bölümünden **Publish App (In production)** butonuna basın! *(Bunu yapmazsanız Google 7 gün sonra token'ı otomatik düşürür.)*
4. **APIs & Services > Credentials > Create Credentials > OAuth client ID** seçin:
   - Application type: **Web application**
   - Authorized redirect URIs kısmına tam olarak şunu ekleyin:
     `https://developers.google.com/oauthplayground`
   - Oluşturulan **Client ID** ve **Client Secret** değerlerini kopyalayın.
5. [Google OAuth 2.0 Playground](https://developers.google.com/oauthplayground) sayfasını açın:
   - Sağ üstteki **Dişli Çark (Settings)** ikonuna tıklayın -> **"Use your own OAuth credentials"** kutusunu işaretleyin -> Client ID ve Client Secret değerlerinizi yapıştırın.
   - Sol panelde **Blogger API v3** altında `https://www.googleapis.com/auth/blogger` yetkisini seçip **Authorize APIs** butonuna basın ve Blogger Gmail hesabınızla onaylayın *(Ekranda "Google hasn't verified this app" uyarısı çıkarsa **Advanced > Go to DipnotWeb Autopilot (unsafe)** diyerek kendi uygulamanıza izin verin).*
   - Step 2'de **Exchange authorization code for tokens** butonuna tıklayın ve üretilen **Refresh Token** değerini alın.
6. Sohbetteki güvenli **Kimlik Bilgisi Kartlarına** (`BLOGGER_CLIENT_ID`, `BLOGGER_CLIENT_SECRET`, `BLOGGER_REFRESH_TOKEN`) bu 3 değeri kaydedin. *(Asla düz metin olarak sohbete yazmayın!)*

---

## 2. Profesyonel Tema Yükleme (30 Saniye)

1. Blogger Paneli -> **Tema** -> **Özelleştir** yanındaki ok simgesi -> **Yedekle** (mevcut temanızı yedekleyin).
2. Aynı menüden **Geri Yükle (Restore)** -> `theme/dipnotweb-pro-theme.xml` dosyasını yükleyin.
3. **Ayarlar > Temel** bölümünden blog açıklamasını güncelleyin:
   `Türkiye ve Dünyadan Güncel Gündem, Ekonomi, Teknoloji ve Trend Analizleri`

---

## 3. Teknik SEO & AdSense Panel Ayarları (1 Dakika)

### A) Özel `robots.txt` (Ayarlar > Tarayıcılar ve dizine ekleme > Özel robots.txt etkinleştir)
```txt
User-agent: Mediapartners-Google
Disallow:

User-agent: *
Disallow: /search
Allow: /

Sitemap: https://dipnotweb.blogspot.com/sitemap.xml
Sitemap: https://dipnotweb.blogspot.com/sitemap-pages.xml
```

### B) Özel `ads.txt` (Ayarlar > Para kazanma > Özel ads.txt etkinleştir)
AdSense panelinizdeki `pub-XXXXXXXXXXXXXXXX` yayıncı kimliğinizle şu satırı ekleyin:
```txt
google.com, pub-XXXXXXXXXXXXXXXX, DIRECT, f08c47fec0942fa0
```

### C) Google Search Console
[Google Search Console](https://search.google.com/search-console) -> `https://dipnotweb.blogspot.com` mülkünde **Site Haritaları** kısmına iki dosyayı ekleyin:
- `sitemap.xml`
- `sitemap-pages.xml`
