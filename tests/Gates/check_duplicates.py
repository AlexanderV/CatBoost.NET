#!/usr/bin/env python3
"""Fails when C# code under src/ contains a copy-pasted block.

Contract (command line, inputs, output, exit codes): tests/Gates/README.md.
"""

import argparse
import sys
from pathlib import Path

EXIT_NOT_IMPLEMENTED = 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Duplicate code gate for src/.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="repository root to check (default: the repository of this script)",
    )
    parser.parse_args(argv)
    print("error: check_duplicates is not implemented", file=sys.stderr)
    return EXIT_NOT_IMPLEMENTED


if __name__ == "__main__":
    sys.exit(main())
