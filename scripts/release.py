#!/usr/bin/env python3
"""Prepare a release from the current main checkout."""
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path("demio-cli/Cargo.toml")
OVERLAY = Path("demio-overlay/Overlay.swift")
LOCKFILE = Path("Cargo.lock")
CHANGELOG = Path("CHANGELOG.md")
NUMBER = r"0|[1-9][0-9]*"
SEMVER = re.compile(rf"({NUMBER})\.({NUMBER})\.({NUMBER})(?:-(alpha|beta|rc)\.({NUMBER}))?")


def version_order(value):
    match = SEMVER.fullmatch(value)
    if not match:
        raise ValueError(f"Expected X.Y.Z or X.Y.Z-alpha.N, -beta.N, or -rc.N: {value!r}")
    major, minor, patch, channel, sequence = match.groups()
    rank = {"alpha": 0, "beta": 1, "rc": 2, None: 3}
    return int(major), int(minor), int(patch), rank[channel], int(sequence or 0)


def current_version():
    return tomllib.loads(MANIFEST.read_text())["package"]["version"]


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def require_unused_tag(tag):
    ref = f"refs/tags/{tag}"
    local = subprocess.run(["git", "show-ref", "--verify", "--quiet", ref], check=False)
    if local.returncode != 1:
        raise ValueError(f"Cannot establish that {ref} is absent locally")
    remote = subprocess.run(
        ["git", "ls-remote", "--exit-code", "--refs", "--tags", "origin", ref],
        stdout=subprocess.DEVNULL,
        check=False,
    )
    if remote.returncode != 2:
        raise ValueError(f"Cannot establish that {ref} is absent on origin")


def replace_once(path, pattern, replacement):
    result, count = re.subn(pattern, replacement, path.read_text(), flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Expected one matching version in {path}")
    return result


def release_notes(target):
    text = CHANGELOG.read_text()
    headings = list(re.finditer(r"^## .+$", text, re.MULTILINE))
    marker = "## [Unreleased]"
    if not headings or headings[0][0] != marker or text.count(marker) != 1:
        raise ValueError("The first release section must be a single Unreleased section")
    if any(heading[0].startswith(f"## [{target}]") for heading in headings[1:]):
        raise ValueError(f"Changelog already has {target}")

    start = headings[0].end()
    end = headings[1].start() if len(headings) > 1 else len(text)
    pending = text[start:end]
    content = re.sub(r"<!--.*?-->", "", pending, flags=re.DOTALL)
    changes = [
        line for raw in content.splitlines()
        if (line := raw.strip())
        and not line.startswith("#")
        and not re.match(r"\[[^]]+\]:", line)
    ]
    if not changes:
        raise ValueError("Unreleased needs at least one actual change")

    date = datetime.now(ZoneInfo("Europe/Warsaw")).date().isoformat()
    result = f"{text[:start]}\n\n## [{target}] - {date}{text[start:]}"
    comparison = re.compile(r"(?m)^\[Unreleased\]: (.+/compare/)(v[^ \n]+)\.\.\.HEAD$")
    return comparison.sub(
        lambda m: f"[Unreleased]: {m[1]}v{target}...HEAD\n[{target}]: {m[1]}{m[2]}...v{target}",
        result,
    )


def prepare_release():
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError("Release requires a clean main worktree and index")
    head = git("rev-parse", "HEAD")
    git("fetch", "origin", "main")
    if head != git("rev-parse", "FETCH_HEAD"):
        raise ValueError("Synchronize main with origin/main first")

    target = os.environ.get("VERSION")
    if not target:
        if not sys.stdin.isatty():
            raise ValueError("Set VERSION for a non-interactive release")
        target = input("Release version: ").strip()
    current = current_version()
    if version_order(target) <= version_order(current):
        raise ValueError(f"Release version must be greater than {current}")
    tag = f"v{target}"
    require_unused_tag(tag)

    old = re.escape(current)
    files = {
        MANIFEST: replace_once(MANIFEST, rf'^version = "{old}"$', f'version = "{target}"'),
        OVERLAY: replace_once(OVERLAY, rf'^let buildVersion = "{old}"$', f'let buildVersion = "{target}"'),
        LOCKFILE: replace_once(
            LOCKFILE,
            rf'^(\[\[package\]\]\nname = "demio-cli"\n)version = "{old}"$',
            rf'\g<1>version = "{target}"',
        ),
        CHANGELOG: release_notes(target),
    }
    for path, contents in files.items():
        path.write_text(contents)

    subprocess.run(["make", "check"], check=True)
    if git("rev-parse", "HEAD") != head or git("diff", "--cached", "--name-only"):
        raise ValueError("HEAD or the index changed during verification")
    git("add", "--", *files)
    if set(git("diff", "--cached", "--name-only").splitlines()) != {str(path) for path in files}:
        raise ValueError("The index does not contain exactly the release files")
    git("diff", "--cached", "--check")
    git("commit", "-m", f"chore(release): {tag}", "--", *files)
    git("tag", "-a", tag, "-m", f"Demio {target}")
    print(f"Prepared {tag}. Publish with make release-push after review.")


def main():
    os.chdir(ROOT)
    if len(sys.argv) == 3 and sys.argv[1] == "--validate-tag":
        version = current_version()
        version_order(version)
        if sys.argv[2] != f"v{version}":
            raise ValueError("Tag does not match the committed Demio version")
    elif len(sys.argv) == 1:
        prepare_release()
    else:
        raise ValueError("Use make release VERSION=X.Y.Z")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from None
