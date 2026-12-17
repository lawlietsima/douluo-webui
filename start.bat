@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
start "" "http://127.0.0.1:8765"
python -m app.main
