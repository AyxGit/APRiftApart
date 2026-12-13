@echo off
rem APRiftApart installer: runs Install-APRiftApart.ps1 next to this file.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-APRiftApart.ps1" %*
pause
