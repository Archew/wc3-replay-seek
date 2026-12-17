import sys

if "--selftest" in sys.argv:
    from w3seek.selftest import run
    i = sys.argv.index("--selftest")
    out = sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest.json"
    sys.exit(0 if run(out) else 1)

from w3seek.app import main

main()
