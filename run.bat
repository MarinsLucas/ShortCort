@echo off
rem Inicia o Cortes Verticais a partir do codigo. Uso: run.bat [video.mp4]
cd /d "%~dp0"
.venv\Scripts\python.exe -m shorts_app %*
