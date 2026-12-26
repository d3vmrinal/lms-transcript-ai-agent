"""
test_followups.py - does the tutor remember the chat?

    python test_followups.py        # needs Ollama running, about a minute
"""
import sys

import rag_engine as eng
import ui

ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    ok = ok and bool(cond)


# 1. Questions about the chat vs questions about a lecture
for q in ["What was my 1st question about?", "No in the chat, what was my first question about??",
          "what did I ask before this?", "summarise our conversation", "what was the first thing I asked?"]:
    check(f"about the chat: {q}", eng.is_about_chat(q))
for q in ["What is the first question a founder should ask?", "explain the previous point",
          "What is my first question to customers in an interview?", "Summarise the lecture on beta"]:
    check(f"about a lecture: {q}", not eng.is_about_chat(q))

# 2. Formulas are drawn, money is left alone
check("formula", "$w_d$" in ui.fix_math(r"\( w_d \) is debt") and "$$" in ui.fix_math(r"\[ a \times b \]"))
check("money", ui.fix_math("from $5 to $10") == r"from \$5 to \$10")

check("money next to a formula", ui.fix_math(r"$100 today. \[ 100 \times 1.05 \] So $100 grows to $105")
      == "\\$100 today. \n$$\n100 \\times 1.05\n$$\n So \\$100 grows to \\$105")
check("formula already in $ signs", ui.fix_math(r"so $w_d \times 5$ here") == r"so $w_d \times 5$ here")

# 2b. Counting questions, and saying "not covered"
past = [{"question": f"q{i}", "answer": "a", "standalone": f"topic {i}"} for i in range(1, 21)]
check("7th question", eng.nth_question_reply("What was my 7th question?", past) == 'Your 7th question was: "q7"')
check("last question", '"q20"' in eng.nth_question_reply("what was my last question", past))
check("30th of 20", "only asked 20" in eng.nth_question_reply("What was my 30th question?", past))
check("'the first thing' points at question 1",
      eng._turn_referred_to("how is it different from the first thing we discussed?", past) is past[0])
check("not covered", eng.is_not_covered("Debit isn't in this transcript.\n\n" + eng.NOT_FOUND))
check("a real answer still counts", not eng.is_not_covered("x" * 400 + eng.NOT_FOUND))
check("SEO in Corporate Finance", "seasoned equity" in eng.spell_out("What is an SEO?", (), ["Corporate Finance"]))
check("SEO in marketing", "search engine" in eng.spell_out("What is SEO?", (), ["Digital Marketing Strategy"]))

CF_SCOPE = ("Corporate Finance", None, ["Corporate Finance"])
check("debit is never mentioned", eng.never_mentioned("What does debit mean?", *CF_SCOPE))
for q in ["What is WACC?", "what is diversifcation", "What is beta?", "Why do companies buy back shares?"]:
    check(f"covered: {q}", not eng.never_mentioned(q, *CF_SCOPE))

T4, T6, T7 = (eng.available_courses(f"Term {n}") for n in (4, 6, 7))
for q, course, courses, covered in [
    ("What is WACC?", "Critical Thinking", T7, False),
    ("What is WACC?", None, T7, True),
    ("What are the components of SEO?", None, T6, False),
    ("What are the components of SEO?", None, T4, True),
    ("What is SEO?", None, T7, True),
    ("What is GDP?", "Principles of Macroeconomics", [], True),
]:
    check(f"{'covered' if covered else 'not covered'}: {q} in {course or 'all of ' + courses[-1]}'s term",
          eng.never_mentioned(q, course, None, courses) != covered)
r = eng.retrieve("What is SEO?", None, None, T7)
check("SEO across Term 7 finds the finance lecture", "SEOs" in r[1], r[1])

for q, want in [("Give me Swot analysis", "Explain Swot analysis"), ("can you tell me about beta", "Explain beta"),
                ("give me an example of that", None), ("tell me why it matters", None), ("What is beta?", None)]:
    check(f"plain question: {q}", eng.plain_question(q) == (want or q), eng.plain_question(q))
check("its own 'not found' replies are hidden from it",
      eng._history_text([{"question": "q", "answer": eng.NOT_FOUND}]) == "")

# 2c. "Give me SWOT analysis" said "not found" on 26 Dec, after an earlier "not found"
s4 = eng.Session()
s4.history = [{"question": "What is WACC?", "answer": eng.NOT_FOUND, "standalone": "What is WACC?", "lecture_id": None}]
for q in ("Give me Swot analysis", "Give me PESTEL analysis"):
    words = "".join(v for k, v in eng.answer_events(s4, q, T4) if k == "token")
    check(f"answers: {q}", words and not eng.is_not_covered(words), words[:60])

# 2d. "What is apple pie and when do people have them?" was answered with WACC on 26 Dec
s5 = eng.Session(course="Corporate Finance")
s5.history = [{"question": "What is WACC?", "answer": "WACC is the average cost of capital.",
               "standalone": "What is WACC?", "lecture_id": None}]
for q in ("what is apple pie and when do people have them?", "Who won the IPL?", "What is the capital of France?"):
    check(f"random question is not covered: {q}", eng.prepare(s5, q, ["Corporate Finance"]) is None)
for q, want in [("What is beta and why does it matter?", False), ("What is IRR then? And how are they different?", True)]:
    check(f"{'needs' if want else 'does not need'} the chat: {q}", eng.leans_on_chat(q) == want)

# 3. The chat that went wrong on 26 Dec
CF = "Corporate Finance"
s = eng.Session(course=CF)


def ask(q):
    prepared, words = None, []
    for kind, val in eng.answer_events(s, q, [CF]):
        if kind == "retrieval":
            prepared = val
        elif kind == "token":
            words.append(val)
    return prepared, "".join(words)


p, a = ask("What was my first question?")
check("empty chat says so", a == eng.NOTHING_ASKED_YET)
p, a = ask("What is WACC and when do we use it??")
check("WACC reaches a cost of capital lecture", "Cost of Capital" in p.sources[0]["lecture"], p.sources[0]["lecture"])
p, a = ask("What is IRR then?? and how re they different??")
check("'they' becomes IRR and WACC", "WACC" in p.question and "IRR" in p.question, p.question)
check("answer compares with WACC", "WACC" in a)
p, a = ask("What was my 1st question about?")
check("remembers the first question", "WACC" in a and "IRR" not in a, a[:120])

print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
sys.exit(0 if ok else 1)
