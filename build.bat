@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onefile --windowed --name XmasTree --icon app.ico --add-data "app.ico;." --add-data "card.html;." --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQuickWidgets --exclude-module PySide6.QtSql --exclude-module PySide6.QtTest --exclude-module PySide6.QtOpenGL --exclude-module PySide6.QtOpenGLWidgets --exclude-module PySide6.QtSvg --exclude-module PySide6.QtDBus --exclude-module PySide6.QtPrintSupport --exclude-module PySide6.QtXml --exclude-module PySide6.QtNetwork christmas_tree.py
echo.
echo Build done: dist\XmasTree.exe
pause
