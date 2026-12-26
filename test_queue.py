"""
test_queue.py - checks the queue with fake jobs (fast), then optionally real ones.

  python test_queue.py          queue logic only, ~5 seconds, no Ollama needed
  python test_queue.py --llm    5 real questions at once through the engine
"""
import sys
import threading
import time
from request_queue import RequestQueue, QueueClosed, RUNNING

ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    ok = ok and cond


def fake_job(name, seconds, log):
    log.append(("start", name, time.time()))
    for i in range(3):
        time.sleep(seconds / 3)
        yield ("token", f"{name}-{i}")
    log.append(("end", name, time.time()))


# 1. One worker: strict first-in-first-out, positions count down
log = []
q = RequestQueue(num_workers=1)
tickets = [q.submit(fake_job, f"u{i}", 0.3, log) for i in range(5)]
time.sleep(0.05)
positions = [q.position(t) for t in tickets]
check("positions 0,1,2,3,4", positions == [0, 1, 2, 3, 4], str(positions))
check("first ticket running", tickets[0].status == RUNNING)
outs = [[v for _, v in t.events(timeout=10)] for t in tickets]
starts = [n for kind, n, _ in log if kind == "start"]
check("served in arrival order", starts == ["u0", "u1", "u2", "u3", "u4"], str(starts))
check("each user got only their own tokens", all(
    o == [f"u{i}-0", f"u{i}-1", f"u{i}-2"] for i, o in enumerate(outs)))
check("no overlap with 1 worker", all(
    log[i][0] == "start" and log[i + 1][0] == "end" for i in range(0, len(log), 2)))

# 2. Two workers: two run at once
log = []
q2 = RequestQueue(num_workers=2)
t0 = time.time()
ts = [q2.submit(fake_job, f"p{i}", 0.6, log) for i in range(4)]
for t in ts:
    list(t.events(timeout=10))
elapsed = time.time() - t0
check("2 workers ~halve total time", elapsed < 1.6, f"{elapsed:.2f}s for 4x0.6s jobs")

# 3. Cancel while waiting
q3 = RequestQueue(num_workers=1)
a = q3.submit(fake_job, "a", 0.5, [])
b = q3.submit(fake_job, "b", 0.5, [])
c = q3.submit(fake_job, "c", 0.5, [])
time.sleep(0.05)
check("cancel waiting ticket", q3.cancel(b))
check("positions close the gap", q3.position(c) == 1)
check("cannot cancel running ticket", not q3.cancel(a))

# 4. Failing job doesn't kill the worker
def bad_job():
    yield ("token", "x")
    raise RuntimeError("boom")

q4 = RequestQueue(num_workers=1)
bad = q4.submit(bad_job)
good = q4.submit(fake_job, "after", 0.1, [])
try:
    list(bad.events(timeout=5))
    check("error reaches the user", False)
except RuntimeError:
    check("error reaches the user", True)
check("worker survives an error", len(list(good.events(timeout=5))) == 3)

# 5. Closed queue (kill switch) refuses new questions
q4.set_open(False)
try:
    q4.submit(fake_job, "late", 0.1, [])
    check("closed queue refuses", False)
except QueueClosed:
    check("closed queue refuses", True)

# 6. Many users submitting from different threads at the same moment
q5 = RequestQueue(num_workers=1)
got = []
def user(i):
    t = q5.submit(fake_job, f"t{i}", 0.01, [])
    got.append(len(list(t.events(timeout=10))))
threads = [threading.Thread(target=user, args=(i,)) for i in range(20)]
[t.start() for t in threads]
[t.join() for t in threads]
check("20 simultaneous users all answered", got == [3] * 20)

if "--llm" in sys.argv:
    import rag_engine as eng
    eng.warm_up()
    courses = eng.get_courses("Term 4")
    qs = [("Digital Marketing Strategy", "What are the components of SEO?"),
          ("Operations Management", "What is a bottleneck?"),
          ("Digital Marketing Strategy", "What is inbound marketing?"),
          ("Introduction to Strategic Management", "What is competitive strategy?"),
          ("People, Work and Organisations", "What makes teams effective?")]
    rq = RequestQueue(num_workers=1)
    sessions, tickets = [], []
    for course, question in qs:
        s = eng.Session(); s.set_scope(course, None); sessions.append(s)
        tickets.append(rq.submit(eng.answer_events, s, question, courses))
    print("queue positions right after submit:", [rq.position(t) for t in tickets])
    for (course, question), t, s in zip(qs, tickets, sessions):
        ans = "".join(v for k, v in t.events(timeout=600) if k == "token")
        print(f"  #{t.id} waited {t.wait_seconds:5.1f}s, answered in "
              f"{t.finished_at - t.started_at:5.1f}s | {course[:25]:25} -> {s.lecture_id}")
        check(f"real answer for {course[:20]}", len(ans) > 30 and s.course == course)

print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
sys.exit(0 if ok else 1)
