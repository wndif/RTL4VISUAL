#!/usr/bin/env python3
"""Repair miner: from GitHub queries to a labelled edit corpus.

Implements the funnel of the paper (§5.1):

    42 queries -> 1,414 repositories -> screening -> fix commits
              -> changed hunks -> labelled edits (action, construct, module)

Two data sources are supported:

* ``--github``  search and clone repositories through the GitHub API
  (``GITHUB_TOKEN`` raises the rate limit; unauthenticated works for a pilot).
* ``--local``   mine repositories that are already cloned under a directory,
  which is how the published dataset was produced and how the tool can be
  exercised without network access.

The output is one CSV of hunk-level edits; every downstream number in the paper
is a count over this file.

    python -m miner.mine --github --out corpus --limit 50
    python -m miner.mine --local ~/repos --out corpus
    python -m miner.mine --label-only edits.csv --out relabelled.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .label import (CONSTRUCTS, OUT_OF_SCOPE_MODULES, action_of, construct_of,
                    is_testbench, module_of)
from .queries import build_queries

FIX_RE = re.compile(r"\b(fix|bug|repair|error|wrong|incorrect|defect|issue)\b", re.I)
MEDIA_RE = re.compile(r"image|video|jpeg|mpeg|camera|display|lcd|isp|codec|"
                      r"huffman|dct|pixel|frame|color|colour", re.I)
GENERIC_RE = re.compile(r"uart|i2c|spi|ethernet|riscv|cpu|soc|usb|pcie|ddr|"
                        r"neural|cnn|arm\b", re.I)

FIELDS = ["repo", "commit", "file", "module", "action", "construct",
          "added", "removed", "add_txt", "rem_txt"]


# ---------------------------------------------------------------- GitHub API
def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer %s" % token)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def search_repos(queries: list[str], per_query: int = 100) -> list[dict]:
    """Run the paper's queries and de-duplicate by full name."""
    seen: dict[str, dict] = {}
    for qi, query in enumerate(queries, 1):
        url = ("https://api.github.com/search/repositories?q=%s&per_page=%d"
               % (urllib.parse.quote(query), per_query))
        try:
            payload = _get(url)
        except Exception as error:                      # rate limit, network
            print("[query %d] %s: %s" % (qi, query, error), file=sys.stderr)
            continue
        for item in payload.get("items", []):
            seen[item["full_name"]] = {
                "repo": item["full_name"],
                "url": item["clone_url"],
                "stars": item.get("stargazers_count", 0),
                "archived": item.get("archived", False),
                "size": item.get("size", 0),
                "description": item.get("description") or "",
                "topics": ";".join(item.get("topics") or []),
            }
        print("[query %d/%d] %-40s +%d (total %d)"
              % (qi, len(queries), query, len(payload.get("items", [])), len(seen)),
              flush=True)
        time.sleep(2)                                   # stay under the limit
    return list(seen.values())


def screen(repos: list[dict]) -> tuple[list[dict], list[dict]]:
    """Keep multimedia repositories; drop generic logic and tiny projects."""
    kept, dropped = [], []
    for r in repos:
        blob = " ".join([r["repo"], r["description"], r["topics"]])
        if r["archived"] or r["size"] < 20:
            dropped.append(dict(r, reason="archived or empty"))
        elif GENERIC_RE.search(blob) and not MEDIA_RE.search(blob):
            dropped.append(dict(r, reason="generic logic"))
        elif not MEDIA_RE.search(blob):
            dropped.append(dict(r, reason="not multimedia"))
        else:
            kept.append(r)
    return kept, dropped


# ---------------------------------------------------------------- git mining
def _git(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(repo)] + list(args),
                       capture_output=True, text=True, timeout=120)
    return p.stdout if p.returncode == 0 else ""


def mine_repo(repo: Path, name: str) -> list[dict]:
    """Extract labelled hunks from every fix commit of one repository."""
    log = _git(repo, "log", "--no-merges", "--format=%H\t%s", "-n", "500")
    rows: list[dict] = []
    for line in log.splitlines():
        if "\t" not in line:
            continue
        sha, subject = line.split("\t", 1)
        if not FIX_RE.search(subject):
            continue
        diff = _git(repo, "show", "--unified=0", "--no-color", "--format=", sha)
        rows.extend(_parse_diff(name, sha, diff))
    return rows


def _parse_diff(repo: str, sha: str, diff: str) -> list[dict]:
    rows: list[dict] = []
    file = None
    added: list[str] = []
    removed: list[str] = []

    def flush():
        if file is None:
            return
        if not added and not removed:
            return
        if is_testbench(file):
            return
        # A whole-file addition or deletion carries no repair context.
        rows.append({
            "repo": repo, "commit": sha, "file": file,
            "module": module_of(file),
            "action": action_of(added, removed),
            "construct": construct_of(added, removed),
            "added": len(added), "removed": len(removed),
            "add_txt": " ".join(added)[:300], "rem_txt": " ".join(removed)[:300],
        })

    for line in diff.splitlines():
        if line.startswith("+++ "):
            flush()
            added, removed = [], []
            file = line[4:].strip()
            if file.startswith("b/"):
                file = file[2:]
            if file == "/dev/null":
                file = None
        elif line.startswith("@@ "):
            flush()
            added, removed = [], []
        elif line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:].strip())
        elif line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:].strip())
    flush()
    return rows


def mine_local(root: Path) -> tuple[list[dict], list[dict]]:
    repos, rows = [], []
    for child in sorted(root.iterdir()):
        if not (child / ".git").exists():
            continue
        info = {"repo": child.name, "url": "", "stars": 0, "archived": False,
                "size": 1, "description": child.name, "topics": ""}
        repos.append(info)
        rows.extend(mine_repo(child, child.name))
        print("[mine] %-50s %d edits" % (child.name, len(rows)), flush=True)
    return repos, rows


# ---------------------------------------------------------------- driver
def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--github", action="store_true")
    src.add_argument("--local", type=Path)
    src.add_argument("--label-only", type=Path)
    ap.add_argument("--out", type=Path, default=Path("corpus"))
    ap.add_argument("--limit", type=int, default=100,
                    help="repositories to mine in --github mode")
    ap.add_argument("--per-query", type=int, default=100)
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)

    if args.label_only:                                  # relabel an export
        with open(args.label_only, newline="") as f:
            rows = list(csv.DictReader(f))
        for r in rows:
            a = [r.get("add_txt", "")] if r.get("add_txt") else []
            d = [r.get("rem_txt", "")] if r.get("rem_txt") else []
            r["module"] = module_of(r["file"])
            r["action"] = action_of(a, d)
            r["construct"] = construct_of(a, d)
        write_csv(args.out / "edits.csv", rows, FIELDS)
        print("relabelled %d edits -> %s" % (len(rows), args.out / "edits.csv"))
        return

    if args.github:
        repos = search_repos(build_queries(), args.per_query)
        kept, dropped = screen(repos)
        write_csv(args.out / "repos.csv", repos,
                  ["repo", "url", "stars", "archived", "size", "description", "topics"])
        write_csv(args.out / "screened.csv", kept,
                  ["repo", "url", "stars", "archived", "size", "description", "topics"])
        write_csv(args.out / "dropped.csv", dropped,
                  ["repo", "url", "stars", "archived", "size", "description",
                   "topics", "reason"])
        print("\nfunnel: %d repos -> %d kept (%d dropped)"
              % (len(repos), len(kept), len(dropped)))
        targets = kept[:args.limit]
        rows = []
        for info in targets:
            dest = args.out / "clones" / info["repo"].replace("/", "__")
            if not dest.exists():
                subprocess.run(["git", "clone", "--quiet", "--depth", "300",
                                info["url"], str(dest)], timeout=600)
            if dest.exists():
                rows.extend(mine_repo(dest, info["repo"]))
        write_csv(args.out / "edits.csv", rows, FIELDS)
    else:
        repos, rows = mine_local(args.local)
        write_csv(args.out / "repos.csv", repos,
                  ["repo", "url", "stars", "archived", "size", "description", "topics"])
        write_csv(args.out / "edits.csv", rows, FIELDS)

    edits = rows
    in_scope = [r for r in edits if r["module"] not in OUT_OF_SCOPE_MODULES]
    print("\nedits: %d total, %d in scope" % (len(edits), len(in_scope)))
    print("by construct:", {c: sum(1 for r in edits if r["construct"] == c)
                            for c in CONSTRUCTS})
    print("by action:", {a: sum(1 for r in edits if r["action"] == a)
                         for a in ("insert", "update", "delete")})


if __name__ == "__main__":
    main()
