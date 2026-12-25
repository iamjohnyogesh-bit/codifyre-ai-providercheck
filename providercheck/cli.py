"""Command line: providercheck roster.csv."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import List, Optional

from . import __version__
from .roster import RosterError, build_report, clean_csv, parse_date, read_rows
from .render import build_html, render_csv, render_json, render_text

FAIL_LEVELS = ("never", "error", "warning")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="providercheck",
        description="Check a provider roster: NPI check digits, duplicates, missing fields, dead dates.",
    )
    parser.add_argument("roster", help="CSV with an npi column (name, tin, taxonomy, type, effective_date, termination_date, group optional)")
    parser.add_argument("--as-of", dest="as_of", help="Date to judge dates against, YYYY-MM-DD (default: today)")
    parser.add_argument("--format", choices=("text", "json", "csv"), default="text", help="Output format (default: text)")
    parser.add_argument("--html", dest="html_path", help="Also write a single-file HTML dashboard here")
    parser.add_argument("--clean-out", dest="clean_out", help="Write the rows with no errors to this CSV")
    parser.add_argument("--fail-on", choices=FAIL_LEVELS, default="error",
                        help="Exit 1 at this level of finding (default: error)")
    parser.add_argument("--quiet", action="store_true", help="Print nothing on stdout (use with --html)")
    parser.add_argument("--version", action="version", version=f"providercheck {__version__}")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        as_of = parse_date(args.as_of) if args.as_of else dt.date.today()
    except ValueError:
        parser.error(f"--as-of is not a date: {args.as_of!r}")

    try:
        rows = read_rows(args.roster)
    except (OSError, RosterError) as exc:
        print(f"providercheck: {exc}", file=sys.stderr)
        return 2

    report = build_report(rows, as_of=as_of)

    if not args.quiet:
        if args.format == "json":
            print(render_json(report))
        elif args.format == "csv":
            sys.stdout.write(render_csv(report))
        else:
            print(render_text(report))

    if args.html_path:
        with open(args.html_path, "w", encoding="utf-8") as handle:
            handle.write(build_html(report, source=args.roster))
        if not args.quiet:
            print(f"\nwrote {args.html_path}", file=sys.stderr)

    if args.clean_out:
        with open(args.clean_out, "w", encoding="utf-8", newline="") as handle:
            handle.write(clean_csv(report))
        if not args.quiet:
            print(f"wrote {args.clean_out}", file=sys.stderr)

    for problem in report.problems:
        print(f"providercheck: skipped row - {problem}", file=sys.stderr)

    if args.fail_on == "error" and report.providers_with("error"):
        print(f"providercheck: {len(report.providers_with('error'))} provider(s) with errors", file=sys.stderr)
        return 1
    if args.fail_on == "warning" and (report.providers_with("error") or report.providers_with("warning")):
        print("providercheck: findings at or above warning", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
