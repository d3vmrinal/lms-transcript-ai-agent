"""
generate_learnings.py - builds the "did you know" facts shown while users wait.

Uses your local Ollama model on the cleaned transcripts in cleaned_output/.
Two steps per module:
  1. MAP    - each lecture -> 3 candidate learnings (cached, so you can stop and resume)
  2. REDUCE - all candidates -> the 10 best, most varied ones for the module

    python generate_learnings.py --course "Digital Marketing Strategy" --module 4
    python generate_learnings.py --course "Digital Marketing Strategy"     # every module
    python generate_learnings.py --all                                      # everything

Output: learnings.json (read by learnings.py). Re-running a module replaces it.
Per-lecture results are cached in learnings_cache/ - delete that folder to start fresh.
"""

import argparse
import hashlib
import json
import os
import re
import time
from datetime import datetime

import ollama

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
CLEANED_DIR = os.path.join(PROJECT_DIR, "cleaned_output")
CACHE_DIR = os.path.join(PROJECT_DIR, "learnings_cache")
OUTPUT = os.path.join(PROJECT_DIR, "learnings.json")

MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
NUM_CTX = int(os.getenv("LEARNINGS_NUM_CTX", "8192"))
PER_LECTURE = 3
ASK_PER_LECTURE = 5                    # ask for more, keep the best 3 that pass checks
BANNED_STARTS = ("the lecture", "the speaker", "in this lecture", "the professor",
                 "this lecture", "the transcript", "the video", "in the lecture")
PER_MODULE = 10
MIN_WORDS, MAX_WORDS = 18, 85          # 2-3 lines, readable in ~20 seconds
MAX_LECTURE_CHARS = 20000              # longer lectures are sampled from start + end

client = ollama.Client()


# ---------- loading lectures ----------

def load_lectures(course_filter=None, module_filter=None):
    """Returns {(course, module): [lecture, ...]} from cleaned_output, de-duplicated."""
    modules = {}
    seen = set()
    for root, _, files in os.walk(CLEANED_DIR):
        for f in sorted(files):
            if not f.endswith(".json"):
                continue
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                d = json.load(fh)
            text = (d.get("cleaned_content") or "").strip()
            course, module = d.get("course", ""), d.get("module", "")
            if not text or not course or not module:
                continue
            if course_filter and course.casefold() != course_filter.casefold():
                continue
            if module_filter and not module_matches(module, module_filter):
                continue
            digest = hashlib.md5(text.encode()).hexdigest()
            if digest in seen:          # parent + sub-lecture often have identical text
                continue
            seen.add(digest)
            modules.setdefault((course, module), []).append({
                "lecture_id": d.get("lecture_id"),
                "title": d.get("sublecture") or d.get("lecture"),
                "text": text,
                "hash": digest,
            })
    for lst in modules.values():
        lst.sort(key=lambda x: [int(n) for n in re.findall(r"\d+", x["lecture_id"].split("__")[-1])])
    return modules


def module_matches(module, wanted):
    wanted = str(wanted).strip()
    if wanted.isdigit():
        m = re.match(r"\s*Module\s*(\d+)", module, re.I)
        return bool(m) and m.group(1) == wanted
    return wanted.casefold() in module.casefold()


# ---------- LLM helpers ----------

def ask_json(prompt, num_predict=700):
    r = client.chat(model=MODEL, messages=[{"role": "user", "content": prompt}],
                    format="json", keep_alive="10m",
                    options={"num_ctx": NUM_CTX, "temperature": 0.3, "num_predict": num_predict})
    try:
        return json.loads(r["message"]["content"])
    except json.JSONDecodeError:
        return {}


FILLER = re.compile(r"^(one |a |another )?(key |important )?(learning|takeaway|insight)s?"
                    r"( from (this|the) lecture)?( is)?( that)?\s*[:,-]?\s*", re.I)


def clean(text):
    text = re.sub(r"\s+", " ", str(text)).strip().strip('"')
    text = FILLER.sub("", text)
    return text[:1].upper() + text[1:]


def good_length(text):
    return MIN_WORDS <= len(text.split()) <= MAX_WORDS


def passes(text):
    return good_length(text) and not text.casefold().startswith(BANNED_STARTS)


def sample(text):
    if len(text) <= MAX_LECTURE_CHARS:
        return text
    half = MAX_LECTURE_CHARS // 2
    return text[:half] + "\n...\n" + text[-half:]


# ---------- step 1: per lecture ----------

def lecture_candidates(course, module, lec):
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache = os.path.join(CACHE_DIR, f"{lec['hash']}_{MODEL.replace(':', '_')}.json")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as fh:
            return json.load(fh), True

    prompt = f"""You are writing short "did you know" learning cards for business students.
Read this lecture transcript from the course "{course}" ({module}), lecture "{lec['title']}".

Write {ASK_PER_LECTURE} key learnings from it. Each learning must:
- be 2-3 sentences, between {MIN_WORDS} and {MAX_WORDS} words
- teach one concrete idea, framework, definition, example or research finding FROM THE TRANSCRIPT
- make sense on its own, without having watched the lecture
- state the idea directly - never mention "the lecture", "the speaker", "the professor" or "the transcript"
- not invent facts that are not in the transcript

Return JSON exactly like: {{"learnings": ["...", "...", "...", "...", "..."]}}

Transcript:
{sample(lec['text'])}
"""
    items = []
    for attempt in range(2):
        out = ask_json(prompt)
        items = [clean(x) for x in out.get("learnings", []) if isinstance(x, str)]
        items = [x for x in items if passes(x)]
        if len(items) >= PER_LECTURE:
            break
    result = [{"text": x, "lecture_id": lec["lecture_id"], "lecture_title": lec["title"]}
              for x in items[:PER_LECTURE]]
    with open(cache, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    return result, False


# ---------- step 2: pick the best 10 ----------

def pick_top(course, module, candidates):
    """Pick PER_MODULE cards, at most one per lecture, so the module's topics are covered."""
    by_lecture = {}
    for i, c in enumerate(candidates):
        by_lecture.setdefault(c["lecture_id"], []).append(i)
    if len(candidates) <= PER_MODULE:
        return candidates

    numbered = "\n".join(f"{i}. [{c['lecture_title']}] {c['text']}" for i, c in enumerate(candidates))
    prompt = f"""Below are candidate learning cards for "{module}" of the course "{course}".
Each card shows the lecture it came from in [brackets].
Choose the {PER_MODULE} best cards. Rules:
- take AT MOST ONE card from each lecture, so the selection covers as many lectures as possible
- prefer cards with a concrete framework, definition, example or research finding
- prefer the module's central topics over passing remarks

Return JSON exactly like: {{"chosen": [3, 0, 7, ...]}} with {PER_MODULE} card numbers.

Cards:
{numbered}
"""
    out = ask_json(prompt, num_predict=120)
    chosen, used = [], set()
    for i in out.get("chosen", []):
        try:
            i = int(i)
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(candidates) and candidates[i]["lecture_id"] not in used:
            chosen.append(i)
            used.add(candidates[i]["lecture_id"])
    # Top up: first lectures not yet represented, then second cards round-robin
    for lec_id, idxs in by_lecture.items():
        if len(chosen) >= PER_MODULE:
            break
        if lec_id not in used:
            chosen.append(idxs[0]); used.add(lec_id)
    for idxs in by_lecture.values():
        for i in idxs:
            if len(chosen) < PER_MODULE and i not in chosen:
                chosen.append(i)
    chosen = chosen[:PER_MODULE]
    return [candidates[i] for i in sorted(chosen)]   # keep course order


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--course")
    ap.add_argument("--module", help="module number (e.g. 4) or part of its name")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--max-lectures", type=int, default=None,
                    help="stop after this many NEW lectures (run again to continue)")
    args = ap.parse_args()
    if not (args.all or args.course):
        ap.error("give --course (optionally --module) or --all")

    modules = load_lectures(None if args.all else args.course, args.module)
    if not modules:
        raise SystemExit("No lectures matched. Check the course/module name.")

    data = {"version": 1, "modules": {}}
    if os.path.exists(OUTPUT):
        with open(OUTPUT, encoding="utf-8") as fh:
            data = json.load(fh)

    new_done = 0
    for (course, module), lectures in modules.items():
        print(f"\n📦 {course} -> {module}  ({len(lectures)} unique lectures, model {MODEL})")
        candidates, complete = [], True
        for lec in lectures:
            if args.max_lectures is not None and new_done >= args.max_lectures:
                complete = False
                break
            t0 = time.time()
            items, cached = lecture_candidates(course, module, lec)
            if not cached:
                new_done += 1
            candidates += items
            print(f"   {'cached' if cached else f'{time.time()-t0:5.1f}s':>6}  "
                  f"{lec['title'][:55]:55} -> {len(items)} learnings")
        if not complete:
            print("   ⏸  stopped early (--max-lectures); run again to continue")
            break
        top = pick_top(course, module, candidates)
        key = f"{course} || {module}"
        data["modules"][key] = {
            "course": course, "module": module, "model": MODEL,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "learnings": top,
        }
        print(f"   ✅ saved {len(top)} learnings")

    data["updated_at"] = datetime.now().isoformat(timespec="seconds")
    with open(OUTPUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    print(f"\n📄 {OUTPUT}")


if __name__ == "__main__":
    main()
