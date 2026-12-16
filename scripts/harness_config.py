#!/usr/bin/env python3
"""Resolve a config file for the current checkout.

  harness_config.py <file>    print the project config's file, else the global config's

The project config is ~/.claude/harness/projects/<owner>/<repo>/, named by the checkout's
`origin`; the global config is ~/.claude/harness/. Exits 1 with the reason on stderr when
the file is in neither layer or the checkout has no `origin`.
"""

import argparse
import subprocess
import sys
from pathlib import Path

# A global tracker would send every project's tickets to one team's tracker.
PROJECT_ONLY = {"tracker.md"}


class ConfigError(Exception):
    pass


def harness_dir():
    return Path.home() / ".claude" / "harness"


def project_key(cwd):
    url = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=cwd, capture_output=True, text=True
    ).stdout.strip()
    if not url:
        raise ConfigError(f"{cwd} has no origin remote, so it has no project config")
    if url.startswith("file://") or ":" not in url:
        raise ConfigError(f"origin {url} names no owner/repo, so it has no project config")
    if "://" in url:
        path = url.split("://", 1)[1].split("/", 1)[1]
    else:
        path = url.split(":", 1)[1]
    return path.removesuffix(".git").lower()


def resolve(name, cwd):
    harness = harness_dir()
    key = project_key(cwd)
    candidates = [harness / "projects" / key / name]
    if name not in PROJECT_ONLY:
        candidates.append(harness / name)
    for path in candidates:
        if path.is_file():
            return path
    looked_in = " and ".join(f"{path.parent}/" for path in candidates)
    raise ConfigError(f"{name} is missing for project {key}: looked in {looked_in}")


def main():
    parser = argparse.ArgumentParser(description="Resolve a config file.")
    parser.add_argument("name")
    args = parser.parse_args()
    try:
        print(resolve(args.name, Path.cwd()))
    except ConfigError as error:
        print(f"harness_config: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
