"""
test_engine.py - checks the engine without typing anything.

  python test_engine.py            retrieval + session tests (no LLM needed)
  python test_engine.py --llm      also runs real answers through Ollama
"""
import sys
import time
import rag_engine as eng

eng.warm_up()
term4 = eng.get_courses("Term 4")
ok = True


def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    ok = ok and cond


# 1. Term input variants
for raw in ["4", "term 4", "Term 4", "four", "fourth", " TERM 4 "]:
    check(f"normalize_term({raw!r})", eng.normalize_term(raw) == "Term 4")
check("normalize_term('banana') is None", eng.normalize_term("banana") is None)

# 2. Modules load per course
mods = eng.get_modules("Digital Marketing Strategy")
check("DMS has 8 modules", len(mods) == 8, f"{len(mods)}")

# 3. Retrieval finds the SEO lecture
r = eng.retrieve("What are the components of SEO?", "Digital Marketing Strategy", None, term4)
check("SEO question -> 4.6 Components of SEO", r is not None and "SEO" in r[1], r[1] if r else "")

# 4. Module filter is respected
r = eng.retrieve("What is SEO?", "Digital Marketing Strategy",
                 "Module 4: Digital Inbound Marketing", term4)
check("module filter respected", r is not None and all(
    s["module"] == "Module 4: Digital Inbound Marketing" for s in r[3]))

# 5. Two sessions don't interfere
a, b = eng.Session(), eng.Session()
a.set_scope("Digital Marketing Strategy", None)
b.set_scope("Operations Management", None)
pa = eng.prepare(a, "What are the components of SEO?", term4)
pb = eng.prepare(b, "What is a bottleneck in operations?", term4)
check("sessions get different lectures", a.lecture_id != b.lecture_id,
      f"{a.lecture_id} | {b.lecture_id}")
check("session A context untouched by B", a.context == pa.context and a.context != b.context)

# 6. Changing scope resets memory
a.history.append({"question": "q", "answer": "x"})
a.set_scope("Operations Management", None)
check("scope change clears history + lecture", a.history == [] and a.context == "")

# 7. Long lectures are trimmed to fit, short ones aren't
short, t1 = eng.fit_context("x" * 1000, "q", "")
long_, t2 = eng.fit_context("x" * 200000, "q", "")
check("fit_context keeps short lecture", not t1 and len(short) == 1000)
check("fit_context trims huge lecture", t2 and len(long_) < 200000)

if "--llm" in sys.argv:
    s = eng.Session()
    s.set_scope("Digital Marketing Strategy", "Module 4: Digital Inbound Marketing")
    t0 = time.time()
    events = list(eng.answer_events(s, "What are the components of SEO?", term4))
    kinds = [k for k, _ in events]
    answer = "".join(v for k, v in events if k == "token")
    stats = dict(events)["stats"]
    check("answer_events order", kinds[0] == "retrieval" and kinds[-1] == "stats")
    check("answer is non-empty", len(answer) > 50, f"{len(answer)} chars, {round(time.time()-t0,1)}s")
    check("full prompt fits window (no silent cut)",
          stats["prompt_tokens"] is not None and stats["prompt_tokens"] < eng.NUM_CTX,
          f"{stats['prompt_tokens']} prompt tokens")
    check("history saved", len(s.history) == 1)
    print("\n--- answer preview ---\n" + answer[:400])

print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
sys.exit(0 if ok else 1)
