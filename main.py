"""Command-line entry point for Snake AI."""

import argparse
from collections.abc import Sequence

from human.game import HumanGame


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for selecting the Snake AI execution mode."""
    parser = argparse.ArgumentParser(description="Run Snake AI.")
    parser.add_argument(
        "--mode",
        type=str,
        choices=["human"],
        default="human",
        help="Execution mode to launch (default: human).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Launch the selected Snake AI mode."""
    args = parse_args(argv)
    mode: str = str(args.mode)
    if mode == "human":
        HumanGame().run()


if __name__ == "__main__":
    main()
