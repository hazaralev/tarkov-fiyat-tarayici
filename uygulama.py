"""Tarkov Envanter Fiyat Tarayici - pencere."""
import json
import os
import queue
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, ttk

if sys.stdout is None:  # pythonw ile konsol yoktur
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")

import cv2
import numpy as np
from PIL import Image, ImageGrab, ImageTk

import tarayici as t

AYAR = Path(__file__).resolve().parent / "ayarlar.json"
ZEMIN, PANEL, SATIR = "#15171a", "#1d2024", "#24282d"
YAZI, SOLUK, VURGU, KIRMIZI, YESIL = "#eceae5", "#a5a59f", "#ffc43d", "#ff6b5e", "#7ddc8a"
DILLER = ["en", "tr", "ru", "de", "fr", "es", "it", "pl", "pt", "cs", "hu", "ro", "sk"]
VARSAYILAN_ESIK = 20_000


def para(n):
    return "-" if not n else f"{int(round(n)):,}".replace(",", ".") + " ₽"


class Uygulama(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Tarkov Fiyat Tarayıcı")
        self.olcek = max(1.0, self.winfo_fpixels("1i") / 96)  # Windows ekran olceklemesi
        g = min(int(1280 * self.olcek), self.winfo_screenwidth() - 40)
        y = min(int(760 * self.olcek), self.winfo_screenheight() - 90)
        self.geometry(f"{g}x{y}")
        self.minsize(int(g * 0.6), int(y * 0.55))
        self.configure(bg=ZEMIN)
        try:
            ayar = json.loads(AYAR.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            ayar = {}
        self.mod = ayar.get("oyun_modu", "PVE")
        self.dil = ayar.get("dil", "en")
        self.anahtar = ayar.get("market_anahtari", "")
        self.ustte = bool(ayar.get("ustte", False))
        try:
            self.esik = max(0, int(ayar.get("slot_esigi", VARSAYILAN_ESIK)))
        except (TypeError, ValueError):
            self.esik = VARSAYILAN_ESIK
        self.kuyruk, self.db = queue.Queue(), None
        self.goruntu, self.bgr, self.bulgu = None, None, []
        self.siralama, self.ters = "slot", False  # atilacaklar en ustte
        self.mesgul = False
        self._stil()
        self._arayuz()
        self.attributes("-topmost", self.ustte)
        for tus in ("<Control-v>", "<Control-V>"):  # Caps Lock acikken de calissin
            self.bind(tus, self._ctrl_v)
        self.protocol("WM_DELETE_WINDOW", self.kapat)
        self.after(100, self._kuyruk_oku)

    def px(self, n):
        return int(round(n * self.olcek))

    # ---- gorunum
    def _stil(self):
        self.f = tkfont.Font(self, family="Segoe UI", size=11)
        self.fk = tkfont.Font(self, family="Segoe UI", size=11, weight="bold")
        self.fb = tkfont.Font(self, family="Segoe UI", size=15, weight="bold")
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=ZEMIN, foreground=YAZI, font=self.f, bordercolor=ZEMIN,
                    lightcolor=ZEMIN, darkcolor=ZEMIN, troughcolor=PANEL)
        s.configure("TButton", background="#363b42", foreground=YAZI, borderwidth=0,
                    padding=(self.px(14), self.px(7)))
        s.map("TButton", background=[("active", "#474e57")])
        s.configure("Ana.TButton", background=VURGU, foreground="#1a1a1a", font=self.fk)
        s.map("Ana.TButton", background=[("active", "#ffd470")])
        s.configure("TCheckbutton", indicatorsize=self.px(14), indicatormargin=self.px(4))
        s.map("TCheckbutton", background=[("active", ZEMIN)])
        for w in ("TCombobox", "TEntry"):
            s.configure(w, fieldbackground=SATIR, background="#363b42", foreground=YAZI,
                        insertcolor=YAZI, arrowcolor=YAZI, arrowsize=self.px(14),
                        bordercolor="#474e57", padding=self.px(5))
        s.map("TCombobox", fieldbackground=[("readonly", SATIR)], foreground=[("readonly", YAZI)])
        self.option_add("*TCombobox*Listbox.font", self.f)
        s.configure("TNotebook", borderwidth=0, tabmargins=(self.px(12), self.px(8), 0, 0))
        s.configure("TNotebook.Tab", background=ZEMIN, foreground=SOLUK, borderwidth=1,
                    bordercolor=ZEMIN, lightcolor=ZEMIN, padding=(self.px(18), self.px(7)))
        s.map("TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", YAZI)],
              expand=[("selected", (0, 0, 0, 0))],
              padding=[("selected", (self.px(18), self.px(7)))],
              bordercolor=[("selected", VURGU)], lightcolor=[("selected", PANEL)])
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=YAZI,
                    rowheight=int(self.f.metrics("linespace") * 1.65), borderwidth=0)
        s.configure("Treeview.Heading", background=SATIR, foreground=SOLUK, relief="flat",
                    padding=(self.px(6), self.px(6)))
        s.map("Treeview.Heading", background=[("active", "#363b42")])
        s.map("Treeview", background=[("selected", "#424a55")])
        s.configure("Vertical.TScrollbar", background="#363b42", arrowcolor=SOLUK,
                    arrowsize=self.px(13))

    def _arayuz(self):
        self.defter = ttk.Notebook(self)
        self.defter.pack(fill="both", expand=True)
        self.sayfa_tara = ttk.Frame(self.defter, padding=(self.px(12), self.px(10)))
        self.sayfa_ayar = ttk.Frame(self.defter, padding=(self.px(28), self.px(24)))
        self.defter.add(self.sayfa_tara, text="Tarama")
        self.defter.add(self.sayfa_ayar, text="Ayarlar")
        self._tarama_sayfasi(self.sayfa_tara)
        self._ayar_sayfasi(self.sayfa_ayar)

    def _tarama_sayfasi(self, sayfa):
        ust = ttk.Frame(sayfa)
        ust.pack(fill="x", pady=(0, self.px(10)))
        ttk.Button(ust, text="Yapıştır (Ctrl+V)", style="Ana.TButton", command=self.yapistir).pack(side="left")
        ttk.Button(ust, text="Dosya aç", command=self.dosya_ac).pack(side="left", padx=self.px(8))
        self.toplam = ttk.Label(ust, foreground=VURGU, font=self.fb)
        self.toplam.pack(side="right")
        self.ozet = ttk.Label(ust, foreground=KIRMIZI, font=self.fk)
        self.ozet.pack(side="right", padx=self.px(18))

        self.durum = ttk.Label(sayfa, foreground=SOLUK,
                               text="SS al (Win+Shift+S), sonra bu pencerede Ctrl+V ile yapıştır.")
        self.durum.pack(side="bottom", fill="x", pady=(self.px(8), 0))

        orta = ttk.Frame(sayfa)
        orta.pack(fill="both", expand=True)
        orta.rowconfigure(0, weight=1)
        orta.columnconfigure(0, weight=9, uniform="o")
        orta.columnconfigure(1, weight=11, uniform="o")
        self.tuval = tk.Label(orta, bg=PANEL)
        self.tuval.grid(row=0, column=0, sticky="nsew", padx=(0, self.px(10)))
        self.tuval.bind("<Configure>", lambda _: self._resim_goster())
        sag = ttk.Frame(orta)
        sag.grid(row=0, column=1, sticky="nsew")
        sag.grid_propagate(False)
        sag.rowconfigure(0, weight=1)
        sag.columnconfigure(0, weight=1)
        # genislikler yazi boyuna gore olculur, hicbir ekranda kesilmez
        sutunlar = (("karar", "Karar", "AT ?  ", "center"), ("ad", "Eşya", "Emergency Water", "w"),
                    ("slot", "Slot başı", "1.000.000 ₽ ", "e"), ("toplam", "Toplam", "1.000.000 ₽ ", "e"),
                    ("nereye", "Sat", "Peacekeeper ", "w"))
        self.tablo = ttk.Treeview(sag, columns=[s[0] for s in sutunlar], show="headings",
                                  selectmode="browse")
        for k, baslik, ornek, a in sutunlar:
            en = self.fk.measure(ornek) + self.px(14)
            self.tablo.heading(k, text=baslik, anchor=a, command=lambda k=k: self._sirala(k))
            self.tablo.column(k, width=en, minwidth=en, anchor=a, stretch=(k == "ad"))
        self.tablo.tag_configure("cift", background=SATIR)
        self.tablo.tag_configure("at", foreground=KIRMIZI, font=self.fk)
        self.tablo.tag_configure("yok", foreground=SOLUK)
        cubuk = ttk.Scrollbar(sag, command=self.tablo.yview)
        self.tablo.configure(yscrollcommand=cubuk.set)
        self.tablo.grid(row=0, column=0, sticky="nsew")
        cubuk.grid(row=0, column=1, sticky="ns")
        self.detay = ttk.Label(sag, foreground=SOLUK, text="Ayrıntı için bir satıra tıkla.",
                               justify="left", padding=(self.px(6), self.px(8)))
        self.detay.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.detay.bind("<Configure>", lambda e: self.detay.configure(wraplength=e.width - self.px(14)))
        self.tablo.bind("<<TreeviewSelect>>", lambda _: self._detay())

    def _ayar_sayfasi(self, sayfa):
        self.v_esik = tk.StringVar(value=f"{self.esik:,}".replace(",", "."))
        self.v_mod = tk.StringVar(value=self.mod)
        self.v_dil = tk.StringVar(value=self.dil)
        self.v_anahtar = tk.StringVar(value=self.anahtar)
        self.v_ustte = tk.BooleanVar(value=self.ustte)

        def satir(n, ad, kutu, aciklama):
            ttk.Label(sayfa, text=ad, font=self.fk).grid(row=n * 2, column=0, sticky="w",
                                                         padx=(0, self.px(24)))
            kutu.grid(row=n * 2, column=1, sticky="w")
            ttk.Label(sayfa, text=aciklama, foreground=SOLUK).grid(
                row=n * 2 + 1, column=1, sticky="w", pady=(self.px(3), self.px(18)))
        e = ttk.Entry(sayfa, textvariable=self.v_esik, width=12, font=self.f, justify="right")
        e.bind("<Return>", lambda _: self.ayar_kaydet())
        satir(0, "En az slot başı fiyat (₽)", e,
              "Slot başı değeri bunun altında kalan eşya kırmızı görünür ve AT yazar. 0 yazarsan kapanır.")
        satir(1, "Oyun modu", ttk.Combobox(sayfa, textvariable=self.v_mod, values=["PVE", "PVP"], width=8,
                                           state="readonly", font=self.f), "Fiyatların alınacağı mod.")
        satir(2, "Oyun dili", ttk.Combobox(sayfa, textvariable=self.v_dil, values=DILLER, width=8,
                                           state="readonly", font=self.f), "Eşya adlarının oyundaki dili.")
        satir(3, "Tarkov Market anahtarı", ttk.Entry(sayfa, textvariable=self.v_anahtar, width=44, show="•",
                                                     font=self.f),
              "Yalnızca bu bilgisayarda saklanır. Boşsa tarkov.dev fiyatları kullanılır.")
        satir(4, "Pencere", ttk.Checkbutton(sayfa, text="Hep üstte tut", variable=self.v_ustte), "")
        alt = ttk.Frame(sayfa)
        alt.grid(row=10, column=1, sticky="w")
        ttk.Button(alt, text="Kaydet", style="Ana.TButton", command=self.ayar_kaydet).pack(side="left")
        self.ayar_durum = ttk.Label(alt, foreground=KIRMIZI)
        self.ayar_durum.pack(side="left", padx=self.px(14))

    # ---- ayarlar
    def ayar_kaydet(self):
        ham = "".join(c for c in self.v_esik.get().lower() if c not in " .,₽")
        if ham.endswith("k"):  # 20k da yazilabilsin
            ham = ham[:-1] + "000"
        if not ham.isdigit():
            self.ayar_durum["text"] = "Fiyat için yalnızca sayı yaz, örneğin 20000."
            return
        self.ayar_durum["text"] = ""
        self.esik = int(ham)
        self.v_esik.set(f"{self.esik:,}".replace(",", "."))
        yeni = (self.v_mod.get(), self.v_dil.get(), self.v_anahtar.get().strip())
        yeniden = yeni != (self.mod, self.dil, self.anahtar)
        self.mod, self.dil, self.anahtar = yeni
        self.ustte = self.v_ustte.get()
        self.attributes("-topmost", self.ustte)
        self._diske_yaz()
        self.defter.select(self.sayfa_tara)
        if yeniden and self.goruntu is not None:
            self.tara(self.goruntu)
        else:
            self._tabloyu_doldur()
            self._resim_goster()

    def _diske_yaz(self):
        try:
            AYAR.write_text(json.dumps(dict(oyun_modu=self.mod, dil=self.dil, ustte=self.ustte,
                                            slot_esigi=self.esik, market_anahtari=self.anahtar)),
                            encoding="utf-8")
        except OSError as e:
            self.durum["text"] = f"Ayarlar kaydedilemedi: {e}"

    # ---- goruntu girisi
    def _ctrl_v(self, olay):
        if isinstance(olay.widget, (tk.Entry, ttk.Entry)):
            return  # ayarlarda metin yapistiriliyor
        self.yapistir()

    def _pano(self):
        try:
            im = ImageGrab.grabclipboard()
            if isinstance(im, list):  # Gezgin'den kopyalanan dosya
                yol = next((p for p in im if str(p).lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp"))), None)
                im = Image.open(yol) if yol else None
            return im.convert("RGB") if im is not None else None
        except Exception:
            return None  # pano baska programda acik olabilir

    def yapistir(self):
        self.defter.select(self.sayfa_tara)
        im = self._pano()
        if im is None:
            self.durum["text"] = "Panoda görüntü yok. Önce Win+Shift+S ile SS al."
            return
        self.tara(im)

    def dosya_ac(self):
        yol = filedialog.askopenfilename(filetypes=[("Görüntü", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if yol:
            try:
                self.tara(Image.open(yol).convert("RGB"))
            except OSError:
                self.durum["text"] = "Bu dosya görüntü olarak açılamadı."

    # ---- tarama
    def tara(self, im):
        if self.mesgul:
            self.durum["text"] = "Önceki tarama sürüyor, birazdan tekrar dene."
            return
        self.mesgul, self.goruntu = True, im
        self.durum["text"] = "Taranıyor… (ilk seferde fiyatlar ve ikonlar iner, biraz sürebilir)"
        mod = "pve" if self.mod == "PVE" else "regular"
        threading.Thread(target=self._isle, args=(im, mod, self.dil, self.anahtar), daemon=True).start()

    def _isle(self, im, mod, dil, anahtar):
        try:
            db = self.db
            if db is None or (db.mod, db.dil, db.anahtar) != (mod, dil, anahtar) or db.eski_mi():
                db = self.db = t.Veritabani(mod, dil, anahtar)
            bgr = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
            bulgu, bilinmeyen = t.tara(bgr, db)
            self.kuyruk.put(("tamam", bgr, bulgu, bilinmeyen, db.uyari, db.kaynak,
                             "PVE" if mod == "pve" else "PVP"))
        except Exception as e:
            self.kuyruk.put(("hata", str(e)))

    def _kuyruk_oku(self):
        try:
            while True:
                m = self.kuyruk.get_nowait()
                self.mesgul = False
                if m[0] == "hata":
                    self.durum["text"] = "Hata: " + m[1][:140]
                else:
                    self._goster(*m[1:])
        except queue.Empty:
            pass
        self.after(100, self._kuyruk_oku)

    # ---- sonuc
    def _goster(self, bgr, bulgu, bilinmeyen, uyari, kaynak, mod):
        self.bgr, self.bulgu = bgr, bulgu
        self._resim_goster()
        self._tabloyu_doldur()
        notlar = [f"{len(bulgu)} eşya", f"fiyat: {kaynak} ({mod})"]
        belirsiz = sum(not b.emin for b in bulgu)
        if uyari:
            notlar.append(uyari)
        if belirsiz:
            notlar.append(f"{belirsiz} tanesi kesin değil (?)")
        if bilinmeyen:
            tekil = list(dict.fromkeys(bilinmeyen))
            notlar.append("tanınmayan: " + ", ".join(tekil[:4]) + ("…" if len(tekil) > 4 else ""))
        self.durum["text"] = "  •  ".join(notlar)

    def _satirlar(self):
        """Ayni esyalari tek satirda toplar."""
        grup = {}
        for b in self.bulgu:
            grup.setdefault((b.esya["id"], b.emin, round(b.slot)), []).append(b)
        satirlar = list(grup.values())
        anahtar = {"ad": lambda s: s[0].esya["name"].casefold(), "nereye": lambda s: s[0].fiyat["nereye"],
                   "toplam": lambda s: sum(b.toplam for b in s)}.get(self.siralama, lambda s: s[0].slot)
        return sorted(satirlar, key=anahtar, reverse=self.ters)

    def _sirala(self, k):
        k = "slot" if k == "karar" else k
        self.ters = not self.ters if k == self.siralama else False
        self.siralama = k
        self._tabloyu_doldur()

    def _tabloyu_doldur(self):
        self.tablo.delete(*self.tablo.get_children())
        self.satirlar = {}
        for n, s in enumerate(self._satirlar()):
            b = s[0]
            etiket = ["cift"] if n % 2 else []
            soru = "" if b.emin else " ?"
            karar = {"at": "AT" + soru, "tut": "", "yok": "-"}[b.karar(self.esik)]
            if b.karar(self.esik) != "tut":
                etiket.append(b.karar(self.esik))
            adet = sum(x.adet for x in s)
            ad = (f"{adet}x " if adet > 1 else "") + b.esya["name"] + soru
            iid = self.tablo.insert("", "end", tags=etiket, values=(
                karar, ad, para(b.slot), para(sum(x.toplam for x in s)), b.fiyat["nereye"]))
            self.satirlar[iid] = b
        at = [b for b in self.bulgu if b.karar(self.esik) == "at"]
        self.ozet["text"] = f"At: {len(at)} eşya" if at else ""
        self.toplam["text"] = "Toplam ≈ " + para(sum(b.toplam for b in self.bulgu)) if self.bulgu else ""
        self.detay["text"] = "Ayrıntı için bir satıra tıkla." if self.bulgu else ""

    def _detay(self):
        sec = self.tablo.selection()
        if not sec:
            return
        b = self.satirlar[sec[0]]
        f, e = b.fiyat, b.esya
        kare = f"{e['width'] * e['height']} slot"
        trader = f"{para(f['trader'])} ({f['trader_ad']})" if f["trader"] else "yok"
        flea = f"{para(f['flea'])}, vergiden sonra {para(f['net'])}" if f["flea"] else "satılamıyor / veri yok"
        self.detay["text"] = f"{e['name']}  •  {kare}\nFlea: {flea}  •  Trader: {trader}"

    def _resim_goster(self):
        if self.bgr is None:
            return
        g, y = self.tuval.winfo_width() - 8, self.tuval.winfo_height() - 8
        if g < 60 or y < 60:
            return
        self._foto = ImageTk.PhotoImage(t.ciz(self.bgr, self.bulgu, (g, y), self.esik, self.px(13)))
        self.tuval.configure(image=self._foto)

    def kapat(self):
        self._diske_yaz()
        self.destroy()


if __name__ == "__main__":
    try:  # yuksek DPI ekranlarda bulanik gorunmesin
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    Uygulama().mainloop()
