@echo off
title Claude Spend
cd /d "%~dp0"
start "" http://127.0.0.1:8791/
python server.py --port 8791
pause
