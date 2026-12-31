@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ortam\kuruldu.txt goto calistir
where py >nul 2>nul
if errorlevel 1 (
  echo Python bulunamadi. python.org adresinden Python 3.12 kur, sonra tekrar ac.
  pause
  exit /b 1
)
echo Ilk kurulum yapiliyor, birkac dakika surebilir...
py -3 -m venv ortam
if errorlevel 1 goto hata
ortam\Scripts\python.exe -m pip install -r gereksinimler.txt
if errorlevel 1 goto hata
echo tamam> ortam\kuruldu.txt
:calistir
start "" ortam\Scripts\pythonw.exe uygulama.py
exit /b 0
:hata
echo Kurulum tamamlanamadi. Yukaridaki hatayi Claude'a gonder.
pause
exit /b 1
