"""Phase 0 Meko spike. Same as `flightdeck meko-spike`.

The logic lives in flightdeck/memory/meko_spike.py.
"""

import sys

from flightdeck.cli import app

if __name__ == "__main__":
    app(["meko-spike", *sys.argv[1:]])
