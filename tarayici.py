"""Ekran goruntusundeki Tarkov esyalarini tanir ve fiyatlarini bulur."""
import functools
import hashlib
import io
import json
import math
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont
from rapidfuzz import fuzz

API = "https://json.tarkov.dev"
MARKET = "https://api.tarkov-market.app/api/v1"
# .exe icinde __file__ gecici klasoru gosterir; ayar ve onbellek exe'nin yaninda durmali
KOK = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
ONBELLEK = KOK / "onbellek"
FIYAT_OMRU = 10 * 60  # saniye
ILK_OCR_BOYU = 1000   # buyuk goruntuler bu boyda parcalara bolunur
IKON_ESIK = 0.45      # bunun altindaki ikon benzerligi "emin degilim" sayilir

TRADERLAR = {
    "54cb50c76803fa8b248b4571": "Prapor", "54cb57776803fa99248b456e": "Therapist",
    "579dc571d53a0658a154fbec": "Fence", "58330581ace78e27b8b10cee": "Skier",
    "5935c25fb3acc3127c3d8cd9": "Peacekeeper", "5a7c2eca46aef81a7ca2145d": "Mechanic",
    "5ac3b934156ae10c4430e83c": "Ragman", "5c0647fdd443bc2504c2d371": "Jaeger",
    "6617beeaa9cfa777ca915b7c": "Ref",
}
ISTASYONLAR = {
    "5d484fba654e7600691aadf7": "Lavatory", "5d484fc8654e760065037abf": "Water Collector",
    "5d484fcd654e7668ec2ec322": "Medstation", "5d484fd1654e76006732bf2e": "Nutrition Unit",
    "5d484fda654e7600681d9315": "Workbench", "5d484fdf654e7600691aadf8": "Intelligence Center",
    "5d494a3f5b56502f18c98a0e": "Booze Generator", "5d494a445b56502f18c98a10": "Bitcoin Farm",
}
PARALAR = {"5449016a4bdc2d6f028b456f", "5696686a4bdc2da3298b456a", "569668774bdc2da2298b4568"}


def json_indir(url, **ek):
    r = requests.get(url, timeout=90, **ek)
    r.raise_for_status()
    return r.json()


def tarifleri_indir(mod):
    """Takas ve uretimler: [{tur, yer, seviye, gorev, gereken, odul}]"""
    tarifler = []
    for tur, uc in (("takas", "barters"), ("üretim", "crafts")):
        for t in json_indir(f"{API}/{mod}/{uc}")["data"]:
            # aletler harcanmaz; sartli esyalar (kunye seviyesi vb.) hesaplanamaz
            gereken = [g for g in t["requiredItems"] if not (g.get("attributes") or {}).get("tool")]
            odul = t.get("rewardItems") or [t.get("offeredItem") or t.get("productItem")]
            if not gereken or not all(odul) or any(g.get("attributes") for g in gereken):
                continue
            tarifler.append({
                "tur": tur, "gorev": bool(t.get("taskUnlock")),
                "yer": TRADERLAR.get(t.get("trader")) or ISTASYONLAR.get(t.get("station"), "Hideout"),
                "seviye": t.get("minTraderLevel") or t.get("level") or 1,
                "gereken": [[g["item"], g["count"]] for g in gereken],
                "odul": [[o["item"], o["count"]] for o in odul]})
    return tarifler


def tarkov_dev_indir(mod, dil):
    """json.tarkov.dev verisini sadelestirir; adlar ayri dil dosyasindan gelir."""
    ana = json_indir(f"{API}/{mod}/items")["data"]
    ceviri = json_indir(f"{API}/{mod}/items_{dil}")["data"]
    esyalar = []
    for e in ana["items"].values():
        esyalar.append({
            **{k: e.get(k) for k in ("id", "width", "height", "types", "gridImageLink",
                                     "basePrice", "lastLowPrice", "avg24hPrice")},
            "name": ceviri.get(e.get("name")), "shortName": ceviri.get(e.get("shortName")),
            "sellFor": [{"priceRUB": t.get("priceRUB"), "trader": TRADERLAR.get(t.get("trader"), "Trader")}
                        for t in e.get("sellToTrader") or []],
            "traderAlis": min((t["priceRUB"] for t in e.get("buyFromTrader") or [] if t.get("priceRUB")),
                              default=None),
        })
    try:
        tarifler = tarifleri_indir(mod)
    except Exception:
        tarifler = []  # takas bilgisi olmadan da fiyatlar calissin
    return {"items": esyalar, "fleaMarket": ana.get("fleaMarket") or {}, "tarifler": tarifler}


def sade(s):
    return re.sub(r"[\W_]+", "", (s or "").casefold())


# ---------------------------------------------------------------- fiyatlar
class Veritabani:
    def __init__(self, mod="regular", dil="en", anahtar=""):
        self.mod, self.dil, self.anahtar = mod, dil, anahtar
        self.uyari, self.kaynak = "", "tarkov.dev"
        veri = self._dev_yukle()
        market = self._market_yukle() if anahtar else None
        if veri is None and market is None:
            raise RuntimeError(self.uyari)
        flea = (veri or {}).get("fleaMarket") or {}
        self.oranlar = (flea.get("sellOfferFeeRate") or 0, flea.get("sellRequirementFeeRate") or 0)
        esyalar = veri["items"] if veri else self._marketten_esyalar(market)
        if market:
            self.kaynak = "tarkov-market.com"
            self.zaman = time.time()
            for e in esyalar:
                self._market_fiyati(e, market.get(e["id"]))
        self._tarif_degerleri(esyalar, (veri or {}).get("tarifler") or [])
        self.esyalar = [e for e in esyalar if e.get("shortName") and e.get("name")
                        and e.get("width") and e.get("height")]
        self.indeks = defaultdict(list)
        for e in self.esyalar:
            self.indeks[sade(e["shortName"])].append(e)
        self.indeks.pop("", None)

    def _dev_yukle(self):
        """Boyut, ikon ve yedek fiyatlar (tarkov.dev)."""
        ONBELLEK.mkdir(exist_ok=True)
        dosya = ONBELLEK / f"tarkovdev2_{self.mod}_{self.dil}.json"
        self.zaman = dosya.stat().st_mtime if dosya.exists() else 0
        if time.time() - self.zaman > FIYAT_OMRU:
            try:
                veri = tarkov_dev_indir(self.mod, self.dil)
                if not veri["items"]:
                    raise RuntimeError("boş liste geldi")
                gecici = dosya.with_suffix(".tmp")
                gecici.write_text(json.dumps(veri), encoding="utf-8")
                gecici.replace(dosya)
                self.zaman = time.time()
            except Exception as e:
                if not dosya.exists():
                    self.uyari = f"tarkov.dev verisi indirilemedi: {e}"
                    return None
                saat = time.strftime("%d.%m %H:%M", time.localtime(self.zaman))
                self.uyari = f"tarkov.dev güncellenemedi, {saat} verisi kullanılıyor"
        return json.loads(dosya.read_text(encoding="utf-8"))

    def _market_yukle(self):
        """Fiyatlar (tarkov-market.com): {bsgId: esya}"""
        yol = "/pve/items/all" if self.mod == "pve" else "/items/all"
        try:
            r = requests.get(MARKET + yol, headers={"x-api-key": self.anahtar}, timeout=60,
                             params={"lang": {"cs": "cz", "pt": "po"}.get(self.dil, self.dil)})
            if r.status_code == 401:
                raise RuntimeError("anahtar geçersiz ya da Pro üyelik yok")
            if r.status_code == 429:
                raise RuntimeError("istek sınırı doldu, 1 dakika bekle")
            r.raise_for_status()
            liste = {m["bsgId"]: m for m in r.json() if m.get("bsgId")}
            if not liste:
                raise RuntimeError("boş liste geldi")
            return liste
        except Exception as e:
            onceki = self.uyari + "; " if self.uyari else ""
            self.uyari = f"{onceki}Tarkov Market alınamadı ({e}), fiyatlar tarkov.dev'den"
            self.zaman = 0  # sonraki taramada yeniden dene
            return None

    @staticmethod
    def _market_fiyati(e, m):
        if not m:
            return
        e["guvenilir"] = m.get("haveMarketData", True)
        e["avg24hPrice"], e["avg7"] = m.get("avg24hPrice"), m.get("avg7daysPrice")
        # site "fiyat taze degil" diyorsa son fiyat yerine ortalama kullanilir
        e["lastLowPrice"] = m.get("price") if e["guvenilir"] else (e["avg24hPrice"] or m.get("price"))
        e["types"] = [x for x in e.get("types") or [] if x != "noFlea"]
        if m.get("bannedOnFlea"):
            e["types"].append("noFlea")
        if m.get("traderPriceRub"):
            e["sellFor"] = [{"priceRUB": m["traderPriceRub"], "trader": m.get("traderName") or "Trader"}]

    @staticmethod
    def _marketten_esyalar(market):
        """tarkov.dev yoksa: boyut bilinmez, kare sayisindan olasi yerlesimler denenir."""
        esyalar = []
        for m in market.values():
            n = max(1, int(m.get("slots") or 1))
            esyalar.append({
                "id": m["bsgId"], "name": m.get("name"), "shortName": m.get("shortName"),
                "width": n, "height": 1, "gridImageLink": m.get("img"), "sellFor": [],
                "basePrice": m.get("basePrice"),
                "types": ["ammo"] if any("ammo" in str(x).lower() for x in m.get("tags") or []) else [],
                "boyutlar": [[g, n // g] for g in range(1, n + 1) if n % g == 0 and max(g, n // g) <= 8]
                            or [[n, 1]],
            })
        return esyalar

    def _tarif_degerleri(self, esyalar, tarifler):
        """Her esyaya, en karli takas/uretimdeki payini yazar (e["tarif"]).

        Odulun satis degeri malzemelere fiyatlariyla orantili bolunur; boylece ucuz bir
        malzeme butun kari tek basina ustlenmez.
        """
        sozluk = {e["id"]: e for e in esyalar}

        def satis(i):
            e = sozluk.get(i)
            if not e:
                return 0
            if i in PARALAR:
                return e.get("basePrice") or 0
            f = [x for x in (e.get("lastLowPrice"), e.get("avg24hPrice")) if x]
            # tek ucuk ilana kanmamak icin dusuk olan fiyat alinir
            return fiyat({**e, "lastLowPrice": min(f) if f else None}, self.oranlar)["en_iyi"]

        def alis(i):
            e = sozluk.get(i)
            if not e:
                return None
            if i in PARALAR:
                return e.get("basePrice")
            secenek = [e["traderAlis"]] if e.get("traderAlis") else []
            f = [x for x in (e.get("lastLowPrice"), e.get("avg24hPrice")) if x]
            if f and "noFlea" not in (e.get("types") or []):
                secenek.append(max(f))
            return min(secenek) if secenek else None

        for t in tarifler:
            maliyetler = [(i, n, alis(i)) for i, n in t["gereken"]]
            if any(not m for _, _, m in maliyetler):
                continue
            maliyet = sum(n * m for _, n, m in maliyetler)
            kazanc = sum(n * satis(i) for i, n in t["odul"])
            for i, n, m in maliyetler:
                deger = kazanc * m / maliyet
                e = sozluk[i]
                if i in PARALAR or deger <= satis(i) * 1.15 + 3000:
                    continue
                if not e.get("tarif") or deger > e["tarif"]["deger"]:
                    e["tarif"] = {
                        "deger": deger, "tur": t["tur"], "yer": t["yer"], "seviye": t["seviye"],
                        "gorev": t["gorev"], "gereken": n,
                        "diger": [f"{k:g}x {sozluk[j].get('name')}" for j, k, _ in maliyetler if j != i],
                        "odul": ", ".join(f"{k:g}x {(sozluk.get(j) or {}).get('name')}" for j, k in t["odul"])}

    def eski_mi(self):
        return time.time() - self.zaman > FIYAT_OMRU

    def adaylar(self, yazi):
        """(yazi benzerligi 0-1, esya) listesi."""
        s = sade(yazi)
        if not s:
            return []
        if s in self.indeks:
            return [(1.0, e) for e in self.indeks[s]]
        if len(s) < 4:
            return []
        sonuc = []
        for ad, liste in self.indeks.items():
            if len(ad) < 3:
                continue
            p = fuzz.ratio(s, ad) / 100
            # oyun uzun adlari kirpabiliyor
            if len(ad) > len(s) and (ad.startswith(s) or ad.endswith(s)):
                p = max(p, 0.86)
            if p >= 0.8:
                sonuc += [(p, e) for e in liste]
        return sorted(sonuc, key=lambda x: -x[0])[:40]


def flea_vergisi(taban, fiyat, oranlar):
    """tarkov.dev'in kullandigi flea vergisi formulu (1 adet, indirimsiz)."""
    if not taban or not fiyat:
        return 0
    po, pr = math.log10(taban / fiyat), math.log10(fiyat / taban)
    if fiyat < taban:
        po **= 1.08
    else:
        pr **= 1.08
    return round(taban * oranlar[0] * 4 ** po + fiyat * oranlar[1] * 4 ** pr)


def fiyat(e, oranlar=(0, 0)):
    """Flea, vergi sonrasi flea ve en iyi trader fiyati."""
    flea = None
    if "noFlea" not in (e.get("types") or []):
        flea = e.get("lastLowPrice") or e.get("avg24hPrice") or None
    net = flea - flea_vergisi(e.get("basePrice"), flea, oranlar) if flea else None
    trader, trader_ad = None, ""
    for t in e.get("sellFor") or []:
        if not t.get("priceRUB"):
            continue
        if trader is None or t["priceRUB"] > trader:
            trader, trader_ad = t["priceRUB"], t.get("trader") or ""
    if net and net > (trader or 0):
        return dict(flea=flea, net=net, trader=trader, trader_ad=trader_ad,
                    en_iyi=net, nereye="Flea")
    return dict(flea=flea, net=net, trader=trader, trader_ad=trader_ad,
                en_iyi=trader or 0, nereye=trader_ad or "-")


def piyasa(e, f):
    """Flea fiyati ortalamaya gore nerede? -> (durum, fark, ortalama) ya da None."""
    if f["nereye"] != "Flea" or not e.get("guvenilir", True) or not e.get("lastLowPrice"):
        return None
    ort7, ort24 = e.get("avg7"), e.get("avg24hPrice")
    ort, sinir = (ort7, 0.10) if ort7 else (ort24, 0.20)
    if not ort:
        return None
    fark = f["flea"] / ort - 1
    if fark <= -sinir and (not ort24 or f["flea"] <= ort24):
        return "bekle", fark, ort
    return ("iyi" if fark >= sinir else "normal"), fark, ort


# ---------------------------------------------------------------- ikonlar
def ikon_getir(url):
    if not url:
        return None
    dosya = ONBELLEK / "ikonlar" / hashlib.md5(url.encode()).hexdigest()
    try:
        if not dosya.exists():
            r = requests.get(url, timeout=15)
            r.raise_for_status()
            Image.open(io.BytesIO(r.content)).verify()
            dosya.parent.mkdir(parents=True, exist_ok=True)
            dosya.write_bytes(r.content)
        im = Image.open(dosya).convert("RGBA")
        zemin = Image.new("RGBA", im.size, (28, 28, 28, 255))
        return cv2.cvtColor(np.array(Image.alpha_composite(zemin, im))[:, :, :3],
                            cv2.COLOR_RGB2BGR)
    except Exception:
        return None


def ikon_benzerligi(img, kutu, ikon):
    """Yazi seritlerini disarida birakip ikonu bolgede arar (-1..1)."""
    x0, y0, x1, y1 = kutu
    g, y = x1 - x0, y1 - y0
    pay = max(3, int(min(g, y) * 0.06))
    ikon = cv2.resize(ikon, (g, y), interpolation=cv2.INTER_AREA)
    ust = int(min(g, y) * 0.24)
    kes = max(3, int(min(g, y) * 0.06))
    sablon = ikon[ust:y - kes, kes:g - kes]
    X0, Y0 = max(0, x0 + kes - pay), max(0, y0 + ust - pay)
    bolge = img[Y0:min(img.shape[0], y1 - kes + pay), X0:min(img.shape[1], x1 - kes + pay)]
    if bolge.shape[0] < sablon.shape[0] or bolge.shape[1] < sablon.shape[1]:
        return -1.0
    a = cv2.GaussianBlur(bolge, (3, 3), 0)
    b = cv2.GaussianBlur(sablon, (3, 3), 0)
    return float(np.nan_to_num(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)).max())


# ---------------------------------------------------------------- OCR
_ocr = None


def ocr_motoru():
    global _ocr
    if _ocr is None:
        import logging
        from rapidocr import RapidOCR
        _ocr = RapidOCR()
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
    return _ocr


def yazilari_oku(img):
    """[(yazi, guven, x0, y0, x1, y1)]"""
    h, w = img.shape[:2]
    adim = ILK_OCR_BOYU - 200
    bulunan = []
    for ty in range(0, max(1, h - 200), adim):
        for tx in range(0, max(1, w - 200), adim):
            parca = img[ty:ty + ILK_OCR_BOYU, tx:tx + ILK_OCR_BOYU]
            olcek = 2 if max(parca.shape[:2]) <= 1000 else 1
            r = ocr_motoru()(cv2.resize(parca, None, fx=olcek, fy=olcek,
                                       interpolation=cv2.INTER_CUBIC), use_cls=False)
            if r.txts is None:
                continue
            ph, pw = parca.shape[:2]
            for yazi, guven, k in zip(r.txts, r.scores, r.boxes):
                k = np.asarray(k) / olcek
                x0, y0 = k.min(0)
                x1, y1 = k.max(0)
                # ic kenarda kesilmis yaziyi atla, komsu parcada tam gorunur
                if (tx and x0 < 3) or (ty and y0 < 3) or \
                   (tx + pw < w and x1 > pw - 3) or (ty + ph < h and y1 > ph - 3):
                    continue
                bulunan.append((yazi.strip(), float(guven), x0 + tx, y0 + ty, x1 + tx, y1 + ty))
    tekil = []
    for b in sorted(bulunan, key=lambda b: -(b[4] - b[2])):
        cx, cy = (b[2] + b[4]) / 2, (b[3] + b[5]) / 2
        if not any(t[2] <= cx <= t[4] and t[3] <= cy <= t[5] for t in tekil):
            tekil.append(b)
    return tekil


def hucre_boyu(yazilar):
    """Izgara adimini, esya adlarinin sag/ust kenar araliklarindan bulur."""
    if not yazilar:
        return 84.0
    tahmin = float(np.median([y[5] - y[3] for y in yazilar])) * 4.6
    farklar = []
    for i, a in enumerate(yazilar):
        for b in yazilar[i + 1:]:
            for d in (abs(a[4] - b[4]), abs(a[3] - b[3])):
                if tahmin * 0.7 < d < tahmin * 6:
                    farklar.append(d)
    if len(farklar) < 3:
        return tahmin
    f = np.array(farklar)
    en_iyi, en_puan = tahmin, -1.0
    for p in np.arange(tahmin * 0.75, tahmin * 1.3, 0.25):
        kat = np.maximum(1, np.round(f / p))
        puan = np.exp(-((f - kat * p) / 2.0) ** 2).sum() * np.exp(-((p / tahmin - 1) / 0.3) ** 2)
        if puan > en_puan:
            en_iyi, en_puan = float(p), puan
    return en_iyi


# ---------------------------------------------------------------- tarama
@dataclass
class Bulgu:
    esya: dict
    kutu: tuple
    adet: int
    emin: bool
    yazi: str
    fiyat: dict = field(default_factory=dict)

    @property
    def toplam(self):
        return self.fiyat["en_iyi"] * self.adet

    @property
    def slot(self):
        return self.toplam / self.kare

    @property
    def kare(self):
        return self.esya["width"] * self.esya["height"]

    @property
    def piyasa(self):
        return piyasa(self.esya, self.fiyat)

    def deger(self, tarif=True):
        """Elden cikinca kaybedilecek deger: satis ya da takas/uretim payi."""
        t = self.esya.get("tarif") if tarif else None
        return max(self.fiyat["en_iyi"], t["deger"] if t else 0) * self.adet

    def karar(self, esik, tarif=True):
        if not self.fiyat["en_iyi"]:
            return "yok"  # fiyat verisi yoksa "at" deme
        if self.slot >= esik:
            return "tut"
        if self.deger(tarif) / self.kare >= esik:
            return "sakla"
        p = self.piyasa
        if p and p[0] == "bekle" and self.slot / (1 + p[1]) >= esik:
            return "tut"  # yalnizca gecici olarak ucuz
        return "at"


# icinde baska esya olabilir ya da takili parcalari fiyata girmez
YER_ACMAZ = {"rig", "backpack", "container", "gun", "preset"}


def yer_ac(bulgular, slot, tarif=True, koru=()):
    """En az `slot` kare bosaltan en ucuz secim (bulgu listesi); yetmezse None."""
    aday = [b for b in bulgular if b.emin and b.fiyat["en_iyi"] and id(b) not in koru
            and not YER_ACMAZ & set(b.esya.get("types") or [])]
    if slot < 1 or sum(b.kare for b in aday) < slot:
        return None
    # en[j]: en az j kare bosaltmanin (deger, kare, secim) karsiligi
    en = [(0, 0, ())] + [None] * slot
    for b in aday:
        for j in range(slot, 0, -1):
            o = en[max(0, j - b.kare)]
            if o is not None:
                yeni = (o[0] + b.deger(tarif), o[1] + b.kare, o[2] + (b,))
                if en[j] is None or yeni[:2] < en[j][:2]:
                    en[j] = yeni
    return list(en[slot][2])


def _parcala(db, y):
    """OCR yan yana iki adi birlestirdiyse kelimelerden ayirir."""
    yazi, guven, x0, y0, x1, y1 = y
    if db.adaylar(yazi) or " " not in yazi:
        return [y]
    kelimeler, birim = yazi.split(), (x1 - x0) / len(yazi)

    def bol(i):
        if i == len(kelimeler):
            return []
        for j in range(len(kelimeler), i, -1):
            if sade(" ".join(kelimeler[i:j])) in db.indeks:
                kalan = bol(j)
                if kalan is not None:
                    return [(i, j)] + kalan
        return None
    cikti = []
    for i, j in bol(0) or []:
        bas = len(" ".join(kelimeler[:i])) + (1 if i else 0)
        son = len(" ".join(kelimeler[:j]))
        cikti.append((" ".join(kelimeler[i:j]), guven, x0 + bas * birim, y0, x0 + son * birim, y1))
    return cikti or [y]


def tara(img, db, ikon=ikon_getir):
    """BGR goruntu -> (bulgular, eslesmeyen yazilar)"""
    H, W = img.shape[:2]
    ham = yazilari_oku(img)
    sayilar = [y for y in ham if re.fullmatch(r"\d{1,3}([ .,]?\d{3})*", y[0])]
    adlar = [p for y in ham if y not in sayilar and re.search(r"\w", y[0]) for p in _parcala(db, y)]
    esleme = [(y, db.adaylar(y[0])) for y in adlar]
    p = hucre_boyu([y for y, a in esleme if a and a[0][0] == 1.0] or adlar)

    linkler = {e["gridImageLink"] for _, a in esleme for _, e in a if e.get("gridImageLink")}
    with ThreadPoolExecutor(12) as havuz:
        ikonlar = dict(zip(linkler, havuz.map(ikon, linkler)))

    bulgular, bilinmeyen = [], []
    for y, adaylar in esleme:
        yazi, guven, x0, y0, x1, y1 = y
        secenek = []
        for benz, e in adaylar:
            boyutlar = dict.fromkeys(map(tuple, e.get("boyutlar") or
                                         [(e["width"], e["height"]), (e["height"], e["width"])]))
            for g, b in boyutlar:
                kutu = (int(round(x1 - g * p)), int(round(y0)),
                        int(round(x1)), int(round(y0 + b * p)))
                # goruntu disina tasan ya da adin sigmadigi yerlesim olamaz
                if kutu[0] < -p * 0.15 or kutu[1] < -5 or kutu[2] > W + 5 \
                        or kutu[3] > H + p * 0.15 or x1 - x0 > g * p * 1.12:
                    continue
                kutu = (max(0, kutu[0]), max(0, kutu[1]), min(W, kutu[2]), min(H, kutu[3]))
                resim = ikonlar.get(e.get("gridImageLink"))
                if resim is None:
                    skor = None
                else:
                    yonler = [resim] if e.get("boyutlar") or (g, b) == (e["width"], e["height"]) else [
                        cv2.rotate(resim, cv2.ROTATE_90_CLOCKWISE),
                        cv2.rotate(resim, cv2.ROTATE_90_COUNTERCLOCKWISE)]
                    skor = max(ikon_benzerligi(img, kutu, r) for r in yonler)
                secenek.append((benz, skor, e, kutu))
        if not secenek:
            if guven > 0.8 and len(re.findall(r"[^\W\d_]", yazi)) > 2:
                bilinmeyen.append(yazi)
            continue
        secenek.sort(key=lambda s: -(s[0] + (s[1] if s[1] is not None else 0.0)))
        benz, skor, e, kutu = secenek[0]
        if skor is None:
            # ikon yoksa yalnizca tam ve tek anlamli ad guvenilirdir
            if benz < 1.0 and benz < 0.9:
                bilinmeyen.append(yazi)
                continue
            emin = benz == 1.0 and len({s[2]["id"] for s in secenek}) == 1
        else:
            tek_ad = benz == 1.0 and len({s[2]["id"] for s in secenek}) == 1
            # adi benzersiz kucuk esyayi ikon zayif diye dusurme, "?" ile goster
            kurtar = tek_ad and len(sade(yazi)) >= 4 and e["width"] * e["height"] <= 2
            if (skor < 0.2 and not kurtar) or (benz < 1.0 and skor < IKON_ESIK):
                bilinmeyen.append(yazi)
                continue
            rakip = max((s[1] for s in secenek if s[2]["id"] != e["id"] and s[1] is not None), default=-1.0)
            emin = skor >= IKON_ESIK or (tek_ad and skor >= 0.2) or \
                (benz == 1.0 and skor >= 0.3 and skor - rakip >= 0.15)
        adet = 1
        if {"ammo"} & set(e.get("types") or []) or sade(e["shortName"]) in ("rub", "usd", "eur"):
            for s in sayilar:
                cx, cy = (s[2] + s[4]) / 2, (s[3] + s[5]) / 2
                if kutu[0] < cx < kutu[2] and kutu[3] - p * 0.4 < cy < kutu[3] + 3:
                    adet = max(1, int(re.sub(r"\D", "", s[0])))
        bulgular.append(Bulgu(e, kutu, adet, emin, yazi, fiyat(e, db.oranlar)))
    bulgular.sort(key=lambda b: -b.toplam)
    return bulgular, bilinmeyen


# ---------------------------------------------------------------- cizim
def kisa(n):
    if n >= 999_500:
        return f"{n / 1e6:.2f}M"
    return f"{n / 1000:.0f}K" if n >= 10_000 else (f"{n / 1000:.1f}K" if n >= 1000 else f"{n:.0f}")


@functools.lru_cache(64)
def yazi_tipi(boy):
    for ad in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(ad, boy)
        except OSError:
            pass
    return ImageFont.load_default(boy)


def ciz(img, bulgular, alan, esik=0, yazi_boyu=13, tarif=True, cikar=()):
    """Goruntuyu alana sigdirir, fiyatlari son boyutta yazar ki kucultulunce bozulmasin."""
    olcek = min(alan[0] / img.shape[1], alan[1] / img.shape[0], 3)
    im = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).resize(
        (max(1, int(img.shape[1] * olcek)), max(1, int(img.shape[0] * olcek))), Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(im, "RGBA")
    for b in sorted(bulgular, key=lambda b: -b.esya["width"] * b.esya["height"]):
        x0, y0, x1, y1 = (v * olcek for v in b.kutu)
        if x1 - x0 < 6 or y1 - y0 < 6:
            continue
        karar = "cikar" if id(b) in cikar else b.karar(esik, tarif)
        renk = {"at": (255, 107, 94), "yok": (170, 170, 170), "tut": (125, 220, 138),
                "sakla": (110, 180, 255), "cikar": (255, 150, 40)}[karar]
        if karar == "cikar":
            d.rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1), fill=renk + (70,))
        metin = kisa(b.toplam) + ("" if b.emin else "?") if karar != "yok" else "-"
        f = yazi_tipi(int(max(yazi_boyu, min(x1 - x0, y1 - y0, 110) * 0.22)))
        while f.size > 9 and d.textlength(metin, font=f) > x1 - x0 - 6:
            f = yazi_tipi(f.size - 1)
        g, yuk = d.textlength(metin, font=f), f.size + 4
        d.rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1), outline=renk + (190,), width={"at": 2, "cikar": 4}.get(karar, 1))
        d.rectangle((x0 + 1, y1 - yuk - 1, x0 + g + 7, y1 - 1), fill=(0, 0, 0, 225))
        d.text((x0 + 4, y1 - yuk / 2 - 1), metin, font=f, fill=renk, anchor="lm")
    return im
