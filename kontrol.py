"""
kontrol.py - graph.py geçişini doğrular.

  python3 kontrol.py

1) Python ve paket sürümleri
2) app.py / eval_runner.py'nin graph.py'den import ettiği isimler gerçekten var mı?
3) GERÇEK gemini-3.5-flash-lite ile çok turlu araç çağrısı (thought_signature testi).
   Veritabanına hiçbir şey yazmaz; sahte bir hesap makinesi aracı kullanır.
"""
from __future__ import annotations

import ast
import sys
import warnings

warnings.filterwarnings("ignore")
TAMAM, HATA = "[OK]  ", "[HATA]"
sorun = 0

# 1) Sürümler -------------------------------------------------------------
print("Python:", sys.version.split()[0])
try:
    from importlib.metadata import version
    for p in ("google-genai", "langgraph", "streamlit", "chromadb"):
        try:
            print("  %-14s %s" % (p, version(p)))
        except Exception:
            print("  %-14s YÜKLÜ DEĞİL" % p)
except Exception:
    pass

# 2) Arayüz uyumu ---------------------------------------------------------
import graph  # noqa: E402

for dosya in ("app.py", "eval_runner.py"):
    try:
        agac = ast.parse(open(dosya, encoding="utf-8").read())
    except FileNotFoundError:
        print(HATA, dosya, "bulunamadı"); sorun += 1; continue
    gerekenler = set()
    for dugum in ast.walk(agac):
        if isinstance(dugum, ast.ImportFrom) and dugum.module == "graph":
            gerekenler |= {a.name for a in dugum.names if a.name != "*"}
        if (isinstance(dugum, ast.Attribute) and isinstance(dugum.value, ast.Name)
                and dugum.value.id == "graph"):
            gerekenler.add(dugum.attr)
    # "graph.invoke" gibi kullanımlar derlenmiş grafiğin metodudur, onları ayır
    eksik = sorted(g for g in gerekenler
                   if not hasattr(graph, g) and not hasattr(graph.graph, g))
    if eksik:
        sorun += 1
        print(HATA, "%s, graph.py'de olmayan isimler kullanıyor: %s" % (dosya, ", ".join(eksik)))
    else:
        print(TAMAM, "%s -> graph importları uyumlu (%s)" % (dosya, ", ".join(sorted(gerekenler)) or "-"))

# 3) Canlı thought_signature testi ---------------------------------------
from google.genai import types  # noqa: E402

def topla(a: int, b: int) -> int:
    """İki tam sayıyı toplar."""
    return a + b

def carp(a: int, b: int) -> int:
    """İki tam sayıyı çarpar."""
    return a * b

import tools  # noqa: E402
for f in (topla, carp):
    setattr(tools, "_test_" + f.__name__, f)

try:
    sonuc = graph.ajan_dongusu(
        "Hesapları SADECE araçlarla yap. Önce toplama, sonra o sonucu çarpma aracıyla kullan.",
        "(17 + 25) * 3 kaç eder? Önce _test_topla, sonra _test_carp aracını çağır.",
        ["_test_topla", "_test_carp"])
    cagrilar = [k["arac"] for k in sonuc["arac_kayitlari"]]
    print("  model:", graph.MODEL_ADI, "| araç çağrıları:", cagrilar)
    print("  yanıt:", sonuc["yanit"][:200])
    if len(cagrilar) >= 2:
        print(TAMAM, "Çok turlu araç çağrısı thought_signature hatası olmadan tamamlandı.")
    else:
        print("[UYARI] Model 2. turda araç çağırmadı; hata yok ama test tam çok turlu olmadı.")
except Exception as e:
    sorun += 1
    print(HATA, "Canlı test başarısız: %s: %s" % (type(e).__name__, e))

print("\nSONUÇ:", "Her şey hazır." if sorun == 0 else "%d sorun var (yukarıya bak)." % sorun)
sys.exit(1 if sorun else 0)
