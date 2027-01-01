"""Command line, like the server's server.ts: ekam-worker consume | health."""

import argparse
import logging
import signal
import sys
import threading
from types import FrameType

from ekam_worker.app import check_health, consume
from ekam_worker.shared.config.settings import get_settings
from ekam_worker.shared.services.logger.logger import setup_logging

logger = logging.getLogger("ekam_worker")


def _stop_on_signals() -> threading.Event:
    """SIGTERM (docker stop) and Ctrl+C finish the current message, then exit."""
    stop = threading.Event()

    def handle(signum: int, _frame: FrameType | None) -> None:
        logger.info("Stopping", extra={"signal": signal.Signals(signum).name})
        stop.set()

    signal.signal(signal.SIGTERM, handle)
    signal.signal(signal.SIGINT, handle)
    return stop


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ekam-worker")
    parser.add_argument("command", choices=["consume", "health"])
    args = parser.parse_args(argv)
    settings = get_settings()
    setup_logging(settings.log_level, settings.log_format)
    if args.command == "health":
        return 0 if check_health(settings) else 1
    consume(settings, _stop_on_signals())
    return 0


if __name__ == "__main__":
    sys.exit(main())
