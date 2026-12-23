#!/usr/bin/env python3
import subprocess, sys
cmd=[sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed","--name","puppy-board","--collect-all","boardcore","puppy_board.py"]
print("Running:"," ".join(cmd)); raise SystemExit(subprocess.call(cmd))
