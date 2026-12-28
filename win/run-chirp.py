# Starts CHIRP from its own folder, so its parts don't mix with Go Bag Command's.
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
if sys.stdout is None:
    log = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "chirp.log"), "w", buffering=1)
    sys.stdout = sys.stderr = log
from chirp.wxui import chirpmain                                     # noqa: E402
sys.exit(chirpmain())
