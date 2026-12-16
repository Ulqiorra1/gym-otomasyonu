@echo off
chcp 65001 >nul
cd /d "%~dp0"
setlocal EnableExtensions
set "HERE=%~dp0"
setlocal EnableDelayedExpansion
title Gym Otomasyonu - Baslat
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "LOG=logs\kurulum.log"
set "ADIM="

echo ============================================================
echo  Spor Salonu / PT Studio Otomasyonu - Baslatici
echo ============================================================
echo.

rem ---------------------------------------------------------------
rem 1) ZIP / gecici klasor kontrolu
rem ---------------------------------------------------------------
if not exist "app.py" goto :zip
if not exist "requirements.txt" goto :zip
set "T=!HERE:%TEMP%=!"
if /i not "!T!"=="!HERE!" goto :zip
set "T=!HERE:.zip\=!"
if /i not "!T!"=="!HERE!" goto :zip

if not exist "logs" mkdir "logs"
>>"%LOG%" echo ===== baslat.bat %DATE% %TIME% =====

rem ---------------------------------------------------------------
rem 2) Python secimi: 3.12, 3.11, 3.13, sonra python
rem ---------------------------------------------------------------
set "PYCMD="
for %%V in (3.12 3.11 3.13) do if not defined PYCMD (py -%%V -c "import sys" >nul 2>&1 && set "PYCMD=py -%%V")
if not defined PYCMD (python -c "import sys" >nul 2>&1 && set "PYCMD=python")
if not defined PYCMD goto :python_yok

set "PYNUM="
set "PYVER="
for /f "tokens=1,2,3" %%A in ('%PYCMD% -c "import sys; v=sys.version_info; print(v[0]*100+v[1], v[0], v[1])"') do (set "PYNUM=%%A" & set "PYVER=%%B.%%C")
if not defined PYNUM goto :python_yok
echo Python bulundu: !PYCMD!  (surum !PYVER!)
>>"%LOG%" echo Python: !PYCMD! !PYVER!

set "UYAR="
if !PYNUM! GEQ 314 set "UYAR=1"
if !PYNUM! LSS 310 set "UYAR=1"
if not defined UYAR goto :py_tamam
echo.
echo UYARI: Python !PYVER! ile chromadb/torch kurulamayabilir, Python 3.12 onerilir.
call :sor "Yine de devam edilsin mi? (E/H)"
if "!DEVAM!"=="0" goto :iptal
:py_tamam

rem ---------------------------------------------------------------
rem 3) Sanal ortam (.venv)
rem ---------------------------------------------------------------
if not exist ".venv\Scripts\python.exe" goto :venv_yap
".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
if not errorlevel 1 goto :venv_hazir
echo Mevcut .venv bozuk, silinip yeniden olusturulacak...
:venv_yap
if exist ".venv" rmdir /s /q ".venv"
echo Sanal ortam olusturuluyor (.venv)...
%PYCMD% -m venv ".venv" >>"%LOG%" 2>&1
if errorlevel 1 set "ADIM=Sanal ortam (venv) olusturma" & goto :hata
:venv_hazir

rem ---------------------------------------------------------------
rem 4) Paketler (requirements.txt hash'i degismediyse atla)
rem ---------------------------------------------------------------
set "NEWHASH="
for /f "skip=1 delims=" %%H in ('certutil -hashfile "requirements.txt" SHA256 2^>nul') do if not defined NEWHASH set "NEWHASH=%%H"
if defined NEWHASH set "NEWHASH=!NEWHASH: =!"
if not defined NEWHASH echo UYARI: requirements.txt hash'i hesaplanamadi, paketler her acilista kontrol edilecek.
set "OLDHASH="
if exist ".venv\.req_hash" set /p OLDHASH=<".venv\.req_hash"
if defined NEWHASH if /i "!OLDHASH!"=="!NEWHASH!" goto :paket_atla

echo.
echo Ilk kurulum 5-15 dakika surebilir (torch/chromadb buyuk paketler).
echo Lutfen pencereyi kapatmayin. Ayrintilar: %LOG%
echo.
call :logla -m pip install --upgrade pip
if errorlevel 1 echo UYARI: pip guncellenemedi, mevcut surumle devam ediliyor.
call :logla -m pip install -r requirements.txt
if errorlevel 1 set "ADIM=Paket kurulumu (pip install -r requirements.txt)" & goto :hata
if defined NEWHASH >".venv\.req_hash" echo !NEWHASH!
goto :paket_tamam
:paket_atla
echo Paketler guncel (requirements.txt degismedi), kurulum atlandi.
:paket_tamam

rem ---------------------------------------------------------------
rem 5) .env ve API anahtari
rem ---------------------------------------------------------------
if exist ".env" goto :env_var
if exist ".env.example" (copy /y ".env.example" ".env" >nul) else (>".env" echo GOOGLE_API_KEY=)
:env_var
rem Bos "GEMINI_MODEL=" satiri varsayilan model adini ezip bos birakir; temizle.
findstr /b /r /c:"GEMINI_MODEL= *$" ".env" >nul 2>&1
if errorlevel 1 goto :env_temiz
findstr /v /b /r /c:"GEMINI_MODEL= *$" ".env" >".env.tmp"
move /y ".env.tmp" ".env" >nul
:env_temiz

call :anahtar_kontrol
if "!KEYOK!"=="1" goto :anahtar_tamam
echo.
echo Google AI Studio anahtariniz gerekli: https://aistudio.google.com/apikey
echo .env dosyasi simdi Not Defteri'nde acilacak, anahtari yazip kaydedin ve kapatin.
echo GOOGLE_API_KEY= yazisinin hemen sonuna, bosluk birakmadan yapistirin.
start /wait notepad ".env"
call :anahtar_kontrol
if "!KEYOK!"=="1" goto :anahtar_tamam
echo.
echo Anahtar henuz gorunmuyor. Not Defteri hala aciksa kaydedip kapatin,
echo sonra buraya donup bir tusa basin.
pause >nul
call :anahtar_kontrol
if "!KEYOK!"=="1" goto :anahtar_tamam
echo.
echo UYARI: GOOGLE_API_KEY hala bos. Arayuz acilir ama sohbet calismaz.
:anahtar_tamam

rem ---------------------------------------------------------------
rem 6) data klasoru ve kurulum kontrolu
rem ---------------------------------------------------------------
if not exist "data" mkdir "data"
echo.
echo Kurulum kontrolu yapiliyor (kontrol.py)...
call :logla kontrol.py
if not errorlevel 1 goto :kontrol_tamam
echo.
call :sor "Kontrol basarisiz, yine de arayuz acilsin mi? (E/H)"
if "!DEVAM!"=="0" goto :iptal
:kontrol_tamam

rem ---------------------------------------------------------------
rem 7) Streamlit ilk acilis e-posta sorusunu atlat, arayuzu baslat
rem ---------------------------------------------------------------
set "SLDIR=%USERPROFILE%\.streamlit"
if exist "!SLDIR!\credentials.toml" goto :sl_hazir
if not exist "!SLDIR!" mkdir "!SLDIR!"
>"!SLDIR!\credentials.toml" echo [general]
>>"!SLDIR!\credentials.toml" echo email = ""
:sl_hazir
echo.
echo Arayuz baslatiliyor. Tarayici otomatik acilacak.
echo Durdurmak icin bu pencerede Ctrl+C tuslarina basin.
echo Ilk sohbette model indiriliyor olabilir, birkac dakika bekleyin.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 set "ADIM=Arayuz (streamlit) hata ile kapandi" & goto :hata
echo.
echo Uygulama kapatildi.
pause
exit /b 0

rem ===============================================================
:zip
echo.
echo Proje ZIP icinden calistiriliyor. ZIP'e sag tiklayip 'Tumunu ayikla' deyin, cikan klasordeki baslat.bat'i calistirin.
echo.
pause
exit /b 1

:python_yok
echo.
echo Python bulunamadi. Python 3.12 indirin: https://www.python.org/downloads/
echo Kurulumda 'Add Python to PATH' kutusunu isaretleyin.
echo Kurulumdan sonra baslat.bat'i tekrar calistirin.
echo.
pause
exit /b 1

:iptal
echo.
echo Islem kullanici tarafindan iptal edildi.
pause
exit /b 1

:hata
echo.
echo ============================================================
echo  HATA - basarisiz adim: !ADIM!
echo  Ayrintilar icin log dosyasi: %~dp0%LOG%
echo ============================================================
echo.
pause
exit /b 1

rem ---------------------------------------------------------------
rem Alt programlar
rem ---------------------------------------------------------------
:sor
set "DEVAM=1"
choice /c EH /n /m "%~1 "
if errorlevel 2 set "DEVAM=0"
exit /b 0

:anahtar_kontrol
rem Anahtar degeri ekrana veya loga ASLA yazdirilmaz.
set "KEYVAL="
for /f "usebackq tokens=1,* delims==" %%A in (".env") do if /i "%%A"=="GOOGLE_API_KEY" set "KEYVAL=%%B"
if defined KEYVAL set "KEYVAL=!KEYVAL:"=!"
if defined KEYVAL set "KEYVAL=!KEYVAL: =!"
set "KEYOK=1"
if not defined KEYVAL set "KEYOK=0"
if /i "!KEYVAL!"=="anahtariniz" set "KEYOK=0"
exit /b 0

:logla
powershell -NoProfile -ExecutionPolicy Bypass -Command "cmd /c '.venv\Scripts\python.exe %* 2>&1' | ForEach-Object { Write-Host $_; Add-Content -LiteralPath 'logs\kurulum.log' -Value $_ -Encoding UTF8 }; exit $LASTEXITCODE"
exit /b %errorlevel%
