@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Gym Otomasyonu - Veritabanini Sifirla

echo ============================================================
echo  Veritabanini sifirla
echo ============================================================
echo Silinecekler:
echo   data\gym.db      (PT seanslari, stoklar, onay kuyrugu)
echo   data\chroma      (kural indeksi)
echo Bu islem geri alinamaz. Uygulama aciksa once kapatin.
echo Sonraki acilista ornek veriler yeniden olusturulur.
echo.
choice /c EH /n /m "Emin misiniz? (E/H) "
if errorlevel 2 goto :iptal

if exist "data\gym.db" del /f /q "data\gym.db"
if exist "data\gym.db-wal" del /f /q "data\gym.db-wal"
if exist "data\gym.db-shm" del /f /q "data\gym.db-shm"
if exist "data\gym.db-journal" del /f /q "data\gym.db-journal"
if exist "data\gym.db" goto :hata

if exist "data\chroma" rmdir /s /q "data\chroma"
if exist "data\chroma" goto :hata

echo.
echo Tamam. Veritabani ve kural indeksi silindi.
pause
exit /b 0

:iptal
echo.
echo Iptal edildi, hicbir sey silinmedi.
pause
exit /b 0

:hata
echo.
echo HATA: Dosyalar silinemedi. Uygulama (Streamlit penceresi) acik olabilir; kapatip tekrar deneyin.
pause
exit /b 1
