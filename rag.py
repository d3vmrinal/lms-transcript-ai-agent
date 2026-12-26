"""
rag.py - terminal version of the tutor.

All the real work happens in rag_engine.py; this file only handles the menus
and printing. Run:  python rag.py
"""

import time
import rag_engine as eng


def choose_scope():
    terms = eng.get_term_mapping()

    while True:
        print("\nTerms:", ", ".join(terms.keys()))
        raw = input("Select Term (mandatory, or /bye to quit): ").strip()
        if raw.lower() == "/bye":
            return None
        term = eng.normalize_term(raw)
        if term:
            break
        print("Invalid term.")

    courses = eng.get_courses(term)

    print("\nCourses:")
    for i, c in enumerate(courses, 1):
        print(f"  {i}. {c}")
    print(f"  0. All courses in {term}")

    choice = input("Select course number: ").strip()
    course = None
    if choice.isdigit() and 1 <= int(choice) <= len(courses):
        course = courses[int(choice) - 1]

    module = None
    if course:
        modules = eng.get_modules(course)
        print("\nModules:")
        for i, m in enumerate(modules, 1):
            print(f"  {i}. {m}")
        print("  0. All modules")
        choice = input("Select module number: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(modules):
            module = modules[int(choice) - 1]

    return term, courses, course, module


def main():
    print("\n🧠 Loading models...")
    eng.warm_up()
    print("✅ RAG Ready")

    while True:
        scope = choose_scope()
        if scope is None:
            print("\n👋 Goodbye")
            return
        term, courses, course, module = scope

        session = eng.Session()
        session.set_scope(course, module)

        while True:
            question = input(
                "\nAsk a question (/bye to quit, /new to change term/course/module): "
            ).strip()

            if not question:
                continue
            if question.lower() == "/bye":
                print("\n👋 Goodbye")
                return
            if question.lower() == "/new":
                break

            start = time.time()
            prepared = eng.prepare(session, question, courses)

            if prepared is None:
                print("\n❌ No matching content found for this scope. Try broadening it.\n")
                continue

            if prepared.used_cache:
                print("\n🧠 Using Cached Lecture")
            else:
                print("\nTop Retrieval Results:\n")
                for i, h in enumerate(prepared.hits, 1):
                    print(f"{i}. {h['title']} | {h['lecture_id']} | Distance: {h['distance']}")
                print(f"\n📚 Best Lecture: {session.lecture_id}")

            print("🤖 Generating answer...\n")
            print("=" * 70)
            print("📚 ANSWER")
            print("=" * 70 + "\n")

            stats = {}
            first_token_at = None
            for token in eng.stream_answer(session, question, prepared, stats):
                if first_token_at is None:
                    first_token_at = time.time()
                print(token, end="", flush=True)
            print("\n")

            elapsed = round(time.time() - start, 2)

            print("=" * 70)
            print("📖 SOURCES")
            print("=" * 70)
            for i, s in enumerate(prepared.sources, 1):
                print(f"\n{i}. {s['lecture']}")
                print("   Lecture ID:", s["lecture_id"])
                print("   Chunk:", s["chunk"])

            print("\n" + "=" * 70)
            print("📊 RAG ANALYTICS")
            print("=" * 70)
            print("Question:", question)
            print("Lecture Chunks Used:", len(prepared.sources))
            print("Model:", eng.OLLAMA_MODEL)
            print("Embedding Model:", eng.MODEL_NAME)
            print("Context Size:", len(prepared.context), "chars")
            print("Prompt Tokens:", stats.get("prompt_tokens"), f"(window {eng.NUM_CTX})")
            if stats.get("trimmed"):
                print("⚠️ Lecture was longer than the context window and was trimmed")
            if first_token_at:
                print("First Words After:", f"{round(first_token_at - start, 2)}s")
            print("Response Time:", f"{elapsed}s")


if __name__ == "__main__":
    main()
