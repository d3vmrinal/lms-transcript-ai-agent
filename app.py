"""
app.py - the web app's pages.   Run it through server.py:  streamlit run server.py

Two pages:
  /        the tutor (tutor.py)
  /admin   kill switch + stats (admin.py), password-protected, not shown in the menu
"""

import streamlit as st

st.set_page_config(page_title="LMS AI Tutor", page_icon="🎓", layout="wide")

pages = [
    st.Page("tutor.py", title="LMS AI Tutor", icon="🎓", default=True),
    st.Page("admin.py", title="Admin", icon="🛠️", url_path="admin"),
]
st.navigation(pages, position="hidden").run()
