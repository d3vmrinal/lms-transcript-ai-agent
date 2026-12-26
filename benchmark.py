"""
benchmark.py - how many people can your computer answer at the same time?

For each parallel level (default 1, 2, 3) this starts its OWN Ollama server on
port 11435 with OLLAMA_NUM_PARALLEL set, fires that many real questions at once,
and measures how long each person waits. Your normal Ollama app is not changed.

    python benchmark.py                 # levels 1 2 3
    python benchmark.py --levels 1 2 4  # custom levels

Tip: quit the Ollama app first (menu bar on Mac, system tray on Windows), so two copies of the model
aren't competing for memory. Takes ~5-10 minutes. Results -> benchmark_results.json
"""

import argparse
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request

PORT = 11435
HOST = f"http://127.0.0.1:{PORT}"


def find_ollama(explicit):
    for p in [explicit, shutil.which("ollama"), "/usr/local/bin/ollama",
              "/opt/homebrew/bin/ollama",
              "/Applications/Ollama.app/Contents/Resources/ollama"]:
        if p and os.path.exists(p):
            return p
    raise SystemExit("Couldn't find the ollama command. Is Ollama installed?")


def start_server(binary, parallel):
    env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{PORT}",
           "OLLAMA_NUM_PARALLEL": str(parallel), "OLLAMA_MAX_LOADED_MODELS": "1"}
    proc = subprocess.Popen([binary, "serve"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(HOST + "/api/version", timeout=1)
            return proc
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise SystemExit("Benchmark Ollama server didn't start.")


def loaded_model_gb():
    try:
        data = json.load(urllib.request.urlopen(HOST + "/api/ps", timeout=3))
        return round(sum(m.get("size", 0) for m in data.get("models", [])) / 1e9, 2)
    except Exception:
        return None


def one_request(client, model, prompt, num_ctx, out):
    t0 = time.time()
    first = None
    for chunk in client.chat(model=model, messages=[{"role": "user", "content": prompt}],
                             options={"num_ctx": num_ctx}, stream=True, keep_alive="5m"):
        if first is None and chunk["message"]["content"]:
            first = time.time()
        if chunk.get("done"):
            out.append({"first_words_s": round((first or time.time()) - t0, 1),
                        "total_s": round(time.time() - t0, 1),
                        "prompt_tokens": chunk.get("prompt_eval_count"),
                        "answer_tokens": chunk.get("eval_count")})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--ollama-bin", default=None)
    args = ap.parse_args()

    os.environ["OLLAMA_HOST"] = HOST          # engine + client talk to the benchmark server
    import ollama
    import rag_engine as eng

    binary = find_ollama(args.ollama_bin)
    print(f"Model: {eng.OLLAMA_MODEL} | context window: {eng.NUM_CTX} tokens\n")

    # Real prompts built by the engine (same as the app sends)
    eng.warm_up()
    courses = eng.get_courses("Term 4")
    questions = [("Digital Marketing Strategy", "What are the components of SEO?"),
                 ("Operations Management", "What is a bottleneck?"),
                 ("Introduction to Strategic Management", "What is competitive strategy?"),
                 ("People, Work and Organisations", "What makes teams effective?")]
    prompts = []
    for course, q in questions:
        s = eng.Session(); s.set_scope(course, None)
        r = eng.retrieve(q, course, None, courses)
        ctx, _ = eng.fit_context(r[2], q, "")
        prompts.append(eng.build_prompt(q, ctx, []))

    # A long lecture for the context check (~27k chars, ~6.7k tokens)
    _, col, _ = eng._resources()
    lec = col.get(where={"lecture_id": "OPERATIONS_MANAGEMENT__3_4_2"})
    long_ctx = "\n\n".join(d for d, _ in sorted(zip(lec["documents"], lec["metadatas"]),
                                                 key=lambda x: x[1]["chunk_index"]))
    long_prompt = eng.build_prompt("Summarise this lecture.", long_ctx, [])

    client = ollama.Client(host=HOST)
    results = {"model": eng.OLLAMA_MODEL, "num_ctx": eng.NUM_CTX, "levels": {}}

    # Context check: does the server's default window cut the lecture off?
    proc = start_server(binary, 1)
    try:
        client.chat(model=eng.OLLAMA_MODEL, messages=[{"role": "user", "content": "hi"}],
                    options={"num_ctx": eng.NUM_CTX, "num_predict": 1})   # load model
        d = client.chat(model=eng.OLLAMA_MODEL, messages=[{"role": "user", "content": long_prompt}],
                        options={"num_predict": 1})
        f = client.chat(model=eng.OLLAMA_MODEL, messages=[{"role": "user", "content": long_prompt}],
                        options={"num_ctx": eng.NUM_CTX, "num_predict": 1})
        results["context_check"] = {"default_window_tokens_seen": d["prompt_eval_count"],
                                    "full_prompt_tokens": f["prompt_eval_count"]}
        print(f"Context check: default settings saw {d['prompt_eval_count']} of "
              f"{f['prompt_eval_count']} prompt tokens "
              f"({'CUT OFF - the fix matters' if d['prompt_eval_count'] < f['prompt_eval_count'] else 'no cut'})\n")
    finally:
        proc.terminate(); proc.wait()

    print(f"{'parallel':>8} | {'avg first words':>15} | {'avg answer time':>15} | "
          f"{'slowest':>8} | {'answers/min':>11} | {'memory':>7}")
    print("-" * 80)

    for level in args.levels:
        proc = start_server(binary, level)
        try:
            client.chat(model=eng.OLLAMA_MODEL, messages=[{"role": "user", "content": "hi"}],
                        options={"num_ctx": eng.NUM_CTX, "num_predict": 1})   # warm-up load
            out = []
            t0 = time.time()
            threads = [threading.Thread(target=one_request,
                                        args=(client, eng.OLLAMA_MODEL,
                                              prompts[i % len(prompts)], eng.NUM_CTX, out))
                       for i in range(level)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            wall = time.time() - t0
            mem = loaded_model_gb()
        finally:
            proc.terminate(); proc.wait()

        avg_first = sum(r["first_words_s"] for r in out) / len(out)
        avg_total = sum(r["total_s"] for r in out) / len(out)
        per_min = round(level / wall * 60, 1)
        results["levels"][level] = {"requests": out, "wall_s": round(wall, 1),
                                    "answers_per_min": per_min, "memory_gb": mem}
        print(f"{level:>8} | {avg_first:>14.1f}s | {avg_total:>14.1f}s | "
              f"{max(r['total_s'] for r in out):>7.1f}s | {per_min:>11} | {mem or '?':>6}G")

    # Recommendation: most answers/min, as long as each person's answer time
    # doesn't get worse than ~2x the one-at-a-time speed.
    lv = results["levels"]
    base = sum(r["total_s"] for r in lv[min(lv)]["requests"]) / len(lv[min(lv)]["requests"])
    ok = [l for l in lv if max(r["total_s"] for r in lv[l]["requests"]) <= 2 * base]
    best = max(ok, key=lambda l: lv[l]["answers_per_min"])
    results["recommended_workers"] = best
    print(f"\nRecommended: num_workers={best} and OLLAMA_NUM_PARALLEL={best}")

    with open("benchmark_results.json", "w") as fh:
        json.dump(results, fh, indent=2)
    print("Saved benchmark_results.json - send me the table above.")


if __name__ == "__main__":
    main()
