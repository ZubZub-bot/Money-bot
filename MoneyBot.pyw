"""Double-click launcher for the Money-bot desktop app (no console window on Windows)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from forexbot.gui import main  # noqa: E402

main()
