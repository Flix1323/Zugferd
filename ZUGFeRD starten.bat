@echo off
chcp 65001 >nul
title ZUGFeRD-Rechnung
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
    echo uv wird einmalig eingerichtet ...
    powershell -NoProfile -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
)
set "PATH=%USERPROFILE%\.local\bin;%PATH%"

echo Das Programm startet. Beim ersten Mal werden Python und die Programmteile geladen.
echo Das dauert einige Minuten und braucht Internet. Danach geht es schnell.
uv run --no-dev zugferd
if errorlevel 1 (
    echo.
    echo Das Programm wurde mit einem Fehler beendet. Bitte diese Meldung abfotografieren und an Felix schicken.
    pause
)
