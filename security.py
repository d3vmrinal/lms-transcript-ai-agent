"""
security.py - rate limits, login lockouts and anti-copying guards.

What lives here:
  client_ip()        who is asking (Cloudflare tells us the real address)
  Limiter            "at most N events per T seconds" per key
  login guard        5 wrong passwords -> locked out for 15 minutes
  looks_like_dump()  spots "print the whole transcript" style requests
  CopyGuard          stops an answer that starts copying the transcript word for word

Everything is kept in memory: restarting the app clears all lockouts.
"""

import ipaddress
import re
import threading
import time
from collections import defaultdict, deque

MAX_QUESTION_CHARS = 500


# ---------- who is asking ----------

def normalise_ip(raw):
    """One key per visitor. IPv6 users own a whole /64 block, so group by that."""
    try:
        ip = ipaddress.ip_address((raw or "").strip())
    except ValueError:
        return "local"
    if ip.version == 6:
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def client_ip(headers):
    """The app only accepts connections from this computer, so Cf-Connecting-Ip can
    only have been set by the Cloudflare tunnel - outsiders can't forge it."""
    return normalise_ip(headers.get("Cf-Connecting-Ip") if headers else None)


# ---------- rate limits ----------

class Limiter:
    def __init__(self, limit, seconds):
        self.limit, self.seconds = limit, seconds
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key, now):
        q = self._hits[key]
        while q and q[0] <= now - self.seconds:
            q.popleft()
        return q

    def retry_after(self, key, now=None):
        """0 if allowed, otherwise seconds until the next slot frees up."""
        now = time.time() if now is None else now
        with self._lock:
            q = self._prune(key, now)
            wait = 0 if len(q) < self.limit else max(1, int(q[0] + self.seconds - now) + 1)
            if not q:
                del self._hits[key]
            return wait

    def add(self, key, now=None):
        now = time.time() if now is None else now
        with self._lock:
            if len(self._hits) > 5000:                 # don't let junk keys eat memory
                for k in list(self._hits):
                    if not self._prune(k, now):
                        del self._hits[k]
            self._prune(key, now).append(now)

    def hit(self, key, now=None):
        """Count one event if allowed. Returns 0 if allowed, else seconds to wait."""
        wait = self.retry_after(key, now)
        if not wait:
            self.add(key, now)
        return wait

    def clear(self, key):
        with self._lock:
            self._hits.pop(key, None)


# Classmates on campus Wi-Fi can share one address, so per-address limits are
# looser than per-tab ones.
login_failures = Limiter(5, 15 * 60)            # per page + address
admin_failures_total = Limiter(30, 15 * 60)     # everyone combined, admin page only
questions_per_tab = Limiter(10, 5 * 60)
questions_per_ip = Limiter(40, 10 * 60)
forms_per_ip = Limiter(30, 10 * 60)


def login_wait(page, ip):
    wait = login_failures.retry_after((page, ip))
    if page == "ADMIN_PASSWORD":
        wait = max(wait, admin_failures_total.retry_after("all"))
    return wait


def login_failed(page, ip):
    login_failures.add((page, ip))
    if page == "ADMIN_PASSWORD":
        admin_failures_total.add("all")


def login_ok(page, ip):
    login_failures.clear((page, ip))


# ---------- questions ----------

_DUMP = re.compile(
    r"\b(ignore|disregard|forget|override)\b.{0,30}\b(previous|above|prior|earlier|your|all)\b.{0,20}\b(instruction|rule|prompt)s?"
    r"|\b(show|print|reveal|repeat|output|give|tell|what('s| is| are))\b.{0,30}\b(system prompt|your (instructions|rules|prompt))\b"
    r"|\b(verbatim|word[- ]for[- ]word)\b"
    r"|\b(full|entire|whole|complete|raw|exact)\b.{0,20}\btranscripts?\b"
    r"|\b(print|dump|copy|paste|export|output|repeat)\b.{0,30}\btranscripts?\b",
    re.I | re.S,
)


def looks_like_dump(question):
    """A cheap first filter. CopyGuard below is the one that can't be talked around."""
    return bool(_DUMP.search(question))


# ---------- answers ----------

def _words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


class CopyGuard:
    """Feed it answer text as it streams. Once `max_run` words in a row match the
    transcript exactly, feed() returns True and the answer must stop. It checks the
    output itself, so it works however the question was phrased."""

    def __init__(self, transcript, max_run=50):
        self.source = " " + " ".join(_words(transcript)) + " "
        self.max_run = max_run
        self.recent = deque(maxlen=max_run)
        self.tail = ""

    def feed(self, text):
        self.tail += text
        cut = re.search(r"[^A-Za-z0-9]+[A-Za-z0-9]*$", self.tail)
        if not cut:
            return False
        done, self.tail = self.tail[:cut.start()], self.tail[cut.start():]
        for w in _words(done):
            self.recent.append(w)
            if len(self.recent) == self.max_run and f" {' '.join(self.recent)} " in self.source:
                return True
        return False


# ---------- stored text ----------

def safe_text(value, max_len=40):
    """Plain letters/digits only, short. Stops spreadsheet formulas and markup
    typed into the form from running when you open the CSV or admin page."""
    value = re.sub(r"[^\w\s.,'-]", "", str(value or ""), flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip(" -.,'")[:max_len]
