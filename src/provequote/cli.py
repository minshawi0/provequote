"""Command line. Exit code: 0 pass, 1 fail, 2 the page could not be checked."""

import argparse
import json
import re
import sys

from . import __version__
from .check import check
from .reader import ReadError, read


def printable(text: str) -> str:
    """A page must not be able to send control codes to the terminal."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "", text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="provequote", description="Check a quote and a claim against a web page.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    c = commands.add_parser("check", help="is the quote on the page, and do the claim's numbers match it?")
    c.add_argument("url")
    c.add_argument("--quote", required=True, help="the exact words that should be on the page")
    c.add_argument("--claim", default="", help="a sentence based on the quote; its numbers are checked")
    c.add_argument("--json", action="store_true", help="print the result as JSON")
    r = commands.add_parser("read", help="print the page as text")
    r.add_argument("url")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    if args.command == "read":
        try:
            print(printable(read(args.url).text))
            return 0
        except ReadError as e:
            print(f"UNREADABLE: {printable(str(e))}", file=sys.stderr)
            return 2

    result = check(args.url, args.quote, args.claim)
    if args.json:
        print(json.dumps(result.as_dict(), indent=2))
    else:
        lines = [result.status.upper()]
        lines += [f"  - {p}" for p in result.problems]
        lines += [f"  number {n.text}: {'ok' if n.supported else 'NOT SUPPORTED'}" for n in result.numbers]
        if result.context:
            lines.append(f"  on the page: {result.context}")
        if result.nearest:
            lines.append(f"  closest text: {result.nearest}")
        print(printable("\n".join(lines)))
    return {"pass": 0, "fail": 1}.get(result.status, 2)


if __name__ == "__main__":
    sys.exit(main())
