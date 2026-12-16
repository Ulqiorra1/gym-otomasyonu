#!/usr/bin/env bash
# Spor Salonu / PT Studio Otomasyonu - tek tikla kurulum ve calistirma (Linux / macOS)
# Kullanim:  ./baslat.sh     (macOS'ta cift tiklamak icin baslat.command)

cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
ROOT="$(pwd)"
LOG="logs/kurulum.log"
VPY=".venv/bin/python"
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8

bekle() { if [ -t 0 ]; then read -r -p "Kapatmak icin Enter'a basin... " _ || true; fi; }

sor() {  # sor "soru (E/H)"  -> evet ise 0
    local c=""
    if [ -t 0 ]; then read -r -p "$1 " c || c="H"; fi
    case "$c" in E|e|Y|y) return 0 ;; *) return 1 ;; esac
}

hata() {  # hata "adim adi"
    echo
    echo "============================================================"
    echo " HATA - basarisiz adim: $1"
    echo " Ayrintilar icin log dosyasi: $ROOT/$LOG"
    echo "============================================================"
    bekle
    exit 1
}

iptal() { echo; echo "Islem kullanici tarafindan iptal edildi."; bekle; exit 1; }

logla() {  # komutu calistirir; cikti hem ekrana hem log dosyasina gider
    "$@" 2>&1 | tee -a "$LOG"
    return "${PIPESTATUS[0]}"
}

hash_hesapla() {
    if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | awk '{print $1}'
    elif command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
    fi
}

anahtar_tamam_mi() {  # anahtar degeri ekrana veya loga ASLA yazdirilmaz
    local v
    v="$(grep -E '^[[:space:]]*GOOGLE_API_KEY=' .env 2>/dev/null | tail -n 1 | cut -d= -f2- | tr -d " \r\"'")"
    [ -n "$v" ] && [ "$(printf '%s' "$v" | tr '[:upper:]' '[:lower:]')" != "anahtariniz" ]
}

echo "============================================================"
echo " Spor Salonu / PT Studio Otomasyonu - Baslatici"
echo "============================================================"
echo

# ---------------------------------------------------------------
# 1) ZIP / gecici klasor kontrolu
# ---------------------------------------------------------------
zip_uyari() {
    echo
    echo "Proje ZIP icinden veya gecici bir klasorden calistiriliyor."
    echo "ZIP'i kalici bir klasore ayiklayin, cikan klasordeki baslat betigini calistirin."
    echo
    bekle
    exit 1
}
if [ ! -f app.py ] || [ ! -f requirements.txt ]; then zip_uyari; fi
case "$ROOT" in
    /tmp/*|/private/tmp/*|/var/folders/*|/private/var/folders/*|*.zip/*|*/Temp/*) zip_uyari ;;
esac
if [ -n "${TMPDIR:-}" ]; then
    case "$ROOT/" in "${TMPDIR%/}"/*) zip_uyari ;; esac
fi

mkdir -p logs data
echo "===== baslat.sh $(date '+%Y-%m-%d %H:%M:%S') =====" >> "$LOG"

# ---------------------------------------------------------------
# 2) Python secimi: 3.12, 3.11, 3.13, sonra python3
# ---------------------------------------------------------------
PY=""
for c in python3.12 python3.11 python3.13 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys" >/dev/null 2>&1; then
        PY="$c"
        break
    fi
done
if [ -z "$PY" ]; then
    echo
    echo "Python bulunamadi. Python 3.12 indirin: https://www.python.org/downloads/"
    echo "macOS: brew install python@3.12   |   Debian/Ubuntu: sudo apt install python3 python3-venv"
    echo
    bekle
    exit 1
fi
read -r PYNUM PYVER < <("$PY" -c 'import sys; v=sys.version_info; print(v[0]*100+v[1], "%d.%d" % (v[0], v[1]))')
echo "Python bulundu: $PY (surum $PYVER)"
echo "Python: $PY $PYVER" >> "$LOG"
if [ "$PYNUM" -ge 314 ] || [ "$PYNUM" -lt 310 ]; then
    echo
    echo "UYARI: Python $PYVER ile chromadb/torch kurulamayabilir, Python 3.12 onerilir."
    sor "Yine de devam edilsin mi? (E/H)" || iptal
fi

# ---------------------------------------------------------------
# 3) Sanal ortam (.venv)
# ---------------------------------------------------------------
if [ -e .venv ] && ! "$VPY" -c "import sys" >/dev/null 2>&1; then
    echo "Mevcut .venv bozuk, silinip yeniden olusturulacak..."
    rm -rf .venv
fi
if [ ! -x "$VPY" ]; then
    echo "Sanal ortam olusturuluyor (.venv)..."
    if ! "$PY" -m venv .venv >> "$LOG" 2>&1; then
        echo "Ipucu: Debian/Ubuntu icin 'sudo apt install python3-venv' gerekebilir."
        hata "Sanal ortam (venv) olusturma"
    fi
fi

# ---------------------------------------------------------------
# 4) Paketler (requirements.txt hash'i degismediyse atla)
# ---------------------------------------------------------------
NEWHASH="$(hash_hesapla requirements.txt)"
OLDHASH=""
[ -f .venv/.req_hash ] && OLDHASH="$(cat .venv/.req_hash)"
if [ -z "$NEWHASH" ]; then
    echo "UYARI: requirements.txt hash'i hesaplanamadi, paketler her acilista kontrol edilecek."
fi
if [ -n "$NEWHASH" ] && [ "$NEWHASH" = "$OLDHASH" ]; then
    echo "Paketler guncel (requirements.txt degismedi), kurulum atlandi."
else
    echo
    echo "Ilk kurulum 5-15 dakika surebilir (torch/chromadb buyuk paketler)."
    echo "Lutfen pencereyi kapatmayin. Ayrintilar: $LOG"
    echo
    logla "$VPY" -m pip install --upgrade pip || echo "UYARI: pip guncellenemedi, mevcut surumle devam ediliyor."
    logla "$VPY" -m pip install -r requirements.txt || hata "Paket kurulumu (pip install -r requirements.txt)"
    [ -n "$NEWHASH" ] && printf '%s\n' "$NEWHASH" > .venv/.req_hash
fi

# ---------------------------------------------------------------
# 5) .env ve API anahtari
# ---------------------------------------------------------------
if [ ! -f .env ]; then
    if [ -f .env.example ]; then cp .env.example .env; else echo "GOOGLE_API_KEY=" > .env; fi
fi
chmod 600 .env 2>/dev/null || true
# Bos "GEMINI_MODEL=" satiri varsayilan model adini ezip bos birakir; temizle.
if grep -qE '^GEMINI_MODEL=[[:space:]]*$' .env; then
    grep -vE '^GEMINI_MODEL=[[:space:]]*$' .env > .env.tmp
    mv .env.tmp .env
    chmod 600 .env 2>/dev/null || true
fi

if ! anahtar_tamam_mi; then
    echo
    echo "Google AI Studio anahtariniz gerekli: https://aistudio.google.com/apikey"
    echo ".env dosyasi simdi acilacak: GOOGLE_API_KEY= yazisinin hemen sonuna anahtari"
    echo "bosluk birakmadan yazin, kaydedip kapatin."
    if [ "$(uname)" = "Darwin" ]; then
        open -W -e .env
    else
        ED="${EDITOR:-}"
        if [ -z "$ED" ]; then
            for e in nano vim vi; do
                if command -v "$e" >/dev/null 2>&1; then ED="$e"; break; fi
            done
        fi
        if [ -n "$ED" ]; then
            "$ED" .env
        else
            echo "Metin duzenleyici bulunamadi. .env dosyasini elle duzenleyin: $ROOT/.env"
        fi
    fi
    if ! anahtar_tamam_mi; then
        echo
        echo "UYARI: GOOGLE_API_KEY hala bos. Arayuz acilir ama sohbet calismaz."
    fi
fi

# ---------------------------------------------------------------
# 6) Kurulum kontrolu
# ---------------------------------------------------------------
echo
echo "Kurulum kontrolu yapiliyor (kontrol.py)..."
if ! logla "$VPY" kontrol.py; then
    echo
    sor "Kontrol basarisiz, yine de arayuz acilsin mi? (E/H)" || iptal
fi

# ---------------------------------------------------------------
# 7) Streamlit ilk acilis e-posta sorusunu atlat, arayuzu baslat
# ---------------------------------------------------------------
if [ ! -f "$HOME/.streamlit/credentials.toml" ]; then
    mkdir -p "$HOME/.streamlit"
    printf '[general]\nemail = ""\n' > "$HOME/.streamlit/credentials.toml"
fi
echo
echo "Arayuz baslatiliyor. Tarayici otomatik acilacak."
echo "Durdurmak icin bu pencerede Ctrl+C tuslarina basin."
echo "Ilk sohbette model indiriliyor olabilir, birkac dakika bekleyin."
echo
"$VPY" -m streamlit run app.py
rc=$?
if [ "$rc" -ne 0 ] && [ "$rc" -ne 130 ] && [ "$rc" -ne 143 ]; then
    hata "Arayuz (streamlit) hata ile kapandi (cikis kodu $rc)"
fi
echo
echo "Uygulama kapatildi."
bekle
exit 0
