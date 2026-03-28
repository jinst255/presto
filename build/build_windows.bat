@echo off
setlocal enabledelayedexpansion

cd /d %~dp0\..

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python -m PyInstaller ^
	--noconfirm ^
	--clean ^
	--onefile ^
	--name presto ^
	--add-data "strings;strings" ^
	--add-data "audio;audio" ^
	main.py

echo Build complete: dist\presto.exe

