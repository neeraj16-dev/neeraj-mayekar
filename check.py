"""Run: python check.py <pack folder>    (writes flags.csv into the current folder)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checker.__main__ import main  # noqa: E402

main()
