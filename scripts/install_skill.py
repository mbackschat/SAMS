#!/usr/bin/env python3
"""Link the portable SAMS skill from a trusted checkout into one Agent Skills directory."""

import argparse
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--user", action="store_true", help="install for every project in this profile")
    scope.add_argument("--project", type=Path, help="install only in this project directory")
    args = parser.parse_args()
    checkout = Path(__file__).resolve().parents[1]
    source = checkout / "plugins/sams/skills/sams-setup"
    try:
        if not (source / "SKILL.md").is_file() or source.resolve() != source:
            raise ValueError("Use the full trusted SAMS software checkout")
        base = (Path.home() if args.user else args.project).resolve(strict=True)
        if any((root / "state/exchange/config.json").exists() for root in (checkout, base)):
            raise ValueError("Keep the skill source and installation outside initialized exchanges")
        target = base / ".agents/skills/sams-setup"
        if target.parent.resolve() != target.parent:
            raise ValueError(f"Redirected skills directory. Review before installing: {target.parent}")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            target.symlink_to(source, target_is_directory=True)
        except FileExistsError:
            if not target.is_symlink() or target.resolve() != source:
                raise ValueError(f"Existing skill left untouched: {target}")
        print(f"LINKED {target} -> {source}")
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Skill installation stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
