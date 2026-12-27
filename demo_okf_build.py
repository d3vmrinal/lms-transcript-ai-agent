"""
demo_okf_build.py - packs the concept notes in okf/ into docs/demo_okf.json for the demo page.

    python demo_okf_build.py          # run again after changing a note

If the lecture files are on this computer it also counts how many words the full lectures have,
so the page can compare "read the notes" with "read the lecture". No lecture text is saved.
"""

import glob
import json
import os
import re

from okf_check import LINK, ROOT, check, read

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "docs", "demo_okf.json")
LECTURES = {"society": "Exploring_Society__Social_Structure", "macroeconomics": "Principles_of_Macroeconomics",
            "supply-chain": "Supply_Chain_Logistics_Management", "corporate-finance": "Corporate_Finance"}


def lecture_words(course):
    """{'5.6': average words in one part of lecture 5.6}. The real tutor reads one part at a time."""
    sizes = {}
    for path in glob.glob(os.path.join(HERE, "cleaned_output", LECTURES[course], "**", "*.json"), recursive=True):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        number = re.match(r"[\d.]+", data["lecture"])
        if number:
            sizes.setdefault(number[0].strip("."), []).append(len((data.get("cleaned_content") or "").split()))
    return {k: round(sum(v) / len(v)) for k, v in sizes.items()}


def main():
    count, links, problems = check()
    if problems:
        raise SystemExit("Fix these first (python okf_check.py):\n" + "\n".join(problems))
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)["courses"]

    courses = {}
    for course in sorted(LECTURES):
        labels, body = read(os.path.join(ROOT, course, "index.md"))
        entry = {"title": labels["title"], "about": labels["description"], "modules": {}, "notes": {}}
        words = lecture_words(course)
        for folder in sorted(glob.glob(os.path.join(ROOT, course, "module-*"))):
            module = os.path.basename(folder)
            entry["modules"][module] = read(os.path.join(folder, "index.md"))[0]["title"]
            for path in sorted(glob.glob(os.path.join(folder, "*.md"))):
                slug = os.path.basename(path)[:-3]
                if slug == "index":
                    continue
                labels, body = read(path)
                text = re.sub(r"^# .*\n|\nCovered in lecture .*", "", body.strip()).strip()
                size = words.get(labels["lecture"]) or old.get(course, {}).get("notes", {}).get(slug, {}).get("lecture_words")
                entry["notes"][slug] = {
                    "title": labels["title"], "module": module, "lecture": labels["lecture"], "lecture_words": size,
                    "text": LINK.sub(lambda m: f"[{m[1]}]({os.path.basename(m[2])[:-3]})", text)}
        courses[course] = entry
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"concepts": count, "links": links, "courses": courses}, f, ensure_ascii=False, indent=1)
    print(f"Saved {OUT}: {count} concepts from {len(courses)} courses")


if __name__ == "__main__":
    main()
