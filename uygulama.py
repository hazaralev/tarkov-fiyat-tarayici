"""Tarkov Envanter Fiyat Tarayici - pencere."""
import json
import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

if sys.stdout is None:  # pythonw ile konsol yoktur
    sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")

import cv2
import numpy as np
from PIL import Image, ImageGrab, ImageTk

import tarayici as t

AYAR = Path(__file__).resolve().parent / "ayarlar.json"
ZEMIN, PANEL, YAZI, SOLUK, VURGU = "#15171a", "#1f2226", "#e8e6e1", "#9a9a94", "#ffc43d"
DILLER = ["en", "tr", "ru", "de", "fr", "es", "it", "pl", "pt", "cs", "hu", "ro", "sk"]


def para(n):
    return "-" if not n else f"{int(n):,}".replace(",", ".") + " ₽"


class Uygulama(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Tarkov Fiyat Tarayıcı")
        self.geometry("1240x720")
        self.minsize(820, 480)
        self.configure(bg=ZEMIN)
        try:
            ayar = json.loads(AYAR.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            ayar = {}
        self.mod = tk.StringVar(value=ayar.get("oyun_modu", "PVE"))
        self.dil = tk.StringVar(value=ayar.get("dil", "en"))
        self.ustte = tk.BooleanVar(value=ayar.get("ustte", False))
        self.anahtar = ayar.get("market_anahtari", "")
        self.kuyruk, self.db, self.sonuc, self.goruntu = queue.Queue(), None, None, None
        self.mesgul = False
        self._stil()
        self._arayuz()
        self.attributes("-topmost", self.ustte.get())
        for tus in ("<Control-v>", "<Control-V>"):  # Caps Lock acikken de calissin
            self.bind(tus, lambda _: self.yapistir())
        self.protocol("WM_DELETE_WINDOW", self.kapat)
        self.after(100, self._kuyruk_oku)

    def _stil(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=ZEMIN, foreground=YAZI, font=("Segoe UI", 10))
        s.configure("TButton", background="#33373d", foreground=YAZI, borderwidth=0, padding=(12, 6))
        s.map("TButton", background=[("active", "#444a52")])
        s.configure("TCheckbutton", background=ZEMIN, foreground=YAZI)
        s.map("TCheckbutton", background=[("active", ZEMIN)])
        s.configure("TCombobox", fieldbackground=PANEL, background="#33373d",
                    foreground=YAZI, arrowcolor=YAZI, borderwidth=0)
        s.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", YAZI)])
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=YAZI,
                    rowheight=26, borderwidth=0)
        s.configure("Treeview.Heading", background="#2a2e33", foreground=SOLUK, relief="flat")
        s.map("Treeview", background=[("selected", "#3a4048")])

    def _arayuz(self):
        ust = ttk.Frame(self, padding=(12, 10))
        ust.pack(fill="x")
        ttk.Button(ust, text="Yapıştır (Ctrl+V)", command=self.yapistir).pack(side="left")
        ttk.Button(ust, text="Dosya aç", command=self.dosya_ac).pack(side="left", padx=8)
        ttk.Button(ust, text="Tarkov Market anahtarı", command=self.anahtar_sor).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(ust, text="Hep üstte", variable=self.ustte,
                        command=lambda: self.attributes("-topmost", self.ustte.get())).pack(side="left")
        for ad, degisken, degerler in (("Oyun dili", self.dil, DILLER), ("Mod", self.mod, ["PVE", "PVP"])):
            k = ttk.Combobox(ust, textvariable=degisken, values=degerler, width=5, state="readonly")
            k.pack(side="right")
            k.bind("<<ComboboxSelected>>", lambda _: self._yeniden())
            ttk.Label(ust, text=ad, foreground=SOLUK).pack(side="right", padx=(12, 6))

        alt = ttk.Frame(self, padding=(12, 8))
        alt.pack(side="bottom", fill="x")
        self.durum = ttk.Label(alt, foreground=SOLUK,
                               text="SS al (Win+Shift+S), sonra bu pencerede Ctrl+V ile yapıştır.")
        self.durum.pack(side="left")
        self.toplam = ttk.Label(alt, text="", foreground=VURGU, font=("Segoe UI", 15, "bold"))
        self.toplam.pack(side="right")

        orta = tk.PanedWindow(self, bg=ZEMIN, sashwidth=6, borderwidth=0)
        orta.pack(fill="both", expand=True, padx=12)
        self.tuval = tk.Label(orta, bg=PANEL)
        self.tuval.bind("<Configure>", lambda _: self._resim_goster())
        orta.add(self.tuval, width=500, stretch="always")
        sag = ttk.Frame(orta)
        sutunlar = (("ad", "Eşya", 190, "w"), ("adet", "Adet", 45, "e"), ("flea", "Flea", 90, "e"),
                    ("trader", "Trader", 150, "e"), ("sat", "Nereye sat", 80, "w"),
                    ("slot", "Slot başı", 90, "e"))
        self.tablo = ttk.Treeview(sag, columns=[s[0] for s in sutunlar], show="headings")
        for k, b, g, a in sutunlar:
            self.tablo.heading(k, text=b, anchor=a)
            self.tablo.column(k, width=g, minwidth=40, anchor=a, stretch=(k == "ad"))
        cubuk = ttk.Scrollbar(sag, command=self.tablo.yview)
        self.tablo.configure(yscrollcommand=cubuk.set)
        cubuk.pack(side="right", fill="y")
        self.tablo.pack(fill="both", expand=True)
        orta.add(sag, width=710, stretch="always")

    # ---- goruntu girisi
    def _pano(self):
        try:
            im = ImageGrab.grabclipboard()
            if isinstance(im, list):  # Gezgin'den kopyalanan dosya
                yol = next((p for p in im if str(p).lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp"))), None)
                im = Image.open(yol) if yol else None
            if im is None:
                return None
            return im.convert("RGB")
        except Exception:
            return None  # pano baska programda acik olabilir

    def yapistir(self):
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

    def anahtar_sor(self):
        yeni = simpledialog.askstring(
            "Tarkov Market", "API anahtarını yapıştır.\nBoş bırakırsan tarkov.dev kullanılır.",
            show="•", initialvalue=self.anahtar, parent=self)
        if yeni is not None:
            self.anahtar = yeni.strip()
            self._kaydet()
            self.durum["text"] = "Kaynak: " + ("tarkov-market.com" if self.anahtar else "tarkov.dev")
            self._yeniden()

    def _yeniden(self):
        if self.goruntu is not None:
            self.tara(self.goruntu)

    # ---- tarama
    def tara(self, im):
        if self.mesgul:
            self.durum["text"] = "Önceki tarama sürüyor, birazdan tekrar dene."
            return
        self.mesgul, self.goruntu = True, im
        self.durum["text"] = "Taranıyor… (ilk seferde fiyatlar ve ikonlar iner, biraz sürebilir)"
        mod = "pve" if self.mod.get() == "PVE" else "regular"
        threading.Thread(target=self._isle, args=(im, mod, self.dil.get(), self.anahtar), daemon=True).start()

    def _isle(self, im, mod, dil, anahtar):
        try:
            db = self.db
            if db is None or (db.mod, db.dil, db.anahtar) != (mod, dil, anahtar) or db.eski_mi():
                db = self.db = t.Veritabani(mod, dil, anahtar)
            bgr = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
            bulgu, bilinmeyen = t.tara(bgr, db)
            self.kuyruk.put(("tamam", bulgu, bilinmeyen, t.ciz(bgr, bulgu), db.uyari, db.kaynak,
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

    def _goster(self, bulgu, bilinmeyen, resim, uyari, kaynak, mod):
        self.sonuc = resim
        self._resim_goster()
        self.tablo.delete(*self.tablo.get_children())
        for b in bulgu:
            f = b.fiyat
            self.tablo.insert("", "end", values=(
                b.esya["name"] + ("" if b.emin else "  (?)"), b.adet, para(f["flea"]),
                f"{para(f['trader'])} {f['trader_ad']}" if f["trader"] else "-", f["nereye"], para(b.slot)))
        self.toplam["text"] = "Toplam ≈ " + para(sum(b.toplam for b in bulgu)) if bulgu else ""
        notlar = [f"{len(bulgu)} eşya bulundu", f"fiyat: {kaynak} ({mod})"]
        belirsiz = sum(not b.emin for b in bulgu)
        if belirsiz:
            notlar.append(f"{belirsiz} tanesi kesin değil (?)")
        if bilinmeyen:
            notlar.append("tanınmayan: " + ", ".join(bilinmeyen[:5]) + ("…" if len(bilinmeyen) > 5 else ""))
        if uyari:
            notlar.append(uyari)
        self.durum["text"] = "  •  ".join(notlar)

    def _resim_goster(self):
        if self.sonuc is None:
            return
        g, y = max(50, self.tuval.winfo_width() - 8), max(50, self.tuval.winfo_height() - 8)
        im = self.sonuc.copy()
        im.thumbnail((g, y), Image.Resampling.LANCZOS)
        self._foto = ImageTk.PhotoImage(im)
        self.tuval.configure(image=self._foto)

    def _kaydet(self):
        try:
            AYAR.write_text(json.dumps(dict(oyun_modu=self.mod.get(), dil=self.dil.get(),
                                            ustte=self.ustte.get(),
                                            market_anahtari=self.anahtar)), encoding="utf-8")
        except OSError:
            pass

    def kapat(self):
        self._kaydet()
        self.destroy()


if __name__ == "__main__":
    try:  # yuksek DPI ekranlarda bulanik gorunmesin
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    Uygulama().mainloop()
