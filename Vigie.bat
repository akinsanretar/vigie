@echo off
rem Lance Vigie sans fenetre de terminal (pythonw = Python sans console).
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" app_bureau.py
