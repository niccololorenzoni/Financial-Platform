"""Administration commands, run from a terminal (never by the end users).

    py manage.py init-db                       create the database tables
    py manage.py seed                          load markets and securities (seed/*.csv)
    py manage.py update [--provider yahoo|mock] [--asset-class fx] [--force]
                                               download new data into the database
    py manage.py status                        number of rows of the main tables
    py manage.py check [--stale-days 7]        data quality report
    py manage.py finalize                      compact and check the DB before packaging
    py manage.py create-user --username NAME [--role admin]   new user + QR code
    py manage.py reset-otp   --username NAME   new OTP secret + QR code
    py manage.py unlock      --username NAME   end the lock after too many errors
    py manage.py create-demo                   demo user (password and secret in .env)

Each command only calls functions that live in src/: no logic here.
"""
import argparse
import logging
from typing import Optional

from src.auth import commands as auth_commands
from src.data import (DataService, Repository, check_data_quality, finalize_db, init_db,
                      seed_all)
from src.providers import get_provider
from src.providers.base import DataProvider


USER_COMMANDS = ["create-user", "reset-otp", "unlock"]   # they need --username


def build_provider(name: str) -> Optional[DataProvider]:
    """Return the provider called `name` via the providers registry, or None if unavailable."""
    try:
        return get_provider(name)
    except Exception as exc:  # noqa: BLE001  (e.g. unknown name, yfinance not installed)
        print(f"Provider '{name}' not available: {exc}")
        return None


def print_finalize(report: dict) -> None:
    """Readable output of finalize_db()."""
    print(f"database    {report['path']} ({report['size_mb']} MB)")
    print(f"integrity   {report['integrity']}")
    for table, count in report["counts"].items():
        print(f"{table:12}{count}")
    print(f"prices      {report['price_min_date']} -> {report['price_max_date']}")
    print(f"no prices   {report['instruments_without_prices']} instruments")
    if report["error"]:
        print(f"ERROR       {report['error']}")
    print("RESULT      " + ("OK: ready to be packaged" if report["ok"] else "FAILED"))


def print_quality(report: dict) -> None:
    """Short output of check_data_quality()."""
    if report["error"]:
        print(f"ERROR {report['error']} ({report['path']})")
        return
    print(f"latest price date {report['max_date']} (stale = older than {report['stale_days']} days)")
    print(f"without prices ({len(report['missing_prices'])}): "
          + ", ".join(f"{r['symbol']} [{r['exchange']}]" for r in report["missing_prices"]))
    print(f"stale ({len(report['stale'])}): "
          + ", ".join(f"{r['symbol']} [{r['exchange']}] {r['last_date']}" for r in report["stale"]))
    print(f"close <= 0 or missing ({len(report['bad_close'])}): "
          + ", ".join(f"{r['symbol']} [{r['exchange']}] {r['rows']} rows" for r in report["bad_close"]))


def run_user_command(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """create-user, reset-otp, unlock, create-demo: see src/auth/commands.py."""
    if args.command in USER_COMMANDS and not args.username:
        parser.error("--username is required")
    try:
        if args.command == "create-user":
            auth_commands.create_user(args.username, args.role)
        elif args.command == "reset-otp":
            auth_commands.reset_otp(args.username)
        elif args.command == "unlock":
            auth_commands.unlock(args.username)
        else:
            auth_commands.create_demo()
    except ValueError as exc:
        raise SystemExit(f"ERROR: {exc}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init-db", "seed", "update", "status", "finalize", "check",
                                            *USER_COMMANDS, "create-demo"])
    parser.add_argument("--provider", default="yahoo")
    parser.add_argument("--asset-class", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--stale-days", type=int, default=7)
    parser.add_argument("--username")
    parser.add_argument("--role", choices=["user", "admin"], default="user")
    args = parser.parse_args()

    if args.command in USER_COMMANDS or args.command == "create-demo":
        run_user_command(args, parser)
    elif args.command == "init-db":
        print("DB ready:", init_db())
    elif args.command == "seed":
        print(seed_all())
    elif args.command == "update":
        provider = build_provider(args.provider)
        if provider is None:
            raise SystemExit("No provider available: update aborted.")
        service = DataService(Repository(), provider)
        print(service.update_all(args.asset_class, force=args.force,
                                 progress=lambda i, n, s: print(f"[{i}/{n}] {s}")))
    elif args.command == "finalize":
        report = finalize_db()
        print_finalize(report)
        raise SystemExit(0 if report["ok"] else 1)
    elif args.command == "check":
        report = check_data_quality(stale_days=args.stale_days)
        print_quality(report)
        raise SystemExit(1 if report["error"] else 0)
    else:
        repo = Repository()
        for table in ("exchange", "instrument", "price", "dividend", "fundamental", "users"):
            print(f"{table:12} {repo.count_rows(table)}")


if __name__ == "__main__":
    main()