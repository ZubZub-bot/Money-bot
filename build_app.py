"""Build a standalone, double-clickable Money-bot app with PyInstaller.

    pip install pyinstaller
    python build_app.py

Output: dist/MoneyBot.exe (Windows), dist/MoneyBot.app (macOS) or dist/MoneyBot (Linux).
Build on the operating system you want to run it on.
"""
import PyInstaller.__main__

PyInstaller.__main__.run([
    "MoneyBot.pyw",
    "--name", "MoneyBot",
    "--onefile",
    "--windowed",          # no console window
    "--noconfirm",
    "--clean",
    "--hidden-import", "forexbot.engine",
    "--hidden-import", "forexbot.validate",
    "--hidden-import", "forexbot.broker.oanda",
    "--exclude-module", "pytest",
    "--exclude-module", "matplotlib",
])
