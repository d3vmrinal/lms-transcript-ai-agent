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

@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding-top: 2.8rem; }
  h1 { font-size: 1.9rem !important; }
}
</style>
"""

FOOTER = ("Answers come from a small AI model and can be wrong, so check important points against the "
          "lecture. Independent student project, not an official IIM Bangalore tool.")


def apply_style():
    st.html(CSS)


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
