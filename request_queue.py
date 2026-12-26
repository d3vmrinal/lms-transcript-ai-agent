"""
request_queue.py - a shared first-in-first-out queue for answer requests.

Every user's question becomes a Ticket. A fixed number of worker threads take
tickets in order and run them; everyone else waits and can see their position.

    from request_queue import RequestQueue
    q = RequestQueue(num_workers=1)
    ticket = q.submit(rag_engine.answer_events, session, question, courses)
    q.position(ticket)        # 1 = next in line, 0 = being answered now
    for kind, value in ticket.events():   # streams events as the worker produces them
        ...

The job must be a generator (like rag_engine.answer_events); everything it
yields is forwarded to the ticket. Set num_workers to match OLLAMA_NUM_PARALLEL
(benchmark.py tells you the best value for your computer).
"""

import itertools
import queue
import threading
import time
from collections import deque

WAITING, RUNNING, DONE, ERROR, CANCELLED = "waiting", "running", "done", "error", "cancelled"


class QueueClosed(Exception):
    """Raised by submit() when the queue isn't accepting new requests (e.g. host offline)."""


class QueueFull(Exception):
    """Raised by submit() when too many people are already waiting."""


class Ticket:
    _ids = itertools.count(1)

    def __init__(self, job, args, kwargs):
        self.id = next(Ticket._ids)
        self.job, self.args, self.kwargs = job, args, kwargs
        self.status = WAITING
        self.error = None
        self.created_at = time.time()
        self.started_at = None
        self.finished_at = None
        self._events = queue.Queue()

    def events(self, timeout=None):
        """Yield (kind, value) pairs until the job finishes.
        Raises the job's exception if it failed."""
        while True:
            kind, value = self._events.get(timeout=timeout)
            if kind == "_end":
                return
            if kind == "_error":
                raise value
            yield kind, value

    def get_event(self, timeout=1.0):
        """Next (kind, value), or None if nothing arrived within `timeout` seconds.
        Returns ("end", None) when the job is finished; re-raises the job's error.
        Lets a UI refresh (queue position, learning cards) while it waits."""
        try:
            kind, value = self._events.get(timeout=timeout)
        except queue.Empty:
            return None
        if kind == "_end":
            return ("end", None)
        if kind == "_error":
            raise value
        return kind, value

    @property
    def wait_seconds(self):
        end = self.started_at or time.time()
        return end - self.created_at


class RequestQueue:
    def __init__(self, num_workers=1, max_waiting=25):
        self.num_workers = num_workers
        self.max_waiting = max_waiting
        self._waiting = deque()
        self._running = set()
        self._lock = threading.Condition()
        self._open = True
        self.completed = 0
        self._recent_durations = deque(maxlen=20)
        for i in range(num_workers):
            threading.Thread(target=self._worker, name=f"rag-worker-{i+1}", daemon=True).start()

    # ---------- public API ----------

    def submit(self, job, *args, **kwargs):
        with self._lock:
            if not self._open:
                raise QueueClosed("Not accepting new questions right now.")
            if len(self._waiting) >= self.max_waiting:
                raise QueueFull("Too many people are waiting right now.")
            t = Ticket(job, args, kwargs)
            self._waiting.append(t)
            self._lock.notify()
            return t

    def position(self, ticket):
        """1 = next in line, 2 = one person ahead, ... 0 = running now or finished."""
        with self._lock:
            try:
                return self._waiting.index(ticket) + 1
            except ValueError:
                return 0

    def cancel(self, ticket):
        """Remove a ticket that hasn't started (e.g. the user closed the tab)."""
        with self._lock:
            if ticket in self._waiting:
                self._waiting.remove(ticket)
                ticket.status = CANCELLED
                ticket._events.put(("_end", None))
                return True
            return False

    def estimated_wait(self, ticket):
        """Rough seconds until this ticket starts, from recent answer times."""
        pos = self.position(ticket)
        if pos == 0:
            return 0
        avg = (sum(self._recent_durations) / len(self._recent_durations)
               if self._recent_durations else 20.0)
        return round(avg * pos / self.num_workers)

    def set_open(self, is_open):
        """Close to refuse new questions (kill switch); waiting ones still finish."""
        with self._lock:
            self._open = is_open

    @property
    def is_open(self):
        return self._open

    def snapshot(self):
        with self._lock:
            return {"waiting": len(self._waiting), "running": len(self._running),
                    "completed": self.completed, "workers": self.num_workers,
                    "open": self._open}

    # ---------- worker ----------

    def _worker(self):
        while True:
            with self._lock:
                while not self._waiting:
                    self._lock.wait()
                t = self._waiting.popleft()
                self._running.add(t)
                t.status = RUNNING
                t.started_at = time.time()
            try:
                for item in t.job(*t.args, **t.kwargs):
                    t._events.put(item)
                t.status = DONE
                t._events.put(("_end", None))
            except Exception as e:          # one failed request must not kill the worker
                t.status, t.error = ERROR, e
                t._events.put(("_error", e))
            finally:
                t.finished_at = time.time()
                with self._lock:
                    self._running.discard(t)
                    self.completed += 1
                    if t.status == DONE:
                        self._recent_durations.append(t.finished_at - t.started_at)
