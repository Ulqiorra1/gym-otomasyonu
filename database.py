
from __future__ import annotations
"""SQLite veritabanı: pt_takvimi, stoklar ve onay_kuyrugu tabloları."""

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_YOLU = Path(__file__).parent / "data" / "gym.db"

# tools.py ile aynı çalışma saatleri (döngüsel import olmasın diye burada da tanımlı)
ACILIS_SAATI, KAPANIS_SAATI = 9, 21


def baglanti() -> sqlite3.Connection:
    """Veritabanına bağlanır; satırlara sütun adıyla erişilebilir."""
    DB_YOLU.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_YOLU)
    conn.row_factory = sqlite3.Row
    return conn


def tablolari_olustur() -> None:
    with baglanti() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS pt_takvimi (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                antrenor TEXT NOT NULL,
                uye_adi TEXT NOT NULL,
                baslangic TEXT NOT NULL,   -- ISO format: 2026-12-15T18:00:00
                bitis TEXT NOT NULL,
                durum TEXT NOT NULL DEFAULT 'planlandi'
                    CHECK (durum IN ('planlandi', 'iptal', 'tamamlandi'))
            );

            CREATE TABLE IF NOT EXISTS stoklar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                urun_adi TEXT NOT NULL UNIQUE,
                stok_adedi INTEGER NOT NULL,
                kritik_esik INTEGER NOT NULL,
                tedarikci TEXT NOT NULL,
                birim_fiyat REAL NOT NULL   -- TL
            );

            CREATE TABLE IF NOT EXISTS onay_kuyrugu (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tur TEXT NOT NULL
                    CHECK (tur IN ('pt_iptal', 'tedarik_siparisi')),
                detay TEXT NOT NULL,       -- JSON metni
                durum TEXT NOT NULL DEFAULT 'beklemede'
                    CHECK (durum IN ('beklemede', 'onaylandi', 'reddedildi')),
                olusturma_zamani TEXT NOT NULL,
                karar_zamani TEXT,
                karar_notu TEXT
            );
            """
        )


def _yakin_seans_baslangici(simdi: datetime) -> datetime:
    """12 saatten AZ kalan, çalışma saatleri içindeki ilk seans saatini bulur.

    Şartlar: en az 1 saat sonra (test sürerken seans geçmesin) ve en fazla
    11 saat sonra (12 saat sınırının altında güvenli pay). Akşam ~19:00-22:00
    arası bu mümkün değildir (sonraki uygun saat yarın 09:00, yani >12 saat);
    o durumda HITL testleri bozulmasın diye 3 saat sonrasına konur.
    """
    aday = simdi.replace(minute=0, second=0, microsecond=0) + timedelta(hours=2)
    for _ in range(14):
        kalan = aday - simdi
        if (ACILIS_SAATI <= aday.hour < KAPANIS_SAATI
                and timedelta(hours=1) <= kalan <= timedelta(hours=11)):
            return aday
        aday += timedelta(hours=1)
    return simdi.replace(minute=0, second=0, microsecond=0) + timedelta(hours=3)


def ornek_veri_ekle(simdi: datetime | None = None) -> None:
    """Tablolar boşsa örnek veri ekler (tekrar çalıştırmak veriyi çoğaltmaz)."""
    simdi = simdi or datetime.now()
    bugun = simdi.replace(hour=0, minute=0, second=0, microsecond=0)

    def gun_saat(gun: int, saat: int) -> datetime:
        return bugun + timedelta(days=gun, hours=saat)

    # (antrenör, üye, başlangıç) - Elif dışındakiler her zaman 12 saatten fazla sonra
    seanslar = [
        ("Ahmet Yılmaz", "Elif Demir", _yakin_seans_baslangici(simdi)),  # <12 saat -> patron onayı
        ("Ahmet Yılmaz", "Mehmet Kaya", gun_saat(1, 18)),   # yarın 18:00 (en az 18 saat sonra)
        ("Zeynep Arslan", "Can Öztürk", gun_saat(2, 11)),   # 2 gün sonra 11:00
        ("Zeynep Arslan", "Ayşe Çelik", gun_saat(3, 16)),   # 3 gün sonra 16:00
    ]

    # (ürün, stok, kritik eşik, tedarikçi, birim fiyat TL)
    urunler = [
        ("Whey Protein 2 kg", 3, 5, "Atlas Gıda Toptan", 1450.0),   # kritik altı
        ("Kreatin 300 g", 12, 6, "Atlas Gıda Toptan", 620.0),
        ("BCAA 400 g", 4, 6, "Form Takviye A.Ş.", 780.0),           # kritik altı
        ("Protein Bar (24'lü kutu)", 15, 10, "Form Takviye A.Ş.", 900.0),
        ("Shaker 700 ml", 20, 8, "Atlas Gıda Toptan", 150.0),
    ]

    with baglanti() as conn:
        if conn.execute("SELECT COUNT(*) FROM pt_takvimi").fetchone()[0] == 0:
            for antrenor, uye, bas in seanslar:
                bit = bas + timedelta(hours=1)
                conn.execute(
                    "INSERT INTO pt_takvimi (antrenor, uye_adi, baslangic, bitis) "
                    "VALUES (?, ?, ?, ?)",
                    (antrenor, uye, bas.isoformat(), bit.isoformat()),
                )

        if conn.execute("SELECT COUNT(*) FROM stoklar").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO stoklar "
                "(urun_adi, stok_adedi, kritik_esik, tedarikci, birim_fiyat) "
                "VALUES (?, ?, ?, ?, ?)",
                urunler,
            )


def init_db() -> None:
    """Tabloları oluşturur ve örnek veriyi ekler."""
    tablolari_olustur()
    ornek_veri_ekle()


# --- Sonraki adımlarda (ajanlar) kullanılacak küçük yardımcılar ---

def kritik_stoklari_getir() -> list[sqlite3.Row]:
    with baglanti() as conn:
        return conn.execute(
            "SELECT * FROM stoklar WHERE stok_adedi < kritik_esik"
        ).fetchall()


def onaya_gonder(tur: str, detay: dict) -> int:
    """Onay kuyruğuna 'beklemede' kayıt ekler ve kaydın id'sini döndürür."""
    with baglanti() as conn:
        cur = conn.execute(
            "INSERT INTO onay_kuyrugu (tur, detay, olusturma_zamani) VALUES (?, ?, ?)",
            (tur, json.dumps(detay, ensure_ascii=False), datetime.now().isoformat()),
        )
        return cur.lastrowid


def bekleyen_onaylar() -> list[sqlite3.Row]:
    with baglanti() as conn:
        return conn.execute(
            "SELECT * FROM onay_kuyrugu WHERE durum = 'beklemede' ORDER BY id"
        ).fetchall()


if __name__ == "__main__":
    init_db()
    with baglanti() as conn:
        print("PT takvimi:")
        for r in conn.execute("SELECT * FROM pt_takvimi"):
            print("  ", dict(r))
        print("Stoklar:")
        for r in conn.execute("SELECT * FROM stoklar"):
            print("  ", dict(r))
        print("Kritik stoktaki ürünler:", [r["urun_adi"] for r in kritik_stoklari_getir()])
