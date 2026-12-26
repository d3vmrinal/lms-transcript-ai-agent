"""
test_retrieval.py - does each question reach the right lecture?

    python test_retrieval.py        # no Ollama needed

Add a line whenever the tutor picks a wrong lecture, so it stays fixed.
Each entry: course, question, text that must appear in the chosen lecture's title.
"""
import re
import sys

CASES = [
    ("Digital Marketing Strategy", "What are the components of SEO?", "Components of SEO"),
    ("Digital Marketing Strategy", "What metrics are used to measure SEO performance?", "Performance Metrics"),
    ("Digital Marketing Strategy", "What is inbound marketing?", "Inbound Marketing|Introduction to Module 4|Module Overview"),
    ("Digital Marketing Strategy", "How is storytelling used in marketing?", "Storytelling"),
    ("Corporate Finance", "How do you calculate NPV?", "NPV|Net Present Value"),
    ("Corporate Finance", "What are the pitfalls of IRR?", "Pitfalls of IRR"),
    ("Corporate Finance", "What are the pitfalls of IRR? Keep it short.", "Pitfalls of IRR"),
    ("Corporate Finance", "What is beta?", "Beta"),
    ("Corporate Finance", "What is yield to maturity?", "Yield to Maturity"),
    ("Corporate Finance", "What are the types of mergers and acquisitions?", "Types of M&A|Overview of Mergers"),
    ("Corporate Finance", "How does the discounted payback period work?", "Discounted Payback"),
    ("Critical Thinking", "What is confirmation bias?", "Obstacles|Confirmation|Bias"),
    ("Critical Thinking", "What is devil's advocacy?", "Devil"),
    ("Critical Thinking", "How does framing influence interpretation?", "Framing"),
    ("Supply Chain & Logistics Management", "What is the newsvendor model?", "Newsvendor"),
    ("Supply Chain & Logistics Management", "How do you deseasonalise demand?", "Seasonal"),
    ("Supply Chain & Logistics Management", "What are the drivers of supply chain performance?", "Drivers of Supply Chain"),
    ("Supply Chain & Logistics Management", "What are the obstacles to coordination in a supply chain?", "Coordination"),
    ("Principles of Macroeconomics", "What is the money multiplier?", "Money Multiplier"),
    ("Principles of Macroeconomics", "What is inflation targeting?", "Inflation:? Targeting"),
    ("Principles of Macroeconomics", "What is a circular flow?", "Circular Flow"),
    ("New-Age Business Models", "How do platform business models work?", "Platform"),
    ("Business Statistics for Entrepreneurs", "What is a confidence interval?", "Confidence Interval"),
    ("Startup Dilemmas Founding or Joining", "How ready am I to found a startup?", "Ready to Found|Found"),
    ("Behavioural Economics", "What is anchoring?", "Anchoring"),
]

if __name__ == "__main__":
    import rag_engine as eng
    eng.warm_up()
    good = 0
    for course, q, want in CASES:
        r = eng.retrieve(q, course, None, [course])
        ok = bool(r and re.search(want, r[1], re.I))
        good += ok
        if not ok:
            print(f"MISS {q}\n     got: {r[1] if r else None}\n     want: {want}")
    print(f"\n{good}/{len(CASES)} questions reach the right lecture")
    sys.exit(0 if good >= len(CASES) - 2 else 1)
