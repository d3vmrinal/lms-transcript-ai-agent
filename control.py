"""
control.py - the kill switch.

The app checks this on every page load. Flip it from the Admin page on your
phone, or from the terminal:

    python control.py off "Back at 9pm!"     # go offline with a message
    python control.py on                      # back online
    python control.py                         # show current state

State lives in data/control.json, so it survives app restarts.
"""

import json
import os
import sys
import tempfile
from datetime import datetime

PATH = os.getenv("CONTROL_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "control.json"))
DEFAULT = {"online": True, "message": "", "changed_at": None}


def get_state():
    try:
        with open(PATH, encoding="utf-8") as fh:
            return {**DEFAULT, **json.load(fh)}
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT)


def set_state(online, message=""):
    state = {"online": bool(online), "message": message.strip(),
             "changed_at": datetime.now().isoformat(timespec="seconds")}
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    # write to a temp file then rename, so the app never reads a half-written file
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH))
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(tmp, PATH)
    return state


def is_online():
    return get_state()["online"]


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("on", "off"):
        s = set_state(sys.argv[1] == "on", " ".join(sys.argv[2:]))
    else:
        s = get_state()
    print(("🟢 ONLINE" if s["online"] else "🔴 OFFLINE") +
          (f" - {s['message']}" if s["message"] else "") +
          (f"  (changed {s['changed_at']})" if s["changed_at"] else ""))
