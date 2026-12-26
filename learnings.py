"""
learnings.py - serves the "did you know" cards shown while a user waits.

    import learnings
    pool, every = learnings.get_pool(term_courses, course, module)
    card = learnings.card_at(pool, seconds_waited, every)   # which card to show now

The pool depends on what the user picked:
  module chosen  -> that module's cards              rotate every 18s
  course only    -> every module of that course      rotate every 22s
  term only      -> every course in the term         rotate every 30s
If the chosen scope has no cards yet, it falls back to the wider scope, and
finally to any cards at all, so the user always sees something.
"""

import json
import os
import random

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learnings.json")
INTERVALS = {"module": 18, "course": 22, "term": 30}

_cache = {"mtime": None, "data": {"modules": {}}}


def _load():
    """Reloads automatically when learnings.json changes on disk."""
    try:
        mtime = os.path.getmtime(PATH)
    except OSError:
        return {"modules": {}}
    if mtime != _cache["mtime"]:
        with open(PATH, encoding="utf-8") as fh:
            _cache["data"] = json.load(fh)
        _cache["mtime"] = mtime
    return _cache["data"]


def _cards(match):
    out = []
    for entry in _load().get("modules", {}).values():
        if match(entry):
            for c in entry["learnings"]:
                out.append({**c, "course": entry["course"], "module": entry["module"]})
    return out


def get_pool(term_courses=None, course=None, module=None, seed=None):
    """Returns (cards, seconds_per_card). Cards are shuffled for course/term scope
    (stable per seed) and kept in lecture order for a single module."""
    term_courses = set(term_courses or [])
    attempts = []
    if course and module:
        attempts.append(("module", lambda e: e["course"] == course and e["module"] == module))
    if course:
        attempts.append(("course", lambda e: e["course"] == course))
    if term_courses:
        attempts.append(("term", lambda e: e["course"] in term_courses))
    attempts.append(("term", lambda e: True))

    for scope, match in attempts:
        cards = _cards(match)
        if cards:
            if scope != "module":
                random.Random(seed).shuffle(cards)
            return cards, INTERVALS[scope]
    return [], INTERVALS["term"]


def card_at(pool, seconds_waited, every):
    """The card to show after `seconds_waited` seconds, cycling through the pool."""
    if not pool:
        return None
    return pool[int(seconds_waited // every) % len(pool)]


def coverage():
    """Which modules have cards - handy to see what still needs generating."""
    return sorted((e["course"], e["module"], len(e["learnings"]))
                  for e in _load().get("modules", {}).values())
