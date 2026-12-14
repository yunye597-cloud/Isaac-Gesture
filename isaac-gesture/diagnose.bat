@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$p=(Get-Content -LiteralPath '.python-path.txt' -Raw).Trim(); & $p diagnose.py"
pause
