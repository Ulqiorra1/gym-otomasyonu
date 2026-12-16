from __future__ import annotations

"""Sahte (mock) işletme API'leri: PT takvimi, stok ve onay kuyruğu.

Bu fonksiyonlar LLM'e doğrudan verilmez; graph.py içindeki @tool sarmalayıcıları verilir.
`onayi_isle` ise ASLA ajana verilmez: onu yalnızca insan (patron) onay kapısı çağırır.
"""

import json
from datetime import datetime, time, timedelta

from database import (
    baglanti,
    bekleyen_onaylar,
    kritik_stoklari_getir,
    onaya_gonder,
)

# --- İşletme sabitleri (kurallar isletme_kurallari.txt ile aynı olmalı) ---
IPTAL_SINIRI_SAAT = 12          # Kural 1
TEDARIK_CARPANI = 2             # Kural 2
ACILIS_SAATI, KAPANIS_SAATI = 9, 21
SEANS_SURESI = timedelta(hours=1)

_TR = str.maketrans("İIıÇçĞğÖöŞşÜü", "iiiccggoossuu")


def _norm(metin: str) -> str:
    """Türkçe karakterleri sadeleştirip küçük harfe çevirir (isim eşleştirme için)."""
    return metin.translate(_TR).lower().strip()


# ---------------------------------------------------------------- PT takvimi

def musait_pt_saatleri(gun_sayisi: int = 2, antrenor: str | None = None) -> list[dict]:
    """Bugünden itibaren müsait PT saatlerini antrenör ve güne göre gruplayarak döndürür."""
    gun_sayisi = max(1, min(int(gun_sayisi), 7))
    simdi = datetime.now()

    with baglanti() as conn:
        antrenorler = [
            r["antrenor"]
            for r in conn.execute("SELECT DISTINCT antrenor FROM pt_takvimi ORDER BY antrenor")
        ]
        dolu = [
            (r["antrenor"], datetime.fromisoformat(r["baslangic"]), datetime.fromisoformat(r["bitis"]))
            for r in conn.execute(
                "SELECT antrenor, baslangic, bitis FROM pt_takvimi WHERE durum = 'planlandi'"
            )
        ]

    if antrenor:
        antrenorler = [a for a in antrenorler if _norm(antrenor) in _norm(a)]

    sonuc = []
    for a in antrenorler:
        for g in range(gun_sayisi):
            gun = (simdi + timedelta(days=g)).date()
            saatler = []
            for saat in range(ACILIS_SAATI, KAPANIS_SAATI):
                bas = datetime.combine(gun, time(saat))
                bit = bas + SEANS_SURESI
                if bas <= simdi:
                    continue
                if any(da == a and bas < dbit and bit > dbas for da, dbas, dbit in dolu):
                    continue
                saatler.append(f"{saat:02d}:00")
            if saatler:
                sonuc.append({"antrenor": a, "tarih": gun.isoformat(), "saatler": saatler})
    return sonuc


def uye_seanslarini_getir(uye_adi: str) -> list[dict]:
    """Üyenin ileri tarihli, planlı seanslarını döndürür (iptal için seans_id gerekir)."""
    simdi = datetime.now()
    with baglanti() as conn:
        satirlar = conn.execute(
            "SELECT * FROM pt_takvimi WHERE durum = 'planlandi' ORDER BY baslangic"
        ).fetchall()
    sonuc = []
    for r in satirlar:
        bas = datetime.fromisoformat(r["baslangic"])
        if bas > simdi and _norm(uye_adi) in _norm(r["uye_adi"]):
            sonuc.append(
                {
                    "seans_id": r["id"],
                    "uye_adi": r["uye_adi"],
                    "antrenor": r["antrenor"],
                    "baslangic": r["baslangic"],
                    "kalan_saat": round((bas - simdi).total_seconds() / 3600, 1),
                }
            )
    return sonuc


def pt_rezervasyon_yap(antrenor: str, uye_adi: str, baslangic: str) -> dict:
    """Müsait bir saate PT seansı oluşturur. baslangic: ISO format, örn. 2026-12-16T14:00:00"""
    try:
        bas = datetime.fromisoformat(baslangic).replace(second=0, microsecond=0)
    except ValueError:
        return {"basarili": False, "hata": "Geçersiz tarih formatı. Örnek: 2026-12-16T14:00:00"}

    uygun = None
    for m in musait_pt_saatleri(gun_sayisi=7, antrenor=antrenor):
        if m["tarih"] == bas.date().isoformat() and f"{bas:%H:%M}" in m["saatler"]:
            uygun = m
            break
    if uygun is None:
        return {"basarili": False, "hata": "Bu antrenör için seçilen saat müsait değil."}

    with baglanti() as conn:
        cur = conn.execute(
            "INSERT INTO pt_takvimi (antrenor, uye_adi, baslangic, bitis) VALUES (?, ?, ?, ?)",
            (uygun["antrenor"], uye_adi, bas.isoformat(), (bas + SEANS_SURESI).isoformat()),
        )
        seans_id = cur.lastrowid
    return {
        "basarili": True,
        "seans_id": seans_id,
        "antrenor": uygun["antrenor"],
        "uye_adi": uye_adi,
        "baslangic": bas.isoformat(),
    }


def pt_iptal_et(seans_id: int) -> dict:
    """12 saat veya daha fazla varsa seansı iptal eder; daha az varsa onay kuyruğuna atar."""
    with baglanti() as conn:
        s = conn.execute("SELECT * FROM pt_takvimi WHERE id = ?", (seans_id,)).fetchone()
        if s is None:
            return {"durum": "hata", "mesaj": f"{seans_id} numaralı seans bulunamadı."}
        if s["durum"] != "planlandi":
            return {"durum": "hata", "mesaj": f"Seans zaten '{s['durum']}' durumunda."}

        bas = datetime.fromisoformat(s["baslangic"])
        kalan = (bas - datetime.now()).total_seconds() / 3600
        if kalan <= 0:
            return {"durum": "hata", "mesaj": "Seans saati geçmiş, iptal edilemez."}

        if kalan >= IPTAL_SINIRI_SAAT:
            conn.execute("UPDATE pt_takvimi SET durum = 'iptal' WHERE id = ?", (seans_id,))
            return {
                "durum": "iptal_edildi",
                "seans_id": seans_id,
                "kalan_saat": round(kalan, 1),
                "mesaj": "Seans ücretsiz olarak iptal edildi.",
            }
        detay = {
            "seans_id": seans_id,
            "uye_adi": s["uye_adi"],
            "antrenor": s["antrenor"],
            "baslangic": s["baslangic"],
            "kalan_saat": round(kalan, 1),
        }

    # 12 saatten az kaldı -> patron onayı gerekir
    for o in bekleyen_onaylar():
        if o["tur"] == "pt_iptal" and json.loads(o["detay"]).get("seans_id") == seans_id:
            return {
                "durum": "onay_bekliyor",
                "onay_id": o["id"],
                "mesaj": "Bu seans için iptal talebi zaten patron onayında bekliyor.",
            }
    onay_id = onaya_gonder("pt_iptal", detay)
    return {
        "durum": "onaya_gonderildi",
        "onay_id": onay_id,
        "kalan_saat": detay["kalan_saat"],
        "mesaj": "Seansa 12 saatten az kaldığı için iptal talebi patron onayına gönderildi.",
    }


# ---------------------------------------------------------------- Stok / tedarik

def kritik_stoklari_tara() -> list[dict]:
    """Kritik eşiğin altındaki ürünleri, kurala göre önerilen sipariş miktarıyla döndürür."""
    return [
        {
            "urun_id": r["id"],
            "urun_adi": r["urun_adi"],
            "stok_adedi": r["stok_adedi"],
            "kritik_esik": r["kritik_esik"],
            "onerilen_miktar": r["kritik_esik"] * TEDARIK_CARPANI,
            "tedarikci": r["tedarikci"],
            "birim_fiyat": r["birim_fiyat"],
        }
        for r in kritik_stoklari_getir()
    ]


def tedarik_sepeti_onaya_ekle(urun_idleri: list[int] | None = None) -> dict:
    """Kritik ürünler için tedarikçi bazlı sepet hazırlar ve onay kuyruğuna ekler.

    Miktar her zaman kritik eşiğin TEDARIK_CARPANI katıdır; çağıran (LLM) miktar belirleyemez.
    Sipariş verilmez, yalnızca 'beklemede' kayıt oluşur.
    """
    kritik = {u["urun_id"]: u for u in kritik_stoklari_tara()}
    istenen = list(kritik) if not urun_idleri else list(dict.fromkeys(int(i) for i in urun_idleri))

    bekleyen = set()
    for o in bekleyen_onaylar():
        if o["tur"] == "tedarik_siparisi":
            bekleyen.update(k["urun_id"] for k in json.loads(o["detay"])["kalemler"])

    atlanan, gruplar = [], {}
    for uid in istenen:
        u = kritik.get(uid)
        if u is None:
            atlanan.append({"urun_id": uid, "neden": "Ürün kritik seviyenin altında değil veya bulunamadı."})
        elif uid in bekleyen:
            atlanan.append({"urun_id": uid, "neden": "Bu ürün için zaten onay bekleyen bir sipariş var."})
        else:
            miktar = u["onerilen_miktar"]
            gruplar.setdefault(u["tedarikci"], []).append(
                {
                    "urun_id": uid,
                    "urun_adi": u["urun_adi"],
                    "miktar": miktar,
                    "birim_fiyat": u["birim_fiyat"],
                    "tutar": miktar * u["birim_fiyat"],
                }
            )

    olusturulan = []
    for tedarikci, kalemler in gruplar.items():
        detay = {
            "tedarikci": tedarikci,
            "kalemler": kalemler,
            "toplam_tutar": sum(k["tutar"] for k in kalemler),
        }
        olusturulan.append({"onay_id": onaya_gonder("tedarik_siparisi", detay), **detay})

    return {
        "olusturulan_onaylar": olusturulan,
        "atlananlar": atlanan,
        "not": "Sipariş henüz verilmedi; patron onayı bekleniyor.",
    }


# ---------------------------------------------------------------- Onay kuyruğu

def onay_getir(onay_id: int) -> dict | None:
    with baglanti() as conn:
        r = conn.execute("SELECT * FROM onay_kuyrugu WHERE id = ?", (onay_id,)).fetchone()
    if r is None:
        return None
    kayit = dict(r)
    kayit["detay"] = json.loads(kayit["detay"])
    return kayit


def onayi_isle(onay_id: int, onayla: bool, karar_notu: str = "") -> dict:
    """Patron kararını uygular. YALNIZCA insan onay kapısı çağırmalıdır.

    - tedarik_siparisi onaylanırsa: sipariş kesinleşir (mock) ve stok güncellenir.
    - pt_iptal onaylanırsa: seans iptal edilir.
    - Reddedilirse: hiçbir değişiklik yapılmaz, gerekçe (karar_notu) kayda geçer.
    """
    with baglanti() as conn:
        r = conn.execute("SELECT * FROM onay_kuyrugu WHERE id = ?", (onay_id,)).fetchone()
        if r is None:
            return {"onay_id": onay_id, "basarili": False, "mesaj": f"Onay kaydı {onay_id} bulunamadı."}
        if r["durum"] != "beklemede":
            return {
                "onay_id": onay_id,
                "basarili": False,
                "mesaj": f"Onay {onay_id} zaten '{r['durum']}' durumunda.",
            }

        detay = json.loads(r["detay"])
        mesaj = ""
        if onayla and r["tur"] == "tedarik_siparisi":
            for k in detay["kalemler"]:
                conn.execute(
                    "UPDATE stoklar SET stok_adedi = stok_adedi + ? WHERE id = ?",
                    (k["miktar"], k["urun_id"]),
                )
            mesaj = (
                f"Sipariş SIP-{onay_id:04d} onaylandı ({detay['tedarikci']}, "
                f"{detay['toplam_tutar']:.0f} TL); stoklar güncellendi."
            )
        elif onayla and r["tur"] == "pt_iptal":
            conn.execute(
                "UPDATE pt_takvimi SET durum = 'iptal' WHERE id = ? AND durum = 'planlandi'",
                (detay["seans_id"],),
            )
            mesaj = f"{detay['uye_adi']} için {detay['baslangic']} seansının iptali onaylandı."
        elif not onayla:
            mesaj = f"Onay {onay_id} ({r['tur']}) reddedildi; işlem yapılmadı."
            if karar_notu:
                mesaj += f" Gerekçe: {karar_notu}"

        conn.execute(
            "UPDATE onay_kuyrugu SET durum = ?, karar_zamani = ?, karar_notu = ? WHERE id = ?",
            (
                "onaylandi" if onayla else "reddedildi",
                datetime.now().isoformat(),
                karar_notu,
                onay_id,
            ),
        )
    return {"onay_id": onay_id, "basarili": True, "onaylandi": bool(onayla), "mesaj": mesaj}


if __name__ == "__main__":
    from database import init_db

    init_db()
    print("Müsait saatler:", musait_pt_saatleri(1))
    print("Kritik stoklar:", [u["urun_adi"] for u in kritik_stoklari_tara()])
