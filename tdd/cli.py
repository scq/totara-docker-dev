"""The tdd command. Uses only the standard library, and has to run on the Python 3.9 that macOS ships."""

from __future__ import annotations

import argparse
import sys

from tdd import app
from tdd.docker_dev import TddError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tdd", description="Totara docker-dev tools.")
    commands = parser.add_subparsers(metavar="command", required=True)
    app.register(commands)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except TddError as error:
        print(f"tdd: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
