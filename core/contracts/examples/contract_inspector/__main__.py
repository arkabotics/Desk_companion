"""Generate the standalone Contract Inspector report."""

import argparse
from pathlib import Path

from .report import generate_report

_DEFAULT_OUTPUT = Path(__file__).with_name("contract-inspector.html")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=_DEFAULT_OUTPUT, help="HTML output path")
    output: Path = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(generate_report().encode("utf-8"))
    print(output.resolve())


if __name__ == "__main__":
    main()
