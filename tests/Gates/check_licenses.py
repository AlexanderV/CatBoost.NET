#!/usr/bin/env python3
"""Fails when a package or pinned tool has no verified, allowed license.

Contract (command line, inputs, registry format, output, exit codes): tests/Gates/README.md.
"""

import argparse
import os
import sys
from pathlib import Path

EXIT_NOT_IMPLEMENTED = 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="License gate for packages and pinned tools.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="repository root to check (default: the repository of this script)",
    )
    parser.add_argument(
        "--packages",
        type=Path,
        default=Path(os.environ.get("NUGET_PACKAGES") or Path.home() / ".nuget" / "packages"),
        help="NuGet global packages folder (default: NUGET_PACKAGES or ~/.nuget/packages)",
    )
    parser.parse_args(argv)
    print("error: check_licenses is not implemented", file=sys.stderr)
    return EXIT_NOT_IMPLEMENTED


if __name__ == "__main__":
    sys.exit(main())
