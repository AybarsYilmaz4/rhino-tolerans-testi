#! python3
# -*- coding: utf-8 -*-
"""Tolerans Testi'nin sınanması: olasılığı formülle bilinen geçmeler ve ölçüsü bilinen delikler. Rhino komut satırına:

    _-RunPythonScript "C:\\...\\rhino-tolerans-testi\\testler\\sinama.py"

Delik ve mil hatası ±a aralığında düzgün dağılırsa, c boşluğunun kapanma olasılığı (2a - c)² / (8a²) olur (0 <= c <= 2a).
Açık modele dokunmaz. Sonuç komut geçmişine yazılır (F2).
"""
import importlib.util
import math
import os
import sys
import traceback

import Rhino
import Rhino.Geometry as rg
import System

BURASI = os.path.dirname(os.path.abspath(__file__))


def arac_yukle(dosya):
    """Aracı, penceresini açmadan yükler."""
    eski, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        t = importlib.util.spec_from_file_location("sinanan_" + dosya[:-3], os.path.join(os.path.dirname(BURASI), dosya))
        m = importlib.util.module_from_spec(t)
        t.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = eski


def kutu(x0, x1, y0, y1, z0, z1):
    return rg.Brep.CreateFromBox(rg.BoundingBox(x0, y0, z0, x1, y1, z1))


def silindir(r, z0, z1, x=0.0, y=0.0):
    return rg.Cylinder(rg.Circle(rg.Plane(rg.Point3d(x, y, z0), rg.Vector3d.ZAxis), r), z1 - z0).ToBrep(True, True)


def cikar(a, *digerleri):
    for b in digerleri:
        a = rg.Brep.CreateBooleanDifference(a, b, 0.001)[0]
    return a


def birlestir(*parcalar):
    return rg.Brep.CreateBooleanUnion(list(parcalar), 0.001)[0]


class Belge(object):
    """Ekranda görünmeyen geçici belge. Sınama, Rhino'da açık duran modele dokunmaz."""

    def __init__(self, birim=Rhino.UnitSystem.Millimeters):
        self.belge = Rhino.RhinoDoc.CreateHeadless(None)
        self.belge.ModelUnitSystem = birim

    def __enter__(self):
        return self.belge

    def __exit__(self, *_):
        self.belge.Dispose()


def oznitelik(belge, ad, katman="Parçalar"):
    oz, l = Rhino.DocObjects.ObjectAttributes(), belge.Layers.FindName(katman)
    oz.Name = ad
    oz.LayerIndex = l.Index if l is not None else belge.Layers.Add(katman, System.Drawing.Color.Black)
    return oz


def ekle(belge, geometri, ad, katman="Parçalar"):
    return belge.Objects.Add(geometri, oznitelik(belge, ad, katman))


class Sinama(object):
    """Karşılaştırmaları toplar, sonunda kaçının doğru çıktığını yazar."""

    def __init__(self):
        self.satirlar = []

    def bak(self, ad, beklenen, bulunan, birim="", pay=None):
        """pay: izin verilen fark; yazılmazsa binde bir"""
        iyi = abs(beklenen - bulunan) <= (1e-3 * max(1.0, abs(beklenen)) if pay is None else pay)
        self.satirlar.append((iyi, "%-52s beklenen %10.3f   bulunan %10.3f %s" % (ad, beklenen, bulunan, birim)))

    def esit(self, ad, beklenen, bulunan):
        self.satirlar.append((beklenen == bulunan, "%-52s %s" % (ad, bulunan if beklenen == bulunan else "beklenen: %s, bulunan: %s" % (beklenen, bulunan))))

    def yaz(self):
        for iyi, metin in self.satirlar:
            print(("tamam  " if iyi else "HATA   ") + metin.rstrip())
        print("%d karşılaştırmadan %d doğru" % (len(self.satirlar), sum(1 for iyi, _ in self.satirlar if iyi)))
        return all(iyi for iyi, _ in self.satirlar)


def calistir():
    T, s, n, a = arac_yukle("tolerans_testi.py"), Sinama(), 200000, 0.25

    def gecme(bosluk, adet=1):
        g = T.Gecme("deneme", "", "", 10 + bosluk, 10.0, adet)
        g.delik_hatasi, g.mil_hatasi = [-a, a], [-a, a]
        return g
    olasilik = lambda c: (2 * a - c) ** 2 / (8 * a * a)
    pay = lambda p: 100 * (4 * math.sqrt(p * (1 - p) / n) + 1e-9)                      # rastgele çekilişte dört standart sapma

    # 1) formülle karşılaştırma
    for c in (0.0, 0.1, 0.2, 0.35, 0.5):
        s.bak("%.2f mm boşluk: sıkışan takım" % c, 100 * olasilik(c), 100.0 * T.dene([gecme(c)], n)["birlesmeyen"] / n, "%", pay(olasilik(c)))
    p = 1 - (1 - olasilik(0.2)) ** 3
    s.bak("aynı geçmeden üç tane, en az biri sıkışır", 100 * p, 100.0 * T.dene([gecme(0.2, 3)], n)["birlesmeyen"] / n, "%", pay(p))
    g = gecme(0.2)
    g.en_cok = 0.3                                                                     # 0,3 mm'den bol olan da kusurlu sayılır
    r = T.dene([g], n)["gecmeler"][0]
    s.bak("0,3 mm'den bol kalan takım", 100 * (2 * a - 0.1) ** 2 / (8 * a * a), 100.0 * r["gevsek"] / n, "%", pay(0.32))
    s.bak("önerilen ek çap, 0,2 mm boşlukta", 0.30, T.gereken_ek(-0.30, 0.0), "mm")
    s.esit("aynı ayar aynı sonucu verir", T.dene([gecme(0.2)], 20000)["birlesmeyen"], T.dene([gecme(0.2)], 20000)["birlesmeyen"])

    # 2) geçmeleri modelden bulma
    levha = kutu(-30, 30, -20, 20, 0, 10)
    with Belge() as belge:
        ekle(belge, cikar(levha, silindir(3.2, -1, 11, -15), silindir(3.2, -1, 11, 15)), "Levha")
        ekle(belge, birlestir(kutu(-25, 25, -10, 10, 10, 14), silindir(3.0, -2, 11, -15), silindir(3.0, -2, 11, 15)), "Çatal")      # iki pimli tek parça
        ekle(belge, silindir(3.0, -5, 15, 0, 60), "Boştaki pim")
        L = T.gecmeleri_bul(T.parcalari_oku(belge)[0], 0.01)
    s.esit("modelde bulunan geçme", [("Levha ← Çatal", 2)], [(g.ad, g.adet) for g in L])
    s.bak("bulunan delik çapı", 6.4, L[0].delik, "mm")
    s.bak("bulunan mil çapı", 6.0, L[0].mil, "mm")
    s.esit("STL payı, toleransın iki katını geçmez", True, 0 < L[0].stl_payi <= 0.0201)

    # 3) iki yarımdan oluşan delik tek delik sayılır; eğik eksenli geçme de bulunur
    yarim = [cikar(kutu(x0, x1, -20, 20, 0, 10), silindir(3.2, -1, 11)) for x0, x1 in ((-30, 0), (0, 30))]
    delikli, mil = rg.Brep.JoinBreps(yarim, 0.001), silindir(3.0, -2, 12)
    delikli = birlestir(*yarim) if len(delikli) != 1 or not delikli[0].IsSolid else delikli[0]
    don = rg.Transform.Rotation(math.radians(35), rg.Vector3d(1, 2, 0.5), rg.Point3d(7, 3, 1))
    with Belge(Rhino.UnitSystem.Inches) as belge:
        for g, ad in ((delikli, "Gövde"), (mil, "Mil")):
            g.Transform(don)
            g.Transform(rg.Transform.Scale(rg.Point3d.Origin, 1 / 25.4))
            ekle(belge, g, ad)
        L = T.gecmeleri_bul(T.parcalari_oku(belge)[0])
    s.esit("eğik eksenli, iki yarımdan delik (inç model)", ["Gövde ← Mil"], [g.ad for g in L])
    s.bak("tasarımdaki boşluk", 0.4, L[0].bosluk, "mm")
    return s.yaz()


if __name__ == "__main__":
    try:
        calistir()
    except Exception:
        print(traceback.format_exc())
