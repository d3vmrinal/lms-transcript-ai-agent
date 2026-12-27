// demo_okf.js - walks through the concept notes in demo_okf.json. No AI runs on this page:
// it shows which notes an AI would open for a question, and how much it would have to read.

const $ = id => document.getElementById(id);
const TRY = {
  "corporate-finance": ["How does beta affect WACC?", "When does IRR mislead?", "Why does idle cash cause problems?"],
  "macroeconomics": ["How does the repo rate affect inflation?", "What is the impossible trinity?", "What causes crowding out?"],
  "society": ["How are Hobbes and Rousseau different?", "What did Weber say about capitalism?", "What is anomie?"],
  "supply-chain": ["What causes the bullwhip effect?", "How is safety stock linked to forecasting?", "How do I choose a transport mode?"],
};
let all, key, course;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function button(cls, text, onClick) {
  const b = el("button", cls, text);
  b.type = "button";
  b.onclick = onClick;
  return b;
}
const LINK = /\[([^\]]+)\]\(([\w-]+)\)/g;
const linksIn = slug => [...new Set([...course.notes[slug].text.matchAll(LINK)].map(m => m[2]))];
const linksTo = slug => Object.keys(course.notes).filter(s => s !== slug && linksIn(s).includes(slug));
const size = slug => course.notes[slug].text.replace(LINK, "$1").split(/\s+/).length;

function noteText(slug) {                        // the note, with its links turned into buttons
  const p = el("p"), text = course.notes[slug].text;
  let at = 0;
  for (const m of text.matchAll(LINK)) {
    p.append(text.slice(at, m.index), button("ref", m[1], () => open(m[2])));
    at = m.index + m[0].length;
  }
  p.append(text.slice(at));
  return p;
}

// ---------- finding the notes for a question ----------
const SMALL = new Set("what whats is are the a an of how do does did in to and or for i me my it why when explain give tell about this that with affect cause causes linked different difference compare between say said problems problem work works mean".split(" "));
const stem = w => w.replace(/(ies|ing|ed|es|s)$/, "");
const words = s => s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(w => w && !SMALL.has(w)).map(stem);

function rank(question) {
  const asked = [...new Set(words(question))], notes = Object.entries(course.notes);
  const has = (list, w) => list.some(x => x === w || (w.length > 4 && x.startsWith(w)) || (x.length > 4 && w.startsWith(x)));
  const rows = notes.map(([slug, n]) => ({ slug, title: words(n.title), text: words(n.text.replace(LINK, "$1")) }));
  const weight = Object.fromEntries(asked.map(w => [w, Math.log(1 + rows.length / (1 + rows.filter(r => has(r.title, w) || has(r.text, w)).length))]));
  return rows.map(r => [asked.reduce((sum, w) => sum + weight[w] * (has(r.title, w) ? 3 : has(r.text, w) ? 1 : 0), 0), r.slug,
                        asked.filter(w => has(r.title, w))])
             .filter(r => r[0] > 0).sort((a, b) => b[0] - a[0]);
}

function route(from, to) {                       // shortest way between two notes, links followed both ways
  const back = { [from]: null }, queue = [from];
  while (queue.length) {
    const s = queue.shift();
    if (s === to) { const path = []; for (let x = to; x; x = back[x]) path.unshift(x); return path; }
    for (const n of [...linksIn(s), ...linksTo(s)]) if (!(n in back)) { back[n] = s; queue.push(n); }
  }
  return [from];
}

function find(question) {
  const ranked = rank(question);
  if (!ranked.length) return nothing(question);
  const first = ranked[0];
  // a second concept named in the question ("beta" ... "WACC") gives the walk a destination
  const second = ranked.slice(1, 8).find(r => r[2].some(w => !first[2].includes(w)) && r[2].length);
  let path = [first[1]];
  if (second) {                                  // walk in the order the question names them
    const at = r => Math.min(...r[2].map(w => words(question).indexOf(w)));
    const ends = [first, second].sort((a, b) => at(a) - at(b));
    path = route(ends[0][1], ends[1][1]);
    if (path.length > 5) path = [first[1]];
  }
  const joined = path.length > 1;
  if (!joined) path = path.concat(linksIn(first[1]).slice(0, 2));
  show(path, first[1], question, joined);
}

// ---------- screens ----------
function home() {
  $("view").replaceChildren(el("h1", "", "See how concepts connect"), el("p", "soft", `${course.about} · ${Object.keys(course.notes).length} concepts`));
  for (const q of TRY[key]) $("view").append(button("start", q, () => find(q)));
}
function nothing(question) {
  $("view").replaceChildren(el("h1", "", "No note on that"), el("p", "", `Nothing here matches “${question}”. That's the weak side of OKF: it only knows what someone wrote a note for. This is where the tutor would fall back to RAG and search the full lectures.`));
  for (const q of TRY[key]) $("view").append(button("start", q, () => find(q)));
}

function show(path, main, question, joined) {
  const view = $("view"), read = path.reduce((sum, s) => sum + size(s), 0);
  const { lecture, lecture_words: full } = course.notes[main];
  view.replaceChildren(el("h1", "", question), el("p", "soft", joined ? "The links that join the two concepts:" : "The best note, and the ones it points to:"));
  const steps = el("ol", "path");
  for (const s of path) { const li = el("li"); li.append(button("chip", course.notes[s].title, () => open(s))); steps.append(li); }
  view.append(steps);
  for (const s of path) view.append(card(s));
  const count = el("div", "found");
  count.append(el("p", "", `Reading these ${path.length} notes: about ${read} words.`),
               el("p", "", `The tutor today reads one full lecture for a question like this (${lecture}): about ${full.toLocaleString("en-IN")} words, or ${Math.round(full / read)} times more.`),
               el("p", "soft", "Fewer words means a faster and cheaper answer. The lecture still wins on detail, so the two work best together."));
  view.append(count);
  scrollTo(0, 0);
}

function card(slug) {
  const n = course.notes[slug], box = el("article", "concept");
  box.append(el("h4", "", n.title), noteText(slug), el("p", "meta", `${course.modules[n.module]} · lecture ${n.lecture}`));
  return box;
}

function open(slug) {
  document.body.classList.remove("side-open");
  const view = $("view"), near = [...new Set([...linksIn(slug), ...linksTo(slug)])];
  view.replaceChildren(button("chip", "‹ Back to questions", home), card(slug), el("h4", "", "Connected to"));
  const chips = el("div", "chips");
  for (const s of near) chips.append(button("chip", course.notes[s].title, () => open(s)));
  view.append(chips);
  const file = el("p", "meta"), a = el("a", "", "See this note's file on GitHub");
  a.href = `https://github.com/d3vmrinal/lms-transcript-ai-agent/blob/main/okf/${key}/${course.notes[slug].module}/${slug}.md`;
  a.target = "_blank"; a.rel = "noopener";
  file.append(a);
  view.append(file);
  scrollTo(0, 0);
}

function tree() {
  $("tree").replaceChildren(...Object.entries(course.modules).map(([module, title]) => {
    const d = el("details"), list = Object.entries(course.notes).filter(([, n]) => n.module === module);
    d.append(el("summary", "", title), ...list.map(([slug, n]) => button("leaf", n.title, () => open(slug))));
    return d;
  }));
}

$("ask").onsubmit = e => {
  e.preventDefault();
  const q = $("q").value.trim();
  if (q) { $("q").value = ""; document.body.classList.remove("side-open"); find(q); }
};
$("open-side").onclick = () => $("open-side").setAttribute("aria-expanded", document.body.classList.toggle("side-open"));
$("course").onchange = () => {
  key = $("course").value; course = all.courses[key];
  $("term").textContent = course.about;
  $("q").placeholder = TRY[key][0];
  tree(); home();
};
fetch("demo_okf.json").then(r => r.json()).then(d => {
  all = d;
  for (const [k, c] of Object.entries(d.courses)) $("course").append(new Option(c.title, k));
  $("course").onchange();
}).catch(() => $("view").replaceChildren(el("p", "", "The notes didn't load. Please refresh the page.")));
