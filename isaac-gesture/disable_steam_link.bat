@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0steam_link.ps1" -Remove
if errorlevel 1 pause
