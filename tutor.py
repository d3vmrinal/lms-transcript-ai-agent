"""
tutor.py - the page students use.

Flow:  password -> chat, with a short notice to agree to -> pick term/course/module -> ask questions.
Every question goes through the shared queue; while a user waits they see their
place in line and a short "did you know" card. The card stays put while the answer
is written, and afterwards a small button under the answer reopens it.

Per-user state lives in st.session_state (one per browser tab):
  session      rag_engine.Session (conversation memory)
  messages     chat history shown on screen
  active       the question currently being answered (survives page reruns)
  visitor_id   random id for this tab, set when they tap "I agree"
"""

import re
import time
import uuid

import streamlit as st

import control
import deadlines
import learnings
import rag_engine as eng
import security
import storage
import ui
from app_state import get_queue, load_engine, password_gate, visitor_ip
from request_queue import WAITING, QueueClosed, QueueFull

URGENCY_ICON = {"overdue": "🔴", "today": "🔴", "soon": "🟠", "this_week": "🟡", "later": "⚪"}
TITLE = "LMS AI Tutor"

ui.apply_style()

# ------------------------------------------------------------------
# 1. Gates: kill switch, password, notice
# ------------------------------------------------------------------

state = control.get_state()
queue = get_queue()
queue.set_open(state["online"])

if not state["online"]:
    st.title(TITLE)
    st.warning("**The tutor is offline right now.**\n\n" +
               (state["message"] or "It'll be back soon. Please check again later."))
    st.stop()

if not st.session_state.get("app_ok"):
    intro = st.empty()
    with intro.container():
        st.title(TITLE)
        st.markdown("Ask about your IIMB DBE lectures and get answers drawn from the actual "
                    "transcripts, with the source lecture named.")
if not password_gate("APP_PASSWORD", "app_ok", "Class password", allow_if_unset=True):
    st.caption(ui.FOOTER)
    st.stop()

load_engine()
ui.fit_phone()

# The real button is always red. A grey copy lies on top of it, counts (3) (2) (1) (0) and then
# disappears, so the button turns red the moment it can be tapped.
AGREE_AFTER_S = 3.5
AGREE_WAIT = f"""
<style>
[data-testid="stDialog"]:has(.st-key-agree) {{ align-items: center; }}
[data-testid="stDialog"]:has(.st-key-agree) > div {{ max-width: min(400px, calc(100vw - 32px)); }}
[data-testid="stDialog"]:has(.st-key-agree) h2 {{ display: none; }}
[data-testid="stDialog"]:has(.st-key-agree) section > div {{ padding: 24px; }}
.st-key-agree {{ position: relative; }}
.st-key-agree button {{ height: 48px; background: #B01116 !important; border: 2px solid #7A0F14 !important; }}
.st-key-agree button, .st-key-agree button p {{ color: #fff !important; font-size: 1rem; font-weight: 600; }}
.st-key-agree button:hover {{ background: #980E13 !important; }}
.st-key-agree [data-testid="stElementContainer"]:has(.agree-wait) {{ position: absolute; inset: 0; height: 48px; pointer-events: none; }}
.agree-wait {{ position: absolute; inset: 0; box-sizing: border-box; display: flex; align-items: center; justify-content: center;
  background: #7D736D; border: 2px solid #4A413D; border-radius: 10px; color: #fff; font-size: 1rem; font-weight: 600;
  cursor: not-allowed; pointer-events: auto; animation: agree-gone 0s {AGREE_AFTER_S}s forwards; }}
.agree-count {{ display: inline-block; height: 1.5em; line-height: 1.5em; width: 1ch; overflow: hidden; text-align: center; }}
.agree-count i {{ display: block; font-style: normal; animation: agree-count 4s steps(4) forwards; }}
@keyframes agree-gone {{ to {{ visibility: hidden; }} }}
@keyframes agree-count {{ to {{ transform: translateY(-6em); }} }}
</style>
<div class="agree-wait" aria-hidden="true"><span style="white-space:pre">I agree (</span><span
 class="agree-count"><i>3<br>2<br>1<br>0</i></span>)</div>
"""


@st.dialog("Before you start", dismissible=False)
def notice():
    st.markdown("There's no login. Your chat stays in this tab and is gone when you close it, and your "
                "questions aren't saved. We only keep anonymous usage stats.")
    shown = st.session_state.setdefault("notice_at", time.time())
    with st.container(key="agree"):
        agreed = st.button("I agree", type="primary", width="stretch")
        st.html(AGREE_WAIT)
    if agreed and time.time() - shown >= AGREE_AFTER_S - 0.5:       # the page's clock can run slightly ahead
        too_many = security.forms_per_ip.hit(visitor_ip())          # still let them in, just don't count them
        st.session_state.visitor_id = uuid.uuid4().hex[:12] if too_many else storage.save_visitor("", "", "", "")
        st.rerun()


if "visitor_id" not in st.session_state:
    notice()

# ------------------------------------------------------------------
# 2. Per-user state
# ------------------------------------------------------------------

ss = st.session_state
ss.setdefault("session", eng.Session())
ss.setdefault("messages", [])
ss.setdefault("scope", None)
ss.setdefault("active", None)
ss.setdefault("tab_id", uuid.uuid4().hex)
busy = ss.active is not None

# ------------------------------------------------------------------
# 3. Side panel: scope picker, new chat, deadlines
# ------------------------------------------------------------------

with st.sidebar:
    st.header(TITLE)
    with st.container(key="scope_card"):
        term = st.selectbox("Term", eng.available_terms(), key="term", disabled=busy)
        courses = eng.available_courses(term)
        course_opts = [f"All courses in {term}"] + courses
        course_pick = st.selectbox("Course", course_opts, key=f"course_{term}", disabled=busy)
        course = None if course_pick == course_opts[0] else course_pick
        module = None
        if course:
            mod_opts = ["All modules"] + eng.get_modules(course)
            mod_pick = st.selectbox("Module", mod_opts, key=f"module_{course}", disabled=busy)
            module = None if mod_pick == "All modules" else mod_pick
    st.caption("Pick a module for the most precise answers.")

    if st.button("New chat", key="new_chat", icon=":material/add:", width="stretch", disabled=busy):
        ss.scope = None          # forces a reset below

    snap = queue.snapshot()
    if snap["waiting"]:
        st.caption(f"{snap['waiting']} waiting in line right now")

    try:
        items = deadlines.upcoming(within_days=45)
        if items:
            st.subheader("Upcoming deadlines")
            with st.container(key="deadlines"):
                for d in items:
                    st.markdown(f"{URGENCY_ICON[d['urgency']]} **{d['course']}**  \n"
                                f"{d['title']} · {d['label']}  \n{d['countdown']}")
            st.caption("All times IST")
    except Exception as e:
        print(f"[deadlines] {e!r}", flush=True)

# Apply a scope change (never while an answer is being generated for this session)
scope = (term, course, module)
if scope != ss.scope and not busy:
    ss.session = eng.Session(course=course, module=module)
    ss.messages = []
    ss.scope = scope

# ------------------------------------------------------------------
# 4. Chat
# ------------------------------------------------------------------


def starter_questions():
    """Three ready-made questions built from real lecture titles in this scope."""
    titles = eng.lecture_titles(course, module, tuple(courses))
    step = max(1, len(titles) // 3)
    return [f"Explain the key ideas in {t}" for t in titles[::step][:3]]


starter = None
start_area = st.empty()
if not ss.messages and not busy:
    with start_area.container():
        st.title("What do you want to understand?")
        st.caption(" › ".join(x for x in scope if x))
        for i, q in enumerate(starter_questions()):
            if st.button(q, key=f"start_{i}", width="stretch"):
                starter = q
else:
    st.caption(" › ".join(x for x in scope if x))

for i, m in enumerate(ss.messages):
    newest = i == len(ss.messages) - 1 and m["role"] == "assistant"
    with st.container(key="last_answer" if newest else f"msg_{i}"), st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m.get("meta"):
            st.caption(m["meta"])
        if m.get("cards"):
            ui.know_button(m["cards"], i)


def drive(active):
    """Show the queue and learning cards while waiting, then stream the answer.
    Safe to call again after a page rerun: it picks up where it left off."""
    ticket = active["ticket"]
    parts = active.setdefault("parts", [])
    seen = active.setdefault("cards", [])
    pool, every = learnings.get_pool(courses, course, module, seed=ss.visitor_id)

    with st.container(key="live_answer"), st.chat_message("assistant"):
        status, body, tip = st.empty(), st.empty(), st.empty()

        def paint_tip(c):
            active["paints"] = active.get("paints", 0) + 1      # keys must be unique per run
            with tip.container(key=f"tip_{active['paints']}"):
                st.markdown(ui.tip_line(c))

        if parts:
            body.markdown(ui.fix_math("".join(parts)) + " ▌")
        if seen:
            paint_tip(seen[-1])
        last_paint = 0.0
        try:
            while True:
                elapsed = time.time() - active["t0"]
                if ticket.status == WAITING:
                    eta = queue.estimated_wait(ticket)
                    status.info(f"You're **#{queue.position(ticket)}** in line, about {eta}s to go")
                elif "prepared" not in active:
                    status.caption("Finding the right lecture...")
                if not parts:                       # the card freezes once the answer starts
                    c = learnings.card_at(pool, elapsed, every)
                    if c and (not seen or seen[-1]["text"] != c["text"]):
                        seen[:] = [x for x in seen if x["text"] != c["text"]] + [c]
                        paint_tip(c)

                try:
                    ev = ticket.get_event(timeout=0.5)
                except Exception as e:          # the job failed (e.g. Ollama not running)
                    active["error"] = e
                    print(f"[answer] {e!r}", flush=True)
                    break
                if ev is None:
                    continue
                kind, val = ev
                if kind == "end":
                    break
                if kind == "retrieval":
                    active["prepared"] = val
                    status.caption("Looking back at our chat..." if val.about_chat
                                   else "Continuing with the same lecture..." if val.used_cache
                                   else f"Reading {val.sources[0]['lecture']}...")
                elif kind == "token":
                    if not parts:
                        active["first_s"] = time.time() - active["t0"]
                    parts.append(val)
                    if time.time() - last_paint > 0.08:      # repaint ~12x/second
                        body.markdown(ui.fix_math("".join(parts)) + " ▌")
                        last_paint = time.time()
                elif kind == "stats":
                    active["stats"] = val
                elif kind == "not_found":
                    active["not_found"] = True
        except BaseException:
            # Page rerun or tab closed. If still waiting, give up the place in line;
            # if already running, keep `active` so the next rerun resumes it.
            if ticket.status == WAITING:
                queue.cancel(ticket)
                ss.active = None
            raise

        status.empty()
        total = time.time() - active["t0"]
        prepared = active.get("prepared")
        meta = None
        if "error" in active:
            text = "The tutor's AI engine isn't responding right now. Please try again in a minute."
            outcome = "error"
        elif active.get("not_found"):
            text = eng.not_covered_reply(ss.session, courses, term)
            outcome = "not_found"
        else:
            text, outcome = "".join(parts), "ok"
            if eng.is_not_covered(text):
                text, outcome = eng.not_covered_reply(ss.session, courses, term), "not_found"
                prepared.sources = []           # nothing was answered, so there's no source to name
            else:
                text = ui.fix_math(eng.drop_not_found_line(text))
            src = prepared.sources[0] if prepared and prepared.sources else None
            bits = []
            if src:
                bits.append(f"Source: **{src['lecture']}**, {src['module']}, {src['course']}")
                also = {s["lecture"] for s in prepared.sources} - {src["lecture"]}
                if also:
                    bits.append(f"also **{also.pop()}**")
            bits.append(f"{total:.0f}s")
            if (active.get("stats") or {}).get("trimmed"):
                bits.append("long lecture, partly read")
            meta = " · ".join(bits)
        body.markdown(text)

    ss.messages.append({"role": "assistant", "content": text, "meta": meta, "cards": list(seen)})
    stats = active.get("stats") or {}
    storage.log_question(
        ss.visitor_id, term, course, module,
        lecture_id=ss.session.lecture_id, used_cache=getattr(prepared, "used_cache", None),
        queue_wait_s=ticket.wait_seconds, first_words_s=active.get("first_s"), total_s=total,
        prompt_tokens=stats.get("prompt_tokens"), status=outcome, question_text=active["question"],
    )
    ss.active = None


def refuse(text):
    ss.messages.append({"role": "assistant", "content": text})
    st.rerun()


# Resume an answer that was interrupted by a page rerun
if ss.active is not None:
    drive(ss.active)
    st.rerun()

typed = st.chat_input("Ask about your lectures..." if course else
                      "Select a term and course for better answers" if ui.on_phone() else
                      "Select a term and course on the left for better answers", disabled=busy,
                      max_chars=security.MAX_QUESTION_CHARS)
with st.bottom:
    st.caption("Answers can be wrong, so check the lecture. Student project, not an official IIM Bangalore tool.",
               text_alignment="center")
question = re.sub(r"\s+", " ", typed or starter or "").strip()[:security.MAX_QUESTION_CHARS]
if question and "visitor_id" in ss:
    start_area.empty()
    ss.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    if security.looks_like_dump(question):
        refuse("I can explain, summarise or quiz you on a lecture, but I can't hand over transcripts "
               "or my own instructions. What would you like to understand?")
    wait = security.questions_per_tab.hit(ss.tab_id) or security.questions_per_ip.hit(visitor_ip())
    if wait:
        refuse(f"You're asking faster than one laptop can answer. Try again in about {wait // 60 + 1} min.")
    try:
        ticket = queue.submit(eng.answer_events, ss.session, question, courses)
    except QueueClosed:
        refuse("The tutor just went offline. Please try again later.")
    except QueueFull:
        refuse("The line is full right now. Please try again in a few minutes.")
    ss.active = {"ticket": ticket, "question": question, "t0": time.time()}
    drive(ss.active)
    st.rerun()
