# Tarkov Fiyat Tarayıcı

Escape from Tarkov envanterinin ekran görüntüsünü okuyup eşyaların tahmini fiyatını gösteren Windows uygulaması. Slot başı değeri düşük eşyaları kırmızıyla **AT** diye işaretler.

## Kurulum
1. [Python 3.12](https://www.python.org/downloads/) kur.
2. Bu sayfada yeşil **Code** düğmesine, sonra **Download ZIP**'e bas ve zip'i bir klasöre çıkar.
3. `Baslat.bat` dosyasına çift tıkla. İlk açılışta gerekli paketleri indirir, birkaç dakika sürebilir.

Anahtar girmeden de çalışır; o zaman fiyatlar tarkov.dev'den gelir. Tarkov Market Pro üyeliğin varsa **Ayarlar** sekmesine kendi API anahtarını girebilirsin.

## Kullanım
1. Win+Shift+S ile envanterin ekran görüntüsünü al.
2. Uygulama penceresinde Ctrl+V yap ya da **Dosya aç** ile bir görüntü seç.

Slot başı değeri **Ayarlar** sekmesindeki sınırın (varsayılan 20.000 ₽) altında kalan eşyalar kırmızı görünür ve **AT** yazar. Yanında **?** olan eşya kesin tanınamamıştır, atmadan önce kendin kontrol et.

- **SAKLA:** Satışı ucuz ama takasta veya üretimde değerli. Satıra tıklayınca hangi takas olduğunu görürsün; trader ve hideout seviyeni program bilmez.
- **Zaman:** Flea fiyatı ortalamadan düşükse *Bekle*, yüksekse *Şimdi* yazar.
- **Yer aç:** Kaç slot lazımsa yaz, en az kayıpla atabileceğin eşyalar turuncu olur. Açılan kareler yan yana olmayabilir.

Oyun modu varsayılan olarak PVE'dir. PVP oynuyorsan ya da oyunun dili İngilizce değilse Ayarlar'dan değiştir.

## Sınırlar
- Silahların üstündeki parçalar ve eşyaların yıpranması hesaba katılmaz.
- Flea fiyatı, eşyanın flea'da satılabildiğini varsayar.
- Görev eşyalarını, giydiğin ekipmanı ve ihtiyacın olan ilaçları ayırt etmez.

## Güvenlik
- API anahtarı yalnızca bilgisayarındaki `ayarlar.json` dosyasında, şifresiz durur. Uygulama klasörünü başkasına gönderirsen önce bu dosyayı sil.
- Uygulama oyunun belleğine ve dosyalarına dokunmaz, yalnızca verdiğin görüntüyü okur. Yine de Battlestate Games'in onayladığı bir araç değildir; kullanım sorumluluğu sana aittir.

## Veri kaynakları
Fiyat verisi: [tarkov-market.com](https://tarkov-market.com) ve [tarkov.dev](https://tarkov.dev)

Sürüm notları: [SURUM_NOTLARI.md](SURUM_NOTLARI.md)

Bu proje Battlestate Games, Tarkov Market veya tarkov.dev ile bağlantılı değildir.
