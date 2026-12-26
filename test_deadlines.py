"""test_deadlines.py - checks deadline ordering, weekly roll-over and urgency."""
from datetime import datetime
from zoneinfo import ZoneInfo
import deadlines as D

IST = ZoneInfo("Asia/Kolkata")
ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    ok = ok and cond

now = datetime(2026, 11, 18, 15, 0, tzinfo=IST)
u = D.upcoming(now)
check("soonest first", [d["due"] for d in u] == sorted(d["due"] for d in u))
check("first is a Nov 25 item at 10:30pm", u[0]["due"] == datetime(2026, 11, 25, 22, 30, tzinfo=IST), u[0]["label"])
check("Macroeconomics (done) hidden", not any(d["course"] == "Macroeconomics" for d in u))
check("Phase 3 on Fri 1 Jan", any(d["title"] == "Phase 3" and d["label"].startswith("Fri 1 Jan") for d in u))

# The day after Nov 25: weekly CLAs roll to Dec 2, one-off Project 2 shows as overdue
later = datetime(2026, 11, 26, 9, 0, tzinfo=IST)
u2 = D.upcoming(later)
cla = [d for d in u2 if d["course"] == "Supply Chain & Logistics"][0]
check("CLA still shown as overdue right after deadline", cla["urgency"] == "overdue")
much_later = datetime(2026, 11, 27, 9, 0, tzinfo=IST)
cla2 = [d for d in D.upcoming(much_later) if d["course"] == "Supply Chain & Logistics"][0]
check("weekly CLA rolls to next Wednesday", cla2["due"].date().isoformat() == "2026-12-02", cla2["label"])
check("one-off Project 2 gone after grace", not any(d["title"].startswith("Project 2") for d in D.upcoming(much_later)))

eve = datetime(2026, 11, 25, 12, 0, tzinfo=IST)
check("due tonight -> 'today' urgency", [d for d in D.upcoming(eve)][0]["urgency"] == "today")

print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
