@echo off
cd /d %~dp0
echo Close the ZYTO app before running.
python live_graph.py --port COM13 %*
pause
