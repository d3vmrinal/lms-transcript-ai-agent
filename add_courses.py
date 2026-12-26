"""
add_courses.py - index courses that are in cleaned_output/ but not in the tutor yet.

    python add_courses.py            # chunk + embed every missing course
    python add_courses.py --list     # just show what's missing
    python add_courses.py --redo New_Product_Development   # one course again
    python chroma_db.py              # then rebuild the database (~1 min)

Unlike st_chunk_pipeline.py + embedder.py (which redo everything), this only
touches new courses. It also skips lectures whose text is an exact duplicate
(4.2 and 4.2.1 often are) and keeps lecture ids unique.
"""

import argparse
import hashlib
import json
import os
import re
from datetime import datetime
from uuid import uuid4

SRC, CHUNKS, EMB = "cleaned_output", "st_chunked_output", "embeddings"
CHUNK_SIZE, OVERLAP, MIN_TAIL = 1000, 150, 250
MODEL = "BAAI/bge-base-en-v1.5"


def chunk(text):
    """~1000-word chunks on sentence ends, 150 words of overlap."""
    cur, n, out = [], 0, []
    for s in re.split(r"(?<=[.!?])\s+", text):
        w = s.split()
        while w:
            if n + len(w) <= CHUNK_SIZE:
                cur += w; n += len(w); w = []
            elif n > OVERLAP:
                out.append(cur); cur = cur[-OVERLAP:]; n = len(cur)
            else:                                   # one giant "sentence": split it
                take = CHUNK_SIZE - n
                cur += w[:take]; n += take; w = w[take:]
    if cur:
        if out and len(cur) < MIN_TAIL:
            out[-1] += cur[OVERLAP:]                # merge a tiny tail, minus the overlap
        else:
            out.append(cur)
    return [" ".join(c) for c in out]


def missing():
    done = set(os.listdir(EMB)) if os.path.isdir(EMB) else set()
    return sorted(d for d in os.listdir(SRC)
                  if os.path.isdir(os.path.join(SRC, d)) and d not in done)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--redo", metavar="FOLDER", help="index one course folder again")
    args = ap.parse_args()
    todo = [args.redo] if args.redo else missing()
    print("Not indexed yet:", ", ".join(todo) or "nothing, you're up to date")
    if args.list or not todo:
        return

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL)

    for folder in todo:
        seen, ids, lectures, total = set(), set(), 0, 0
        for root, _, files in os.walk(os.path.join(SRC, folder)):
            # longest names first, so the more specific sub-lecture wins over its parent
            for f in sorted(files, key=lambda x: (-len(x), x)):
                if not f.endswith(".json"):
                    continue
                with open(os.path.join(root, f), encoding="utf-8") as fh:
                    d = json.load(fh)
                text = (d.get("cleaned_content") or "").strip()
                digest = hashlib.md5(text.encode()).hexdigest()
                if not text or digest in seen:
                    continue
                seen.add(digest)

                lid = d.get("lecture_id") or f[:-5]
                if lid in ids:
                    lid = f"{lid}__{digest[:6]}"
                ids.add(lid)

                parts = chunk(text)
                vecs = model.encode(parts, normalize_embeddings=True)
                title = d.get("sublecture") or d.get("lecture") or lid
                title = re.sub(r",? ?(Incomplete|Completed) unit$", "", title)
                rows = [{
                    "chunk_id": str(uuid4()), "chunk_index": i + 1, "total_chunks": len(parts),
                    "chunk_word_count": len(p.split()), "chunk_char_count": len(p),
                    "chunk_strategy": "sentence_aware_fixed", "chunk_size_limit": CHUNK_SIZE,
                    "overlap": OVERLAP, "course_name": d["course"], "module_name": d["module"],
                    "lecture_title": title, "lecture_id": lid, "source_type": d.get("type", ""),
                    "generated_at": datetime.now().isoformat(), "chunk_text": p,
                } for i, p in enumerate(parts)]
                rel = os.path.relpath(root, SRC)
                for base, extra in ((CHUNKS, None), (EMB, vecs)):
                    os.makedirs(os.path.join(base, rel), exist_ok=True)
                    out = rows if extra is None else [
                        {**r, "embedding_model": MODEL, "embedding_dimension": len(v),
                         "embedding": v.tolist()} for r, v in zip(rows, extra)]
                    with open(os.path.join(base, rel, f), "w", encoding="utf-8") as fh:
                        json.dump({"lecture_title": title, "lecture_id": lid,
                                   "total_chunks": len(out), "chunks": out},
                                  fh, indent=2, ensure_ascii=False)
                lectures += 1; total += len(rows)
        print(f"✅ {folder}: {lectures} lectures, {total} chunks", flush=True)
    print("\nNow run: python chroma_db.py")


if __name__ == "__main__":
    main()
