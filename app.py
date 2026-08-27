"""
app.py
---
Single entry point for the AI SQL Reviewer workflow.

    python app.py review                    AI review of every reviewable file
    python app.py review --scope sql        SQL files only
    python app.py review --dry-run          show what would be sent, call nothing
    python app.py test                      run the full test suite
    python app.py all                       test, then review
    python app.py list                      list discovered files and their skills

Reviews are read-only. Nothing in this entry point modifies a reviewed file.
Fix mode lives in Claude Code (`/review-loop fix`), where a human can answer the
approval gates the fix loop depends on — there is no safe unattended equivalent.

Requires ANTHROPIC_API_KEY in the environment (or an `ant auth login` profile)
for anything that calls the API. `list`, `test`, and `--dry-run` need no
credentials.
"""

from __future__ import annotations

import argparse
import sys

import config
import reviewer

SCOPES = ("all", "sql", "dbt", "pyspark")
EFFORTS = ("low", "medium", "high", "xhigh", "max")


def cmd_list(args: argparse.Namespace) -> int:
    targets = reviewer.discover(args.scope)
    if not targets:
        print(f"No reviewable files found for scope '{args.scope}'.")
        return 0

    print(f"{len(targets)} file(s) in scope '{args.scope}':\n")
    for number, target in enumerate(targets, start=1):
        print(f"  {number}. {target.label}")
        if target.companion is not None:
            companion = target.companion.relative_to(reviewer.REPO_ROOT).as_posix()
            print(f"       companion: {companion}")

    fixtures = sum(1 for t in targets if t.is_fixture)
    print(f"\n{len(targets) - fixtures} production, {fixtures} fixture")
    return 0


def cmd_dry_run(args: argparse.Namespace) -> int:
    """Show exactly what would be sent, without calling the API."""
    targets = reviewer.discover(args.scope)
    if not targets:
        print(f"No reviewable files found for scope '{args.scope}'.")
        return 0

    print(f"DRY RUN — no API calls will be made\n")
    print(f"Model:   {reviewer.MODEL}")
    print(f"Effort:  {args.effort}")
    print(f"Thinking: adaptive")
    print(f"Files:   {len(targets)}\n")

    skill_cache: dict[str, str] = {}
    total_system = 0
    total_user = 0

    for number, target in enumerate(targets, start=1):
        if target.skill not in skill_cache:
            skill_cache[target.skill] = reviewer.load_skill(target.skill)
        skill_text = skill_cache[target.skill]
        user_message = reviewer.build_user_message(target)

        total_system += len(skill_text)
        total_user += len(user_message)

        print(f"[{number}/{len(targets)}] {target.label}")
        print(f"    system: {len(skill_text):>7,} chars  ({target.skill}/SKILL.md)")
        print(f"    user:   {len(user_message):>7,} chars")
        if args.verbose:
            print("    --- user message ---")
            for line in user_message.splitlines():
                print(f"    | {line}")
            print("    --- end ---")

    print(f"\nTotal: {total_system:,} chars of skill text, {total_user:,} chars of file content")
    print(
        "Skill text is cached per type, so files sharing a skill re-use the "
        "cached prefix rather than re-paying for it."
    )
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    if args.dry_run:
        return cmd_dry_run(args)

    results = reviewer.review(args.scope, args.effort)
    if not results:
        print(f"No reviewable files found for scope '{args.scope}'.")
        return 0

    out_dir = reviewer.write_reports(results)
    failures = [r for r in results if not r.ok]

    print(f"\nReports written to {out_dir.relative_to(reviewer.REPO_ROOT).as_posix()}/")

    if failures:
        print(f"\n{len(failures)} of {len(results)} review(s) failed:")
        for result in failures:
            print(f"  {result.target.rel}: {result.error}")
        return 1

    print(f"{len(results)} file(s) reviewed successfully.")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    code, output = reviewer.run_tests()
    print(output)
    print("Tests passed." if code == 0 else "Tests FAILED.")
    return code


def cmd_all(args: argparse.Namespace) -> int:
    print("=== Tests ===")
    code = cmd_test(args)
    if code != 0:
        print("\nSkipping review — fix the failing tests first.")
        return code

    print("\n=== Review ===")
    return cmd_review(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="app.py",
        description=f"{config.APP_NAME} v{config.VERSION} — review orchestrator",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_scope(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--scope",
            choices=SCOPES,
            default="all",
            help="which file types to include (default: all)",
        )

    review_parser = subparsers.add_parser("review", help="AI review of files in scope")
    add_scope(review_parser)
    review_parser.add_argument(
        "--effort",
        choices=EFFORTS,
        default=reviewer.DEFAULT_EFFORT,
        help=f"reasoning effort (default: {reviewer.DEFAULT_EFFORT})",
    )
    review_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would be sent without calling the API",
    )
    review_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="with --dry-run, print the full user message for each file",
    )
    review_parser.set_defaults(func=cmd_review)

    list_parser = subparsers.add_parser("list", help="list discovered files")
    add_scope(list_parser)
    list_parser.set_defaults(func=cmd_list)

    test_parser = subparsers.add_parser("test", help="run the full test suite")
    test_parser.set_defaults(func=cmd_test)

    all_parser = subparsers.add_parser("all", help="run tests, then review")
    add_scope(all_parser)
    all_parser.add_argument(
        "--effort", choices=EFFORTS, default=reviewer.DEFAULT_EFFORT
    )
    all_parser.add_argument("--dry-run", action="store_true")
    all_parser.add_argument("-v", "--verbose", action="store_true")
    all_parser.set_defaults(func=cmd_all)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
