# LMS AI Tutor

An AI tutor for IIM Bangalore DBE students. It scrapes lecture transcripts from
the LMS, turns them into a searchable knowledge base, and answers questions with
a **local** language model, naming the lecture each answer comes from.
No paid AI APIs: everything runs on one ordinary laptop, Windows or Mac.

An independent student project, not an official IIMB product. Lecture content is not in
this repo.

**Scale:** 1,098 lectures · 2,115 chunks · 17 courses · 84 modules

---

## How it works

```text
IIMB LMS
  │  lms_bot.py            Playwright scraper (JS pages, iframes, nested lectures)
  ▼
output/                    raw lecture JSON
  │  clean_pipeline.py     filter + normalise transcripts
  │  module_tree.py        hierarchy + audit reports
  │  st_chunk_pipeline.py  ~1000-word sentence-aware chunks, 150-word overlap
  │  embedder.py           BAAI/bge-base-en-v1.5 embeddings (768-D)
  │  chroma_db.py          index into ChromaDB (~/LMS_VectorDB)
  ▼
rag_engine.py              question → best lecture → full lecture as context
  │                        → qwen2.5:3b via Ollama (streamed answer)
  ▼
request_queue.py           shared first-in-first-out queue, N workers
  ▼
server.py                  front door: blocks bots, rate limits, security headers
  ▼
app.py (Streamlit)         password → notice → scope picker → chat, queue position,
                           "did you know" cards, deadline tracker, /admin kill switch
  ▼
start.bat / start.sh       Ollama + app + Cloudflare tunnel = public link
```

### Retrieval in one paragraph
The question (prefixed for BGE) is embedded and matched against chunks inside the
chosen Term → Course → Module scope. Each lecture is scored by its closest chunk plus
how well its title matches the question, and the winner is loaded **whole**, in order:
answering from one complete lecture worked far better than stitching fragments
from different lectures.

### Memory in one paragraph
Small models lose the thread, so the chat is handled before the search. A question about
the chat itself ("what was my 7th question?") is answered from the chat, not the lectures.
A follow-up ("how are they different?") is first rewritten into a full question ("how is
IRR different from WACC?"), and if it ties two topics together the model gets both lectures.
Each answer sees the last 5 turns, so a long chat never outgrows the context window. If a
topic's words never occur in the chosen lectures, the tutor says so instead of guessing.

---

## Demo (always on, no setup)

`docs/` is a small website for GitHub Pages with two parts. Nothing on it runs a model, so it's free and never sleeps.

- **Ask (RAG):** real answers recorded from this tutor, with a "How it found this" view of the lectures it compared.
  `demo_record.py` asks the questions; no answer is edited by hand.
- **Concepts (OKF):** 118 short, linked concept notes from 4 courses in Google's
  [Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/tree/main/okf). RAG finds the right
  lecture; the notes show how ideas from different lectures connect. The files are in `okf/`, one folder per module.
  They were drafted with AI help in new words, and the live tutor doesn't use them yet.

Try it on your computer: `python3 -m http.server 8080 --directory docs` (Windows: `py` instead of `python3`), then open
http://localhost:8080.

| Command | What it does |
|---|---|
| `python demo_record.py` | records missing answers (needs Ollama and the lecture database) |
| `python okf_check.py` | checks the notes' format and links |
| `python demo_okf_build.py` | packs the notes for the website; run it after changing one |
| `python test_demo.py` | checks the website's data, and that nothing is copied from a lecture |

---

## Setup

You need [Python 3.14](https://www.python.org/downloads/) and [Ollama](https://ollama.com).
Lecture data isn't included: scrape your own (see *Re-scrape* below) or copy an existing
`embeddings/` folder into the project.

**Windows** (PowerShell, inside the project folder)

```powershell
py -3.14 -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
ollama pull qwen2.5:3b
venv\Scripts\python chroma_db.py       # builds the LMS_VectorDB folder in your user folder
copy .env.example .env                 # then set the two passwords in it
```

**Mac / Linux**

```bash
python3.14 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
ollama pull qwen2.5:3b
python chroma_db.py                    # builds ~/LMS_VectorDB
cp .env.example .env                   # then set the two passwords in it
```

## Running it

| Windows | Mac / Linux | What it does |
|---|---|---|
| `.\start.bat --local` | `./start.sh --local` | Web app on this computer only: http://localhost:8501 |
| `.\start.bat` | `./start.sh` | Web app + public link (prints the URL and the `/admin` URL) |

With the virtual environment active (`venv\Scripts\activate` or `source venv/bin/activate`):

| Command | What it does |
|---|---|
| `python rag.py` | Terminal version of the tutor |
| `python control.py off "Back at 9pm"` / `on` | Kill switch from the terminal |
| `python storage.py` / `--export` | Usage summary / export visits and stats to CSV |
| `python deadlines.py` | Show upcoming deadlines |

### Going public
The start script uses a **Cloudflare quick tunnel**: free, no account, works behind
home Wi-Fi. The trade-off is a new random `*.trycloudflare.com` link every time you
start, and no uptime guarantee. For a permanent link you need a free Cloudflare
account + a domain ("named tunnel").

While public:
- keep the laptop **plugged in** with the lid open; the start script stops it from sleeping
- long busy stretches heat a laptop up and slow it down, more so without a fan
- keep `APP_PASSWORD` set: the content is IIMB course material, meant for classmates

### Kill switch from your phone
Open `<public link>/admin`, enter `ADMIN_PASSWORD`, tap **Go offline**. New
questions stop immediately; anyone already in line still gets their answer;
visitors see your offline message. Tap **Go online** to reopen. The state is saved
in `data/control.json`, so it survives restarts.

---

## Maintaining it

| Task | How |
|---|---|
| Deadlines changed (Instincts, every Thursday) | Edit `deadlines.json`: one-off `due`, weekly `repeat` + `next`, or `"status": "done"` |
| Index courses that are in `cleaned_output/` but not in the app | `python add_courses.py`, then `python chroma_db.py` |
| Learning cards for more modules | `python generate_learnings.py --course "Digital Marketing Strategy"` (or `--all`). Resumable; review `learnings.json` after |
| Answer more people at once | `python benchmark.py` (quit the Ollama app first), then set `NUM_WORKERS` in `.env` |
| New term's courses | Add them to `term_mapping.json`; courses without data are hidden automatically |
| Re-scrape / re-index | `lms_bot.py` → `clean_pipeline.py` → `st_chunk_pipeline.py` → `embedder.py` → `chroma_db.py` |

### Settings (environment variables / `.env`)
`APP_PASSWORD`, `ADMIN_PASSWORD`, `NUM_WORKERS` (default 1), `OLLAMA_MODEL`
(default `qwen2.5:3b`), `NUM_CTX` (default 16384), `CHROMA_PATH`
(default `~/LMS_VectorDB`), `STORE_QUESTION_TEXT` (default off).

---

## Tests

| Command | Checks | Needs Ollama |
|---|---|---|
| `python test_engine.py` | term parsing, retrieval, scope filters, session isolation, context fitting | no |
| `python test_engine.py --llm` | + a real streamed answer that fits the context window | yes |
| `python test_retrieval.py` | 25 questions reach the right lecture | no |
| `python test_followups.py` | chat memory, follow-ups, "not covered" replies, formulas | yes |
| `python test_queue.py` | order, positions, 2 workers, cancel, errors, 20 simultaneous users | no |
| `python test_queue.py --llm` | 5 real questions queued at once | yes |
| `python test_learnings.py` | card pool, rotation timing, fallbacks | no |
| `python test_deadlines.py` | sorting, weekly roll-over, urgency | no |
| `python test_security.py` (`--url http://localhost:8501` to attack a running app) | lockouts, prompt tricks, transcript copying, bots, private files | no |
| `python test_app.py` | the whole web app clicked through: notice, scope, chat, follow-up, logging, password, kill switch, admin | yes |

---

## Security

| Threat | Defence |
|---|---|
| Guessing a password | 5 wrong tries per address = 15-minute lock; admin also locks after 30 wrong tries in total. Admin logs out after 30 minutes |
| Weak or missing password | The start script refuses to open a public link; the app also stays closed |
| Changing a password | Not possible from the web. Passwords exist only in `.env` on the host computer |
| Scrapers and AI crawlers | The page source holds no content; lectures are only used after the password. Known bots get a 403, plus robots.txt and no-index headers |
| Tricking the AI into dumping lectures | Obvious requests are refused, and `CopyGuard` stops any answer that copies about 50 words in a row |
| Flooding | 10 questions per 5 min per tab, 40 per 10 min per address, at most 25 people in line |
| Leaking code or files | Errors are hidden from visitors; no project file is served |

**What this can't stop:** someone who has the class password can still read answers and paste
them elsewhere, and a slow, patient bot can pretend to be a normal browser. Change
`APP_PASSWORD` if it spreads. Locked yourself out? Restart the app.

---

## Privacy

- No login. Chats live only in the browser tab and are never saved.
- Saved locally in `data/app.db` (never uploaded anywhere): when each visitor
  started and per-question stats (scope, lecture used, timings). Question text is **not** stored unless `STORE_QUESTION_TEXT=1`.
- Scraped course content, the DB, `.env` and `data/` are gitignored.

---

## Files

**Pipeline:** `lms_bot.py`, `clean_pipeline.py`, `module_tree.py`,
`st_chunk_pipeline.py` (`sm_chunk_pipeline.py` = older alternative), `embedder.py`,
`chroma_db.py`, `nbl_pdf.py` (NotebookLM PDFs)

**Tutor:** `rag_engine.py` (engine), `rag.py` (terminal app), `request_queue.py`

**Web app:** `app.py` (router), `tutor.py` (student page), `admin.py` (kill switch +
stats), `app_state.py` (shared queue/engine/passwords), `ui.py` (look and colours),
`server.py` + `security.py` (defences), `.streamlit/config.toml`

**Features:** `learnings.py` + `generate_learnings.py` + `learnings.json`,
`deadlines.py` + `deadlines.json`, `storage.py`, `control.py`

**Ops:** `start.bat` + `start.ps1` (Windows), `start.sh` (Mac/Linux), `.env.example`, `benchmark.py`, `term_mapping.json`

### Suggested reading order (to learn the codebase)
1. `rag_engine.py`: `retrieve()` then `prepare()` then `stream_answer()`: the core idea
2. `rag.py`: how a UI drives the engine
3. `request_queue.py` + `test_queue.py`: threads, a lock, and fairness
4. `tutor.py`: Streamlit reruns, `st.session_state`, the `drive()` loop
5. `app_state.py`: what `st.cache_resource` shares between users
6. `start.ps1` or `start.sh`: processes, ports and the tunnel

---

## Known limitations
- Answers come from a 3B-parameter model: good on direct questions, weaker on
  synthesis across lectures.
- Lectures with sub-lectures are stored twice (e.g. 4.2 and 4.2.1 hold the same text),
  which slightly skews retrieval scores.
- One laptop = limited capacity; see `benchmark.py` for how many simultaneous answers yours handles.
- The quick-tunnel link changes on every start.
