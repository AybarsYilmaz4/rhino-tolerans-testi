#! python3
# -*- coding: utf-8 -*-
"""
Kurulum: Rhino'ya 'ToleransTesti' komut kısayolunu (alias) ekler. Bir kez çalıştırmak yeter. Rhino komut satırına:

    _-RunPythonScript "<bu dosyanın yolu>"

Sonra komut satırına ToleransTesti yazılınca Tolerans Testi penceresi açılır. Klasör taşınırsa kurulum yeniden çalıştırılır.
"""
import os

import Rhino

ARAC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tolerans_testi.py")
KISAYOL = "ToleransTesti"
MAKRO = '! _-RunPythonScript "%s"' % ARAC

if not os.path.isfile(ARAC):
    print("tolerans_testi.py bu klasörde yok. ZIP dosyasını bir klasöre çıkar, kurulumu oradan çalıştır.")
else:
    kisayollar = Rhino.ApplicationSettings.CommandAliasList
    if kisayollar.IsAlias(KISAYOL):
        kisayollar.SetMacro(KISAYOL, MAKRO)
    else:
        kisayollar.Add(KISAYOL, MAKRO)
    print("Kısayol hazır: Komut satırına %s yaz." % KISAYOL)
