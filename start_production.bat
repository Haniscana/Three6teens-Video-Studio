@echo off
chcp 65001 > nul
echo 🎥 Starting JOHN Video Production System...
echo Current directory: %CD%
python production_cli.py interactive
pause