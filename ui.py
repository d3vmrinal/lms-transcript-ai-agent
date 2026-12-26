"""
ui.py - the look of the app: colours, spacing and small shared pieces.

Accent colour #B01116 is the red in IIMB's own logo; the side panel is a darker
shade of it. Base colours and fonts are in .streamlit/config.toml. No IIMB logo
is used, because this is an independent student project.
"""

import re

import streamlit as st

CSS = """
<style>
:root { --accent:#B01116; --panel:#7A0F14; --ink:#2B2523; --soft:#7A706A; --line:#E3DCD3; --card:#F1EDE7; }

/* page frame */
.stApp { border-top: 4px solid var(--accent); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"] { max-width: 820px; padding-top: 3.2rem; padding-bottom: 2rem; }
[data-testid="stBottomBlockContainer"] { max-width: 820px; padding-bottom: 1.4rem; }
h1 { font-weight: 600 !important; letter-spacing: -0.01em; }

/* side panel */
[data-testid="stSidebar"] { border-right: 0; }
[data-testid="stSidebarHeader"] { height: 2.6rem; padding-bottom: 0; }
[data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 { color: #fff; font-weight: 600; }
[data-testid="stSidebar"] h2 { font-size: 1.45rem; padding: 0 0 .7rem; }
[data-testid="stSidebar"] h3 { font-size: 1.02rem; padding: .4rem 0 .5rem; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * { color: #F3DADB !important; opacity: 1; }
[data-testid="stSidebarCollapseButton"] * { color: #fff !important; }

/* the padded card holding term / course / module */
.st-key-scope_card { background: var(--card); border-radius: 14px; padding: 1rem 1rem 1.1rem; }
.st-key-scope_card label p { color: var(--ink); font-size: .84rem; font-weight: 600; }
.st-key-new_chat button { background: transparent; border: 1px solid rgba(255,255,255,.45); color: #fff; }
.st-key-new_chat button:hover { background: rgba(255,255,255,.12); border-color: #fff; color: #fff; }

/* deadlines */
.st-key-deadlines { gap: .5rem; }
.st-key-deadlines [data-testid="stMarkdownContainer"] p { color: #fff; font-size: .88rem; line-height: 1.4; }
.st-key-deadlines [data-testid="stMarkdown"] { background: rgba(255,255,255,.09); border-radius: 10px; padding: .55rem .75rem; }

/* chat */
[data-testid="stChatMessage"] { padding: .9rem 1rem; gap: .9rem; background: transparent; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: var(--card); border-radius: 14px; }
[data-testid="stChatMessageAvatarUser"] { background: #4A413D; color: #fff; }
[data-testid="stChatMessageAvatarAssistant"] { background: var(--accent); color: #fff; }
[data-testid="stChatInput"] > div { border-radius: 14px; }

/* "did you know" card and its button */
[class*="st-key-tip"] { border-left: 3px solid var(--accent); background: var(--card); border-radius: 0 10px 10px 0; padding: .55rem .9rem; }
[class*="st-key-tip"] p { font-size: .86rem; line-height: 1.45; }
[class*="st-key-know"] button { min-height: 0; padding: .2rem .75rem; border-radius: 999px; }
[class*="st-key-know"] button p { font-size: .82rem; }

/* starter questions */
[class*="st-key-start_"] button { justify-content: flex-start; text-align: left; min-height: 3.4rem; background: #fff; border-radius: 12px; }
[class*="st-key-start_"] button > div { justify-content: flex-start; width: 100%; }
[class*="st-key-start_"] button:hover { border-color: var(--accent); color: var(--accent); }

/* "Finding the right lecture..." breathes while the tutor works */
.st-key-live_answer [data-testid="stCaptionContainer"] p { animation: working 1.6s ease-in-out infinite; }
@keyframes working { 50% { opacity: .4; } }
@media (prefers-reduced-motion: reduce) { .st-key-live_answer [data-testid="stCaptionContainer"] p { animation: none; } }

/* ---------- phones only ---------- */
@media (max-width: 640px) {
  /* iPhones zoom the page when a text box has letters smaller than 16px */
  input, textarea, select { font-size: 16px !important; }

  /* the app fills exactly the space above the keyboard (measured by PHONE_JS) */
  .stApp { position: fixed; top: var(--seen-top, 0px); bottom: auto; height: var(--seen-height, 100dvh); }
  [data-testid="stAppViewContainer"], [data-testid="stAppViewContainer"] > div:has(> .stMain),
  .stMain { height: 100% !important; min-height: 0 !important; max-height: 100%; }

  /* the small arrow becomes a bar that is always visible */
  [data-testid="stHeader"]:has([data-testid="stExpandSidebarButton"]) {
    height: 46px; min-height: 46px; background: #FBF9F6; border-bottom: 1px solid var(--line); }
  [data-testid="stHeader"]:has([data-testid="stExpandSidebarButton"]) div { width: 100%; }
  [data-testid="stToolbar"] { padding: 0 .4rem; height: 46px; }
  [data-testid="stExpandSidebarButton"] { width: 100%; height: 44px; display: flex; align-items: center;
    justify-content: flex-start; gap: .45rem; padding: 0 .5rem; }
  [data-testid="stExpandSidebarButton"] * { color: var(--accent) !important; }
  [data-testid="stExpandSidebarButton"]::after { content: "Tap here to select courses"; color: var(--accent);
    font-size: .95rem; font-weight: 600; white-space: nowrap; }

  [data-testid="stMainBlockContainer"] { padding: 4rem 1rem 1rem; }
  [data-testid="stBottomBlockContainer"] { padding: .4rem 1rem .8rem; }
  [data-testid="stChatMessage"] { padding: .8rem .7rem; gap: .7rem; overflow-wrap: anywhere; }
  h1 { font-size: 1.9rem !important; }

  /* room under the newest question, so it can move to the top while its answer appears below it */
  .st-key-live_answer,
  .stApp:not(:has(.st-key-live_answer)) .st-key-last_answer { min-height: calc(var(--seen-height, 100dvh) - 270px); }
}
</style>
"""

FOOTER = ("Answers come from a small AI model and can be wrong, so check important points against the "
          "lecture. Independent student project, not an official IIM Bangalore tool.")


# When the keyboard opens, a phone doesn't tell the page that it has less room, so the chat ends up
# out of view. This measures what is really visible and hands it to the CSS above. It also moves
# the chat to a question that was just sent. It never touches the keyboard.
PHONE_JS = """
<script>
(() => {
  if (window.tutorPhone) return;
  window.tutorPhone = true;
  const seen = window.visualViewport, root = document.documentElement.style;
  const chat = () => document.querySelector('[data-testid="stAppScrollToBottomContainer"]');
  const phone = () => window.innerWidth <= 640;
  const toEnd = () => { const c = chat(); if (c) c.scrollTop = c.scrollHeight; };

  function fit() {
    if (!seen || !phone() || seen.scale > 1.05) return;      // leave pinch-zoom alone
    const c = chat();
    const atEnd = c && c.scrollHeight - c.scrollTop - c.clientHeight < 60;
    root.setProperty('--seen-height', seen.height + 'px');
    root.setProperty('--seen-top', seen.offsetTop + 'px');
    if (atEnd) requestAnimationFrame(toEnd);
  }
  if (seen) { seen.addEventListener('resize', fit); seen.addEventListener('scroll', fit); fit(); }

  let asked = 0;
  new MutationObserver(() => {
    const n = document.querySelectorAll('[data-testid="stChatMessageAvatarUser"]').length;
    if (n > asked && phone()) [0, 120, 350, 700].forEach(ms => setTimeout(toEnd, ms));
    asked = n;
  }).observe(document.body, { childList: true, subtree: true });
})();
</script>
"""


def apply_style():
    st.html(CSS)


def fit_phone():
    st.html(PHONE_JS, unsafe_allow_javascript=True)


def on_phone():
    return bool(re.search(r"iPhone|Android.*Mobile", st.context.headers.get("User-Agent", "")))


_MATH = re.compile(
    r"\\\[(?P<block>.+?)\\\]"                                                # \\[ ... \\]
    r"|\\\((?P<inline>.+?)\\\)"                                              # \\( ... \\)
    r"|(?P<ready>\$\$.+?\$\$|\$(?:(?!\\[\[\]()])[^$\n])*\\[a-zA-Z](?:(?!\\[\[\]()])[^$\n])*\$)",   # already $...$
    re.S)


def _escape_money(text):
    """'$100' -> '\\$100', so two amounts in one line aren't read as a formula."""
    return re.sub(r"(?<!\\)\$(?=\d)", r"\\$", text)


def fix_math(text):
    """The model writes formulas as \\[ ... \\] and \\( ... \\); Streamlit only draws $$ ... $$ and $ ... $.
    Dollar amounts outside the formulas are escaped."""
    out, at = [], 0
    for m in _MATH.finditer(text):
        out.append(_escape_money(text[at:m.start()]))
        if m["block"]:
            out.append(f"\n$$\n{_escape_money(m['block'].strip())}\n$$\n")
        elif m["inline"]:
            out.append(f"${_escape_money(m['inline'].strip())}$")
        else:
            out.append(m["ready"])
        at = m.end()
    return "".join(out) + _escape_money(text[at:])


def tip_line(card):
    return f"💡 **Did you know?** {card['text']}"


def know_button(cards, key):
    """Small button that reopens the cards shown while the user was waiting."""
    with st.container(key=f"know_{key}"):
        with st.popover("💡 Did you know?"):
            for i, c in enumerate(reversed(cards)):        # the one being read comes first
                if i:
                    st.divider()
                st.markdown(c["text"])
                st.caption(c["lecture_title"])
