"""Build a standalone, double-clickable Money-bot app with PyInstaller.

    pip install pyinstaller
    python build_app.py

Output: dist/MoneyBot.exe (Windows), dist/MoneyBot.app (macOS) or dist/MoneyBot (Linux).
Build on the operating system you want to run it on.
"""
import os

import PyInstaller.__main__

PyInstaller.__main__.run([
    "MoneyBot.pyw",
    "--name", "MoneyBot",
    "--onefile",
    "--windowed",          # no console window
    "--noconfirm",
    "--clean",
    "--add-data", f"forexbot/fonts{os.pathsep}forexbot/fonts",   # bundled IBM Plex fonts
    "--hidden-import", "forexbot.theme",
    "--hidden-import", "forexbot.engine",
    "--hidden-import", "forexbot.validate",
    "--hidden-import", "forexbot.broker.oanda",
    "--exclude-module", "pytest",
    "--exclude-module", "matplotlib",
])
