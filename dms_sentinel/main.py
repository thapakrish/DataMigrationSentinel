from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from dms_sentinel.agent import DMSSentinelAgent
from dms_sentinel.config import Settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DMS Sentinel Phase 2 agent")
    parser.add_argument(
        "--iterations",
        type=int,
        default=1,
        help="How many monitor/diagnose/remediate cycles to run. Use 0 for infinite loop.",
    )
    return parser


def main() -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args()

    try:
        settings = Settings.from_env()
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    agent = DMSSentinelAgent(settings=settings)
    loops = None if args.iterations == 0 else args.iterations
    agent.run_loop(iterations=loops)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
