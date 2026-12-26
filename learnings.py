"""
learnings.py - serves the "did you know" cards shown while a user waits.

    import learnings
    pool, every = learnings.get_pool(term_courses, course, module)
    card = learnings.card_at(pool, seconds_waited, every)   # which card to show now

The pool depends on what the user picked:
  module chosen  -> that module's cards              rotate every 18s
  course only    -> every module of that course      rotate every 22s
  term only      -> every course in the term         rotate every 30s
If the chosen scope has fewer than MIN_POOL cards, it adds shuffled cards from the
wider scope, and finally from any course, so nobody stares at one card on repeat.

learnings.json has two lists:
  modules  written by generate_learnings.py, about 10 per module
  picked   short real-world stories chosen by hand; generate_learnings.py leaves them alone
"""

import json
import os
import random

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learnings.json")
INTERVALS = {"module": 18, "course": 22, "term": 30}
MIN_POOL = 8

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
    out += [c for c in _load().get("picked", []) if match(c)]
    return out


def get_pool(term_courses=None, course=None, module=None, seed=None):
    """Returns (cards, seconds_per_card). Every scope is shuffled, in an order that stays
    the same for one visitor (seed). Cards from the chosen scope always come first."""
    term_courses = set(term_courses or [])
    attempts = []
    if course and module:
        attempts.append(("module", lambda e: e["course"] == course and e["module"] == module))
    if course:
        attempts.append(("course", lambda e: e["course"] == course))
    if term_courses:
        attempts.append(("term", lambda e: e["course"] in term_courses))
    attempts.append(("term", lambda e: True))

    pool, seen, every = [], set(), None
    for scope, match in attempts:
        cards = [c for c in _cards(match) if c["text"] not in seen]
        if not cards:
            continue
        random.Random(seed).shuffle(cards)
        pool += cards
        seen.update(c["text"] for c in cards)
        every = every or INTERVALS[scope]
        if len(pool) >= MIN_POOL:
            break
    return pool, every or INTERVALS["term"]


def card_at(pool, seconds_waited, every):
    """The card to show after `seconds_waited` seconds, cycling through the pool."""
    if not pool:
        return None
    return pool[int(seconds_waited // every) % len(pool)]


def coverage():
    """Which modules have cards - handy to see what still needs generating."""
    return sorted((e["course"], e["module"], len(e["learnings"]))
                  for e in _load().get("modules", {}).values())
