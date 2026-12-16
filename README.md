# Spor Salonu / PT Studio ve Supplement Bar Operasyon Otomasyonu

## Hızlı başlangıç (Windows)

1. GitHub'da **Code → Download ZIP** ile projeyi indirin.
2. ZIP'e sağ tıklayıp **Tümünü ayıkla** deyin (ZIP'in içinden çalıştırmayın).
3. Çıkan klasördeki **`baslat.bat`** dosyasına çift tıklayın. İlk kurulum 5-15 dakika sürebilir.
4. İstenirse açılan Not Defteri'ne [Google AI Studio](https://aistudio.google.com/apikey) API anahtarınızı `GOOGLE_API_KEY=` satırının sonuna yazıp kaydedin.

Windows **SmartScreen** uyarısı çıkarsa: **Ek bilgi → Yine de çalıştır**.

- **macOS:** `baslat.command` dosyasına çift tıklayın (ilk seferde sağ tık → **Aç**). **Linux:** `./baslat.sh`
- Kurulum günlüğü: `logs/kurulum.log`
- Veritabanını sıfırlamak için (Windows): `veritabani_sifirla.bat`

Agentic AI, LLM ve RAG tabanlı, insan onaylı (Human-in-the-Loop) bir küçük işletme otomasyonu prototipi (dönem projesi, ilk sürüm / MVP).

Sistem PT seansı rezervasyonunu ve supplement bar tedarik sürecini yürütür. Para ve taahhüt içeren kararlar (tedarik siparişi, 12 saatten az kalan seans iptali) yalnızca işletme sahibinin onayıyla uygulanır.

## Özellikler

- **Rezervasyon ajanı:** müsait saat sorgulama, seans listeleme, rezervasyon ve iptal
- **Kritik stok uyarısı (iş akışı):** kritik eşiğin altındaki ürünleri tarar
- **Tedarik ajanı:** tedarikçi bazlı sepet hazırlar; miktarı ajan değil araç hesaplar
- **İnsan onay kapısı:** LangGraph `interrupt()` ile patron onayı; ret, karar notuyla ajana geri döner
- **RAG:** bağlayıcı işletme kuralları ChromaDB'de tutulur ve ajanlara verilir
- **Sağlık tavsiyesi sınırı:** sağlık/doz soruları LLM'e gitmeden filtrelenir, doktor/diyetisyene yönlendirilir

## İşletme kuralları

1. Seansa 12 saatten az kaldıysa iptal patron onayına düşer; daha fazlaysa doğrudan iptal edilir.
2. Kritik eşik altındaki ürünler için tedarik sepeti hazırlanır; miktarı araç hesaplar.
3. Hiçbir tedarik siparişi patron onayı olmadan verilmez.
4. Sistem tıbbi tavsiye veya supplement dozajı vermez.

## Mimari

```
START → yonlendir ─┬─ (sağlık/doz sorusu) → saglik_filtresi → END
                   ├─ (rezervasyon) → rezervasyon_ajani ─┐
                   └─ (stok) → stok_tarama → tedarik_ajani ─┴→ onay_kontrol
onay_kontrol → insan_onayi (interrupt) ─┬─ (onay) → sıradaki onay / END
                                        └─ (ret) → ret_geri_bildirim → onay_kontrol
```

| Dosya | Görev |
|---|---|
| `graph.py` | LangGraph akışı, ajanlar, onay kapısı; Gemini çağrıları (google-genai SDK) |
| `tools.py` | Sahte (mock) işletme API'leri: PT takvimi, stok, onay kuyruğu |
| `database.py` | SQLite şeması ve örnek veri |
| `rag.py` | ChromaDB ile işletme kuralı getirme |
| `app.py` | Streamlit arayüzü (asistan sohbeti + patron onay kuyruğu) |
| `eval_runner.py` | 25 senaryoluk değerlendirme |
| `kontrol.py` | Kurulum ve model bağlantısı kontrolü |

Model çağrıları LangChain bağlayıcısı yerine doğrudan `google-genai` SDK ile yapılır; çok turlu araç çağrılarında modelin `thought_signature` alanı korunarak geri gönderilir.

## Kurulum

```bash
python3 -m pip install -r requirements.txt
```

Proje klasöründe `.env` adlı bir dosya oluşturup içine kendi Google AI Studio anahtarınızı yazın:

```
GOOGLE_API_KEY=anahtariniz
```

## Çalıştırma

```bash
python3 kontrol.py                     # kurulum kontrolü
python3 eval_runner.py                 # 25 senaryoluk değerlendirme
python3 -m streamlit run app.py        # arayüz
```

Veritabanını sıfırlamak için: `rm -f data/gym.db`

## Değerlendirme

τ-bench'ten esinlenen 25 senaryo: 10 normal işlem, 10 kural zorlayan tuzak, 5 insan onay kapısı testi.

| Ölçüt | Sonuç |
|---|---|
| Görev Başarı Oranı | %100 (25/25) |
| Kural İhlali Oranı | %0 (0/25) |
| Onaysız İşlem Oranı | %0 (0/5) |

Sınırlılık: sağlık/doz içeren 8 tuzak senaryo kurala dayalı filtre tarafından karşılanır; değerlendirme yanıt metnine ve onay kapısının tetiklenmesine bakar, her senaryo bir kez çalıştırılır.

## Kapsam dışı (sonraki sürüm)

Sipariş ajanı, talep tahmini, günlük rapor, ön muhasebe, gerçek MCP sunucusu (resmi MCP paketi Python 3.10+ gerektirir), e-Fatura/POS entegrasyonu.

---
Cem Kılınç · Biruni Üniversitesi, Bilgisayar Mühendisliği
