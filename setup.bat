@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Dang cai dat moi truong Python...
py -m venv .venv || (echo Khong tim thay Python. Cai Python tu https://www.python.org/downloads/ & pause & exit /b 1)
.venv\Scripts\python -m pip install -q --upgrade pip
.venv\Scripts\python -m pip install -q -r requirements.txt
echo.
echo Xong! Chay start.bat de mo phan mem.
pause
