"""FreeSky public package.

The implementation package keeps its original ``opensky`` import name for
compatibility; new code should import from ``freesky`` where possible.
"""

from opensky import __version__

__all__ = ["__version__"]
