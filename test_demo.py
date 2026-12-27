"""
test_demo.py - checks the demo pages' data and files.   Run:  python test_demo.py   (no Ollama needed)
"""

import glob
import json
import os
import re
import sys

import okf_check

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "docs")
ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    ok = ok and cond


def load(name):
    with open(os.path.join(DOCS, name), encoding="utf-8") as f:
        return json.load(f)


def text(path):
    with open(os.path.join(HERE, path), encoding="utf-8") as f:
        return f.read()


def runs(s, n):
    """Every stretch of n words in a row."""
    w = re.findall(r"[a-z0-9]+", s.lower())
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


answers, okf = load("demo_answers.json"), load("demo_okf.json")
turns = [(c, t) for c, v in answers["courses"].items() for chat in v["chats"] for t in chat]

# 1. Files
names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(DOCS, "*")))
check("every demo file says demo", all("demo" in n for n in names if n != "index.html"), ", ".join(names))
check("index.html says it's a demo file", "DEMO FILE" in text("docs/index.html")[:300])
for page in ("index.html", "demo_okf.html"):
    wanted = [w for w in re.findall(r'(?:src|href)="([^":#]+)"', text(f"docs/{page}"))]
    check(f"{page}: every file it uses exists", all(w in names for w in wanted), ", ".join(wanted))

# 2. Recorded answers
check("both courses recorded", len(answers["courses"]) == 2)
check("8 questions and 2 tests each", all(len(v["chats"]) == 10 for v in answers["courses"].values()))
check("every answer names its source", all(t.get("source") for _, t in turns if t["kind"] == "answer"))
check("no answer is a 'not found'", not any("could not find the answer" in t["a"].lower() for _, t in turns))
check("apple pie is not covered", all(t["kind"] == "not_covered" for _, t in turns if "apple pie" in t["q"]))
check("transcripts are refused", all(t["kind"] == "refused" for _, t in turns if "transcript" in t["q"]))
refusal = next(t["a"] for _, t in turns if t["kind"] == "refused")
check("refusal is the real app's", refusal.split(",")[0] in text("tutor.py"))

# 3. Concept notes
count, links, problems = okf_check.check()
check("concept notes are valid and linked", not problems, f"{count} concepts, {links} links")
check("the page has every note", okf["concepts"] == count == sum(len(c["notes"]) for c in okf["courses"].values()))
broken = [(k, s, to) for k, c in okf["courses"].items() for s, n in c["notes"].items()
          for to in re.findall(r"\]\(([\w-]+)\)", n["text"]) if to not in c["notes"]]
check("links work on the page too", not broken, str(broken[:3]) if broken else "")

# 4. Nothing copied from the lectures (only where the lecture files are on this computer)
lectures = glob.glob(os.path.join(HERE, "cleaned_output", "**", "*.json"), recursive=True)
if lectures:
    mine = {}
    for c, t in turns:
        for r in runs(t["a"], 25):
            mine[r] = f"answer: {t['q']}"
    for c in okf["courses"].values():
        for n in c["notes"].values():
            for r in runs(re.sub(r"\]\([\w-]+\)|\[", "", n["text"]), 12):
                mine[r] = f"note: {n['title']}"
    copied = set()
    for path in lectures:
        with open(path, encoding="utf-8") as f:
            said = json.load(f).get("cleaned_content") or ""
        copied |= {mine[r] for size in (12, 25) for r in runs(said, size) if r in mine}
    check("nothing copied word for word", not copied, "; ".join(sorted(copied)))

print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
sys.exit(0 if ok else 1)
