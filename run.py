"""Convenience launcher: python3 run.py [serve|analyze|samples]"""

import sys

from restock.cli import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.argv.append("serve")
    raise SystemExit(main())
