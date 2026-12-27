#! python3
# -*- coding: utf-8 -*-
"""
Tolerans Testi v1.0 (Rhino 8, Python 3)

Ölçüsü biraz kaçık üretilen parçalar yine birleşiyor mu?
Modeldeki delik ve mil çiftlerini kendisi bulur. Sonra 100.000 rastgele takım üretir: Her delik ve her mil kendi hatasını alır.
Bir takımdaki tek geçme bile tutmazsa takım "birleşmedi" sayılır. Sıkışan geçme için kaç mm boşluk gerektiğini yazar.
Parçalara dokunmaz: Sonuçlar 'Tolerans Testi' katmanına eklenir, tek bir Ctrl+Z hepsini geri alır.

Kurulum: kurulum.py bir kez çalıştırılır. Sonra komut satırına ToleransTesti yazılır.

Yazar: Aybars Yılmaz (Claude Code ile birlikte geliştirildi). MIT lisansı.
"""
import ctypes
import json
import math
import os
import random
import time
import traceback

try:
    import Rhino
    import scriptcontext as sc
    import System
    import Rhino.Geometry as rg
    import Eto.Drawing as drawing
    import Eto.Forms as forms
    IN_RHINO = True
except ImportError:
    IN_RHINO = False

ARAC, SURUM = "Tolerans Testi", "1.0"
TOHUM = 20261224           # aynı ayar aynı sonucu verir
ADIM, EN_COK_EK = 0.05, 1.5
# Çaptaki hata aralıkları (mm). Hepsi [VARSAYILAN]: Birkaç deneme parçası üret, kumpasla ölç, kendi aralığını yaz.
DELIK_HATASI = [("3B baskı deliği", -0.30, 0.10), ("Matkapla açılmış delik", 0.0, 0.10), ("Hassas işlenmiş delik", 0.0, 0.03)]
MIL_HATASI = [("Hazır pim ya da cıvata", -0.03, 0.03), ("Hazır boru ya da çubuk", -0.10, 0.10), ("3B baskı mil", -0.10, 0.10)]
VARSAYILAN = {"olcek_hatasi": 0.002, "stl_toleransi": 0.01, "takim": 100000, "gecmeler": {}, "elle": []}
VIDA, HAZIR, YAYLI = ("cıvata", "civata", "vida", "saplama", "bolt", "screw"), ("pim", "mil", "rulman", "pin", "shaft"), ("somun", "segman", "klips", "nut", "ring", "clip")

# ---------------------------------------------------------------------------
# ORTAK YARDIMCILAR (yedi araçta da aynıdır; her araç tek başına çalışsın diye dosyanın içinde durur)
# ---------------------------------------------------------------------------

NOT_METNI = "Ön kontrol – mühendislik doğrulaması yerine geçmez."
IZ = "rhino_testi"                     # sonuç nesnelerine yazılan iz; testler bu nesneleri parça saymaz
KIRMIZI, YESIL, TURUNCU, GRI = (214, 64, 56), (46, 158, 91), (222, 138, 32), (128, 136, 144)


class Iptal(Exception):
    """Kullanıcı Esc'ye bastı ya da seçimi bıraktı."""


def sayi(v, hane=2):
    """Türkçe yazım: binlik nokta, ondalık virgül (1.123,57)"""
    return "{:,.{}f}".format(v, hane).translate({44: 46, 46: 44})


def csv_sayi(v, hane=2):
    """Excel'in sayı olarak okuması için binlik ayraçsız"""
    return "" if v is None else ("%.*f" % (hane, v)).replace(".", ",")


def sayi_oku(metin):
    """'0,02' de '0.02' de aynı sayıdır. İkisi birlikte geçerse sondaki ondalıktır."""
    m = metin.strip().replace(" ", "")
    if "," in m and "." in m:
        m = m.replace("." if m.rfind(",") > m.rfind(".") else ",", "")
    return float(m.replace(",", "."))


def binlik(n):
    return "{:,}".format(int(n)).replace(",", ".")


def buyuk(metin):
    """Türkçe büyük harf: i -> İ"""
    return metin.replace("i", "İ").replace("ı", "I").upper()


# --- dosyalar
def cikti_kok(belge):
    """Rapor ve ayar dosyalarının yolu (uzantısız): modelin yanı, olmazsa Belgeler\\RhinoTestleri"""
    if belge.Path:
        klasor, ad = os.path.split(os.path.splitext(belge.Path)[0])
        if os.access(klasor, os.W_OK):
            return os.path.join(klasor, ad)
    else:
        ad = "adsiz"
    klasor = os.path.join(System.Environment.GetFolderPath(System.Environment.SpecialFolder.MyDocuments), "RhinoTestleri")
    if not os.path.isdir(klasor):
        os.makedirs(klasor)
    return os.path.join(klasor, ad)


def json_oku(yol):
    if not os.path.isfile(yol):
        return {}
    try:
        with open(yol, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except ValueError:
        print("Ayar dosyası okunamadı, varsayılan değerler kullanılıyor: " + yol)
        return {}


def json_yaz(yol, veri):
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=1)


def ayar_oku(belge, yol):
    """Modelin yanındaki ayar dosyası. Kaydedilmemiş belge, başka bir modelden kalan ayarı okumaz."""
    return json_oku(yol) if belge.Path or sc.sticky.get(IZ + yol) == belge.RuntimeSerialNumber else {}


def ayar_yaz(belge, yol, veri):
    json_yaz(yol, veri)
    sc.sticky[IZ + yol] = belge.RuntimeSerialNumber


def metin_yaz(yol, metin):
    with open(yol, "w", encoding="utf-8-sig") as f:
        f.write(metin + "\n")


def csv_yaz(yol, satirlar):
    """Türkçe Excel için: ';' ayraçlı, BOM'lu"""
    def hucre(v):
        v = str(v).replace(";", ",").replace("\r", " ").replace("\n", " ")
        return "'" + v if v[:1] in ("=", "@", "+") or v[:1] == "-" and not v[1:2].isdigit() else v     # parça adı formül sayılmasın
    with open(yol, "w", encoding="utf-8-sig", newline="") as f:
        f.write("".join(";".join(hucre(v) for v in s) + "\r\n" for s in satirlar))


# --- modeli okuma
def mm_carpani(belge):
    """Model birimi -> mm. Hesaplar hep mm ile yapılır."""
    return Rhino.RhinoMath.UnitScale(belge.ModelUnitSystem, Rhino.UnitSystem.Millimeters)


def birim_notu(belge):
    if belge.ModelUnitSystem == Rhino.UnitSystem.Millimeters:
        return ""
    return "Model birimi mm değil (%s); ölçüler hesapta mm'ye çevrilir." % belge.GetUnitSystemName(True, False, True, True)


def bizim(nesne):
    return bool(nesne.Attributes.GetUserString(IZ))


def gorunen_nesneler(belge):
    a = Rhino.DocObjects.ObjectEnumeratorSettings()
    a.HiddenObjects, a.LockedObjects, a.DeletedObjects = False, True, False
    return [n for n in belge.Objects.GetObjectList(a) if n.Visible and belge.Layers[n.Attributes.LayerIndex].IsVisible and not bizim(n)]


TUR_ADI = {"Curve": "eğri", "Point": "nokta", "PointSet": "nokta bulutu", "Annotation": "yazı ya da ölçü", "TextDot": "etiket", "Mesh": "ağ (mesh)",
           "Surface": "açık yüzey", "Brep": "açık yüzey", "Extrusion": "açık yüzey", "SubD": "açık yüzey", "Hatch": "tarama", "Light": "ışık"}


class Parca(object):
    """Modeldeki bir kapalı katı. brep mm cinsindendir."""

    def __init__(self, ad, katman, kimlik, brep):
        self.ad, self.katman, self.kimlik, self.brep = ad, katman, kimlik, brep


def parcalari_oku(belge, yalniz=None):
    """Görünen kapalı katılar -> [Parca], {atlanan tür: sayı}. Bloklar parçalarına açılır."""
    c = mm_carpani(belge)
    olcek = rg.Transform.Scale(rg.Point3d.Origin, c)
    liste, atlanan, sayac = [], {}, {}

    def ekle(nesne, donusum, kimlik):
        g = nesne.Geometry
        katman = belge.Layers[nesne.Attributes.LayerIndex].Name
        b = g.DuplicateBrep() if isinstance(g, rg.Brep) else g.ToBrep() if isinstance(g, (rg.Extrusion, rg.SubD)) else None
        if b is None or not b.IsSolid:
            tur = TUR_ADI.get(str(g.ObjectType), str(g.ObjectType))
            atlanan[tur] = atlanan.get(tur, 0) + 1
            return
        if donusum is not None:
            b.Transform(donusum)
        if c != 1.0:
            b.Transform(olcek)
        if b.SolidOrientation == rg.BrepSolidOrientation.Inward:
            b.Flip()
        ad = nesne.Attributes.Name or katman
        sayac[ad] = sayac.get(ad, 0) + 1
        liste.append(Parca(ad if sayac[ad] == 1 else "%s (%d)" % (ad, sayac[ad]), katman, kimlik, b))

    def gez(nesne, donusum, kimlik):
        if isinstance(nesne, Rhino.DocObjects.InstanceObject):
            t = nesne.InstanceXform if donusum is None else donusum * nesne.InstanceXform
            for alt in nesne.InstanceDefinition.GetObjects():
                gez(alt, t, kimlik)
        else:
            ekle(nesne, donusum, kimlik)
    for nesne in gorunen_nesneler(belge):
        if yalniz is None or str(nesne.Id) in yalniz:
            gez(nesne, None, str(nesne.Id))
    return liste, atlanan


def uyar(ad, kalip):
    """Parça adı kalıba uyuyor mu? 'Vida' kalıbı 'Vida' ve 'Vida (2)' adlarına uyar; * ve ? kullanılabilir."""
    from fnmatch import fnmatchcase
    kok = ad.split(" (")[0]
    return kalip in (ad, kok) or fnmatchcase(ad, kalip) or fnmatchcase(kok, kalip)


def secilen_parcalar(kimlikler):
    """Seçilen nesnelerdeki kapalı katılar -> (adlar, kimlikler), aynı sırada"""
    P = [p for p in parcalari_oku(sc.doc)[0] if p.kimlik in kimlikler]
    if not P:
        mesaj("Seçimde kapalı katı yok.")
        raise Iptal()
    return [p.ad for p in P], [p.kimlik for p in P]


def hareketliler(parcalar, t):
    """Harekete katılan parçalar -> (sıra numaraları, modelde olmayan adlar). Kimliğiyle, parça yeniden çizildiyse adıyla tanınır."""
    oynar, eksik = set(), []
    kimlikler = t.get("kimlikler") or [None] * len(t["parcalar"])
    for ad, k in zip(t["parcalar"], kimlikler):
        b = set(i for i, p in enumerate(parcalar) if p.kimlik == k) or set(i for i, p in enumerate(parcalar) if uyar(p.ad, ad))
        oynar |= b
        if not b:
            eksik.append(ad)
    return sorted(oynar), eksik


def eksik_notu(eksik):
    return "Harekette adı geçen parça modelde yok: %s. Hesap kalan parçalarla yapılır." % ", ".join(eksik)


def atlanan_metni(atlanan):
    return ", ".join("%d %s" % (n, t) for t, n in sorted(atlanan.items(), key=lambda q: -q[1]))


# --- sonuçları modele yazma
def isaretleri_sil(belge, arac):
    """Bu aracın önceki sonuç nesnelerini ve boş kalan katmanlarını siler."""
    a = Rhino.DocObjects.ObjectEnumeratorSettings()
    a.HiddenObjects = a.LockedObjects = True
    for n in [n for n in belge.Objects.GetObjectList(a) if n.Attributes.GetUserString(IZ) == arac]:
        belge.Objects.Delete(n, True, True)
    for l in sorted((l for l in belge.Layers if not l.IsDeleted and l.GetUserString(IZ) == arac), key=lambda l: -l.FullPath.count("::")):
        if not belge.Objects.FindByLayer(l) and l.Index != belge.Layers.CurrentLayerIndex:
            belge.Layers.Purge(l.Index, True)


class Cizici(object):
    """Sonuçları 'Araç adı::alt katman' düzeninde, tek geri alma adımıyla modele ekler. Ölçüler mm gelir."""

    def __init__(self, belge, arac):
        self.belge, self.arac, self.kimlikler = belge, arac, []
        self.geri = rg.Transform.Scale(rg.Point3d.Origin, 1.0 / mm_carpani(belge))

    def __enter__(self):
        self.kayit = self.belge.BeginUndoRecord(self.arac)
        self.belge.Views.RedrawEnabled = False
        isaretleri_sil(self.belge, self.arac)
        self.ust, self.alt = None, {}
        return self

    def __exit__(self, *_):
        self.belge.Views.RedrawEnabled = True
        self.belge.EndUndoRecord(self.kayit)
        self.belge.Views.Redraw()

    def _katman(self, ad, ust, renk):
        yol = ad if ust is None else ust.FullPath + "::" + ad
        i = self.belge.Layers.FindByFullPath(yol, -1)
        if i < 0:
            l = Rhino.DocObjects.Layer()
            l.Name, l.Color = ad, System.Drawing.Color.FromArgb(*renk)
            if ust is not None:
                l.ParentLayerId = ust.Id
            l.SetUserString(IZ, self.arac)
            i = self.belge.Layers.Add(l)
        return self.belge.Layers[i]

    def ekle(self, geometri, katman, ad, renk):
        self.ust = self.ust or self._katman(self.arac, None, GRI)
        if katman not in self.alt:
            self.alt[katman] = self._katman(katman, self.ust, renk)
        oz = Rhino.DocObjects.ObjectAttributes()
        oz.LayerIndex, oz.Name = self.alt[katman].Index, ad
        oz.ObjectColor = System.Drawing.Color.FromArgb(*renk)
        oz.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
        oz.SetUserString(IZ, self.arac)
        if isinstance(geometri, rg.Point3d):
            geometri = rg.Point(geometri)
        g = geometri.Duplicate()
        g.Transform(self.geri)
        k = self.belge.Objects.Add(g, oz)
        if str(k) != "00000000-0000-0000-0000-000000000000":
            self.kimlikler.append(k)
        return k

    def etiket(self, metin, nokta, renk, katman="Etiket"):
        d = rg.TextDot(metin, nokta)
        d.FontHeight = 13
        return self.ekle(d, katman, metin, renk)


# --- Rhino'da seçim (pencere kapalıyken, komut satırından)
def nesne_sec(istek, en_az=1, secili=None):
    """Kullanıcıya nesne seçtirir -> [nesne kimliği]. Esc'de Iptal."""
    belge = sc.doc
    belge.Objects.UnselectAll()
    for k in secili or []:
        belge.Objects.Select(System.Guid(k))
    g = Rhino.Input.Custom.GetObject()
    g.SetCommandPrompt(istek)
    g.GeometryFilter = (Rhino.DocObjects.ObjectType.Brep | Rhino.DocObjects.ObjectType.Extrusion | Rhino.DocObjects.ObjectType.SubD
                        | Rhino.DocObjects.ObjectType.InstanceReference)
    g.SubObjectSelect = False
    g.GroupSelect = True
    g.EnablePreSelect(bool(secili), True)
    g.EnableUnselectObjectsOnExit(True)
    g.DeselectAllBeforePostSelect = False
    g.GetMultiple(en_az, 0)
    if g.CommandResult() != Rhino.Commands.Result.Success:
        raise Iptal()
    k = [str(g.Object(i).ObjectId) for i in range(g.ObjectCount)]
    belge.Objects.UnselectAll()
    belge.Views.Redraw()
    return k


def nokta_sec(istek, taban=None, bos_olur=False):
    """Kullanıcıya nokta seçtirir -> (x, y, z) mm. bos_olur ise Enter'da None döner."""
    c = mm_carpani(sc.doc)
    g = Rhino.Input.Custom.GetPoint()
    g.SetCommandPrompt(istek)
    if taban is not None:
        p = rg.Point3d(*[v / c for v in taban])
        g.SetBasePoint(p, True)
        g.DrawLineFromPoint(p, True)
    g.AcceptNothing(bos_olur)
    r = g.Get()
    if r == Rhino.Input.GetResult.Nothing and bos_olur:
        return None
    if g.CommandResult() != Rhino.Commands.Result.Success:
        raise Iptal()
    p = g.Point()
    return (p.X * c, p.Y * c, p.Z * c)


# --- uzun işler
def esc_basildi():
    """Rhino öndeyken Esc'ye basıldı mı? Script komut olarak çalışırken Rhino'nun Esc olayı gelmediği için tuşa doğrudan bakılır."""
    if os.name != "nt":
        return False
    u, surec_no = ctypes.windll.user32, ctypes.c_ulong()
    basildi = u.GetAsyncKeyState(27) & 0x8001          # basılı ya da son bakıştan beri basılmış
    u.GetWindowThreadProcessId(ctypes.c_void_p(u.GetForegroundWindow()), ctypes.byref(surec_no))
    return bool(basildi) and surec_no.value == os.getpid()


class Ilerleme(object):
    """Komut satırında ve durum çubuğunda ilerleme gösterir, Esc'ye basılınca işi keser."""

    def __init__(self, metin, toplam):
        self.metin, self.toplam, self.kes, self.son, self.yer = metin, max(1, int(toplam)), False, 0.0, 0
        self.ek, self.yazi = "", None      # ek: yüzde yerine yazılacak bilgi

    def _yaz(self, i):
        Rhino.UI.StatusBar.UpdateProgressMeter(int(i), True)
        # Rhino durum çubuğundaki göstergeyi dar pencerede çizmiyor; komut satırı her zaman görünür
        yazi = "%s: %s. Durdurmak için Esc" % (self.metin, self.ek or "%%%d" % (100 * i // self.toplam))
        if yazi != self.yazi:
            self.yazi = yazi
            Rhino.RhinoApp.SetCommandPrompt(yazi)
        Rhino.RhinoApp.Wait()

    def _esc(self, gonderen, e):
        self.kes = True

    def __enter__(self):
        Rhino.RhinoApp.EscapeKeyPressed += self._esc
        esc_basildi()                      # önceden basılmış Esc sayılmaz
        Rhino.UI.StatusBar.ShowProgressMeter(0, self.toplam, self.metin, True, True)
        self.onceki = Rhino.RhinoApp.CommandPrompt
        self._yaz(0)
        return self

    def __call__(self, i):
        if time.time() - self.son > 0.1 or i >= self.toplam:
            self.son = time.time()
            self.kes = esc_basildi() or self.kes
            self._yaz(min(i, self.toplam))
        if self.kes:
            t = time.time()
            while os.name == "nt" and ctypes.windll.user32.GetAsyncKeyState(27) & 0x8000 and time.time() - t < 3:
                time.sleep(0.02)           # tuş bırakılmadan dönülürse aynı Esc sıradaki pencereyi de kapatır
            Rhino.RhinoApp.Wait()
            raise Iptal()

    def __exit__(self, *_):
        Rhino.RhinoApp.EscapeKeyPressed -= self._esc
        Rhino.UI.StatusBar.HideProgressMeter()
        Rhino.RhinoApp.SetCommandPrompt(self.onceki)


# --- pencere parçaları (Eto). Python 3'te metin kendiliğinden etikete dönüşmez, o yüzden elle çevrilir.
if IN_RHINO:
    from Rhino.UI import EtoExtensions, RhinoEtoApp

    def renk_ver(rgb):
        return drawing.Color.FromArgb(*rgb)

    def etiket(metin="", kalin=False, boy=None, renk=None, en=None):
        l = forms.Label()
        l.Text = metin
        l.VerticalAlignment = forms.VerticalAlignment.Center
        if kalin or boy:
            l.Font = drawing.Font(l.Font.Family, boy or l.Font.Size, drawing.FontStyle.Bold if kalin else getattr(drawing.FontStyle, "None"))
        if renk:
            l.TextColor = renk_ver(renk)
        if en:                             # satır kaydıran etikette Eto boyu tek satır sanar, bu yüzden boy ölçülüp verilir
            l.Width, l.Wrap = en, forms.WrapMode.Word
            l.Height = int(math.ceil(l.Font.MeasureString(metin).Width * 1.06 / en)) * int(math.ceil(l.Font.LineHeight * 1.25)) + 6
        return l

    class SayiKutusu(object):
        """Virgülü de noktayı da ondalık kabul eden sayı kutusu. Yukarı ve aşağı ok tuşları değeri artırır, azaltır."""

        def __init__(self, deger, en_az, en_cok, hane, artis, en):
            self.en_az, self.en_cok, self.hane, self.artis, self.son, self.islem = float(en_az), float(en_cok), hane, float(artis), float(deger), None
            self.kutu = forms.TextBox()
            self.kutu.Width, self.kutu.TextAlignment = en, forms.TextAlignment.Right
            self.Value = deger
            self.kutu.LostFocus += lambda s, e: setattr(self, "Value", self.Value)
            self.kutu.TextChanged += lambda s, e: self.islem() if self.islem else None
            self.kutu.KeyDown += self._tus

        def _tus(self, gonderen, e):
            yon = {forms.Keys.Up: 1, forms.Keys.Down: -1}.get(e.Key)
            if yon:
                self.Value, e.Handled = self.Value + yon * self.artis, True

        @property
        def Value(self):
            try:
                self.son = min(self.en_cok, max(self.en_az, sayi_oku(self.kutu.Text)))
            except ValueError:
                pass                       # anlaşılmayan yazıda son geçerli değer kalır
            return self.son

        @Value.setter
        def Value(self, v):
            m = "%.*f" % (self.hane, min(self.en_cok, max(self.en_az, float(v))))
            self.kutu.Text = (m.rstrip("0").rstrip(".") if "." in m else m).replace(".", ",")

        @property
        def Enabled(self):
            return self.kutu.Enabled

        @Enabled.setter
        def Enabled(self, v):
            self.kutu.Enabled = v

    def sayi_kutusu(deger, en_az, en_cok, hane=0, artis=1.0, en=80):
        return SayiKutusu(deger, en_az, en_cok, hane, artis, en)

    def denetim(p):
        return etiket(p) if isinstance(p, str) else getattr(p, "kutu", p)

    def acilir(secenekler, secili=0, en=None):
        d = forms.DropDown()
        d.DataStore = [str(s) for s in secenekler]
        d.SelectedIndex = secili
        if en:
            d.Width = en
        return d

    def isaret_kutusu(metin, acik):
        k = forms.CheckBox()
        k.Text, k.Checked = metin, bool(acik)
        return k

    def metin_kutusu(metin, en=None):
        t = forms.TextBox()
        t.Text = metin or ""
        if en:
            t.Width = en
        return t

    def dugme(metin, islem, en=None):
        b = forms.Button()
        b.Text = metin
        b.Click += lambda s, e: islem()
        b.Width = en or max(90, 7 * len(metin) + 30)
        return b

    def satir(*parcalar):
        """Yan yana dizer; None esneyen boşluktur."""
        l = forms.StackLayout()
        l.Orientation, l.Spacing, l.VerticalContentAlignment = forms.Orientation.Horizontal, 6, forms.VerticalAlignment.Center
        for p in parcalar:
            if p is None:
                l.Items.Add(forms.StackLayoutItem(None, True))
            else:
                l.Items.Add(forms.StackLayoutItem(denetim(p)))
        return l

    def grup(baslik, satirlar):
        l = forms.DynamicLayout()
        l.Spacing = drawing.Size(8, 6)
        for s in satirlar:
            if isinstance(s, tuple):
                l.AddRow(*[denetim(p) for p in s])
            else:
                l.AddSeparateRow(denetim(s))
        g = forms.GroupBox()
        g.Text, g.Padding, g.Content = baslik, drawing.Padding(10, 8), l
        return g

    def tablo(sutunlar, satirlar, boy, secilince=None):
        """sutunlar: [(başlık, genişlik)], satirlar: [[metin, ...]]"""
        t = forms.GridView()
        t.Height, t.Width, t.GridLines = boy, sum(en for _, en in sutunlar) + 26, forms.GridLines.Horizontal
        for i, (baslik, en) in enumerate(sutunlar):
            s = forms.GridColumn()
            s.HeaderText, s.Width, s.DataCell, s.Resizable = baslik, en, forms.TextBoxCell(i), True
            t.Columns.Add(s)
        tablo_doldur(t, satirlar)
        if secilince:
            t.SelectionChanged += lambda s, e: secilince(t.SelectedRow) if t.SelectedRow >= 0 else None
        return t

    def tablo_doldur(t, satirlar):
        v = System.Collections.Generic.List[System.Object]()
        for s in satirlar:
            v.Add(forms.GridItem(System.Array[System.Object]([str(q) for q in s])))
        t.DataStore = v

    def mesaj(metin, baslik=None):
        forms.MessageBox.Show(RhinoEtoApp.MainWindowForDocument(sc.doc), metin, baslik or ARAC, forms.MessageBoxType.Information)

    class Pencere(object):
        """Açıkken model döndürülebilen pencere. Bir düğme bitir('...') der, goster() o metni döndürür.

        Eto penceresi türetilmez, içeride tutulur: Python 3'te iki kat türetilen .NET sınıfında Close(True) kayboluyor.
        """
        konum = None

        def __init__(self, baslik, sagda=False):
            self.dlg = forms.Dialog[bool]()
            self.dlg.Title, self.dlg.Padding, self.dlg.Resizable = baslik, drawing.Padding(12), False
            self.sonuc, self.sagda, self.odak = "iptal", sagda, None

        def yerlestir(self, satirlar, dugmeler, varsayilan, iptal):
            """dugmeler: soldan sağa düğmeler (None esneyen boşluk)"""
            l = forms.DynamicLayout()
            l.Spacing = drawing.Size(8, 8)
            for s in satirlar:
                l.AddRow(s)
            l.AddRow(satir(*dugmeler))
            self.dlg.Content, self.dlg.DefaultButton, self.dlg.AbortButton = l, varsayilan, iptal

        def bitir(self, sonuc):
            self.sonuc = sonuc
            self.dlg.Close(True)

        def _acilinca(self, gonderen, e):
            if self.sagda:
                p = RhinoEtoApp.MainWindowForDocument(sc.doc).Bounds
                self.dlg.Location = drawing.Point(int(max(p.X, p.Right - self.dlg.Width - 30)), int(p.Y + 150))
            elif type(self).konum is not None:
                self.dlg.Location = type(self).konum
            denetim(self.odak or self.dlg.DefaultButton).Focus()       # Enter ana düğmeye gitsin

        def goster(self):
            EtoExtensions.UseRhinoStyle(self.dlg)
            self.dlg.Shown += self._acilinca
            EtoExtensions.ShowSemiModal(self.dlg, sc.doc, RhinoEtoApp.MainWindowForDocument(sc.doc))
            type(self).konum = self.dlg.Location
            return self.sonuc


# --- görünüş
class Saydam(object):
    """Sonuç penceresi açıkken parçaları saydam gösterir, kapanınca eski görünüşe döner."""

    def __init__(self, belge):
        self.belge, self.eski = belge, {}
        self.kamera = [(v.ActiveViewport, Rhino.DocObjects.ViewportInfo(v.ActiveViewport)) for v in belge.Views]

    def kamerayi_geri_al(self):
        for vp, k in self.kamera:
            vp.SetViewProjection(k, True)
        self.belge.Views.Redraw()

    def ac(self, acik=True):
        for v in self.belge.Views:
            vp = v.ActiveViewport
            if acik:
                self.eski.setdefault(vp.Id, vp.DisplayMode)
                m = Rhino.Display.DisplayModeDescription.GetDisplayMode(Rhino.Display.DisplayModeDescription.GhostedId)
                if m is not None:
                    vp.DisplayMode = m
            elif vp.Id in self.eski:
                vp.DisplayMode = self.eski.pop(vp.Id)
        self.belge.Views.Redraw()


def yaklas(belge, kutu, pay=2.5):
    """Bütün görünüşleri mm cinsinden verilen kutuya yaklaştırır."""
    if not kutu.IsValid:
        return
    k = rg.BoundingBox(kutu.Min, kutu.Max)
    if pay:                                # pay 0 ise kutunun kendisi ekrana sığdırılır
        r = max(k.Diagonal.Length * pay / 2.0, 1.0)
        k = rg.BoundingBox(k.Center - rg.Vector3d(r, r, r), k.Center + rg.Vector3d(r, r, r))
    k.Transform(rg.Transform.Scale(rg.Point3d.Origin, 1.0 / mm_carpani(belge)))
    for v in belge.Views:
        v.ActiveViewport.ZoomBoundingBox(k)
    belge.Views.Redraw()


def hata_goster():
    """Beklenmeyen hatayı komut satırına ve bir pencereye yazar; model olduğu gibi kalır."""
    h = traceback.format_exc()
    print(h)
    mesaj("Beklenmeyen bir hata oldu, model değiştirilmedi.\n\n%s\n\nAyrıntı komut geçmişinde (F2)." % h.strip().splitlines()[-1])


# ---------------------------------------------------------------------------
# 1) GEÇMELERİ MODELDEN BULMA
# ---------------------------------------------------------------------------

class Silindir(object):
    """Bir parçadaki tam silindirik yüzey. delik: içe bakıyorsa True"""

    def __init__(self, parca, delik, cap, nokta, yon, t0, t1, aci, yuzler):
        self.parca, self.delik, self.cap, self.nokta, self.yon, self.t0, self.t1, self.aci, self.yuzler = parca, delik, cap, nokta, yon, t0, t1, aci, yuzler


def silindirleri_bul(p):
    """Parçanın silindirik yüzeyleri. İki yarımdan oluşan delik birleştirilir, köşe yuvarlatmaları (yarım turdan az) atlanır."""
    L = []
    for f in p.brep.Faces:
        oldu, s = f.TryGetCylinder(0.01)
        if not oldu:
            continue
        yon, nokta, r = rg.Vector3d(s.Axis), s.Center, s.Radius
        yon.Unitize()
        if (yon.X, yon.Y, yon.Z) < (0, 0, 0) and max(abs(yon.X), abs(yon.Y), abs(yon.Z)) == -min(yon.X, yon.Y, yon.Z):
            yon = -yon
        nokta = nokta - yon * (rg.Vector3d(nokta) * yon)                 # eksenin başlangıca en yakın noktası
        u, v = f.Domain(0).Mid, f.Domain(1).Mid
        q, n = f.PointAt(u, v), f.NormalAt(u, v)                         # NormalAt katının dışına bakar, delikte eksene döner
        disari = (q - nokta) - yon * ((q - nokta) * yon)
        t = [(k.PointAt(w) - nokta) * yon for i in f.AdjacentEdges() for k in [p.brep.Edges[i]] for w in k.DivideByCount(16, True) or [k.Domain.Min, k.Domain.Max]]
        if not t or max(t) - min(t) < 0.2:
            continue
        a = rg.AreaMassProperties.Compute(f)
        aci = math.degrees(a.Area / (r * (max(t) - min(t)))) if a else 0
        yeni = Silindir(p, n * disari < 0, 2 * r, nokta, yon, min(t), max(t), aci, [f.FaceIndex])
        for e in L:
            if (e.delik == yeni.delik and abs(e.cap - yeni.cap) < 0.01 and ayni_eksen(e, yeni, 0.02) and min(e.t1, yeni.t1) - max(e.t0, yeni.t0) > -0.01):
                e.t0, e.t1, e.aci, e.yuzler = min(e.t0, yeni.t0), max(e.t1, yeni.t1), max(e.aci + yeni.aci, 0), e.yuzler + yeni.yuzler
                break
        else:
            L.append(yeni)
    return [s for s in L if s.aci > 200]


def ayni_eksen(a, b, pay):
    if abs(a.yon * b.yon) < math.cos(math.radians(0.5)):
        return False
    d = b.nokta - a.nokta
    return (d - a.yon * (d * a.yon)).Length <= pay


class Gecme(object):
    """Bir deliğe giren bir mil"""

    def __init__(self, ad, delik_ad, mil_ad, delik, mil, adet=1, yer=None, stl_payi=0.0):
        self.ad, self.delik_ad, self.mil_ad, self.delik, self.mil, self.adet, self.yer, self.stl_payi = ad, delik_ad, mil_ad, delik, mil, adet, yer, stl_payi
        self.delik_hatasi, self.mil_hatasi, self.en_az, self.en_cok, self.say = [-0.30, 0.10], [-0.03, 0.03], 0.0, None, True

    @property
    def bosluk(self):
        return self.delik - self.stl_payi - self.mil

    def ayar(self):
        return dict(delik_hatasi=self.delik_hatasi, mil_hatasi=self.mil_hatasi, en_az=self.en_az, en_cok=self.en_cok, say=self.say)

    def ayarla(self, d):
        self.say = d.get("say", True)
        self.delik_hatasi, self.mil_hatasi, self.en_az, self.en_cok = list(d["delik_hatasi"]), list(d["mil_hatasi"]), d.get("en_az", 0.0), d.get("en_cok")


def stl_payi(s, tol):
    """STL'ye çevrilen delik köşeli olur ve daralır: ağın deliğe bıraktığı çap, modeldekinden ne kadar küçük (mm)"""
    if not tol:
        return 0.0
    m, en = rg.MeshingParameters(), s.cap / 2.0
    m.Tolerance, m.SimplePlanes, m.GridAspectRatio = tol, True, 0
    for i in s.yuzler:
        for ag in rg.Mesh.CreateFromBrep(s.parca.brep.Faces[i].DuplicateFace(False), m) or []:
            for k in range(ag.TopologyEdges.Count):                      # iki ucu delikte olan kenarın ortası eksene en yakın yeridir
                d = ag.TopologyEdges.EdgeLine(k).PointAt(0.5) - s.nokta
                en = min(en, (d - s.yon * (d * s.yon)).Length)
    return max(0.0, s.cap - 2.0 * en)


def gecmeleri_bul(parcalar, tol=0.0, ilerle=lambda i: None):
    """Eş eksenli, iç içe duran ve çapı yakın delik-mil çiftleri -> [Gecme]"""
    S = []
    for i, p in enumerate(parcalar):
        S.append(silindirleri_bul(p))
        ilerle(100.0 * (i + 1) / len(parcalar))
    L = []
    for i, A in enumerate(S):
        for d in (s for s in A if s.delik):
            for j, B in enumerate(S):
                aday = []
                for m in (s for s in B if not s.delik):
                    if i == j or not -1.0 <= d.cap - m.cap <= max(1.0, 0.1 * m.cap) or not ayni_eksen(d, m, 0.5):
                        continue
                    isaret = 1 if d.yon * m.yon > 0 else -1
                    kay = (m.nokta - d.nokta) * d.yon
                    t0, t1 = sorted((kay + isaret * m.t0, kay + isaret * m.t1))
                    ortak = min(d.t1, t1) - max(d.t0, t0)
                    if ortak > 0.5:
                        aday.append((abs(d.cap - m.cap), m, max(d.t0, t0), min(d.t1, t1)))
                if aday:
                    _, m, a, b = min(aday, key=lambda q: q[0])
                    g = Gecme("%s ← %s" % (d.parca.ad, m.parca.ad), d.parca.ad, m.parca.ad, round(d.cap, 4), round(m.cap, 4), 1, (d.nokta + d.yon * a, d.yon, b - a))
                    es = [q for q in L if q.ad == g.ad and abs(q.delik - g.delik) < 0.005 and abs(q.mil - g.mil) < 0.005]
                    if es:
                        es[0].adet += 1
                        continue
                    g.stl_payi = round(stl_payi(d, tol), 4)
                    L.append(g)
    return L


# ---------------------------------------------------------------------------
# 2) RASTGELE TAKIMLAR
# ---------------------------------------------------------------------------

def bosluklar(g, n, olcek, r):
    """Bir geçmenin n takımdaki en dar ve en bol boşluğu"""
    cap, u = g.delik - g.stl_payi, r.uniform
    (d0, d1), (m0, m1) = g.delik_hatasi, g.mil_hatasi
    dar = bol = None
    for _ in range(g.adet):
        b = [cap * (1 + u(-olcek, olcek)) + u(d0, d1) - g.mil - u(m0, m1) for _ in range(n)]
        dar, bol = (b, b) if dar is None else ([min(p, q) for p, q in zip(dar, b)], [max(p, q) for p, q in zip(bol, b)])
    return dar, bol


def gereken_ek(en_dar, en_az):
    """Hiçbir takımın takılmaması için deliğe eklenmesi gereken çap, 0,05 mm adımla. 1,5 mm yetmiyorsa None"""
    ek = max(0.0, math.ceil(round((en_az - en_dar) / ADIM, 6)) * ADIM)
    return round(ek, 2) if ek <= EN_COK_EK else None


def dene(gecmeler, n=100000, olcek=0.0, ilerle=lambda i: None):
    r, bozuk, S = random.Random(TOHUM), bytearray(n), []
    for i, g in enumerate(gecmeler):
        dar, bol = bosluklar(g, n, olcek, r)
        sikisan = gevsek = 0
        for k in range(n):
            if dar[k] < g.en_az:
                sikisan += 1
                bozuk[k] = 1
            elif g.en_cok is not None and bol[k] > g.en_cok:
                gevsek += 1
                bozuk[k] = 1
        S.append(dict(g=g, sikisan=sikisan, gevsek=gevsek, en_dar=min(dar), en_bol=max(bol), ek=gereken_ek(min(dar), g.en_az), dagilim=dar))
        ilerle(i + 1)
    S.sort(key=lambda s: -(s["sikisan"] + s["gevsek"]))
    return dict(takim=n, birlesmeyen=sum(bozuk), gecmeler=S, olcek=olcek)


def oneri(s):
    g = s["g"]
    if s["sikisan"]:
        if s["ek"] is None:
            return "Ölçüyü baştan seç, %s mm eklemek yetmiyor" % sayi(EN_COK_EK, 1)
        return "Deliği Ø%s yap (+%s mm)" % (sayi(g.delik + s["ek"]), sayi(s["ek"]))
    if s["gevsek"]:
        return "Bol kalıyor, boşluğu azalt"
    return "Değişiklik gerekmiyor"


def renk(s, n):
    k = s["sikisan"] + s["gevsek"]
    return YESIL if not k else TURUNCU if k < 0.01 * n else KIRMIZI


def yuzde(k, n):
    return "%%%s" % sayi(100.0 * k / n, 0 if k in (0, n) else 1)


def ozet(R):
    n, k = R["takim"], R["birlesmeyen"]
    if not k:
        return "%s takımın hepsi birleşiyor" % binlik(n), YESIL
    return ("%s takımın hiçbiri birleşmiyor" % binlik(n) if k == n else "%s takımdan %s tanesi birleşmiyor" % (binlik(n), binlik(k))), KIRMIZI


def aralik(a):
    return "%s … %s" % tuple(("+" if v > 0 else "") + sayi(v) for v in a)


def rapor_metni(model, R, atlanan):
    S = ["%s v%s: %s" % (buyuk(ARAC), SURUM, model), "", ozet(R)[0], ""]
    for s in R["gecmeler"]:
        g = s["g"]
        S += ["%s%s" % (g.ad, " (%d yerde)" % g.adet if g.adet > 1 else ""),
              "   delik Ø%s%s, mil Ø%s, tasarımdaki boşluk %s mm" % (sayi(g.delik), " (STL payı %s)" % sayi(g.stl_payi, 3) if g.stl_payi >= 0.0005 else "", sayi(g.mil), sayi(g.bosluk)),
              "   delik hatası %s, mil hatası %s mm" % (aralik(g.delik_hatasi), aralik(g.mil_hatasi)),
              "   sıkışan %s (%s), fazla bol %s; en dar %s, en bol %s mm" % (binlik(s["sikisan"]), yuzde(s["sikisan"], R["takim"]), binlik(s["gevsek"]), sayi(s["en_dar"]), sayi(s["en_bol"])),
              "   " + oneri(s)]
    if atlanan:
        S += ["", "Atlanan nesneler (kapalı katı değil): " + atlanan_metni(atlanan)]
    if R.get("denenmeyen"):
        S += ["", "Denenmeyen (vidalı, yaylı ya da bilerek sıkı): " + ", ".join(R["denenmeyen"])]
    return "\n".join(S + ["", "Ölçek hatası ±%%%s. Hata aralıkları üretim yöntemine aittir; deneme parçası ölçülerek yazılmalıdır." % sayi(100 * R["olcek"], 2), NOT_METNI])


def rapor_yaz(kok, model, R, atlanan):
    metin_yaz(kok + "_tolerans_raporu.txt", rapor_metni(model, R, atlanan))
    csv_yaz(kok + "_tolerans_raporu.csv", [["Geçme", "Adet", "Delik Ø", "Mil Ø", "Boşluk", "Sıkışan", "Fazla bol", "En dar", "En bol", "Öneri"]] + [
        [s["g"].ad, s["g"].adet, csv_sayi(s["g"].delik, 3), csv_sayi(s["g"].mil, 3), csv_sayi(s["g"].bosluk, 3), s["sikisan"], s["gevsek"], csv_sayi(s["en_dar"], 3), csv_sayi(s["en_bol"], 3), oneri(s)]
        for s in R["gecmeler"]])
    return kok + "_tolerans_raporu.txt"


def isaretle(belge, R):
    """Her geçmenin yerine renkli bir silindir ve etiket koyar -> [kutu]"""
    K = []
    with Cizici(belge, ARAC) as c:
        for s in R["gecmeler"]:
            g, rk = s["g"], renk(s, R["takim"])
            if g.yer is None:
                K.append(rg.BoundingBox.Empty)
                continue
            taban, yon, boy = g.yer
            b = rg.Cylinder(rg.Circle(rg.Plane(taban, yon), max(g.delik, g.mil) / 2.0 + 0.05), boy).ToBrep(False, False)
            c.ekle(b, "Geçmeler", g.ad, rk)
            c.etiket("%s: %s" % (g.ad, "%s sıkışıyor" % yuzde(s["sikisan"], R["takim"]) if s["sikisan"] else "fazla bol" if s["gevsek"] else "birleşiyor"), taban + yon * (boy / 2.0), rk)
            K.append(b.GetBoundingBox(True))
    return K


# ---------------------------------------------------------------------------
# 3) PENCERELER
# ---------------------------------------------------------------------------

if IN_RHINO:
    class AyarPenceresi(Pencere):
        SUTUN = [("Delik ← mil", 190), ("Adet", 45), ("Delik Ø", 70), ("Mil Ø", 70), ("Boşluk", 70), ("Delik hatası", 110), ("Mil hatası", 110), ("İzin verilen", 90), ("Denensin", 70)]

        def __init__(self, d, L, atlanan):
            super().__init__("%s v%s – Kaçık ölçüyle yine birleşir mi?" % (ARAC, SURUM))
            self.d, self.L = d, L
            self.t = tablo(self.SUTUN, [], 190, lambda i: self._goster())
            self.t.AllowMultipleSelection = True
            self.dh, self.mh = acilir([a for a, _, _ in DELIK_HATASI] + ["Özel"], 0, 190), acilir([a for a, _, _ in MIL_HATASI] + ["Özel"], 0, 190)
            self.d0, self.d1, self.m0, self.m1 = (sayi_kutusu(0, -5, 5, 3, 0.01, 60) for _ in range(4))
            self.az, self.cok = sayi_kutusu(0, -5, 20, 2, 0.05, 60), sayi_kutusu(0, 0, 20, 2, 0.05, 60)
            self.dh.SelectedIndexChanged += lambda s, e: self._hazir(self.dh, DELIK_HATASI, self.d0, self.d1)
            self.mh.SelectedIndexChanged += lambda s, e: self._hazir(self.mh, MIL_HATASI, self.m0, self.m1)
            l = forms.DynamicLayout()
            l.Spacing = drawing.Size(8, 6)
            for ad, k, a, b, son in (("Delik nasıl üretiliyor?", self.dh, self.d0, self.d1, "En az boşluk"), ("Mil nasıl üretiliyor?", self.mh, self.m0, self.m1, "En çok (0: sınırsız)")):
                l.AddRow(etiket(ad), k, etiket("çap hatası"), a.kutu, etiket("…"), b.kutu, etiket("mm"), etiket("   " + son), (self.az if a is self.d0 else self.cok).kutu)
            g1 = [self.t, satir(dugme("Tümünü seç", lambda: self.t.SelectAll()), dugme("Denensin / denenmesin", self._say),
                                etiket("Vidalı, yaylı ve bilerek sıkı geçen çiftler denenmez.", renk=GRI), None)]
            if not L:
                g1.append(etiket("Modelde iç içe duran delik ve mil bulunamadı. Parçaları birleşmiş hâliyle, kapalı katı olarak yerleştir ya da aşağıdan elle ekle.", renk=TURUNCU, en=700))
            if atlanan:
                g1.append(etiket("Atlanan: %s. Yalnız kapalı katılara bakılır." % atlanan_metni(atlanan), renk=TURUNCU, en=700))
            self.ad, self.edelik, self.emil = metin_kutusu("", 200), sayi_kutusu(6.2, 0.1, 10000, 3, 0.1, 70), sayi_kutusu(6, 0.1, 10000, 3, 0.1, 70)
            self.olcek, self.stl = sayi_kutusu(100 * d["olcek_hatasi"], 0, 5, 2, 0.05, 60), sayi_kutusu(d["stl_toleransi"], 0, 1, 3, 0.005, 60)
            self.takim = acilir(["10.000", "100.000", "300.000"], {10000: 0, 300000: 2}.get(d["takim"], 1), 100)
            tamam, vazgec = dugme("Takımları dene", lambda: self.bitir("calistir")), dugme("İptal", lambda: self.bitir("iptal"))
            self.yerlestir([grup("Modelde bulunan geçmeler", g1), grup("Seçili satırların hata aralığı", [l, satir(None, dugme("Seçili satırlara uygula", self._uygula))]),
                            grup("Modelde olmayan bir geçme ekle", [satir("Ad", self.ad, "Delik Ø", self.edelik, "Mil Ø", self.emil, None, dugme("Ekle", self._ekle))]),
                            grup("Deneme", [satir("Takım sayısı", self.takim, "   Ölçek hatası (±%)", self.olcek, "   STL toleransı (mm)", self.stl, etiket("köşeli STL deliği daraltır", renk=GRI))]),
                            etiket("Hazır aralıklar başlangıç içindir. Deneme parçası bas, kumpasla ölç, kendi aralığını 'Özel' ile yaz.", renk=GRI), etiket(NOT_METNI, renk=GRI)],
                           [None, tamam, vazgec], tamam, vazgec)
            self._doldur()
            if L:
                self.t.SelectedRow = 0

        def _doldur(self):
            tablo_doldur(self.t, [[g.ad, g.adet, sayi(g.delik), sayi(g.mil), sayi(g.bosluk), aralik(g.delik_hatasi), aralik(g.mil_hatasi),
                                   "%s … %s" % (sayi(g.en_az), sayi(g.en_cok) if g.en_cok is not None else "∞"), "evet" if g.say else "hayır"] for g in self.L])

        def _goster(self):
            """Seçilen satırın aralıklarını kutulara yazar"""
            g = self.L[self.t.SelectedRow]
            for acil, hazir, a, b, h in ((self.dh, DELIK_HATASI, self.d0, self.d1, g.delik_hatasi), (self.mh, MIL_HATASI, self.m0, self.m1, g.mil_hatasi)):
                acil.SelectedIndex = ([i for i, q in enumerate(hazir) if list(q[1:]) == list(h)] or [len(hazir)])[0]
                a.Value, b.Value = h
            self.az.Value, self.cok.Value = g.en_az, g.en_cok or 0

        @staticmethod
        def _hazir(acil, hazir, a, b):
            if acil.SelectedIndex < len(hazir):
                a.Value, b.Value = hazir[acil.SelectedIndex][1:]

        def _uygula(self):
            secili = list(self.t.SelectedRows)
            for i in secili:
                self.L[i].ayarla(dict(say=self.L[i].say, delik_hatasi=sorted((self.d0.Value, self.d1.Value)), mil_hatasi=sorted((self.m0.Value, self.m1.Value)), en_az=self.az.Value, en_cok=self.cok.Value or None))
            self._doldur()
            self.t.SelectedRows = System.Array[System.Int32](secili)

        def _say(self):
            secili = list(self.t.SelectedRows)
            for i in secili:
                self.L[i].say = not self.L[i].say
            self._doldur()
            self.t.SelectedRows = System.Array[System.Int32](secili)

        def _ekle(self):
            self.L.append(Gecme(self.ad.Text.strip() or "Geçme %d" % (len(self.L) + 1), "", "", self.edelik.Value, self.emil.Value))
            self._doldur()
            self.t.SelectedRow = len(self.L) - 1

        def oku(self):
            self.d.update(olcek_hatasi=self.olcek.Value / 100.0, stl_toleransi=self.stl.Value, takim=[10000, 100000, 300000][self.takim.SelectedIndex])
            self.d["gecmeler"].update({g.ad: g.ayar() for g in self.L if g.yer})
            self.d["elle"] = [dict(g.ayar(), ad=g.ad, delik=g.delik, mil=g.mil) for g in self.L if not g.yer]

    class SonucPenceresi(Pencere):
        def __init__(self, belge, R, kutular, rapor, saydam):
            super().__init__("%s – Sonuç" % ARAC, sagda=True)
            metin, rk = ozet(R)
            self.R, self.baslik, self.secili, n = R, etiket(metin, True, 15, rk), 0, R["takim"]
            self.ciz = forms.Drawable()
            self.ciz.Width, self.ciz.Height = 740, 150
            self.ciz.Paint += self._dagilim
            self.t = tablo([("Delik ← mil", 190), ("Boşluk", 65), ("Sıkışan", 75), ("Fazla bol", 75), ("En dar … en bol", 120), ("Öneri", 215)],
                           [[s["g"].ad, sayi(s["g"].bosluk), yuzde(s["sikisan"], n), yuzde(s["gevsek"], n), "%s … %s" % (sayi(s["en_dar"]), sayi(s["en_bol"])), oneri(s)] for s in R["gecmeler"]], 190,
                           lambda i: self._sec(belge, kutular, i))
            k = isaret_kutusu("Parçaları saydam göster", True)
            k.CheckedChanged += lambda g, e: saydam.ac(bool(k.Checked))
            kapat, sil = dugme("Kapat", lambda: self.bitir("kapat")), dugme("İşaretleri sil ve kapat", lambda: self.bitir("sil"))
            self.yerlestir([self.baslik, self.t, etiket("Seçili geçmede takımların boşluk dağılımı (mm)", renk=GRI), self.ciz, k, etiket(NOT_METNI, renk=GRI)],
                           [dugme("Raporu aç", lambda: System.Diagnostics.Process.Start("notepad.exe", '"%s"' % rapor)), None, sil, kapat], kapat, kapat)

        def _sec(self, belge, kutular, i):
            self.secili = i
            self.ciz.Invalidate()
            yaklas(belge, kutular[i], 3.0)

        def _dagilim(self, gonderen, e):
            """Boşluk dağılımı: Kırmızı takılan, yeşil birleşen, turuncu fazla bol"""
            s = self.R["gecmeler"][self.secili]
            g, W, H, N = s["g"], 740.0, 122.0, 74
            a, b = min(s["en_dar"], g.en_az) - 0.02, max(max(s["dagilim"]), g.en_az) + 0.02
            kova = [0] * N
            for v in s["dagilim"]:
                kova[min(N - 1, int((v - a) / (b - a) * N))] += 1
            en = float(max(kova))
            yazi, gri = drawing.Font(etiket("").Font.Family, 9), renk_ver(GRI)
            for i, k in enumerate(kova):
                v = a + (i + 0.5) * (b - a) / N
                rk = KIRMIZI if v < g.en_az else TURUNCU if g.en_cok is not None and v > g.en_cok else YESIL
                h = k / en * (H - 18)
                e.Graphics.FillRectangle(renk_ver(rk), float(i * W / N), float(H - h), float(W / N - 1.5), float(h))
            e.Graphics.DrawLine(gri, 0.0, H, W, H)
            x = (g.en_az - a) / (b - a) * W
            e.Graphics.DrawLine(gri, float(x), 14.0, float(x), H)
            e.Graphics.DrawText(yazi, gri, float(min(max(x - 40, 0), W - 130)), 0.0, "gereken en az %s" % sayi(g.en_az))
            for v, x in ((a, 0.0), ((a + b) / 2, W / 2 - 14), (b, W - 34)):
                e.Graphics.DrawText(yazi, gri, float(x), H + 6, sayi(v))


# ---------------------------------------------------------------------------
# 4) ÇALIŞTIRMA
# ---------------------------------------------------------------------------

def tahmin(g):
    """Yeni bulunan geçmenin başlangıç değerleri, parça adından: Hazır pim ve cıvata dar aralık alır.
    Somun, segman gibi parçalar ve deliği milden iri olmayan vidalar birbirine geçmez, tutunur; başta denenmez."""
    mil, delik = g.mil_ad.lower(), g.delik_ad.lower()
    vidali = any(k in mil for k in VIDA)
    g.delik_hatasi, g.mil_hatasi = list(DELIK_HATASI[0][1:]), list(MIL_HATASI[0 if vidali or any(k in mil for k in HAZIR) else 1][1:])
    g.say = not (any(k in delik for k in YAYLI) or vidali and g.delik - g.mil < 0.05)


def calistir():
    belge = sc.doc
    kok, degismis = cikti_kok(belge), belge.Modified
    d = json.loads(json.dumps(dict(VARSAYILAN, **ayar_oku(belge, kok + "_tolerans.json"))))
    parcalar, atlanan = parcalari_oku(belge)
    while True:
        with Ilerleme("Geçmeler aranıyor", 100) as ilerle:
            L = gecmeleri_bul(parcalar, d["stl_toleransi"], ilerle)
        for g in L:
            if g.ad in d["gecmeler"]:
                g.ayarla(d["gecmeler"][g.ad])
            else:
                tahmin(g)
        for e in d["elle"]:
            L.append(Gecme(e["ad"], "", "", e["delik"], e["mil"]))
            L[-1].ayarla(e)
        onceki = d["stl_toleransi"]
        p = AyarPenceresi(d, L, atlanan)
        secim = p.goster()
        p.oku()
        if secim == "iptal":
            print("%s: iptal edildi." % ARAC)
            return
        if secim != "calistir":
            continue
        if not any(g.say for g in L):
            mesaj("Denenecek geçme yok. Modelde delik ve mil iç içe durmalı ya da geçme elle eklenmeli.")
            continue
        break
    if d["stl_toleransi"] != onceki:                       # pay, son yazılan toleransla yeniden ölçülür
        yeni = {g.ad: g.stl_payi for g in gecmeleri_bul(parcalar, d["stl_toleransi"])}
        for g in L:
            g.stl_payi = yeni.get(g.ad, 0.0)
    ayar_yaz(belge, kok + "_tolerans.json", d)
    try:
        with Ilerleme("Tolerans testi", len(L)) as ilerle:
            R = dene([g for g in L if g.say], d["takim"], d["olcek_hatasi"], ilerle)
    except Iptal:
        print("%s: durduruldu." % ARAC)
        return
    R["denenmeyen"] = [g.ad for g in L if not g.say]
    model = os.path.basename(belge.Path) if belge.Path else "adsız model"
    rapor = rapor_yaz(kok, model, R, atlanan)
    saydam = Saydam(belge)
    saydam.ac()
    try:
        secim = SonucPenceresi(belge, R, isaretle(belge, R), rapor, saydam).goster()
    finally:
        saydam.ac(False)
    if secim == "sil":
        isaretleri_sil(belge, ARAC)
        saydam.kamerayi_geri_al()
        belge.Modified = degismis
    print("=" * 60)
    print(rapor_metni(model, R, atlanan))
    print("Rapor: " + rapor)
    print("=" * 60)


if __name__ == "__main__" and IN_RHINO:
    try:
        calistir()
    except Iptal:
        print("%s: durduruldu." % ARAC)
    except Exception:
        hata_goster()
