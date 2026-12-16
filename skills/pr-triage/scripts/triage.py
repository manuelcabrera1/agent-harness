#!/usr/bin/env python3
"""Rank the open pull requests awaiting the user's review by how much a human review is worth.

  triage.py scan                         collect, score and print the report of the new PRs
  triage.py record --run <file> --human <ids> --ai <ids>
                                         remember the decision so later scans skip those PRs
  triage.py groups --run <file> --ids <ids>
                                         print the Workflow args for the groups the AI reviews,
                                         dropping (on stderr) the PRs no longer worth reviewing

<ids> are the group numbers the report prints, comma separated (`1,3`), or `none`.
Config: pr-triage.json in the global config (~/.claude/harness/). State: ~/.claude/pr-triage/.
"""

import argparse
import fnmatch
import json
import math
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import harness_config  # noqa: E402

CONFIG_PATH = harness_config.harness_dir() / "pr-triage.json"
STATE_DIR = Path.home() / ".claude" / "pr-triage"
STATE_PATH = STATE_DIR / "state.json"
RUNS_DIR = STATE_DIR / "runs"
PROFILE_TTL_SECONDS = 24 * 3600

DEFAULT_CONFIG = {
    "repos": {},
    "clone_roots": ["~/github"],
    "author_emails": [],
    "profile_since": "6.months",
    "profile_depth": 2,
    "include_drafts": False,
    "human_threshold": 50,
    "risk_patterns": [
        r"payment", r"billing", r"invoice", r"subscription",
        r"\bauth", r"permission", r"migration", r"^\.github/",
    ],
    "ignore_globs": ["*.lock", "yarn.lock", "*.snap", "**/__generated__/**"],
    "weights": {"proximity": 45, "risk": 25, "size": 15, "direct_request": 10, "re_review": 10},
}


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def sh(args, cwd=None):
    proc = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        die(f"{' '.join(args[:4])}… failed: {proc.stderr.strip()}")
    return proc.stdout


def gh_json(args):
    return json.loads(sh(["gh", *args]) or "null")


def load_json(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def load_config():
    user = load_json(CONFIG_PATH, {})
    config = {**DEFAULT_CONFIG, **user}
    config["weights"] = {**DEFAULT_CONFIG["weights"], **user.get("weights", {})}
    config["repos"] = {**discover_clones(config["clone_roots"]),
                       **{name.lower(): path for name, path in config["repos"].items()}}
    return config


GITHUB_REMOTE = re.compile(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$")


def discover_clones(roots):
    """Map `owner/name` (lowercase) to every clone found one level under the roots."""
    clones = {}
    for root in roots:
        for path in sorted(Path(root).expanduser().glob("*/.git")):
            proc = subprocess.run(["git", "-C", str(path.parent), "remote", "get-url", "origin"],
                                  capture_output=True, text=True)
            match = GITHUB_REMOTE.search(proc.stdout.strip())
            if match:
                clones.setdefault(match.group(1).lower(), str(path.parent))
    return clones


def local_clone(repo, config):
    return config["repos"].get(repo.lower())


# --- profile: where the user has been committing --------------------------------------------

def prefix(path, depth):
    return "/".join(path.split("/")[:depth])


def default_branch(local_path):
    for ref in ("origin/HEAD", "origin/master", "origin/main"):
        if subprocess.run(["git", "rev-parse", "--verify", "-q", ref], cwd=local_path, capture_output=True).returncode == 0:
            return ref
    return "HEAD"


def build_profile(repo, local_path, config):
    emails = config["author_emails"] or [sh(["git", "config", "user.email"], cwd=local_path).strip()]
    counts = {}
    for email in emails:
        out = sh(["git", "log", default_branch(local_path), f"--author={email}", f"--since={config['profile_since']}",
                  "--name-only", "--pretty=format:"], cwd=local_path)
        for line in filter(None, out.splitlines()):
            key = prefix(line, config["profile_depth"])
            counts[key] = counts.get(key, 0) + 1
    return {"built_at": time.time(), "counts": counts}


def profile_for(repo, config):
    local_path = local_clone(repo, config)
    if not local_path:
        return None
    cache_path = STATE_DIR / "profiles" / (repo.replace("/", "__") + ".json")
    cached = load_json(cache_path, None)
    if cached and time.time() - cached["built_at"] < PROFILE_TTL_SECONDS:
        return cached
    profile = build_profile(repo, local_path, config)
    save_json(cache_path, profile)
    return profile


# --- collection -------------------------------------------------------------------------------

def search(query):
    return gh_json(["api", "-X", "GET", "search/issues", "-f", f"q={query}", "-f", "per_page=100",
                    "--jq", "[.items[] | {number, url: .html_url, repo: (.repository_url | sub(\".*/repos/\"; \"\"))}]"])


def requested_prs(config):
    base = "is:pr is:open archived:false" + ("" if config["include_drafts"] else " draft:false")
    direct = {(p["repo"], p["number"]) for p in search(f"{base} user-review-requested:@me")}
    prs = {(p["repo"], p["number"]): p for p in search(f"{base} review-requested:@me")}
    reviewed = {(p["repo"], p["number"]) for p in search(f"{base} reviewed-by:@me")}
    for key, pr in prs.items():
        pr["direct"] = key in direct
        pr["re_review"] = key in reviewed
    return list(prs.values())


PR_FIELDS = "number,title,url,author,isDraft,additions,deletions,changedFiles,files,baseRefName,headRefName,headRefOid,createdAt"


def enrich(pr):
    data = gh_json(["pr", "view", str(pr["number"]), "--repo", pr["repo"], "--json", PR_FIELDS])
    return {**pr, **data, "author": data["author"]["login"]}


def open_heads(repo):
    rows = gh_json(["pr", "list", "--repo", repo, "--state", "open", "--limit", "400",
                    "--json", "number,headRefName,baseRefName,headRefOid,url,title"])
    return {r["headRefName"]: r for r in rows}


# --- stacks -----------------------------------------------------------------------------------

def group_stacks(prs):
    """A stack is a chain of open PRs where each one's base is the head branch of another."""
    groups, by_repo = [], {}
    for pr in prs:
        by_repo.setdefault(pr["repo"], []).append(pr)
    for repo, members in by_repo.items():
        heads = open_heads(repo)
        chains = {}
        for pr in members:
            bottom, chain, seen = pr, [], set()
            while bottom["baseRefName"] in heads and bottom["baseRefName"] not in seen:
                seen.add(bottom["baseRefName"])
                bottom = heads[bottom["baseRefName"]]
            chains.setdefault((repo, bottom["headRefName"]), []).append(pr)
        for (_, root), chain_members in chains.items():
            ordered = sorted(chain_members, key=lambda p: stack_depth(p, heads))
            groups.append({"repo": repo, "kind": "stack" if len(ordered) > 1 or ordered[0]["baseRefName"] in heads else "single",
                           "prs": ordered, "stack_context": stack_context(ordered, heads)})
    return groups


def stack_depth(pr, heads):
    depth, base, seen = 0, pr["baseRefName"], set()
    while base in heads and base not in seen:
        seen.add(base)
        depth += 1
        base = heads[base]["baseRefName"]
    return depth


def stack_context(ordered, heads):
    """The open PRs below the bottom requested one, which the reviewer needs as context only."""
    below, base, seen = [], ordered[0]["baseRefName"], set()
    while base in heads and base not in seen:
        seen.add(base)
        below.insert(0, {"number": heads[base]["number"], "title": heads[base]["title"], "url": heads[base]["url"]})
        base = heads[base]["baseRefName"]
    return below


# --- scoring ----------------------------------------------------------------------------------

def counted_files(pr, config):
    return [f for f in pr.get("files") or []
            if not any(fnmatch.fnmatch(f["path"], g) for g in config["ignore_globs"])]


def score_pr(pr, profile, config):
    w, reasons = config["weights"], []
    files = counted_files(pr, config)
    lines = sum(f["additions"] + f["deletions"] for f in files) or 1

    proximity = 0.0
    if profile and profile["counts"]:
        top = max(profile["counts"].values())
        fam = lambda p: math.log1p(profile["counts"].get(prefix(p, config["profile_depth"]), 0)) / math.log1p(top)
        proximity = sum((f["additions"] + f["deletions"]) * fam(f["path"]) for f in files) / lines
    areas = sorted({prefix(f["path"], config["profile_depth"]) for f in files})
    reasons.append(f"cercanía {proximity:.0%} ({', '.join(areas[:3])}{'…' if len(areas) > 3 else ''})")

    risky = [f["path"] for f in files if any(re.search(p, f["path"], re.I) for p in config["risk_patterns"])]
    risk = 0.0
    if risky:
        risk = 0.6 + 0.4 * len(risky) / max(len(files), 1)
        reasons.append(f"riesgo: {len(risky)} fichero(s) sensibles ({Path(risky[0]).name}…)")

    if lines <= 30:
        size, size_label = 0.0, "trivial"
    elif lines <= 150:
        size, size_label = 0.5, "pequeña"
    elif lines <= 600:
        size, size_label = 1.0, "mediana"
    else:
        size, size_label = 0.6, "grande"
    reasons.append(f"{size_label}: +{pr['additions']}/-{pr['deletions']} en {pr['changedFiles']} ficheros")

    if pr["direct"]:
        reasons.append("te la piden a ti")
    if pr["re_review"]:
        reasons.append("ya la revisaste: hay que mirar si se atendieron tus comentarios")

    score = (w["proximity"] * proximity + w["risk"] * risk + w["size"] * size
             + w["direct_request"] * pr["direct"] + w["re_review"] * pr["re_review"])
    return round(min(score, 100)), reasons


# --- commands ---------------------------------------------------------------------------------

def key(repo, number):
    return f"{repo}#{number}"


def scan(_args):
    config = load_config()
    state = load_json(STATE_PATH, {"handled": {}})
    prs = [enrich(p) for p in requested_prs(config)]
    prs = [p for p in prs if config["include_drafts"] or not p["isDraft"]]
    fresh = [p for p in prs if state["handled"].get(key(p["repo"], p["number"]), {}).get("head") != p["headRefOid"]]
    if not fresh:
        print("NO_NEW_PRS")
        return

    profiles = {}
    groups = group_stacks(fresh)
    for group in groups:
        profile = profiles.setdefault(group["repo"], profile_for(group["repo"], config))
        for pr in group["prs"]:
            pr["score"], pr["reasons"] = score_pr(pr, profile, config)
        group["score"] = max(p["score"] for p in group["prs"])
        group["recommend"] = "human" if group["score"] >= config["human_threshold"] else "ai"
        group["local_path"] = local_clone(group["repo"], config)
    groups.sort(key=lambda g: -g["score"])
    for i, group in enumerate(groups, 1):
        group["id"] = i

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_path = RUNS_DIR / f"{stamp}.json"
    save_json(run_path, {"threshold": config["human_threshold"], "groups": groups})
    print(f"RUN {run_path}")
    print_report(groups, config)


def print_report(groups, config):
    print(f"\n{len(groups)} grupo(s) nuevos · umbral humano {config['human_threshold']}\n")
    for g in groups:
        who = "TÚ" if g["recommend"] == "human" else "IA"
        unreviewable = "" if g["local_path"] else " · sin clon local: la IA no puede revisarla"
        head = f"[{g['id']}] {g['score']:>3} → {who} · {g['repo']}{' · stack de ' + str(len(g['prs'])) if g['kind'] == 'stack' else ''}{unreviewable}"
        print(head)
        for pr in g["prs"]:
            print(f"    #{pr['number']} {pr['title']} — @{pr['author']} ({pr['score']})")
            print(f"      {pr['url']}")
            for reason in pr["reasons"]:
                print(f"      · {reason}")
        if g["stack_context"]:
            print(f"    debajo, como contexto: {', '.join('#' + str(p['number']) for p in g['stack_context'])}")
        print()


def parse_ids(raw):
    return set() if raw in (None, "", "none") else {int(x) for x in raw.split(",")}


def load_run(path):
    return load_json(Path(path), None) or die(f"run {path} not found")


def record(args):
    run = load_run(args.run)
    human, ai = parse_ids(args.human), parse_ids(args.ai)
    if human & ai:
        die(f"groups in both lists: {sorted(human & ai)}")
    state = load_json(STATE_PATH, {"handled": {}})
    now = datetime.now(timezone.utc).isoformat()
    for group in run["groups"]:
        decision = "human" if group["id"] in human else "ai" if group["id"] in ai else None
        for pr in group["prs"] if decision else []:
            state["handled"][key(group["repo"], pr["number"])] = {"head": pr["headRefOid"], "decision": decision, "at": now}
    save_json(STATE_PATH, state)
    print(f"recorded: human={sorted(human)} ai={sorted(ai)}")


def why_not_reviewable(repo, pr, requested):
    live = gh_json(["pr", "view", str(pr["number"]), "--repo", repo, "--json", "state,headRefOid"])
    if live["state"] != "OPEN":
        return live["state"].lower()
    if live["headRefOid"] != pr["headRefOid"]:
        return "el head ha cambiado desde el scan: el próximo scan la vuelve a puntuar"
    if (repo, pr["number"]) not in requested:
        return "ya no te piden la review"
    return None


def drop_unreviewable(groups, config):
    """The run is a snapshot from scan time, and the user may answer the wizard much later."""
    requested = {(p["repo"], p["number"]) for p in requested_prs(config)}
    for group in groups:
        kept = []
        for pr in group["prs"]:
            reason = why_not_reviewable(group["repo"], pr, requested)
            if reason:
                print(f"descartada {group['repo']}#{pr['number']}: {reason}", file=sys.stderr)
            else:
                kept.append(pr)
        group["prs"] = kept
    return [g for g in groups if g["prs"]]


def groups_args(args):
    run = load_run(args.run)
    ids = parse_ids(args.ids)
    selected = [g for g in run["groups"] if g["id"] in ids]
    missing = [g["id"] for g in selected if not g["local_path"]]
    if missing:
        die(f"groups {missing} have no local clone: clone the repo under a `clone_roots` dir or map it in `repos` of {CONFIG_PATH}")
    selected = drop_unreviewable(selected, load_config())
    print(json.dumps([{
        "id": f"{g['repo'].split('/')[-1]}-{g['prs'][0]['number']}",
        "kind": g["kind"], "repo": g["repo"], "localPath": g["local_path"],
        "stackContext": g["stack_context"],
        "prs": [{"number": p["number"], "url": p["url"], "title": p["title"], "author": p["author"],
                 "base": p["baseRefName"], "head": p["headRefName"], "headSha": p["headRefOid"]} for p in g["prs"]],
    } for g in selected], ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan").set_defaults(fn=scan)
    rec = sub.add_parser("record")
    rec.add_argument("--run", required=True)
    rec.add_argument("--human")
    rec.add_argument("--ai")
    rec.set_defaults(fn=record)
    grp = sub.add_parser("groups")
    grp.add_argument("--run", required=True)
    grp.add_argument("--ids", required=True)
    grp.set_defaults(fn=groups_args)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
