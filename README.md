# Tarkov Fiyat Tarayıcı

Escape from Tarkov envanterinin ekran görüntüsünü okuyup eşyaların tahmini fiyatını gösteren Windows uygulaması.

## Kurulum
1. Python 3.12 kur (python.org).
2. `Baslat.bat` dosyasına çift tıkla. İlk açılışta gerekli paketleri indirir.
3. **Ayarlar** sekmesinden Tarkov Market API anahtarını gir (Pro üyelik gerekir). Anahtar girilmezse tarkov.dev fiyatları kullanılır.

## Kullanım
1. Win+Shift+S ile envanterin ekran görüntüsünü al.
2. Uygulama penceresinde Ctrl+V yap ya da **Dosya aç** ile bir görüntü seç.

Slot başı değeri **Ayarlar** sekmesindeki sınırın (varsayılan 20.000 ₽) altında kalan eşyalar kırmızı görünür ve **AT** yazar.

Yanında **?** olan fiyatlarda eşya kesin tanınamamıştır.

## Sınırlar
- Silahların üstündeki parçalar ve eşyaların yıpranması hesaba katılmaz.
- Flea fiyatı, eşyanın raid'de bulunduğunu (FIR) varsayar.

API anahtarı yalnızca bilgisayardaki `ayarlar.json` dosyasında durur ve repoya yüklenmez.

Fiyat verisi: [tarkov-market.com](https://tarkov-market.com) ve [tarkov.dev](https://tarkov.dev)

Sürüm notları: [SURUM_NOTLARI.md](SURUM_NOTLARI.md)
