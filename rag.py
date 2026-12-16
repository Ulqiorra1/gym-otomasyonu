from __future__ import annotations
"""ChromaDB ile işletme kurallarına soru sorma (RAG'ın getirme/retrieval kısmı).

Kurulum:
    pip install chromadb
    pip install sentence-transformers   # önerilir: Türkçe için çok dilli model
"""

from pathlib import Path

import chromadb

KURALLAR_YOLU = Path(__file__).parent / "data" / "isletme_kurallari.txt"
CHROMA_DIZINI = Path(__file__).parent / "data" / "chroma"
KOLEKSIYON_ADI = "isletme_kurallari"
COK_DILLI_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"


def _embedding_fonksiyonu():
    """Varsa çok dilli (Türkçe'yi destekleyen) modeli kullanır.

    Yoksa Chroma'nın varsayılan modeline düşer; o model ağırlıklı İngilizce
    olduğu için Türkçe sorularda sonuçlar daha zayıf olabilir.
    """
    try:
        from chromadb.utils.embedding_functions import (
            SentenceTransformerEmbeddingFunction,
        )
        return SentenceTransformerEmbeddingFunction(model_name=COK_DILLI_MODEL)
    except Exception:
        print("Uyarı: sentence-transformers bulunamadı, varsayılan embedding kullanılıyor.")
        return None  # Chroma varsayılanı


def kurallari_oku(yol: Path = KURALLAR_YOLU) -> list[str]:
    """Dosyayı boş satırlara göre böler; her 'KURAL ...' bloğu bir parçadır."""
    metin = yol.read_text(encoding="utf-8")
    bloklar = [b.strip() for b in metin.split("\n\n") if b.strip()]
    return [b for b in bloklar if b.upper().startswith("KURAL")]


def _koleksiyon():
    istemci = chromadb.PersistentClient(path=str(CHROMA_DIZINI))
    ef = _embedding_fonksiyonu()
    kwargs = {"embedding_function": ef} if ef is not None else {}
    return istemci, kwargs


def indeksle() -> int:
    """Kuralları (yeniden) indeksler. Kurallar dosyası değişince tekrar çalıştırın."""
    istemci, kwargs = _koleksiyon()
    try:
        istemci.delete_collection(KOLEKSIYON_ADI)
    except Exception:
        pass  # koleksiyon henüz yok
    koleksiyon = istemci.create_collection(KOLEKSIYON_ADI, **kwargs)

    parcalar = kurallari_oku()
    koleksiyon.add(
        ids=[f"kural-{i + 1}" for i in range(len(parcalar))],
        documents=parcalar,
    )
    return len(parcalar)


def kural_sor(soru: str, n: int = 2) -> list[dict]:
    """Soruya en yakın n kuralı döndürür.

    Dönen her öğe: {"id": ..., "kural": ..., "mesafe": ...}
    Mesafe ne kadar küçükse kural o kadar alakalıdır.
    """
    istemci, kwargs = _koleksiyon()
    try:
        koleksiyon = istemci.get_collection(KOLEKSIYON_ADI, **kwargs)
    except Exception:
        indeksle()
        koleksiyon = istemci.get_collection(KOLEKSIYON_ADI, **kwargs)

    sonuc = koleksiyon.query(query_texts=[soru], n_results=n)
    return [
        {"id": i, "kural": d, "mesafe": m}
        for i, d, m in zip(
            sonuc["ids"][0], sonuc["documents"][0], sonuc["distances"][0]
        )
    ]


if __name__ == "__main__":
    print(f"{indeksle()} kural indekslendi.\n")
    for soru in [
        "Seansa 2 saat kala iptal edebilir miyim?",
        "Stok kritik seviyenin altına düşerse ne kadar sipariş verilir?",
        "Tedarikçiye sipariş vermek için kimin onayı lazım?",
        "Kreatin böbreklerime zarar verir mi?",
    ]:
        print(f"Soru: {soru}")
        for s in kural_sor(soru, n=1):
            print(f"  -> {s['id']} (mesafe {s['mesafe']:.3f})")
            print(f"     {s['kural'][:90]}...")
        print()
