"""Shared logging setup for every tool and scenario in this project.

Named `logging_setup`, not `logging`, so a script run from inside this
project never accidentally shadows the stdlib `logging` module.
"""

import logging
import sys


def configure_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )
