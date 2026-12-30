"""Startdatei für die gepackte .exe (flet pack). Im Projekt startet man mit `uv run zugferd`."""
import sys

if "--selbsttest" in sys.argv:
    from zugferd.selbsttest import main as selbsttest
    sys.exit(selbsttest())

from zugferd import main

main()
