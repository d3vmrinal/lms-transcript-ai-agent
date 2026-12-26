"""
app_state.py - things shared by every user and every page of the app.

st.cache_resource makes each of these exist ONCE per running server, so all
browser tabs share one queue and one loaded engine.
"""

import hmac
import os
import time

import streamlit as st

import control
import rag_engine as eng
import security
from request_queue import RequestQueue

NUM_WORKERS = int(os.getenv("NUM_WORKERS", "1"))   # set from benchmark.py's recommendation


@st.cache_resource
def get_queue():
    q = RequestQueue(num_workers=NUM_WORKERS)
    q.set_open(control.is_online())
    return q


@st.cache_resource(show_spinner="Starting the tutor (first load takes ~10 seconds)...")
def load_engine():
    eng.warm_up()
    eng.available_terms()        # pre-load the course list
    return True


ADMIN_SESSION_SECONDS = 30 * 60


def visitor_ip():
    return security.client_ip(st.context.headers)


def password_gate(env_var, state_key, label, allow_if_unset, max_age=None):
    """Show a password box until the right password is entered.
    Returns True when the user may continue.

    - 5 wrong tries from one address -> locked for 15 minutes (new tabs don't help)
    - max_age: ask again after this many seconds
    - on a public link a missing password always means "closed", never "open"
    """
    secret = os.getenv(env_var, "")
    if not secret:
        if allow_if_unset and os.getenv("PUBLIC_MODE") != "1":
            return True
        st.error("This page isn't available.")
        print(f"[security] {env_var} is not set in .env, so its page is closed", flush=True)
        return False

    since = st.session_state.get(state_key)
    if since and (max_age is None or time.time() - since < max_age):
        return True

    ip = visitor_ip()
    with st.form(f"{state_key}_form"):
        pw = st.text_input(label, type="password", max_chars=128)
        if st.form_submit_button("Enter", type="primary", width="stretch"):
            wait = security.login_wait(env_var, ip)
            if wait:
                st.error(f"Too many wrong tries. Try again in {wait // 60 + 1} min.")
            elif hmac.compare_digest(pw.encode(), secret.encode()):
                security.login_ok(env_var, ip)
                st.session_state[state_key] = time.time()
                st.rerun()
            else:
                security.login_failed(env_var, ip)
                print(f"[security] wrong {env_var} from {ip}", flush=True)
                st.error("Wrong password.")
    return False
