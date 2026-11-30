"""Điểm vào cho bản exe portable (PyInstaller). Chạy như `python -m game.play`."""

import sys

from game.play import main

if __name__ == "__main__":
    sys.exit(main())
