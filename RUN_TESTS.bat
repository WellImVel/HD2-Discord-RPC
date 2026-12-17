@echo off
cd /d "%~dp0"
py -3 run_tests.py || python run_tests.py
pause
