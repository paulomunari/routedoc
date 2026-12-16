@echo off
title RouteDoc
cd /d "%~dp0"
py -3 -c "" >nul 2>nul && (py -3 routedoc.py %* & goto fim)
python -c "" >nul 2>nul && (python routedoc.py %* & goto fim)
echo.
echo  O RouteDoc precisa do Python 3.10 ou mais novo.
echo  Baixe em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
echo  Depois, abra este arquivo de novo.
:fim
echo.
pause
