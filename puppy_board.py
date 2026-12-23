#!/usr/bin/env python3
import sys
from boardcore.cli import main
if __name__=="__main__":
    if len(sys.argv)>1: raise SystemExit(main(sys.argv[1:]))
    from boardcore.gui import run; run()
