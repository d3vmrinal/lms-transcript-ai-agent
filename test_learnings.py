"""test_learnings.py - checks learnings.json and the rotation logic."""
import learnings as L

ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    ok = ok and cond

cov = L.coverage()
print("Modules with cards:", cov)
check("at least one module generated", len(cov) >= 1)

DMS, M4 = "Digital Marketing Strategy", "Module 4: Digital Inbound Marketing"
pool, every = L.get_pool(["Digital Marketing Strategy", "Operations Management"], DMS, M4)
check("module scope -> its own cards, 18s", len(pool) >= 10 and every == 18
      and all(c["module"] == M4 for c in pool), f"{len(pool)} cards, {every}s")
check("cards are 2-3 lines (18-85 words)", all(18 <= len(c["text"].split()) <= 85 for c in pool))
check("no card talks about 'the lecture'", not any(c["text"].lower().startswith(("the lecture", "the speaker")) for c in pool))
made = L._load()["modules"][f"{DMS} || {M4}"]["learnings"]
check("generated cards: one per lecture", len({c["lecture_id"] for c in made}) == len(made))

pool_c, every_c = L.get_pool(["Digital Marketing Strategy"], DMS, None, seed=1)
check("course scope -> 22s", every_c == 22 and len(pool_c) >= 10)
pool_t, every_t = L.get_pool(["Operations Management"], "Operations Management", None)
check("scope with no cards falls back, still shows something", len(pool_t) > 0, f"{every_t}s")

for course in sorted({c["course"] for c in L._load().get("picked", [])}):
    p, _ = L.get_pool([course], course, None, seed="a")
    check(f"{course}: own card first, no repeats",
          p[0]["course"] == course and len(p) >= L.MIN_POOL and len({c["text"] for c in p}) == len(p))
a, b = (L.get_pool(["Corporate Finance"], None, None, seed=s)[0] for s in ("a", "b"))
check("each visitor gets their own order, and it stays put",
      a != b and a == L.get_pool(["Corporate Finance"], None, None, seed="a")[0])

seq = [L.card_at(pool, s, every)["text"] for s in (0, 17, 18, 36, len(pool) * every)]
check("rotation changes every 18s and wraps", seq[0] == seq[1] and seq[1] != seq[2] and seq[4] == seq[0])
check("empty pool -> None", L.card_at([], 5, 18) is None)

print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
