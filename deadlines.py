"""
deadlines.py - upcoming deadline reminders for the app.

Edit deadlines.json when deadlines change (Instincts refreshes them every
Thursday). Each item is either:
  one-off :  {"course": ..., "title": ..., "due": "YYYY-MM-DD"}            (optional "time": "HH:MM")
  weekly  :  {"course": ..., "title": ..., "repeat": "weekly", "next": "YYYY-MM-DD"}  (optional "until")
  done    :  {"course": ..., "title": ..., "status": "done"}
Times default to "default_due_time" (10:30pm) in the file's timezone.

    import deadlines
    for d in deadlines.upcoming():          # sorted, soonest first
        print(d["label"], d["course"], d["title"], d["countdown"])
"""

import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deadlines.json")


def _load():
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _at(day, time_str, tz):
    h, m = map(int, time_str.split(":"))
    return datetime.fromisoformat(day).replace(hour=h, minute=m, tzinfo=tz)


def _countdown(delta):
    secs = int(delta.total_seconds())
    if secs < 0:
        return "overdue"
    days, rem = divmod(secs, 86400)
    hours = rem // 3600
    if days == 0:
        return f"{hours}h {rem % 3600 // 60}m left"
    return f"{days}d {hours}h left"


def _urgency(delta):
    h = delta.total_seconds() / 3600
    if h < 0:
        return "overdue"
    if h <= 24:
        return "today"       # red
    if h <= 72:
        return "soon"        # orange
    if h <= 7 * 24:
        return "this_week"   # yellow
    return "later"           # grey


def upcoming(now=None, within_days=60, include_overdue_hours=24):
    """All open deadlines from now (plus ones missed in the last day), soonest first.
    Weekly items show their next occurrence only."""
    data = _load()
    tz = ZoneInfo(data.get("timezone", "Asia/Kolkata"))
    default_time = data.get("default_due_time", "22:30")
    now = now or datetime.now(tz)
    horizon = now + timedelta(days=within_days)
    out = []

    for item in data.get("items", []):
        if item.get("status") == "done":
            continue
        t = item.get("time", default_time)
        if item.get("repeat") == "weekly":
            due = _at(item["next"], t, tz)
            # Roll forward past due dates, keeping the recent one if within overdue grace
            while due < now - timedelta(hours=include_overdue_hours):
                due += timedelta(days=7)
            if item.get("until") and due > _at(item["until"], t, tz):
                continue
        elif item.get("due"):
            due = _at(item["due"], t, tz)
            if due < now - timedelta(hours=include_overdue_hours):
                continue
        else:
            continue
        if due > horizon:
            continue
        delta = due - now
        out.append({
            "course": item["course"],
            "title": item["title"],
            "due": due,
            "label": due.strftime("%a %d %b, %I:%M %p").replace(" 0", " "),
            "countdown": _countdown(delta),
            "urgency": _urgency(delta),
            "recurring": item.get("repeat") == "weekly",
        })
    return sorted(out, key=lambda d: d["due"])


def completed():
    return [i for i in _load().get("items", []) if i.get("status") == "done"]


def last_updated():
    return _load().get("updated_at")


if __name__ == "__main__":
    print(f"Deadlines (updated {last_updated()}):\n")
    for d in upcoming():
        flag = {"overdue": "🔴", "today": "🔴", "soon": "🟠", "this_week": "🟡"}.get(d["urgency"], "⚪")
        rep = " (weekly)" if d["recurring"] else ""
        print(f"{flag} {d['label']:<22} {d['countdown']:<14} {d['course']} - {d['title']}{rep}")
    for c in completed():
        print(f"✅ {c['course']} - {c['title']}")
