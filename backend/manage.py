#!/usr/bin/env python
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nexo.settings")

from django.core.management import execute_from_command_line
from django.db import InterfaceError, OperationalError


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        execute_from_command_line(sys.argv)
    except (InterfaceError, OperationalError) as exc:
        offline_safe_commands = {"migrate", "bootstrap_admin", "issue_admin_setup_token"}
        if os.environ.get("NEXO_ALLOW_DB_OFFLINE_START") == "1" and command in offline_safe_commands:
            print(
                f"WARNING: skipped {command} because the database is temporarily unavailable: {exc}",
                file=sys.stderr,
            )
            return 0
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
