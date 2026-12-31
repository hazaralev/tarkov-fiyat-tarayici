"""Kendini sinama: canli tarkov.dev verisi ve gercek ikonlarla yapay bir envanter tarar.

    python uygulama.py --sina      ->  sina_sonuc.txt, sina_pencere.png
"""
import sys
import time
import traceback

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageGrab

import tarayici as t

# "Fleece" hem 2x1 kumas hem 1x1 bere: ikon ayriminin gercek sinavi
ORNEK = [["Intelligence folder", "Secure magnetic tape cassette", "CPU fan"],
         ["Fleece fabric", "Tactical fleece beanie (Tan)", "Toilet paper"],
         ["Emergency Water Ration", "Can of RatCola soda", "Medical tools", "Bundle of wires"]]
P = 84


def envanter(db):
    adla = {e["name"]: e for e in db.esyalar}
    im = Image.new("RGB", (P * 4 + 8, P * len(ORNEK) + 8), (24, 26, 28))
    d, beklenen = ImageDraw.Draw(im), []
    for sira, satir in enumerate(ORNEK):
        x, y = 4, 4 + sira * P
        for ad in satir:
            e = adla.get(ad)
            if not e:
                continue
            ikon = t.ikon_getir(e["gridImageLink"])
            g, h = e["width"] * P, e["height"] * P
            if ikon is None or h != P or x + g > im.width:
                continue
            im.paste(Image.fromarray(cv2.cvtColor(ikon, cv2.COLOR_BGR2RGB)).resize((g, h)), (x, y))
            d.rectangle((x + 1, y + 1, x + g - 2, y + 19), fill=(28, 30, 33))
            d.text((x + g - 3, y + 2), e["shortName"], font=t.yazi_tipi(15), fill=(205, 208, 205), anchor="ra")
            d.rectangle((x, y, x + g - 1, y + h - 1), outline=(75, 80, 84))
            beklenen.append(ad)
            x += g
    return im, beklenen


def calistir(Uygulama):
    satirlar, kod = [], 1
    try:
        db = t.Veritabani("pve", "en", "")
        satirlar.append(f"esya: {len(db.esyalar)}, tarifli: {sum(bool(e.get('tarif')) for e in db.esyalar)}, "
                        f"uyari: {db.uyari!r}")
        im, beklenen = envanter(db)
        im.save(t.KOK / "sina_envanter.png")
        basla = time.time()
        bulgu, bilinmeyen = t.tara(cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), db)
        satirlar.append(f"tarama: {time.time() - basla:.1f} sn, taninmayan: {bilinmeyen}")
        for b in bulgu:
            satirlar.append(f"  {b.yazi} -> {b.esya['name']} | emin={b.emin} | {round(b.slot)} | "
                            f"{b.karar(20000)} | {b.piyasa and b.piyasa[0]}")
        bulunan = sorted(b.esya["name"] for b in bulgu)
        dogru = len(beklenen) >= 8 and bulunan == sorted(beklenen)
        satirlar.append(f"beklenen {len(beklenen)}, bulunan {len(bulunan)}, dogru: {dogru}")

        a = Uygulama()
        a._diske_yaz = lambda: None  # kullanicinin ayarlarina dokunma
        a._goster(cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), bulgu, bilinmeyen, "", db.kaynak, "PVE")
        a.yer_ac()
        satirlar.append("yer ac: " + a.yer_sonuc["text"])
        a.lift()
        for _ in range(20):
            a.update()
            time.sleep(0.1)
        try:
            ImageGrab.grab().save(t.KOK / "sina_pencere.png")
        except Exception as e:
            satirlar.append(f"pencere goruntusu alinamadi: {e}")
        a.destroy()
        kod = 0 if dogru else 1
    except Exception:
        satirlar.append(traceback.format_exc())
    metin = "\n".join(satirlar + [f"SONUC: {'BASARILI' if kod == 0 else 'HATA'}"])
    (t.KOK / "sina_sonuc.txt").write_text(metin, encoding="utf-8")
    print(metin)
    return kod
