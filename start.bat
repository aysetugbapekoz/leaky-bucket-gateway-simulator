@echo off
setlocal enabledelayedexpansion
title Ag Protokolleri - Final Simulasyon Araci

:START
cls
taskkill /F /IM python.exe >nul 2>&1
echo ======================================================
echo     LEAKY BUCKET GATEWAY - INTERAKTIF SIMULATOR
echo ======================================================
echo 1) Tek Normal Kullanici (Parametrik)
echo 2) Tek Saldirgan/Hacker (Parametrik)
echo 3) Karma Trafik (Multi-Client)
echo 4) Cikis
echo ======================================================
set /p choice="Senaryo secin (1-4): "

if "%choice%"=="1" goto CUSTOM
if "%choice%"=="2" goto CUSTOM
if "%choice%"=="3" goto MULTI
if "%choice%"=="4" goto EXIT
goto START

:CUSTOM
cls
echo [SISTEM AYARLARI] - Bos birakirsaniz varsayilanlar kullanilir.
set /p cap="Kova Kapasitesi (Default 20): "
if "!cap!"=="" set cap=20
set /p l_rate="Sizdirma Hizi (Default 5.0): "
if "!l_rate!"=="" set l_rate=5.0
set /p c_rate="Istemci Hizi (Default 10.0): "
if "!c_rate!"=="" set c_rate=10.0

start "SERVER" python server.py
timeout /t 2 >nul
:: Guncellenen gateway.py artik bu argumanlari bekliyor
start "GATEWAY" python gateway.py --capacity !cap! --rate !l_rate!
timeout /t 5 >nul

if "%choice%"=="1" (
    start "USER" python client.py --id Ali --rate !c_rate! --burst 100
) else (
    start "HACKER" python client.py --id Hacker_X --rate !c_rate! --burst 100
)
goto END_WAIT

:MULTI
start "SERVER" python server.py
timeout /t 2 >nul
start "GATEWAY" python gateway.py --capacity 20 --rate 5.0
timeout /t 5 >nul
start "USER_A" python client.py --id Ahmet --rate 2 --burst 100
start "USER_B" python client.py --id Ayse --rate 4 --burst 100
start "HACKER" python client.py --id KotuBot --rate 18 --burst 120
goto END_WAIT

:END_WAIT
echo Menuye donmek icin bir tusa basin...
pause >nul
goto START

:EXIT
taskkill /F /IM python.exe >nul 2>&1
exit