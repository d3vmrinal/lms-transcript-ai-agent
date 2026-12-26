"""
admin.py - your control panel, at <your-url>/admin. Works on a phone.

Needs ADMIN_PASSWORD to be set when you start the app (start.sh asks for it).
  - Go offline / online (the kill switch)
  - See the queue and usage numbers
  - Download the form responses as CSV
"""

import os

import streamlit as st

import control
import security
import storage
import ui
from app_state import ADMIN_SESSION_SECONDS, get_queue, password_gate

ui.apply_style()
st.title("Admin")

if not password_gate("ADMIN_PASSWORD", "admin_ok", "Admin password", allow_if_unset=False,
                     max_age=ADMIN_SESSION_SECONDS):
    st.stop()

state = control.get_state()
queue = get_queue()

if state["online"]:
    st.success("🟢 **The tutor is ONLINE**")
else:
    st.error("🔴 **The tutor is OFFLINE**" + (f"  \nMessage: {state['message']}" if state["message"] else ""))
if state["changed_at"]:
    st.caption(f"Last changed {state['changed_at']}")

msg = st.text_input("Message shown while offline", value=state["message"] or
                    "The tutor is taking a break. Back soon!")
c1, c2 = st.columns(2)
if c1.button("🔴 Go offline", width="stretch", disabled=not state["online"]):
    control.set_state(False, msg)
    queue.set_open(False)
    st.rerun()
if c2.button("🟢 Go online", width="stretch", type="primary", disabled=state["online"]):
    control.set_state(True, "")
    queue.set_open(True)
    st.rerun()
st.caption("Going offline stops new questions immediately. Anyone already in line still gets their answer.")

st.divider()
st.subheader("Right now")
snap = queue.snapshot()
a, b, c = st.columns(3)
a.metric("Being answered", snap["running"])
b.metric("Waiting", snap["waiting"])
c.metric("Answered since start", snap["completed"])

st.subheader("All time")
s = storage.summary()
a, b, c = st.columns(3)
a.metric("Visitors", s["visitors"])
b.metric("Questions", s["questions"])
c.metric("Today", s["questions_today"])
a, b = st.columns(2)
a.metric("Avg answer time", f"{s['avg_answer_s'] or 0:.0f}s")
b.metric("Avg wait in line", f"{s['avg_wait_s'] or 0:.0f}s")
if s["top_courses"]:
    st.markdown("**Most asked courses:** " + ", ".join(f"{c} ({n})" for c, n in s["top_courses"]))
if s["top_cities"]:
    st.markdown("**Top cities:** " + ", ".join(f"{security.safe_text(c) or '—'} ({n})" for c, n in s["top_cities"]))

paths = storage.export_csv()
for p in paths:
    with open(p, "rb") as fh:
        st.download_button(f"⬇️ Download {os.path.basename(p)}", fh.read(),
                           file_name=os.path.basename(p), mime="text/csv",
                           width="stretch")

a, b = st.columns(2)
if a.button("Refresh", width="stretch"):
    st.rerun()
if b.button("Log out", width="stretch"):
    del st.session_state["admin_ok"]
    st.rerun()
