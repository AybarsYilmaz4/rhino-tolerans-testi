# Tolerans Testi (Rhino 8)

**Ölçüsü biraz kaçık çıkan parçalar yine birleşir mi? Modeldeki geçmeleri bulup 100.000 rastgele takımla deneyen Rhino 8 aracı.**

*Tolerance check for Rhino 8 (Python 3): finds hole and shaft pairs in the model, builds 100,000 random kits and reports how many fit, plus the hole size to use. English summary at the bottom.*

![Tolerans Testi](gorseller/ana.png)

---

## Ne işe yarar?

Yazıcı, torna ya da matkap her seferinde biraz farklı ölçü verir. 20 mm'lik direğe 20,2 mm'lik delik yeterli görünür ama bazı parçalar takılır. Tolerans Testi kaç takımın birleşeceğini üretmeden önce sayar:

1. **ToleransTesti yazarsın.** Araç modeldeki eş eksenli delik ve mil çiftlerini kendisi bulur. Modelde olmayan bir geçmeyi elle ekleyebilirsin.
2. **Her geçmenin nasıl üretildiğini seçersin.** 3B baskı deliği, matkap, hazır pim ya da boru gibi. Kendi ölçtüğün hata aralığını da yazabilirsin.
3. **“Takımları dene”ye basarsın.** 100.000 takımda her delik ve her mil kendi rastgele hatasını alır. Tek bir geçmesi bile tutmayan takım birleşmemiş sayılır.
4. **Önerilen ölçüyü okursun.** Tabloda her geçmenin sıkışma oranı ve önerilen delik çapı yazar. Modelde sıkışan geçme kırmızı, tutan geçme yeşil görünür.

Parçalara dokunulmaz. İşaretler `Tolerans Testi` katmanına eklenir ve tek bir **Ctrl+Z** hepsini geri alır.

| Ayar penceresi | Sonuç penceresi |
|---|---|
| ![Ayar penceresi](gorseller/ayar.png) | ![Sonuç penceresi](gorseller/sonuc.png) |

## Örnek: masa lambası

Örnek model kollu bir masa lambası. Araçlar için hazırlandı. İlk sürümdeki (`lamba_1`) hatalar, aracın ne bulduğu görülsün diye bilerek kondu. İkinci sürüm (`lamba_2`) düzeltilmiş hâli.

| Geçme (delik ← mil) | `lamba_1` | Öneri | `lamba_2` |
|---|---|---|---|
| Kol tutucu ← Pim | %100 sıkışıyor | Ø6,40 mm | sıkışan yok |
| Kol tutucu ← Direk | %29,9 sıkışıyor | Ø20,50 mm | sıkışan yok |
| Taban ← Direk (matkap) | sıkışan yok | gerekmiyor | sıkışan yok |
| Birleşen takım | 0 / 100.000 |  | **100.000 / 100.000** |

Hata aralıkları başlangıç değerleridir. Kendi yazıcınla deneme parçası bas, kumpasla ölç ve aralığı oradan yaz.

## Nasıl karar veriyor?

| Konu | Başlangıç değeri | Kaynak |
|---|---|---|
| Geçmeyi bulma | Eş eksenli, iç içe duran ve çapı yakın silindirler. Vidalı, yaylı ve bilerek sıkı geçen çiftler başta denenmez. |  |
| Delik hatası (çapta) | 3B baskı −0,30 … +0,10 mm, matkap 0 … +0,10 mm, hassas delik 0 … +0,03 mm | `[VARSAYILAN]` |
| Mil hatası (çapta) | Hazır pim ya da cıvata ±0,03 mm, hazır boru ±0,10 mm, 3B baskı mil ±0,10 mm | `[VARSAYILAN]` |
| Ölçek hatası | ±%0,2 | `[VARSAYILAN]` |
| STL payı | STL'deki delik düz kenarlardan oluştuğu için biraz daralır. Pay, 0,01 mm STL toleransına göre hesaplanır. |  |
| Öneri | Hiçbir takım takılmayana kadar delik 0,05 mm adımlarla büyütülür, en çok 1,5 mm. |  |

`[VARSAYILAN]` yazan değerler kaynaktan alınmadı. Bunlar başlangıç değeridir ve kodda da böyle işaretlidir.

### Neye bakmıyor?

- Hata, aralığın içinde eşit olasılıkla dağıtılır. Gerçek üretimin dağılımı farklı olabilir.
- Eğrilik, ovallik ve yüzey pürüzü hesaba girmez.
- Yalnız yuvarlak delik ve milleri bulur.

> ⚠️ **Ön kontrol, mühendislik doğrulamasının yerine geçmez.** Araç, tasarımı mühendise göndermeden önce göze çarpmayan sorunları bulmak içindir.

## Kurulum ve kullanım

Gereken: **Rhino 8** (Windows). Rhino 8'in kendi Python 3'ü kullanılır, ayrıca bir şey kurmak gerekmez. Araç 8.38 sürümünde denendi, daha eski bir 8 sürümün varsa önce Rhino'yu güncelle.

1. Bu depoyu indir: **Code → Download ZIP**, sonra bir klasöre çıkar.
2. Rhino'nun komut satırına bir kez şunu yaz (yolu kendi klasörüne göre düzelt):
   ```
   _-RunPythonScript "C:\...\rhino-tolerans-testi-main\kurulum.py"
   ```
   Bu komut Rhino'ya **`ToleransTesti`** adında bir kısayol ekler.
3. Bundan sonra komut satırına **`ToleransTesti`** yazman yeterli. Ayar penceresi açılır.

Denemek için `ornek` klasöründeki bir modeli aç. Örneklerin ayarları hazır, doğrudan çalıştırabilirsin.

- Rapor (`.txt` ve `.csv`) ve ayarlar (`.json`) modelin yanına yazılır. Model henüz kaydedilmemişse `Belgeler\RhinoTestleri` klasörü kullanılır. Aynı modelde araç yeniden açılınca son ayarlar gelir.
- Parça adı nesnenin adından, nesnenin adı yoksa katmanın adından alınır. Nesnelere ad vermek raporu okunur yapar.
- Klasörü taşırsan 2. adımı yinele. Kaldırmak için Rhino'da **Options → Aliases** listesinden `ToleransTesti` satırını, sonra klasörü sil.

## Proje yapısı

```
tolerans_testi.py   Araç: hesap + Eto penceresi
kurulum.py          'ToleransTesti' kısayolunu ekler
testler/sinama.py   Cevabı bilinen örneklerle sınama (Rhino'da çalışır)
ornek/              Örnek masa lambası (iki sürüm) ve ayarları
gorseller/          Ekran görüntüleri
kilavuz.pdf         Resimli kullanım kılavuzu
```

## Nasıl test edildi?

- **15 karşılaştırma.** Sıkışma olasılığı elle hesaplanan beş boşluk, aynı geçmeden üç tane olan takım, önerilen çap ve modelden geçme bulma. Eğik eksenli, iki yarımdan oluşan delik ve inç birimli model de var. 15'i de doğru çıktı.
- **Yinelenebilirlik.** Aynı ayar her seferinde aynı sonucu veriyor.
- **Gerçek kullanım.** ZIP dosyası, adında boşluk ve Türkçe harf olan bir klasöre çıkarıldı. Kurulum, kısayol, ayar penceresi ve sonuç penceresi Rhino 8.38'de sırayla denendi.
- **Geri alma.** Tek bir Undo, eklenen bütün işaretleri ve katmanı kaldırıyor.

Denemelerde bulunan ve düzeltilen hatalar:

- Ayar penceresinde Enter testi başlatmıyor, tabloda satır değiştiriyordu. Pencere artık ana düğme seçili açılıyor.

Sınamayı kendin çalıştırmak için Rhino'nun komut satırına `_-RunPythonScript "C:\...\rhino-tolerans-testi-main\testler\sinama.py"` yaz. Açık modeline dokunmaz, geçici ve görünmeyen bir belge kullanır.

## Geliştirme notu

Bu testi kendi projelerimi kontrol etmek için **yapay zekâ destekli bir iş akışıyla (Claude Code)** Python'da yazdım. Bu depodaki sürüm, onun herkesin Rhino'da pencereden kullanabileceği hâli. Projelerime ait tasarım dosyası ya da veri içermiyor.

Yedi araçlık serinin öteki parçaları: [Montaj Testi](https://github.com/AybarsYilmaz4/rhino-montaj-testi), [Dayanım Testi](https://github.com/AybarsYilmaz4/rhino-dayanim-testi), [Baskı Testi](https://github.com/AybarsYilmaz4/rhino-baski-testi), [Devrilme Testi](https://github.com/AybarsYilmaz4/rhino-devrilme-testi), [Teslim Kontrolü](https://github.com/AybarsYilmaz4/rhino-teslim-kontrolu), [Model Dökümü](https://github.com/AybarsYilmaz4/rhino-model-dokumu). Hepsi bir arada: [rhino-tasarim-testleri](https://github.com/AybarsYilmaz4/rhino-tasarim-testleri).

**Aybars Yılmaz**, Endüstriyel Tasarım (İstanbul Beykent Üniversitesi)

Lisans: [MIT](LICENSE)

---

### English summary

A Rhino 8 (CPython 3) tool with an Eto dialog. It finds coaxial hole and shaft pairs in the model, gives every hole and shaft a random size error in 100,000 virtual kits and counts how many kits go together. For each fit it reports the share that jams, the distribution of the clearance and the hole diameter that removes the problem. The error ranges are starting values; measure your own printer or supplier. Verified with 15 cases that have known answers. This is a preliminary check and does not replace engineering validation. The interface and reports are in Turkish. Install by running `kurulum.py` once, then type `ToleransTesti` in Rhino. MIT licensed.
