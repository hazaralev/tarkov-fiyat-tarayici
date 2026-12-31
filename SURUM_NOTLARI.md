# Sürüm Notları

## 1.0.3 (01.01.2027)
- Yer aç: istenen slot kadar yeri en az kayıpla açacak eşyaları turuncu gösterir, "Bunu koru" ile eşya seçimden çıkarılır
- Zaman sütunu: fiyat ortalamanın en az %10 altındaysa Bekle, üstündeyse Şimdi yazar
- Takas ve üretim değeri: satışı ucuz ama takasta veya üretimde değerli eşyaya AT yerine mavi SAKLA yazar
- Tarkov Market "fiyat taze değil" diyorsa son fiyat yerine 24 saatlik ortalama kullanılır
- Python gerektirmeyen tek dosyalık .exe

## 1.0.2 (31.12.2026)
- Ayarlar sekmesi eklendi: en az slot başı fiyat, oyun modu, dil, anahtar, hep üstte
- Slot başı değeri sınırın altında kalan eşyalar kırmızı görünür ve AT yazar (varsayılan 20.000 ₽)
- Tablo yeniden düzenlendi: büyük yazı, kesilmeyen sütunlar, aynı eşyalar tek satırda
- Başlığa tıklayınca sıralama, satıra tıklayınca flea ve trader ayrıntısı
- Görüntü üstündeki fiyatlar daha okunaklı
- Adı benzersiz eşyalarda gereksiz "?" azaltıldı, atlanan küçük eşyalar listeye alındı

## 1.0.1 (31.12.2026)
- "410 Gone" hatası düzeltildi: tarkov.dev eski adresini kapatmıştı, yeni adrese geçildi
- tarkov.dev'e ulaşılamazsa uygulama yalnızca Tarkov Market anahtarıyla da çalışır

## 1.0.0 (31.12.2026)
İlk sürüm.
- Envanter ekran görüntüsündeki eşyaları adından ve ikonundan tanır
- Fiyatları tarkov-market.com'dan (Pro anahtarı) ya da tarkov.dev'den alır
- PVE ve PVP modu, varsayılan PVE
- Flea ve trader fiyatını karşılaştırır; slot başı değeri ve toplamı gösterir
- Yalnızca görüntü yapıştırılınca ya da dosya açılınca tarar
