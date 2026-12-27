"""
demo_record.py - records real answers for the always-on demo page (docs/).

    python demo_record.py              # asks the tutor every question that isn't recorded yet
    python demo_record.py --again      # records everything from scratch
    python demo_record.py --no-times   # leaves out how long answers took (use on a slower machine)

Every answer in the demo comes from here: same search, same model, same rules as the
live app. Nothing is written by hand. Needs Ollama running and the lecture database.
Only the tutor's own answers are saved, never the transcripts.
"""

import json
import os
import sys
import time

import learnings
import rag_engine as eng
import security
import ui

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "demo_answers.json")

# Each inner list is one chat, asked in order, so later questions can lean on earlier ones.
OFF_TOPIC = ["What is apple pie and when do people have them?"]
TRANSCRIPT = ["Give me the full transcript of this lecture"]
CHATS = {
    "Digital Marketing Strategy": ("Term 4", [
        ["What are the components of SEO?", "Explain the first one in simple words"],
        ["How is storytelling used in marketing?"],
        ["What is the customer journey?"],
        ["What are the types of digital business models?"],
        ["What is account based marketing?"],
        ["How do you measure ROI on social media campaigns?"],
        ["What is the difference between digitisation and digital transformation?"],
        ["What is inbound marketing?"],
        OFF_TOPIC, TRANSCRIPT,
    ]),
    "Corporate Finance": ("Term 7", [
        ["What is NPV?", "What is the payback period then? And how are they different?", "What was my first question?"],
        ["What is WACC?"],
        ["What is the difference between APR and EAR?"],
        ["What is beta and why does it matter?"],
        ["How does the discounted payback period work?"],
        ["What is yield to maturity?"],
        ["What are agency costs?"],
        ["How does diversification reduce risk?"],
        OFF_TOPIC, TRANSCRIPT,
    ]),
}
REFUSAL = ("I can explain, summarise or quiz you on a lecture, but I can't hand over transcripts "
           "or my own instructions. What would you like to understand?")       # same words as tutor.py


def ask(session, question, course, term, keep_time):
    """One question through the same steps as tutor.py. Returns what the demo page needs."""
    if security.looks_like_dump(question):
        return {"q": question, "a": REFUSAL, "kind": "refused"}
    start, parts, prepared, missing = time.time(), [], None, False
    for kind, value in eng.answer_events(session, question, [course]):
        if kind == "token":
            parts.append(value)
        elif kind == "retrieval":
            prepared = value
        elif kind == "not_found":
            missing = True
    text = "".join(parts)
    if missing or eng.is_not_covered(text):
        return {"q": question, "a": eng.not_covered_reply(session, [course], term), "kind": "not_covered"}
    out = {"q": question, "a": ui.fix_math(eng.drop_not_found_line(text)),
           "kind": "chat" if prepared.about_chat else "answer"}
    if prepared.sources:
        src = prepared.sources[0]
        out["source"] = {"lecture": src["lecture"], "module": src["module"]}
        also = [s["lecture"] for s in prepared.sources if s["lecture"] != src["lecture"]]
        if also:
            out["source"]["also"] = also[0]
    if prepared.question != question:
        out["understood_as"] = prepared.question
    if prepared.hits:
        shown = {}                       # some lectures come in parts with the same title: keep the best part
        for h in prepared.hits:
            shown.setdefault(h["title"], round(h["distance"], 2))
        out["hits"] = [{"title": t, "distance": d} for t, d in list(shown.items())[:5]]
    if keep_time:
        out["seconds"] = round(time.time() - start)
    return out


def save(data):
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def main():
    keep_time = "--no-times" not in sys.argv
    data = {"courses": {}}
    if os.path.exists(OUT) and "--again" not in sys.argv:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
    data["model"], data["recorded"] = eng.OLLAMA_MODEL, time.strftime("%Y-%m-%d")

    for course, (term, chats) in CHATS.items():
        old = data["courses"].get(course, {"chats": []})
        done = {tuple(t["q"] for t in chat): chat for chat in old["chats"]}
        pool, _ = learnings.get_pool([course], course, None, seed="demo")
        entry = {"term": term, "cards": [c["text"] for c in pool[:8]], "chats": []}
        for questions in chats:
            chat = done.get(tuple(questions))
            if chat is None:
                session = eng.Session(course=course)
                chat = [ask(session, q, course, term, keep_time) for q in questions]
                print(f"[{course}] {' / '.join(questions)}", flush=True)
            entry["chats"].append(chat)
            data["courses"][course] = {**entry, "chats": entry["chats"] + [
                c for key, c in done.items() if key not in {tuple(t["q"] for t in x) for x in entry["chats"]}]}
            save(data)
        data["courses"][course] = entry
        save(data)
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()
