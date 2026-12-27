"""
okf_check.py - checks the concept notes in okf/.   Run:  python okf_check.py

  - every note starts with labels and has a `type` (the one label OKF requires)
  - every link points to a note that exists
  - every note is listed in its module's index.md
  - every note is linked to at least one other note
"""

import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "okf")
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+\.md)\)")


def read(path):
    """(labels, body) of one note. Labels come back empty if the block is missing."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        return {}, text
    pairs = (line.split(":", 1) for line in m[1].splitlines() if ":" in line)
    return {k.strip(): v.strip().strip('"') for k, v in pairs}, m[2]


def notes():
    for folder, _, files in os.walk(ROOT):
        for name in sorted(files):
            if name.endswith(".md"):
                yield os.path.join(folder, name)


def check():
    problems, links, concepts, linked = [], 0, set(), set()
    listed = set()
    for path in notes():
        labels, body = read(path)
        short = os.path.relpath(path, ROOT)
        is_index = path.endswith("index.md")
        if not labels.get("type"):
            problems.append(f"{short}: no type")
        if not is_index:
            concepts.add(path)
        for _, target in LINK.findall(body):
            if target.startswith("http"):
                continue
            links += 1
            full = os.path.normpath(os.path.join(os.path.dirname(path), target))
            if not os.path.exists(full):
                problems.append(f"{short}: broken link to {target}")
            elif is_index:
                listed.add(full)
            else:
                linked.update((path, full))
    problems += [f"{os.path.relpath(p, ROOT)}: not in its index.md" for p in sorted(concepts - listed)]
    problems += [f"{os.path.relpath(p, ROOT)}: not linked to any other note" for p in sorted(concepts - linked)]
    return len(concepts), links, problems


if __name__ == "__main__":
    count, links, problems = check()
    print("\n".join(problems))
    print(f"{count} concepts, {links} links, {len(problems)} problems")
    sys.exit(1 if problems else 0)
