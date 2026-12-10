@echo off
rem Флорачек: запуск двойным кликом (PostgreSQL + панель + бот в Docker)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
pause
