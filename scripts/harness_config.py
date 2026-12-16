#!/usr/bin/env python3
"""Resolve a config file for the current checkout.

  harness_config.py <file>        print the project config's file
  harness_config.py --conventions print the repo conventions found in the checkout, as JSON
  harness_config.py --record-pointer <kind> <path|none>
                                  record which candidate a convention is, relative to the repo
                                  root, or drop its pointer
  harness_config.py --record-answer <question> <answer>
                                  record the answer to a doubt about the conventions
  harness_config.py --record-detected
                                  record a pointer to every convention detection settles, rebuilding
                                  a broken conventions.json, and print the conventions as JSON
  harness_config.py --target <file>
                                  print where <file> is written in the project config

The project config is ~/.claude/harness/projects/<owner>/<repo>/, named by the checkout's
`origin`; there is no global layer (docs/adr/0003). Exits 1 with the reason on stderr when
the project config lacks the file, offering harness-setup, or the checkout has no `origin`.

Repo conventions rank above the project config (docs/adr/0002). Pointers and answers live in the
project config's conventions.json. A convention whose pointer names no file found, or with
several candidates of the top rank (tracked above untracked), carries a `doubt` and no `path`.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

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
        path = url.split("://", 1)[1].partition("/")[2]
    else:
        path = url.split(":", 1)[1]
    key = path.rstrip("/").removesuffix(".git").lower()
    if any(segment in ("", ".", "..") for segment in key.split("/")):
        raise ConfigError(f"origin {url} names no project: its path has an empty, '.' or '..' segment")
    return key


def resolve(name, cwd):
    key = project_key(cwd)
    project = harness_dir() / "projects" / key
    path = project / name
    if not path.is_file():
        raise ConfigError(
            f"{name} is missing for project {key}: looked in {project}/; run /harness-setup to create it"
        )
    return path


def target(name, cwd):
    if Path(name).name != name or name in ("", ".", ".."):
        raise ConfigError(f"{name} is no config file name: give a bare name such as workflow.md")
    return harness_dir() / "projects" / project_key(cwd) / name


# Where GitHub and commitlint look, as (directory, file names); names match case-insensitively.
CONVENTION_FILES = {
    "pr-template": [
        ("", ["pull_request_template.md", "pull_request_template"]),
        (".github", ["pull_request_template.md", "pull_request_template"]),
        ("docs", ["pull_request_template.md", "pull_request_template"]),
    ],
    "issue-templates": [
        ("", ["issue_template.md"]),
        (".github", ["issue_template.md", "issue_template"]),
        ("docs", ["issue_template.md"]),
    ],
    "commitlint": [
        ("", [".commitlintrc"]
         + [f".commitlintrc.{ext}" for ext in ("json", "yaml", "yml", "js", "cjs", "mjs", "ts", "cts")]
         + [f"commitlint.config.{ext}" for ext in ("js", "cjs", "mjs", "ts", "cts")]),
    ],
    "contributing": [
        ("", ["contributing.md", "contributing", "contributing.rst", "contributing.txt"]),
        (".github", ["contributing.md", "contributing", "contributing.rst", "contributing.txt"]),
        ("docs", ["contributing.md", "contributing", "contributing.rst", "contributing.txt"]),
    ],
}

UNTRACKED_WARNING = "{path} is untracked: linked worktrees and fresh clones of this repo lack it"


def repo_root(cwd):
    root = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True
    ).stdout.strip()
    if not root:
        raise ConfigError(f"{cwd} is not inside a git checkout")
    return Path(root)


def tracked_paths(root):
    listed = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True)
    return set(listed.stdout.splitlines())


def candidates(root, kind):
    found = []
    for directory, names in CONVENTION_FILES[kind]:
        base = root / directory
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if entry.name.lower() in names:
                found.append(entry.relative_to(root).as_posix())
    if kind == "commitlint" and "commitlint" in package_json(root):
        found.append("package.json")
    return found


def package_json(root):
    path = root / "package.json"
    if not path.is_file():
        return {}
    try:
        manifest = json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}
    return manifest if isinstance(manifest, dict) else {}


def is_tracked(path, tracked):
    return path in tracked or any(name.startswith(f"{path}/") for name in tracked)


def recorded_path(cwd):
    return harness_dir() / "projects" / project_key(cwd) / "conventions.json"


def read_recorded(cwd):
    path = recorded_path(cwd)
    try:
        recorded = json.loads(path.read_text()) if path.is_file() else {}
    except json.JSONDecodeError as error:
        raise ConfigError(f"{path} is not valid JSON: {error}")
    malformed = ConfigError(f"{path} must hold a JSON object whose pointers and answers are objects")
    if not isinstance(recorded, dict):
        raise malformed
    sections = {"pointers": recorded.get("pointers", {}), "answers": recorded.get("answers", {})}
    if not all(isinstance(section, dict) for section in sections.values()):
        raise malformed
    return sections


def record(cwd, section, key, value):
    recorded = read_recorded(cwd)
    if value is None:
        recorded[section].pop(key, None)
    else:
        recorded[section][key] = value
    write_recorded(cwd, recorded)


def write_recorded(cwd, recorded):
    path = recorded_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recorded, indent=2) + "\n")


def convention(found, pointer):
    entry = {"path": None, "tracked": None, "candidates": found}
    if pointer is not None:
        entry["pointer"] = pointer
        chosen = [candidate for candidate in found if candidate["path"] == pointer]
        if not chosen:
            return {**entry, "doubt": "pointer"}
    else:
        chosen = [candidate for candidate in found if candidate["tracked"]] or found
        if len(chosen) > 1:
            return {**entry, "doubt": "candidates"}
    entry.update(chosen[0])
    if not entry["tracked"]:
        entry["warning"] = UNTRACKED_WARNING.format(path=entry["path"])
    return entry


def conventions(cwd):
    root = repo_root(cwd)
    tracked = tracked_paths(root)
    recorded = read_recorded(cwd)
    report = {}
    for kind in CONVENTION_FILES:
        found = [{"path": path, "tracked": is_tracked(path, tracked)} for path in candidates(root, kind)]
        pointer = recorded["pointers"].get(kind)
        if found or pointer is not None:
            report[kind] = convention(found, pointer)
    return {"root": str(root), "conventions": report, "answers": recorded["answers"]}


def record_detected(cwd):
    try:
        recorded = read_recorded(cwd)
    except ConfigError:
        recorded = {"pointers": {}, "answers": {}}
        write_recorded(cwd, recorded)
    for kind, entry in conventions(cwd)["conventions"].items():
        # Other checkouts of the same origin share these pointers, and lack untracked files.
        if entry["path"] is not None and entry["tracked"]:
            recorded["pointers"][kind] = entry["path"]
    write_recorded(cwd, recorded)
    return conventions(cwd)


def main():
    parser = argparse.ArgumentParser(description="Resolve a config file.")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("name", nargs="?")
    action.add_argument("--conventions", action="store_true")
    action.add_argument("--record-pointer", nargs=2, metavar=("KIND", "PATH"))
    action.add_argument("--record-answer", nargs=2, metavar=("QUESTION", "ANSWER"))
    action.add_argument("--record-detected", action="store_true")
    action.add_argument("--target", metavar="FILE")
    args = parser.parse_args()
    try:
        if args.target:
            print(target(args.target, Path.cwd()))
        elif args.record_detected:
            print(json.dumps(record_detected(Path.cwd()), indent=2))
        elif args.record_pointer:
            kind, path = args.record_pointer
            if kind not in CONVENTION_FILES:
                raise ConfigError(f"{kind} is no repo convention: use one of {', '.join(CONVENTION_FILES)}")
            found = candidates(repo_root(Path.cwd()), kind)
            if path == "none":
                path = None
            elif path not in found:
                raise ConfigError(
                    f"{path} is no {kind} candidate in this checkout; candidates: {', '.join(found) or 'none'}"
                )
            record(Path.cwd(), "pointers", kind, path)
        elif args.record_answer:
            record(Path.cwd(), "answers", *args.record_answer)
        elif args.conventions:
            print(json.dumps(conventions(Path.cwd()), indent=2))
        else:
            print(resolve(args.name, Path.cwd()))
    except ConfigError as error:
        print(f"harness_config: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
